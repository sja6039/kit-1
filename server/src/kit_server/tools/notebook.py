"""Project notebook tools (PRD F-10): start or switch a project, note something, search notes.

The current project is in each question's [Kit] line (Toolbox.context), so Claude knows where
a note will go without a tool call.
"""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from kit_server.storage.notebook import MAX_NOTE, MAX_PROJECT_NAME, NotebookError, NotebookStore
from kit_server.tools.base import Situation, Tool, ToolInputError, ToolResult, require_text

MAX_RESULTS = 8


def _when(noted_at: str, situation: Situation) -> str:
    """'Tue 15 Dec 2026, 18:10' in Sam's time zone."""
    local = datetime.fromisoformat(noted_at).astimezone(situation.timezone)
    return f"{local:%a} {local.day} {local:%b %Y, %H:%M}"


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def make_notebook_tools(store: NotebookStore) -> list[Tool]:
    def start_project(tool_input: Mapping[str, Any], _situation: Situation) -> ToolResult:
        name = require_text(tool_input, "name", max_length=MAX_PROJECT_NAME)
        try:
            project, created = store.start_project(name)
        except NotebookError as error:
            raise ToolInputError(str(error)) from None
        if created:
            return ToolResult(f"Started the project '{project.name}'; new notes go there.")
        return ToolResult(f"'{project.name}' already existed; it's the current project again.")

    def switch_project(tool_input: Mapping[str, Any], _situation: Situation) -> ToolResult:
        name = require_text(tool_input, "name", max_length=MAX_PROJECT_NAME)
        try:
            project = store.switch_project(name)
        except NotebookError as error:
            names = ", ".join(f"'{p.name}'" for p in store.projects()) or "none yet"
            raise ToolInputError(
                f"{error} Projects: {names}. Ask Sam which he meant, or offer to start it."
            ) from None
        return ToolResult(f"Switched to '{project.name}'; new notes go there.")

    def add_note(tool_input: Mapping[str, Any], _situation: Situation) -> ToolResult:
        text = require_text(tool_input, "text", max_length=MAX_NOTE)
        try:
            note = store.add_note(text)
        except NotebookError as error:
            raise ToolInputError(
                f"{error} Ask Sam which project it's for, then start_project or "
                "switch_project, then add the note."
            ) from None
        return ToolResult(f"Noted in '{note.project}'. Confirm in a few words.")

    def search_notes(tool_input: Mapping[str, Any], situation: Situation) -> ToolResult:
        query = require_text(tool_input, "query", max_length=200)
        everywhere = tool_input.get("all_projects") is True
        current = store.current()
        if not everywhere and current is None:
            everywhere = True
        project = None if everywhere else current.name if current else None
        notes = store.search(query, project=project, limit=MAX_RESULTS)
        scope = "all projects" if project is None else f"'{project}'"
        if not notes:
            hint = "" if project is None else " Try all_projects: true."
            return ToolResult(f"No notes in {scope} match.{hint}")
        lines = [f"Notes in {scope} matching, best first:"]
        lines += [
            f"- [{note.project}, {_when(note.noted_at, situation)}] {note.text}" for note in notes
        ]
        lines.append("Answer from these, saying which project and when it was noted.")
        return ToolResult("\n".join(lines))

    return [
        Tool(
            name="start_project",
            description=(
                "Start a project in Sam's notebook and make it current, for 'start a project "
                "called LED cube'. If it already exists, it becomes current again."
            ),
            input_schema=_object(
                {"name": {"type": "string", "description": "The project's name, as Sam said it."}}
            ),
            run=start_project,
        ),
        Tool(
            name="switch_project",
            description=(
                "Make an existing project current, for 'switch to the LED cube'. The current "
                "project is in the [Kit] line."
            ),
            input_schema=_object(
                {"name": {"type": "string", "description": "The project's name."}}
            ),
            run=switch_project,
        ),
        Tool(
            name="add_note",
            description=(
                "Save a note to the current project, for 'note that pin 4 is TX' or 'remember "
                "the regulator needs 7 V in'. Write it as a short, self-contained fact Sam will "
                "understand later. Only when Sam asks to note or remember something."
            ),
            input_schema=_object(
                {"text": {"type": "string", "description": "The note, one or two sentences."}}
            ),
            run=add_note,
        ),
        Tool(
            name="search_notes",
            description=(
                "Search Sam's notes, for 'what did I wire to pin 4?' or 'what did I note about "
                "the regulator?'. Searches the current project unless all_projects is true."
            ),
            input_schema=_object(
                {
                    "query": {
                        "type": "string",
                        "description": "The key words: 'pin 4', 'regulator input'.",
                    },
                    "all_projects": {
                        "type": "boolean",
                        "description": "True to search every project.",
                    },
                }
            ),
            run=search_notes,
        ),
    ]


def notebook_context(store: NotebookStore) -> str:
    """The [Kit] line's notebook part."""
    current = store.current()
    return f"Current project: {current.name}." if current else "Current project: none."
