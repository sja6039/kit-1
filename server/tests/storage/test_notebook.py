"""Notebook store tests. Every project and note here is made up (CLAUDE.md rule 2)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from kit_server.storage.notebook import MAX_NOTE, NotebookError, NotebookStore


class Clock:
    def __init__(self) -> None:
        self.when = datetime(2026, 12, 16, 18, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        self.when += timedelta(minutes=1)
        return self.when


def store(tmp_path: Path) -> NotebookStore:
    return NotebookStore(tmp_path / "kit.db", clock=Clock())


def test_starts_with_no_project_and_refuses_notes(tmp_path: Path) -> None:
    notebook = store(tmp_path)
    assert notebook.current() is None
    with pytest.raises(NotebookError, match="No project"):
        notebook.add_note("pin 4 is TX")


def test_start_creates_then_reopens_ignoring_case_and_spacing(tmp_path: Path) -> None:
    notebook = store(tmp_path)
    cube, created = notebook.start_project("  LED   cube ")
    assert (cube.name, created) == ("LED cube", True)
    again, created = notebook.start_project("led cube")
    assert (again.id, again.name, created) == (cube.id, "LED cube", False)
    assert notebook.current() == cube


def test_switch_needs_an_existing_project(tmp_path: Path) -> None:
    notebook = store(tmp_path)
    cube, _ = notebook.start_project("LED cube")
    notebook.start_project("Clock")
    assert notebook.switch_project("led CUBE") == cube
    assert notebook.current() == cube
    with pytest.raises(NotebookError, match="no project called 'Radio'"):
        notebook.switch_project("Radio")


def test_notes_go_to_the_current_project_with_a_utc_time(tmp_path: Path) -> None:
    notebook = store(tmp_path)
    notebook.start_project("LED cube")
    note = notebook.add_note("  pin 4 is   TX  ")
    assert (note.project, note.text) == ("LED cube", "pin 4 is TX")
    assert note.noted_at.endswith("Z")
    notebook.start_project("Clock")
    notebook.add_note("the RTC runs on 3.3 V")
    assert [n.text for n in notebook.list_notes(project="LED cube")] == ["pin 4 is TX"]
    assert [n.project for n in notebook.list_notes()] == ["Clock", "LED cube"]


def test_search_finds_notes_by_their_words(tmp_path: Path) -> None:
    notebook = store(tmp_path)
    notebook.start_project("LED cube")
    notebook.add_note("pin 4 is TX to the ESP32")
    notebook.add_note("layer transistors are 2N2222")
    notebook.add_note("pin 7 drives layer 3")
    found = notebook.search("What did I wire to pin 4?")
    assert [n.text for n in found][:2] == ["pin 4 is TX to the ESP32", "pin 7 drives layer 3"]
    assert notebook.search("what did I") == []  # nothing but filler words


def test_search_can_stay_in_one_project(tmp_path: Path) -> None:
    notebook = store(tmp_path)
    notebook.start_project("LED cube")
    notebook.add_note("regulator needs 7 V in")
    notebook.start_project("Clock")
    notebook.add_note("regulator is an LDO")
    assert [n.project for n in notebook.search("regulator", project="Clock")] == ["Clock"]
    assert len(notebook.search("regulator")) == 2


def test_list_filters_by_text_with_wildcards_meaning_themselves(tmp_path: Path) -> None:
    notebook = store(tmp_path)
    notebook.start_project("LED cube")
    notebook.add_note("duty cycle 50%")
    notebook.add_note("duty cycle half")
    assert [n.text for n in notebook.list_notes(query="50%")] == ["duty cycle 50%"]


def test_update_and_delete(tmp_path: Path) -> None:
    notebook = store(tmp_path)
    notebook.start_project("LED cube")
    note = notebook.add_note("pin 4 is RX")
    fixed = notebook.update_note(note.id, "pin 4 is TX")
    assert (fixed.id, fixed.text, fixed.noted_at) == (note.id, "pin 4 is TX", note.noted_at)
    notebook.delete_note(note.id)
    assert notebook.list_notes() == []
    with pytest.raises(KeyError):
        notebook.delete_note(note.id)
    with pytest.raises(KeyError):
        notebook.update_note(note.id, "x")


@pytest.mark.parametrize("text", ["", "   ", "x" * (MAX_NOTE + 1)])
def test_rejects_empty_or_huge_notes(tmp_path: Path, text: str) -> None:
    notebook = store(tmp_path)
    notebook.start_project("LED cube")
    with pytest.raises(NotebookError):
        notebook.add_note(text)


def test_shares_the_database_with_history(tmp_path: Path) -> None:
    from kit_server.storage.history import HistoryStore

    notebook = store(tmp_path)
    HistoryStore(tmp_path / "kit.db")
    notebook.start_project("LED cube")
    assert notebook.current() is not None
