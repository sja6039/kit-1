from pathlib import Path

import pytest

from kit_server.answers import Answered, NotAnswered, Reason
from kit_server.api.ask import Question
from kit_server.assistant.recording import RecordingAssistant
from kit_server.storage.history import HistoryStore
from tests.fakes import FakeAssistant

QUESTION = Question(
    transcript="what's a diode?", session_id="s-9", image=None, image_kind=None, timers=[]
)


async def test_answered_questions_are_saved(tmp_path: Path) -> None:
    history = HistoryStore(tmp_path / "kit.db")
    answer = Answered(transcript="what's a diode?", text="A one-way valve.", cost_usd=0.01)

    result = await RecordingAssistant(FakeAssistant(answer), history).ask(QUESTION)

    assert result == answer
    (saved,) = history.list()
    assert (saved.transcript, saved.text) == ("what's a diode?", "A one-way valve.")


async def test_unanswered_questions_are_not_saved(tmp_path: Path) -> None:
    history = HistoryStore(tmp_path / "kit.db")
    refusal = NotAnswered(reason=Reason.BUDGET_REACHED, message="Budget used up.")

    await RecordingAssistant(FakeAssistant(refusal), history).ask(QUESTION)

    assert history.list() == []


class BrokenHistory:
    def add(self, *, session_id: str, transcript: str, text: str, cost_usd: float) -> int:
        raise OSError("disk full")


async def test_a_save_failure_still_returns_the_answer(caplog: pytest.LogCaptureFixture) -> None:
    answer = Answered(transcript="q", text="a", cost_usd=0.01)

    result = await RecordingAssistant(FakeAssistant(answer), BrokenHistory()).ask(QUESTION)

    assert result == answer
    assert "couldn't save the answer to history" in caplog.text
