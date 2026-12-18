"""The Claude tool loop: send the question, run any tools Claude asks for, return the answer.

Our own loop on the Messages API (see the Decision in docs/kit-1-design.md). No tools are
registered yet (they arrive from M2-03), so today a question takes exactly one request; the
loop already handles `tool_use` and `pause_turn` so adding tools changes nothing here.
"""

import logging
from dataclasses import dataclass

import anthropic
from anthropic.types.beta import (
    BetaContentBlockParam,
    BetaMessage,
    BetaMessageParam,
    BetaToolResultBlockParam,
)
from fastapi.concurrency import run_in_threadpool

from kit_server.answers import Answered, NotAnswered, Reason
from kit_server.api.ask import Question
from kit_server.assistant.budget import BudgetLedger
from kit_server.assistant.pricing import cost_usd
from kit_server.assistant.prompt import SYSTEM_PROMPT
from kit_server.vision.frames import FrameUnreadableError, fit_frame

logger = logging.getLogger(__name__)

# On a policy decline, the API re-runs the question on the model Anthropic recommends for
# that kind of decline, inside the same call (PRD F-7 still counts its cost).
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# Answers are short, but thinking counts toward this limit too.
MAX_TOKENS = 8_000

# A guard against a runaway loop once tools exist; no real question needs this many turns.
MAX_TURNS = 8


@dataclass(frozen=True)
class ClaudeConfig:
    model: str
    effort: str


class ClaudeAssistant:
    def __init__(
        self, client: anthropic.AsyncAnthropic, config: ClaudeConfig, ledger: BudgetLedger
    ) -> None:
        self._client = client
        self._config = config
        self._ledger = ledger

    async def ask(self, question: Question) -> Answered | NotAnswered:
        if await self._ledger.reached():
            return NotAnswered(
                reason=Reason.BUDGET_REACHED,
                message=(
                    f"This month's Claude budget (${self._ledger.cap_usd:.2f}) is used up. "
                    "Raise KIT_MONTHLY_BUDGET_USD on the server, or wait for next month."
                ),
            )

        content: list[BetaContentBlockParam] = []
        if question.image is not None:
            # Resized to exactly what Claude accepts, so its boxes are in known pixels
            # (CLAUDE.md rule 5). Decoding is CPU work; keep it off the event loop.
            try:
                frame = await run_in_threadpool(fit_frame, question.image)
            except FrameUnreadableError:
                return NotAnswered(
                    reason=Reason.IMAGE_UNREADABLE,
                    message=(
                        "I couldn't read the camera frame. Ask again, or turn the camera off "
                        "and ask without it."
                    ),
                )
            content.append(frame.image_block())
        content.append({"type": "text", "text": question.transcript})
        messages: list[BetaMessageParam] = [{"role": "user", "content": content}]
        total_cost = 0.0

        for _turn in range(MAX_TURNS):
            try:
                response = await self._send(messages)
            except anthropic.APIError as error:
                _log_api_error(error)
                return _unavailable()

            cost = cost_usd(response.usage, self._config.model)
            total_cost += cost
            await self._ledger.add(cost)

            if response.stop_reason == "refusal":
                # Every model in the fallback chain declined.
                category = response.stop_details.category if response.stop_details else None
                logger.info("claude refused category=%s", category)
                return NotAnswered(
                    reason=Reason.CLAUDE_REFUSED,
                    message="I can't help with that one. Rephrasing it usually helps.",
                )

            if response.stop_reason in ("tool_use", "pause_turn"):
                # Pass Claude's turn back unchanged, thinking blocks included.
                messages.append({"role": "assistant", "content": response.content})
                if response.stop_reason == "tool_use":
                    messages.append({"role": "user", "content": _run_tools(response)})
                continue

            text = "".join(block.text for block in response.content if block.type == "text")
            if response.stop_reason == "max_tokens":
                logger.warning("claude hit max_tokens=%d", MAX_TOKENS)
            if not text.strip():
                logger.warning("claude returned no text stop_reason=%s", response.stop_reason)
                return _unavailable()
            return Answered(
                transcript=question.transcript,
                text=text.strip(),
                cost_usd=round(total_cost, 6),
            )

        logger.warning("claude tool loop stopped after %d turns", MAX_TURNS)
        return _unavailable()

    async def _send(self, messages: list[BetaMessageParam]) -> BetaMessage:
        return await self._client.beta.messages.create(
            model=self._config.model,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            messages=messages,
            # Thinking is always on for Opus 5.5; effort is the only control.
            output_config={"effort": self._config.effort},  # pyright: ignore[reportArgumentType]  # validated in settings
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )


def _run_tools(response: BetaMessage) -> list[BetaContentBlockParam]:
    """Answer every tool call. No tools exist yet, so each gets an error Claude can read."""
    results: list[BetaContentBlockParam] = []
    for block in response.content:
        if block.type == "tool_use":
            result: BetaToolResultBlockParam = {
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": f"Unknown tool {block.name!r}; no tools are available.",
                "is_error": True,
            }
            results.append(result)
    return results


def _unavailable() -> NotAnswered:
    return NotAnswered(
        reason=Reason.CLAUDE_UNAVAILABLE,
        message="I couldn't reach Claude just now. Ask again in a few seconds.",
    )


def _log_api_error(error: anthropic.APIError) -> None:
    # Status and request id only: the error body can echo the question back.
    if isinstance(error, anthropic.AuthenticationError):
        logger.error("claude rejected the API key: check ANTHROPIC_API_KEY in .env")
    elif isinstance(error, anthropic.APIStatusError):
        logger.warning("claude error status=%d request_id=%s", error.status_code, error.request_id)
    else:
        logger.warning("claude unreachable: %s", type(error).__name__)
