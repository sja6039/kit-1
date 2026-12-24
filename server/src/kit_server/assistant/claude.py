"""The Claude tool loop: send the question, run any tools Claude asks for, return the answer.

Our own loop on the Messages API (see the Decision in docs/kit-1-design.md). Kit's tools run
here and turn into actions for the app; Anthropic's web search runs on Anthropic's side, and
its citations become the answer's sources.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import anthropic
from anthropic.types.beta import (
    BetaContentBlockParam,
    BetaMessage,
    BetaMessageParam,
    BetaToolResultBlockParam,
)
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError

from kit_server.answers import (
    Action,
    Answered,
    CancelTimerAction,
    HighlightAction,
    NotAnswered,
    OpenTabAction,
    Reason,
    SafetyAction,
    SetTimerAction,
    Source,
)
from kit_server.api.ask import Question
from kit_server.assistant.budget import BudgetLedger
from kit_server.assistant.memory import EarlierBox, EarlierTurn, SessionMemory
from kit_server.assistant.pricing import cost_usd
from kit_server.assistant.prompt import SYSTEM_PROMPT
from kit_server.tools.base import FrameGeometry, Situation, Toolbox, ToolResult
from kit_server.tools.timers import describe
from kit_server.vision.frames import FittedFrame, FrameUnreadableError, fit_frame

logger = logging.getLogger(__name__)

# On a policy decline, the API re-runs the question on the model Anthropic recommends for
# that kind of decline, inside the same call (PRD F-7 still counts its cost).
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# Answers are short, but thinking counts toward this limit too.
MAX_TOKENS = 8_000

# A guard against a runaway loop; no real question needs this many turns.
MAX_TURNS = 8

# How many of each action one answer may carry: more tabs would bury the camera view, and
# one safety note is heard; several get tuned out.
ACTION_LIMITS: dict[type, tuple[int, str]] = {
    HighlightAction: (1, "highlight calls"),
    OpenTabAction: (2, "tabs"),
    SafetyAction: (1, "safety notes"),
    SetTimerAction: (3, "new timers"),
    CancelTimerAction: (10, "cancelled timers"),
}


UTC_ZONE = ZoneInfo("UTC")


@dataclass(frozen=True)
class ClaudeConfig:
    model: str
    effort: str
    timezone: ZoneInfo = UTC_ZONE


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ClaudeAssistant:
    def __init__(
        self,
        client: anthropic.AsyncAnthropic,
        config: ClaudeConfig,
        ledger: BudgetLedger,
        toolbox: Toolbox | None = None,
        clock: Callable[[], datetime] = _utc_now,
        memory: SessionMemory | None = None,
    ) -> None:
        self._client = client
        self._config = config
        self._ledger = ledger
        self._toolbox = toolbox or Toolbox()
        self._clock = clock
        # Earlier questions in the app session, for follow-ups (M4-03).
        self._memory = memory or SessionMemory()

    async def ask(self, question: Question) -> Answered | NotAnswered:
        if await self._ledger.reached():
            return NotAnswered(
                reason=Reason.BUDGET_REACHED,
                message=(
                    f"This month's Claude budget (${self._ledger.cap_usd:.2f}) is used up. "
                    "Raise KIT_MONTHLY_BUDGET_USD on the server, or wait for next month."
                ),
            )

        frame: FittedFrame | None = None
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
        situation = Situation(
            now=self._clock(),
            timezone=self._config.timezone,
            timers=tuple(question.timers),
            frame=FrameGeometry(sent=frame.sent, original=frame.original) if frame else None,
        )
        # Per-question facts go in the message, not the system prompt, which stays stable.
        earlier = self._memory.recent(question.session_id)
        context = _context(situation, earlier)
        if self._toolbox.context is not None:
            context += "\n" + await run_in_threadpool(self._toolbox.context)
        content: list[BetaContentBlockParam] = [{"type": "text", "text": context}]
        if frame is not None:
            content.append(frame.image_block())
        content.append({"type": "text", "text": question.transcript})
        messages: list[BetaMessageParam] = [{"role": "user", "content": content}]
        total_cost = 0.0
        actions: list[Action] = []

        for _turn in range(MAX_TURNS):
            try:
                response = await self._send(messages, question.effort or self._config.effort)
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

            text = "".join(block.text for block in response.content if block.type == "text")
            if response.stop_reason in ("tool_use", "pause_turn"):
                # Pass Claude's turn back unchanged, thinking blocks included.
                messages.append({"role": "assistant", "content": response.content})
                if response.stop_reason == "tool_use":
                    results = await self._run_tools(response, actions, situation)
                    if text.strip() and self._done_without_reply(response, results):
                        # The answer is written and the tools only acted in the app: sending
                        # their results back would cost a round trip for nothing.
                        return self._answered(
                            question, text, actions, response, total_cost, situation
                        )
                    messages.append({"role": "user", "content": results})
                continue

            if response.stop_reason == "max_tokens":
                logger.warning("claude hit max_tokens=%d", MAX_TOKENS)
            if not text.strip():
                logger.warning("claude returned no text stop_reason=%s", response.stop_reason)
                return _unavailable()
            return self._answered(question, text, actions, response, total_cost, situation)

        logger.warning("claude tool loop stopped after %d turns", MAX_TURNS)
        return _unavailable()

    def _answered(
        self,
        question: Question,
        text: str,
        actions: list[Action],
        response: BetaMessage,
        total_cost: float,
        situation: Situation,
    ) -> Answered:
        answer = Answered(
            transcript=question.transcript,
            text=text.strip(),
            actions=actions,
            sources=_sources(response),
            cost_usd=round(total_cost, 6),
        )
        self._memory.add(question.session_id, _turn(answer, situation))
        return answer

    def _done_without_reply(
        self, response: BetaMessage, results: list[BetaToolResultBlockParam]
    ) -> bool:
        """Whether every tool call in the turn worked and needs no reply from Claude."""
        calls = [block for block in response.content if block.type == "tool_use"]
        return all(not self._toolbox.needs_reply(call.name) for call in calls) and not any(
            result.get("is_error") for result in results
        )

    async def _send(self, messages: list[BetaMessageParam], effort: str) -> BetaMessage:
        return await self._client.beta.messages.create(
            model=self._config.model,
            max_tokens=MAX_TOKENS,
            # The prompt and tools are the same for every question: cached for an hour, since
            # bench questions come minutes apart. Then each question is cached automatically,
            # so a second round doesn't process the camera frame again.
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral", "ttl": "1h"},
                }
            ],
            cache_control={"type": "ephemeral"},
            messages=messages,
            tools=self._toolbox.definitions(),
            # Thinking is always on for Opus 5.5; effort is the only control.
            output_config={"effort": effort},  # pyright: ignore[reportArgumentType]  # validated in settings and /ask
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )

    async def _run_tools(
        self, response: BetaMessage, actions: list[Action], situation: Situation
    ) -> list[BetaToolResultBlockParam]:
        """Answer every call to Kit's tools, collecting their actions for the app.

        Web search calls (`server_tool_use`) are Anthropic's and get no result from us.
        """
        results: list[BetaToolResultBlockParam] = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            # Tools may block (the notebook's SQLite), so they run off the event loop.
            outcome = _within_limits(
                await run_in_threadpool(self._toolbox.run, block.name, block.input, situation),
                actions,
            )
            actions.extend(outcome.actions)
            result: BetaToolResultBlockParam = {
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": outcome.text,
            }
            if outcome.is_error:
                result["is_error"] = True
            results.append(result)
        return results


def _turn(answer: Answered, situation: Situation) -> EarlierTurn:
    """What a follow-up needs from this answer. Boxes go back into the pixels Claude saw."""
    boxes: list[EarlierBox] = []
    frame = situation.frame
    if frame is not None:
        sx, sy = frame.sent[0] / frame.original[0], frame.sent[1] / frame.original[1]
        for action in answer.actions:
            if isinstance(action, HighlightAction):
                boxes += [
                    EarlierBox(
                        b.label, round(b.x * sx), round(b.y * sy), round(b.w * sx), round(b.h * sy)
                    )
                    for b in action.boxes
                ]
    return EarlierTurn(
        asked_at=situation.now,
        question=answer.transcript,
        answer=answer.text,
        boxes=tuple(boxes),
        image_size=frame.sent if frame else None,
    )


def _earlier(turns: tuple[EarlierTurn, ...], situation: Situation) -> list[str]:
    """Earlier questions in the session, as text: follow-ups like "and the one next to it?"."""
    if not turns:
        return []
    lines = ["Earlier in this session, oldest first (for follow-up questions):"]
    now = situation.frame.sent if situation.frame else None
    for turn in turns:
        when = turn.asked_at.astimezone(situation.timezone)
        lines.append(f"- {when:%H:%M} Sam asked: {_quoted(turn.question)}")
        lines.append(f"  You answered: {_quoted(turn.answer)}")
        if turn.boxes and turn.image_size:
            if now is not None:
                # Put the boxes on this image; the same camera gives the same size, but scale
                # anyway in case it changed.
                sx, sy = now[0] / turn.image_size[0], now[1] / turn.image_size[1]
                where = "in this image's pixels if nothing has moved since"
            else:
                sx = sy = 1.0
                where = f"on that question's {turn.image_size[0]}x{turn.image_size[1]} image"
            drawn = "; ".join(
                f"{_quoted(b.label)} x={round(b.x * sx)} y={round(b.y * sy)} "
                f"w={round(b.w * sx)} h={round(b.h * sy)}"
                for b in turn.boxes
            )
            lines.append(f"  Boxes you drew ({where}): {drawn}")
    return lines


def _quoted(text: str) -> str:
    """Text on one line in quotes, so an answer's own lines can't look like Kit's notes."""
    return '"' + " ".join(text.split()).replace('"', "'") + '"'


