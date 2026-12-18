"""History store tests. All questions and answers here are made up (CLAUDE.md rule 2)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from kit_server.storage.history import MAX_PAGE, HistoryStore


class Clock:
    def __init__(self) -> None:
        self.when = datetime(2026, 12, 16, 18, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        self.when += timedelta(minutes=1)
        return self.when


def store(tmp_path: Path) -> HistoryStore:
    return HistoryStore(tmp_path / "kit.db", clock=Clock())


def add(history: HistoryStore, transcript: str, text: str = "An answer.") -> int:
    return history.add(session_id="s-1", transcript=transcript, text=text, cost_usd=0.01)


def test_lists_newest_first_with_utc_times(tmp_path: Path) -> None:
    history = store(tmp_path)
    add(history, "first question")
    add(history, "second question")

    entries = history.list()

    assert [e.transcript for e in entries] == ["second question", "first question"]
    assert entries[0].asked_at == "2026-12-16T18:02:00Z"


def test_survives_a_restart(tmp_path: Path) -> None:
    add(store(tmp_path), "what's a pull-up resistor?")

    assert [e.transcript for e in store(tmp_path).list()] == ["what's a pull-up resistor?"]


def test_search_matches_question_or_answer_ignoring_case(tmp_path: Path) -> None:
    history = store(tmp_path)
    add(history, "Which one is the RESISTOR?", "Top left.")
    add(history, "What's this chip?", "An LM358 op-amp.")
    add(history, "Is the iron hot?", "Yes, it's at 350 °C.")

    assert [e.transcript for e in history.list(query="resist")] == ["Which one is the RESISTOR?"]
    assert [e.transcript for e in history.list(query="op-AMP")] == ["What's this chip?"]
    assert history.list(query="capacitor") == []


def test_search_treats_wildcards_literally(tmp_path: Path) -> None:
    history = store(tmp_path)
    add(history, "Is 5% tolerance ok?")
    add(history, "What does 5 mean?")

    assert [e.transcript for e in history.list(query="5%")] == ["Is 5% tolerance ok?"]
    assert history.list(query="_") == []


def test_pages_with_before(tmp_path: Path) -> None:
    history = store(tmp_path)
    ids = [add(history, f"question {n}") for n in range(5)]

    first = history.list(limit=2)
    second = history.list(limit=2, before=first[-1].id)

    assert [e.id for e in first] == [ids[4], ids[3]]
    assert [e.id for e in second] == [ids[2], ids[1]]


def test_limit_is_capped(tmp_path: Path) -> None:
    history = store(tmp_path)
    for n in range(MAX_PAGE + 5):
        add(history, f"q{n}")

    assert len(history.list(limit=10_000)) == MAX_PAGE + 1


def test_delete_all_removes_everything_from_the_file(tmp_path: Path) -> None:
    history = store(tmp_path)
    add(history, "a made-up question about zzqqxx")

    assert history.delete_all() == 1
    assert history.list() == []
    for file in tmp_path.iterdir():  # kit.db and its write-ahead log
        assert b"zzqqxx" not in file.read_bytes(), file.name
