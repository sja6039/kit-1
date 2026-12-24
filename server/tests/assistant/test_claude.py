import base64
import io
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx2
import pytest
from PIL import Image

from kit_server.answers import (
    Answered,
    HighlightAction,
    NotAnswered,
    Reason,
    RunningTimer,
    SetTimerAction,
)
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
from kit_server.storage.notebook import NotebookStore
from kit_server.tools.base import Toolbox
from kit_server.tools.find_datasheet import make_find_datasheet
from kit_server.tools.flag_safety import make_flag_safety
from kit_server.tools.kit import make_kit_toolbox
from kit_server.tools.open_tab import make_open_tab
from tests.assistant.fake_claude import FakeClaude, message
from tests.tools.situation import SITUATION

CONTEXT = {
    "type": "text",
    "text": (
        "[Kit] Now: Thursday 2026-12-17 14:00 (America/New_York).\nRunning timers: none.\n"
        "Camera: off, no image."
    ),
}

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
    toolbox: Toolbox | None = None,
) -> tuple[ClaudeAssistant, BudgetLedger]:
    ledger = BudgetLedger(tmp_path / "budget.json", cap, clock=december)
    assistant = ClaudeAssistant(
        fake.client(transport),
        ClaudeConfig(model="claude-opus-5-5", effort="low", timezone=SITUATION.timezone),
        ledger,
        toolbox,
        clock=lambda: SITUATION.now,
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
    # The prompt and tools are cached for an hour; the question itself automatically.
    assert body["system"] == [
        {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral", "ttl": "1h"}}
    ]
    assert body["cache_control"] == {"type": "ephemeral"}
    assert body["messages"] == [
        {"role": "user", "content": [CONTEXT, {"type": "text", "text": "Kit, what's Ohm's law?"}]}
    ]
    assert body["fallbacks"] == "default"
    assert "thinking" not in body  # always on for Opus 5.5; sending "disabled" is a 400
    assert FALLBACK_BETA in fake.requests[0].headers["anthropic-beta"]


async def test_the_question_s_effort_overrides_the_server_s(tmp_path: Path) -> None:
    fake = FakeClaude(message())
    assistant, _ = make(fake, tmp_path)

    await assistant.ask(replace(QUESTION, effort="high"))

    assert fake.bodies[0]["output_config"] == {"effort": "high"}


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

    context, image_block, text_block = fake.bodies[0]["messages"][0]["content"]
    assert context["text"].endswith("Camera image: 2576x1449 pixels (for highlight boxes).")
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


KIT_TOOLS = Toolbox(
    tools=[make_flag_safety(), make_find_datasheet(), make_open_tab()],
    web_searches_per_question=2,
)


def tool_call(
    name: str, tool_input: dict[str, object], call_id: str = "toolu_1"
) -> dict[str, object]:
    return {"type": "tool_use", "id": call_id, "name": name, "input": tool_input}


async def test_sends_kit_tools_and_capped_direct_web_search(tmp_path: Path) -> None:
    fake = FakeClaude(message())
    assistant, _ = make(fake, tmp_path, toolbox=KIT_TOOLS)

    await assistant.ask(QUESTION)

    tools = fake.bodies[0]["tools"]
    assert [t["name"] for t in tools] == ["flag_safety", "find_datasheet", "open_tab", "web_search"]
    assert all(t["strict"] for t in tools[:3])
    assert tools[3] == {
        "type": "web_search_20260318",
        "name": "web_search",
        "max_uses": 2,
        "allowed_callers": ["direct"],
    }


async def test_no_web_search_when_turned_off(tmp_path: Path) -> None:
    fake = FakeClaude(message())
    assistant, _ = make(fake, tmp_path, toolbox=Toolbox(tools=[make_open_tab()]))

    await assistant.ask(QUESTION)

    assert [t["name"] for t in fake.bodies[0]["tools"]] == ["open_tab"]


async def test_find_datasheet_becomes_an_open_tab_action(tmp_path: Path) -> None:
    fake = FakeClaude(
        message(
            None,
            stop_reason="tool_use",
            content=[tool_call("find_datasheet", {"part_number": "NE555P"})],
        ),
        message("That's a 555 timer. Its datasheet is open."),
    )
    assistant, _ = make(fake, tmp_path, toolbox=KIT_TOOLS)

    result = await assistant.ask(QUESTION)

    assert isinstance(result, Answered)
    assert [a.model_dump() for a in result.actions] == [
        {
            "type": "open_tab",
            "url": "https://www.digikey.com/en/products/result?keywords=NE555P",
            "title": "NE555P parts search",
        }
    ]
    tool_result = fake.bodies[1]["messages"][2]["content"][0]
    assert tool_result["tool_use_id"] == "toolu_1"
    assert "is_error" not in tool_result


async def test_a_refused_url_goes_back_to_claude_as_an_error(tmp_path: Path) -> None:
    fake = FakeClaude(
        message(
            None,
            stop_reason="tool_use",
            content=[tool_call("open_tab", {"url": "file:///C:/x", "title": "x"})],
        ),
        message("I can't open that."),
    )
    assistant, _ = make(fake, tmp_path, toolbox=KIT_TOOLS)

    result = await assistant.ask(QUESTION)

    assert isinstance(result, Answered)
    assert result.actions == []
    tool_result = fake.bodies[1]["messages"][2]["content"][0]
    assert tool_result["is_error"] is True
    assert "https" in tool_result["content"]


async def test_at_most_two_tabs_per_answer(tmp_path: Path) -> None:
    calls = [
        tool_call("open_tab", {"url": f"https://example.com/{n}", "title": str(n)}, f"toolu_{n}")
        for n in range(3)
    ]
    fake = FakeClaude(message(None, stop_reason="tool_use", content=calls), message("Opened."))
    assistant, _ = make(fake, tmp_path, toolbox=KIT_TOOLS)

    result = await assistant.ask(QUESTION)

    assert isinstance(result, Answered)
    assert [a.model_dump()["url"] for a in result.actions] == [
        "https://example.com/0",
        "https://example.com/1",
    ]
    results = fake.bodies[1]["messages"][2]["content"]
    assert [r.get("is_error", False) for r in results] == [False, False, True]


async def test_web_search_citations_become_https_sources_and_searches_are_charged(
    tmp_path: Path,
) -> None:
    def cited(text: str, url: str, title: str) -> dict[str, object]:
        location = {
            "type": "web_search_result_location",
            "url": url,
            "title": title,
            "encrypted_index": "x",
            "cited_text": "...",
        }
        return {"type": "text", "text": text, "citations": [location]}

    content: list[dict[str, object]] = [
        {
            "type": "server_tool_use",
            "id": "srvtoolu_1",
            "name": "web_search",
            "input": {"query": "esp32-c6 pins"},
        },
        {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1", "content": []},
        cited("GPIO8 drives the LED. ", "https://docs.example.com/c6", "ESP32-C6 guide"),
        cited("Strapping pins: 8 and 9.", "https://docs.example.com/c6", "ESP32-C6 guide"),
        cited(" Skip this.", "http://insecure.example.com", "Old page"),
    ]
    usage = {
        "input_tokens": 1_000,
        "output_tokens": 200,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 0,
        "server_tool_use": {"web_search_requests": 2, "web_fetch_requests": 0},
    }
    fake = FakeClaude(message(content=content, usage=usage))
    assistant, ledger = make(fake, tmp_path, toolbox=KIT_TOOLS)

    result = await assistant.ask(QUESTION)

    assert isinstance(result, Answered)
    assert result.text == "GPIO8 drives the LED. Strapping pins: 8 and 9. Skip this."
    assert [s.model_dump() for s in result.sources] == [
        {"url": "https://docs.example.com/c6", "title": "ESP32-C6 guide"}
    ]
    assert result.cost_usd == pytest.approx(0.008 + 0.02)
    assert await ledger.spent_usd() == pytest.approx(0.028)


async def test_a_safety_note_comes_back_and_only_one_per_answer(tmp_path: Path) -> None:
    calls = [
        tool_call("flag_safety", {"message": "Unplug it first."}, "toolu_1"),
        tool_call("flag_safety", {"message": "Wear glasses."}, "toolu_2"),
    ]
    fake = FakeClaude(
        message(None, stop_reason="tool_use", content=calls), message("The fuse is by the inlet.")
    )
    assistant, _ = make(fake, tmp_path, toolbox=KIT_TOOLS)

    result = await assistant.ask(QUESTION)

    assert isinstance(result, Answered)
    assert [a.model_dump() for a in result.actions] == [
        {"type": "safety", "message": "Unplug it first."}
    ]
    results = fake.bodies[1]["messages"][2]["content"]
    assert [r.get("is_error", False) for r in results] == [False, True]


def test_the_prompt_names_the_safety_tool_and_warns_against_false_alarms() -> None:
    assert "flag_safety" in SYSTEM_PROMPT
    assert "false alarm" in SYSTEM_PROMPT.lower()


async def test_running_timers_are_listed_and_can_be_cancelled(tmp_path: Path) -> None:
    glue = RunningTimer(
        id="t-1", label="Check the glue", fire_at=SITUATION.now + timedelta(minutes=10)
    )
    fake = FakeClaude(
        message(None, stop_reason="tool_use", content=[tool_call("cancel_timer", {"id": "t-1"})]),
        message("Cancelled the glue timer."),
    )
    assistant, _ = make(fake, tmp_path, toolbox=make_kit_toolbox())

    result = await assistant.ask(replace(QUESTION, timers=[glue]))

    first = fake.bodies[0]["messages"][0]["content"][0]["text"]
    assert "- t-1: 'Check the glue' at 14:10, in 10 minutes" in first
    assert isinstance(result, Answered)
    assert [a.model_dump() for a in result.actions] == [{"type": "cancel_timer", "id": "t-1"}]


async def test_set_timer_becomes_a_utc_action(tmp_path: Path) -> None:
    call = tool_call(
        "set_timer", {"label": "Check the glue", "delay_seconds": 600, "at_local_time": None}
    )
    fake = FakeClaude(message(None, stop_reason="tool_use", content=[call]), message("Set."))
    assistant, _ = make(fake, tmp_path, toolbox=make_kit_toolbox())

    result = await assistant.ask(QUESTION)

    assert isinstance(result, Answered)
    (action,) = result.actions
    assert isinstance(action, SetTimerAction)
    assert action.fire_at == datetime(2026, 12, 17, 19, 10, tzinfo=UTC)


async def test_highlight_boxes_come_back_in_camera_frame_pixels(tmp_path: Path) -> None:
    # A 3840x2160 frame is sent at 2576x1449 (see the resize test above); Claude's box on
    # the right half of that image must land on the right half of the camera frame.
    fake = FakeClaude(
        message(
            None,
            stop_reason="tool_use",
            content=[
                tool_call(
                    "highlight",
                    {"boxes": [{"label": "R1", "x1": 1288, "y1": 0, "x2": 2576, "y2": 1449}]},
                )
            ],
        ),
        message("The boxed one is R1."),
    )
    assistant, _ = make(fake, tmp_path, toolbox=make_kit_toolbox())

    result = await assistant.ask(
        replace(QUESTION, image=frame((3840, 2160)), image_kind=ImageKind.JPEG)
    )

    assert isinstance(result, Answered)
    (action,) = result.actions
    assert isinstance(action, HighlightAction)
    assert [box.model_dump() for box in action.boxes] == [
        {"label": "R1", "x": 1920, "y": 0, "w": 1920, "h": 2160}
    ]


async def test_highlight_without_a_frame_is_an_error_for_claude(tmp_path: Path) -> None:
    box = {"label": "R1", "x1": 0, "y1": 0, "x2": 10, "y2": 10}
    fake = FakeClaude(
        message(None, stop_reason="tool_use", content=[tool_call("highlight", {"boxes": [box]})]),
        message("The camera is off."),
    )
    assistant, _ = make(fake, tmp_path, toolbox=make_kit_toolbox())

    result = await assistant.ask(QUESTION)

    assert isinstance(result, Answered)
    assert result.actions == []
    assert fake.bodies[1]["messages"][2]["content"][0]["is_error"] is True


async def test_the_current_project_is_in_the_kit_line(tmp_path: Path) -> None:
    notebook = NotebookStore(tmp_path / "kit.db")
    notebook.start_project("LED cube")  # made up (CLAUDE.md rule 2)
    fake = FakeClaude(message())
    assistant, _ = make(fake, tmp_path, toolbox=make_kit_toolbox(notebook))

    await assistant.ask(QUESTION)

    context = fake.bodies[0]["messages"][0]["content"][0]["text"]
    assert context.endswith("Camera: off, no image.\nCurrent project: LED cube.")


async def test_an_answer_written_with_its_highlight_finishes_in_one_round(tmp_path: Path) -> None:
    fake = FakeClaude(
        message(
            None,
            stop_reason="tool_use",
            content=[
                {"type": "text", "text": "That's the 555, boxed as U1."},
                tool_call(
                    "highlight",
                    {"boxes": [{"label": "U1", "x1": 10, "y1": 10, "x2": 60, "y2": 40}]},
                ),
            ],
        )
    )
    assistant, _ = make(fake, tmp_path, toolbox=make_kit_toolbox())

    result = await assistant.ask(replace(QUESTION, image=frame((800, 600)), image_kind="jpeg"))

    assert isinstance(result, Answered)
    assert result.text == "That's the 555, boxed as U1."
    assert [type(a) for a in result.actions] == [HighlightAction]
    assert len(fake.bodies) == 1  # no second round


async def test_a_tool_call_without_an_answer_still_gets_its_result(tmp_path: Path) -> None:
    fake = FakeClaude(
        message(
            None,
            stop_reason="tool_use",
            content=[tool_call("open_tab", {"url": "https://example.com/p", "title": "p"})],
        ),
        message("The pinout is open."),
    )
    assistant, _ = make(fake, tmp_path, toolbox=KIT_TOOLS)

    result = await assistant.ask(QUESTION)

    assert isinstance(result, Answered)
    assert result.text == "The pinout is open."
    assert len(fake.bodies) == 2


async def test_a_failed_action_goes_back_to_claude_even_with_an_answer(tmp_path: Path) -> None:
    fake = FakeClaude(
        message(
            None,
            stop_reason="tool_use",
            content=[
                {"type": "text", "text": "Opening it."},
                tool_call("open_tab", {"url": "file:///C:/x", "title": "x"}),
            ],
        ),
        message("I can't open local files."),
    )
    assistant, _ = make(fake, tmp_path, toolbox=KIT_TOOLS)

    result = await assistant.ask(QUESTION)

    assert isinstance(result, Answered)
    assert result.text == "I can't open local files."
    assert fake.bodies[1]["messages"][2]["content"][0]["is_error"] is True


async def test_a_tool_whose_result_claude_needs_gets_a_second_round(tmp_path: Path) -> None:
    notebook = NotebookStore(tmp_path / "kit.db")
    notebook.start_project("LED cube")  # made up (CLAUDE.md rule 2)
    notebook.add_note("pin 4 is TX")  # made up
    fake = FakeClaude(
        message(
            None,
            stop_reason="tool_use",
            content=[
                {"type": "text", "text": "Let me check your notes."},
                tool_call("search_notes", {"query": "pin 4"}),
            ],
        ),
        message("You noted pin 4 is TX."),
    )
    assistant, _ = make(fake, tmp_path, toolbox=make_kit_toolbox(notebook))

    result = await assistant.ask(QUESTION)

    assert isinstance(result, Answered)
    assert result.text == "You noted pin 4 is TX."
    assert len(fake.bodies) == 2