def _context(situation: Situation, earlier: tuple[EarlierTurn, ...] = ()) -> str:
    """The time and the app's running timers, for 'in 10 minutes' and 'what timers are on';
    and earlier questions in the session, for follow-ups."""
    local = situation.local_now
    lines = [f"[Kit] Now: {local:%A %Y-%m-%d %H:%M} ({situation.timezone.key})."]
    if situation.timers:
        lines.append("Running timers:")
        lines += [
            f"- {timer.id}: '{timer.label}' at {describe(timer.fire_at, situation)}"
            for timer in sorted(situation.timers, key=lambda t: t.fire_at)
        ]
    else:
        lines.append("Running timers: none.")
    if situation.frame is not None:
        width, height = situation.frame.sent
        lines.append(f"Camera image: {width}x{height} pixels (for highlight boxes).")
    else:
        lines.append("Camera: off, no image.")
    lines += _earlier(earlier, situation)
    return "\n".join(lines)


def _within_limits(outcome: ToolResult, actions: list[Action]) -> ToolResult:
    for kind, (limit, plural) in ACTION_LIMITS.items():
        had = sum(isinstance(action, kind) for action in actions)
        adding = sum(isinstance(action, kind) for action in outcome.actions)
        if adding and had + adding > limit:
            return ToolResult(
                f"Not done: {limit} {plural} is the limit for one answer.", is_error=True
            )
    return outcome


def _sources(response: BetaMessage) -> list[Source]:
    """The https pages the final answer cites, in order, each once."""
    sources: dict[str, Source] = {}
    for block in response.content:
        if block.type != "text" or not block.citations:
            continue
        for citation in block.citations:
            if citation.type != "web_search_result_location" or citation.url in sources:
                continue
            try:
                sources[citation.url] = Source(url=citation.url, title=citation.title or "")
            except ValidationError:
                continue  # not https: never shown
    return list(sources.values())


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
