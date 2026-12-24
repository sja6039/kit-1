"""Follow-up questions (PRD F-6, M4-03): earlier turns in the session reach Claude as text.

Made-up questions and answers, and synthetic frames only (CLAUDE.md rule 2).
"""

import io
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image

from kit_server.answers import Answered, NotAnswered
from kit_server.api.ask import Question
from kit_server.api.uploads import ImageKind
from kit_server.assistant.budget import BudgetLedger
from kit_server.assistant.claude import ClaudeAssistant, ClaudeConfig
from kit_server.assistant.memory import (
    SESSIONS_REMEMBERED,
    TURNS_REMEMBERED,
    EarlierTurn,
    ForgettingHistory,
    SessionMemory,
)
from kit_server.tools.kit import make_kit_toolbox
from tests.assistant.fake_claude import FakeClaude, message
from tests.fakes import FakeHistory
from tests.tools.situation import SITUATION

QUESTION = Question(
    transcript="Kit, which one is the 10k resistor?",
    session_id="s-1",
    image=None,
    image_kind=None,
    timers=[],
)


def frame(size: tuple[int, int]) -> bytes:
    output = io.BytesIO()
    Image.new("RGB", size, "green").save(output, format="JPEG")
    return output.getvalue()


def make(fake: FakeClaude, tmp_path: Path, memory: SessionMemory) -> ClaudeAssistant:
    ledger = BudgetLedger(
        tmp_path / "budget.json", 20.0, clock=lambda: datetime(2026, 12, 16, tzinfo=UTC)
    )
    return ClaudeAssistant(
        fake.client(),
        ClaudeConfig(model="claude-opus-5-5", effort="low", timezone=SITUATION.timezone),
        ledger,
        make_kit_toolbox(),
        clock=lambda: SITUATION.now,
        memory=memory,
    )


def context(fake: FakeClaude, request: int) -> str:
    return fake.bodies[request]["messages"][0]["content"][0]["text"]


def highlighted(text: str, label: str, box: tuple[int, int, int, int]) -> dict[str, object]:
    x1, y1, x2, y2 = box
    return message(
        None,
        stop_reason="tool_use",
        content=[
            {"type": "text", "text": text},
            {
                "type": "tool_use",
                "id": "toolu_1",
                "name": "highlight",
                "input": {"boxes": [{"label": label, "x1": x1, "y1": y1, "x2": x2, "y2": y2}]},
            },
        ],
    )


async def test_a_follow_up_sees_the_earlier_question_and_answer(tmp_path: Path) -> None:
    fake = FakeClaude(
        message("Top left, brown-black-orange.\nWhy: those bands read 10 kΩ."),
        message("That's a 4.7k."),
    )
    assistant = make(fake, tmp_path, SessionMemory())

    await assistant.ask(QUESTION)
    await assistant.ask(replace(QUESTION, transcript="And the one next to it?"))

    assert "Earlier in this session" not in context(fake, 0)
    follow_up = context(fake, 1)
    assert 'Sam asked: "Kit, which one is the 10k resistor?"' in follow_up
    # On one line, so an answer can't pass for Kit's own notes.
    assert 'You answered: "Top left, brown-black-orange. Why: those bands read 10 kΩ."' in follow_up


async def test_another_session_starts_fresh(tmp_path: Path) -> None:
    fake = FakeClaude(message("Top left."), message("Hello."))
    assistant = make(fake, tmp_path, SessionMemory())

    await assistant.ask(QUESTION)
    await assistant.ask(replace(QUESTION, session_id="s-2", transcript="And the one next to it?"))

    assert "Earlier in this session" not in context(fake, 1)


async def test_earlier_boxes_are_given_in_the_new_image_s_pixels(tmp_path: Path) -> None:
    # A 3840x2160 frame is sent at 2576x1449; the box is in those pixels both times.
    fake = FakeClaude(
        highlighted("That's R1, boxed.", "R1", (1288, 100, 1388, 140)),
        message("The one to its right is R2."),
    )
    assistant = make(fake, tmp_path, SessionMemory())
    with_frame = replace(QUESTION, image=frame((3840, 2160)), image_kind=ImageKind.JPEG)

    await assistant.ask(with_frame)
    await assistant.ask(replace(with_frame, transcript="And the one next to it?"))

    assert (
        "Boxes you drew (in this image's pixels if nothing has moved since): "
        '"R1" x=1288 y=100 w=100 h=40'
    ) in context(fake, 1)


async def test_with_the_camera_off_earlier_boxes_say_which_image_they_were_on(
    tmp_path: Path,
) -> None:
    fake = FakeClaude(
        highlighted("That's R1, boxed.", "R1", (1288, 100, 1388, 140)),
        message("It's a 10k."),
    )
    assistant = make(fake, tmp_path, SessionMemory())

    await assistant.ask(replace(QUESTION, image=frame((3840, 2160)), image_kind=ImageKind.JPEG))
    await assistant.ask(replace(QUESTION, transcript="What value was it?"))

    assert "Boxes you drew (on that question's 2576x1449 image)" in context(fake, 1)


async def test_only_the_last_few_turns_are_sent(tmp_path: Path) -> None:
    fake = FakeClaude(*[message(f"Answer {n}.") for n in range(TURNS_REMEMBERED + 2)])
    assistant = make(fake, tmp_path, SessionMemory())

    for n in range(TURNS_REMEMBERED + 2):
        await assistant.ask(replace(QUESTION, transcript=f"Question {n}?"))

    last = context(fake, TURNS_REMEMBERED + 1)
    assert '"Question 0?"' not in last
    assert '"Question 1?"' in last
    assert '"Question 6?"' in last
    assert last.count("Sam asked:") == TURNS_REMEMBERED


async def test_a_question_kit_didnt_answer_isnt_remembered(tmp_path: Path) -> None:
    fake = FakeClaude(
        message(None, stop_reason="refusal", content=[]),
        message("Hello."),
    )
    memory = SessionMemory()
    assistant = make(fake, tmp_path, memory)

    first = await assistant.ask(QUESTION)
    second = await assistant.ask(replace(QUESTION, transcript="Hello?"))

    assert isinstance(first, NotAnswered)
    assert isinstance(second, Answered)
    assert "Earlier in this session" not in context(fake, 1)


def turn(question: str) -> EarlierTurn:
    return EarlierTurn(asked_at=SITUATION.now, question=question, answer="ok")


def test_the_least_recently_used_session_is_forgotten_first() -> None:
    memory = SessionMemory()
    for n in range(SESSIONS_REMEMBERED):
        memory.add(f"s-{n}", turn(f"q{n}"))
    memory.recent("s-0")  # used again, so s-1 is now the oldest

    memory.add("s-new", turn("q"))

    assert memory.recent("s-0")
    assert memory.recent("s-1") == ()
    assert memory.recent("s-new")


def test_deleting_all_history_also_forgets_follow_ups() -> None:
    memory = SessionMemory()
    memory.add("s-1", turn("q"))
    history = FakeHistory()

    ForgettingHistory(history, memory).delete_all()

    assert history.deleted == 1
    assert memory.recent("s-1") == ()
