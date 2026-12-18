import base64
import io
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import pytest
from PIL import Image

from kit_server.answers import Answered, NotAnswered, Reason
from kit_server.api.ask import Question
from kit_server.api.uploads import ImageKind
from kit_server.assistant.budget import BudgetLedger
from kit_server.assistant.claude import (
    FALLBACK_BETA,
    MAX_TURNS,
    ClaudeAssistant,
    ClaudeConfig,
)
from kit_server.assistant.prompt import SYSTEM_PROMPT
from tests.assistant.fake_claude import FakeClaude, message

QUESTION = Question(
    transcript="Kit, what's Ohm's law?", session_id="s-1", image=None, image_kind=None, timers=[]
)


def december() -> datetime:
    return datetime(2026, 12, 16, tzinfo=UTC)


def make(
    fake: FakeClaude,
    tmp_path: Path,
    *,
    cap: float = 20.0,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> tuple[ClaudeAssistant, BudgetLedger]:
    ledger = BudgetLedger(tmp_path / "budget.json", cap, clock=december)
    assistant = ClaudeAssistant(
        fake.client(transport), ClaudeConfig(model="claude-opus-5-5", effort="low"), ledger
    )
    return assistant, ledger


async def test_answers_a_text_question_with_its_cost(tmp_path: Path) -> None:
    fake = FakeClaude(message("V = IR.\nWhy: ...", input_tokens=1_000, output_tokens=200))
    assistant, ledger = make(fake, tmp_path)

    result = await assistant.ask(QUESTION)

    # 1,000 in at $4/M + 200 out at $20/M = $0.004 + $0.004
    assert result == Answered(
        transcript="Kit, what's Ohm's law?", text="V = IR.\nWhy: ...", cost_usd=0.008
    )
    assert await ledger.spent_usd() == pytest.approx(0.008)


async def test_sends_model_effort_prompt_and_fallbacks(tmp_path: Path) -> None:
    fake = FakeClaude(message())
    assistant, _ = make(fake, tmp_path)

    await assistant.ask(QUESTION)

    (body,) = fake.bodies
    assert body["model"] == "claude-opus-5-5"
    assert body["output_config"] == {"effort": "low"}
    assert body["system"] == SYSTEM_PROMPT
    assert body["messages"] == [
        {"role": "user", "content": [{"type": "text", "text": "Kit, what's Ohm's law?"}]}
    ]
    assert body["fallbacks"] == "default"
    assert "thinking" not in body  # always on for Opus 5.5; sending "disabled" is a 400
    assert FALLBACK_BETA in fake.requests[0].headers["anthropic-beta"]


async def test_budget_reached_skips_claude(tmp_path: Path) -> None:
    fake = FakeClaude()  # any request would fail: no replies queued
    assistant, ledger = make(fake, tmp_path, cap=1.0)
    await ledger.add(1.0)

    result = await assistant.ask(QUESTION)

    assert isinstance(result, NotAnswered)
    assert result.reason == Reason.BUDGET_REACHED
    assert "$1.00" in result.message
    assert fake.requests == []


async def test_spend_reaching_the_cap_stops_the_next_question(tmp_path: Path) -> None:
    # $4 + $20 = $0.024 per question; the cap allows exactly one.
    fake = FakeClaude(message(input_tokens=1_000, output_tokens=1_000))
    assistant, _ = make(fake, tmp_path, cap=0.024)

    first = await assistant.ask(QUESTION)
    second = await assistant.ask(QUESTION)

    assert first.answered
    assert isinstance(second, NotAnswered)
    assert second.reason == Reason.BUDGET_REACHED


async def test_refusal_is_claude_refused_and_still_counted(tmp_path: Path) -> None:
    fake = FakeClaude(
        message(
            None,
            stop_reason="refusal",
            content=[],
            stop_details={"type": "refusal", "category": "cyber", "explanation": None},
        )
    )
    assistant, ledger = make(fake, tmp_path)

    result = await assistant.ask(QUESTION)

    assert isinstance(result, NotAnswered)
    assert result.reason == Reason.CLAUDE_REFUSED
    assert await ledger.spent_usd() > 0


@pytest.mark.parametrize("status", [401, 429, 500, 529])
async def test_api_errors_are_claude_unavailable(tmp_path: Path, status: int) -> None:
    assistant, ledger = make(FakeClaude(status), tmp_path)

    result = await assistant.ask(QUESTION)

    assert isinstance(result, NotAnswered)
    assert result.reason == Reason.CLAUDE_UNAVAILABLE
    assert await ledger.spent_usd() == 0


async def test_network_failure_is_claude_unavailable(tmp_path: Path) -> None:
    def refuse(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("no route", request=request)

    assistant, _ = make(FakeClaude(), tmp_path, transport=httpx2.MockTransport(refuse))

    result = await assistant.ask(QUESTION)

    assert isinstance(result, NotAnswered)
    assert result.reason == Reason.CLAUDE_UNAVAILABLE


async def test_no_text_is_claude_unavailable(tmp_path: Path) -> None:
    assistant, _ = make(FakeClaude(message("   ")), tmp_path)

    result = await assistant.ask(QUESTION)

    assert isinstance(result, NotAnswered)
    assert result.reason == Reason.CLAUDE_UNAVAILABLE


async def test_unknown_tool_call_gets_an_error_result_and_the_loop_continues(
    tmp_path: Path,
) -> None:
    tool_turn = message(
        None,
        stop_reason="tool_use",
        content=[{"type": "tool_use", "id": "toolu_1", "name": "highlight", "input": {}}],
    )
    fake = FakeClaude(tool_turn, message("Done."))
    assistant, _ = make(fake, tmp_path)

    result = await assistant.ask(QUESTION)

    assert isinstance(result, Answered)
    assert result.text == "Done."
    assert result.cost_usd == pytest.approx(0.008 * 2)
    second = fake.bodies[1]["messages"]
    assert second[1]["role"] == "assistant"
    assert second[1]["content"][0]["type"] == "tool_use"  # Claude's turn passed back as-is
    assert second[2]["content"][0]["tool_use_id"] == "toolu_1"
    assert second[2]["content"][0]["is_error"] is True


async def test_pause_turn_continues_without_a_tool_result(tmp_path: Path) -> None:
    fake = FakeClaude(message("Working", stop_reason="pause_turn"), message("Done."))
    assistant, _ = make(fake, tmp_path)

    result = await assistant.ask(QUESTION)

    assert isinstance(result, Answered)
    assert [m["role"] for m in fake.bodies[1]["messages"]] == ["user", "assistant"]


async def test_a_runaway_loop_stops(tmp_path: Path) -> None:
    turns = [message("...", stop_reason="pause_turn") for _ in range(MAX_TURNS)]
    fake = FakeClaude(*turns)
    assistant, _ = make(fake, tmp_path)

    result = await assistant.ask(QUESTION)

    assert isinstance(result, NotAnswered)
    assert result.reason == Reason.CLAUDE_UNAVAILABLE
    assert len(fake.requests) == MAX_TURNS


def frame(size: tuple[int, int]) -> bytes:
    """A synthetic camera frame (CLAUDE.md rule 2: never real photos)."""
    output = io.BytesIO()
    Image.new("RGB", size, "green").save(output, format="JPEG")
    return output.getvalue()


async def test_a_camera_frame_is_resized_and_sent_before_the_question(tmp_path: Path) -> None:
    fake = FakeClaude(message())
    assistant, _ = make(fake, tmp_path)

    await assistant.ask(replace(QUESTION, image=frame((3840, 2160)), image_kind=ImageKind.JPEG))

    image_block, text_block = fake.bodies[0]["messages"][0]["content"]
    assert image_block["type"] == "image"
    assert image_block["transformations"] == {"oversized_image": "error"}
    with Image.open(io.BytesIO(base64.b64decode(image_block["source"]["data"]))) as sent:
        assert sent.size == (2576, 1449)
    assert text_block == {"type": "text", "text": "Kit, what's Ohm's law?"}


async def test_an_undecodable_frame_is_image_unreadable_without_calling_claude(
    tmp_path: Path,
) -> None:
    fake = FakeClaude()
    assistant, ledger = make(fake, tmp_path)
    corrupt = b"\xff\xd8\xff\xe0" + b"\x00" * 64  # a JPEG signature with nothing behind it

    result = await assistant.ask(replace(QUESTION, image=corrupt, image_kind=ImageKind.JPEG))

    assert isinstance(result, NotAnswered)
    assert result.reason == Reason.IMAGE_UNREADABLE
    assert fake.requests == []
    assert await ledger.spent_usd() == 0
