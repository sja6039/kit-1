"""Notebook tool tests. Every project and note here is made up (CLAUDE.md rule 2)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from kit_server.storage.notebook import NotebookStore
from kit_server.tools.base import Tool, Toolbox, ToolInputError
from kit_server.tools.kit import make_kit_toolbox
from kit_server.tools.notebook import make_notebook_tools, notebook_context
from tests.tools.situation import SITUATION


@pytest.fixture
def notebook(tmp_path: Path) -> NotebookStore:
    # 23:10 UTC on 15 Dec is 18:10 in New York.
    return NotebookStore(
        tmp_path / "kit.db", clock=lambda: datetime(2026, 12, 15, 23, 10, tzinfo=UTC)
    )


def tool(notebook: NotebookStore, name: str) -> Tool:
    return next(t for t in make_notebook_tools(notebook) if t.name == name)


def test_start_then_note_then_find_with_project_and_time(notebook: NotebookStore) -> None:
    started = tool(notebook, "start_project").run({"name": "LED cube"}, SITUATION)
    assert "Started" in started.text
    noted = tool(notebook, "add_note").run({"text": "pin 4 is TX"}, SITUATION)
    assert "LED cube" in noted.text

    found = tool(notebook, "search_notes").run({"query": "pin 4", "all_projects": False}, SITUATION)
    assert "[LED cube, Tue 15 Dec 2026, 18:10] pin 4 is TX" in found.text
    assert "which project and when" in found.text


def test_starting_an_existing_project_reopens_it(notebook: NotebookStore) -> None:
    tool(notebook, "start_project").run({"name": "LED cube"}, SITUATION)
    again = tool(notebook, "start_project").run({"name": "led cube"}, SITUATION)
    assert "already existed" in again.text


def test_a_note_without_a_project_asks_which(notebook: NotebookStore) -> None:
    with pytest.raises(ToolInputError, match="Ask Sam which project"):
        tool(notebook, "add_note").run({"text": "pin 4 is TX"}, SITUATION)


def test_switching_to_a_missing_project_lists_the_real_ones(notebook: NotebookStore) -> None:
    tool(notebook, "start_project").run({"name": "LED cube"}, SITUATION)
    with pytest.raises(ToolInputError, match="Projects: 'LED cube'"):
        tool(notebook, "switch_project").run({"name": "Radio"}, SITUATION)


def test_search_stays_in_the_current_project_unless_asked(notebook: NotebookStore) -> None:
    tool(notebook, "start_project").run({"name": "Clock"}, SITUATION)
    tool(notebook, "add_note").run({"text": "regulator is an LDO"}, SITUATION)
    tool(notebook, "start_project").run({"name": "LED cube"}, SITUATION)

    here = tool(notebook, "search_notes").run(
        {"query": "regulator", "all_projects": False}, SITUATION
    )
    assert here.text == "No notes in 'LED cube' match. Try all_projects: true."
    everywhere = tool(notebook, "search_notes").run(
        {"query": "regulator", "all_projects": True}, SITUATION
    )
    assert "[Clock," in everywhere.text


def test_context_names_the_current_project(notebook: NotebookStore) -> None:
    assert notebook_context(notebook) == "Current project: none."
    notebook.start_project("LED cube")
    assert notebook_context(notebook) == "Current project: LED cube."


def test_kit_toolbox_has_notebook_tools_only_with_a_notebook(notebook: NotebookStore) -> None:
    def names(toolbox: Toolbox) -> set[str]:
        return {t.name for t in toolbox.tools}

    notebook_tools = {"start_project", "switch_project", "add_note", "search_notes"}
    assert notebook_tools <= names(make_kit_toolbox(notebook))
    assert not notebook_tools & names(make_kit_toolbox())
    assert make_kit_toolbox().context is None
