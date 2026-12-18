"""The project notebook (PRD F-10): projects, notes in them, and the current project.

Notes are text Sam asked Kit to keep ("note that pin 4 is TX"). They live only in the server's
SQLite database, never in Git, logs or test fixtures (CLAUDE.md rule 2).
"""

import re
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from kit_server.storage.database import connect

MAX_PROJECT_NAME = 80
MAX_NOTE = 2_000
# A home notebook stays small; searching scores this many of the newest notes in Python.
SEARCH_WINDOW = 5_000


@dataclass(frozen=True)
class Project:
    id: int
    name: str


@dataclass(frozen=True)
class Note:
    id: int
    project: str
    text: str
    noted_at: str  # ISO 8601, UTC


class NotebookError(ValueError):
    """Something Kit or the app asked for that the notebook can't do; the message says why."""


def _now() -> datetime:
    return datetime.now(UTC)


def _tidy(text: str, *, limit: int, what: str) -> str:
    tidy = " ".join(text.split())
    if not tidy:
        raise NotebookError(f"The {what} is empty.")
    if len(tidy) > limit:
        raise NotebookError(f"The {what} is longer than {limit} characters.")
    return tidy


class NotebookStore:
    """Blocking SQLite calls; callers run them in a worker thread."""

    def __init__(self, path: Path, *, clock: Callable[[], datetime] = _now) -> None:
        self._path = path
        self._clock = clock
        connect(path).close()

    def _stamp(self) -> str:
        return self._clock().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    def _open(self) -> sqlite3.Connection:
        return connect(self._path)

    # --- projects -------------------------------------------------------------------------

    def projects(self) -> list[Project]:
        connection = self._open()
        try:
            rows = connection.execute("SELECT id, name FROM projects ORDER BY name").fetchall()
        finally:
            connection.close()
        return [Project(id=r[0], name=r[1]) for r in rows]

    def current(self) -> Project | None:
        connection = self._open()
        try:
            row = connection.execute(
                "SELECT p.id, p.name FROM notebook_state s JOIN projects p "
                "ON p.id = s.current_project_id"
            ).fetchone()
        finally:
            connection.close()
        return Project(id=row[0], name=row[1]) if row else None

    def start_project(self, name: str) -> tuple[Project, bool]:
        """Makes `name` current, creating it if it's new. Returns it and whether it was new."""
        tidy = _tidy(name, limit=MAX_PROJECT_NAME, what="project name")
        connection = self._open()
        try:
            with connection:
                row = connection.execute(
                    "SELECT id, name FROM projects WHERE name = ?", (tidy,)
                ).fetchone()
                created = row is None
                if row is None:
                    cursor = connection.execute(
                        "INSERT INTO projects (name, created_at) VALUES (?, ?)",
                        (tidy, self._stamp()),
                    )
                    row = (cursor.lastrowid or 0, tidy)
                connection.execute(
                    "UPDATE notebook_state SET current_project_id = ? WHERE only_row = 1",
                    (row[0],),
                )
        finally:
            connection.close()
        return Project(id=row[0], name=row[1]), created

    def switch_project(self, name: str) -> Project:
        """Makes an existing project current; the name matches ignoring case and spacing."""
        tidy = _tidy(name, limit=MAX_PROJECT_NAME, what="project name")
        connection = self._open()
        try:
            with connection:
                row = connection.execute(
                    "SELECT id, name FROM projects WHERE name = ?", (tidy,)
                ).fetchone()
                if row is None:
                    raise NotebookError(f"There's no project called '{tidy}'.")
                connection.execute(
                    "UPDATE notebook_state SET current_project_id = ? WHERE only_row = 1",
                    (row[0],),
                )
        finally:
            connection.close()
        return Project(id=row[0], name=row[1])

    # --- notes ----------------------------------------------------------------------------

    def add_note(self, text: str) -> Note:
        """Saves a note to the current project."""
        tidy = _tidy(text, limit=MAX_NOTE, what="note")
        project = self.current()
        if project is None:
            raise NotebookError("No project is open yet, so there's nowhere to put the note.")
        noted_at = self._stamp()
        connection = self._open()
        try:
            with connection:
                cursor = connection.execute(
                    "INSERT INTO notes (project_id, text, noted_at) VALUES (?, ?, ?)",
                    (project.id, tidy, noted_at),
                )
        finally:
            connection.close()
        return Note(id=cursor.lastrowid or 0, project=project.name, text=tidy, noted_at=noted_at)

    def list_notes(self, *, project: str | None = None, query: str | None = None) -> list[Note]:
        """Newest first; `query` keeps notes containing it (ignoring case)."""
        conditions: list[str] = []
        params: list[object] = []
        if project is not None:
            conditions.append("p.name = ?")
            params.append(project.strip())
        if query:
            pattern = (
                "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            )
            conditions.append("n.text LIKE ? ESCAPE '\\'")
            params.append(pattern)
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        return self._select(where, params, limit=SEARCH_WINDOW)

    def search(self, query: str, *, project: str | None = None, limit: int = 10) -> list[Note]:
        """Notes best matching the words of `query`, best first, then newest.

        A note scores one point per query word it contains, so "what did I wire to pin 4"
        finds "pin 4 is TX" even though most of the question's words aren't in it.
        """
        words = {word for word in re.findall(r"\w+", query.lower()) if word not in _FILLER}
        if not words:
            return []
        where, params = ("WHERE p.name = ?", [project.strip()]) if project else ("", [])
        scored: list[tuple[int, Note]] = []
        for note in self._select(where, params, limit=SEARCH_WINDOW):
            note_words = set(re.findall(r"\w+", note.text.lower()))
            score = len(words & note_words)
            if score:
                scored.append((score, note))
        # Stable sort: notes come newest first, so ties stay newest first.
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [note for _, note in scored[:limit]]

    def update_note(self, note_id: int, text: str) -> Note:
        tidy = _tidy(text, limit=MAX_NOTE, what="note")
        connection = self._open()
        try:
            with connection:
                changed = connection.execute(
                    "UPDATE notes SET text = ? WHERE id = ?", (tidy, note_id)
                ).rowcount
        finally:
            connection.close()
        if not changed:
            raise KeyError(note_id)
        (note,) = self._select("WHERE n.id = ?", [note_id], limit=1)
        return note

    def delete_note(self, note_id: int) -> None:
        connection = self._open()
        try:
            with connection:
                deleted = connection.execute("DELETE FROM notes WHERE id = ?", (note_id,)).rowcount
            # Old text out of the write-ahead log too (secure_delete zeroes the main file).
            connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            connection.close()
        if not deleted:
            raise KeyError(note_id)

    def _select(self, where: str, params: Sequence[object], *, limit: int) -> list[Note]:
        connection = self._open()
        try:
            rows = connection.execute(
                "SELECT n.id, p.name, n.text, n.noted_at FROM notes n "  # noqa: S608  # fixed fragments; values bound
                f"JOIN projects p ON p.id = n.project_id {where} ORDER BY n.id DESC LIMIT ?",
                [*params, limit],
            ).fetchall()
        finally:
            connection.close()
        return [Note(id=r[0], project=r[1], text=r[2], noted_at=r[3]) for r in rows]


# Question words that would match almost every note.
_FILLER = frozenset({
    "a", "an", "and", "at", "did", "do", "does", "for", "how", "i", "in", "is", "it", "kit",
    "me", "my", "note", "notes", "of", "on", "or", "s", "that", "the", "this", "to", "was",
    "were", "what", "when", "where", "which", "with",
})  # fmt: skip
