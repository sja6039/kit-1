"""History of answered questions (PRD F-11): save, list newest first with search, delete all."""

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from kit_server.storage.database import connect

MAX_PAGE = 200


@dataclass(frozen=True)
class HistoryEntry:
    id: int
    asked_at: str
    transcript: str
    text: str


def _now() -> datetime:
    return datetime.now(UTC)


class HistoryStore:
    """Blocking SQLite calls; the API runs them in a worker thread."""

    def __init__(self, path: Path, *, clock: Callable[[], datetime] = _now) -> None:
        self._path = path
        self._clock = clock
        connect(path).close()  # create the file and tables now, so a problem shows at startup

    def _open(self) -> sqlite3.Connection:
        # A connection per call: simple and safe across worker threads, cheap for one user.
        return connect(self._path)

    def add(self, *, session_id: str, transcript: str, text: str, cost_usd: float) -> int:
        asked_at = self._clock().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        connection = self._open()
        try:
            with connection:
                cursor = connection.execute(
                    "INSERT INTO history (asked_at, session_id, transcript, answer, cost_usd) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (asked_at, session_id, transcript, text, cost_usd),
                )
            return cursor.lastrowid or 0
        finally:
            connection.close()

    def list(
        self, *, query: str | None = None, limit: int = 50, before: int | None = None
    ) -> list[HistoryEntry]:
        """Newest first. `query` matches anywhere in the question or answer, ignoring case.

        `before` is an entry id: pass the last id of one page to get the next.
        """
        conditions: list[str] = []
        params: list[object] = []
        if query:
            # Escape LIKE's wildcards so "%" and "_" in a search mean themselves.
            pattern = (
                "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            )
            conditions.append("(transcript LIKE ? ESCAPE '\\' OR answer LIKE ? ESCAPE '\\')")
            params += [pattern, pattern]
        if before is not None:
            conditions.append("id < ?")
            params.append(before)
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        # One over the page size, so the API can tell whether another page exists.
        params.append(min(max(limit, 1), MAX_PAGE + 1))
        connection = self._open()
        try:
            rows = connection.execute(
                f"SELECT id, asked_at, transcript, answer FROM history {where} "  # noqa: S608  # only fixed fragments; values are bound
                "ORDER BY id DESC LIMIT ?",
                params,
            ).fetchall()
        finally:
            connection.close()
        return [HistoryEntry(id=r[0], asked_at=r[1], transcript=r[2], text=r[3]) for r in rows]

    def delete_all(self) -> int:
        """Remove every entry, and reclaim the space so deleted text doesn't linger in the file."""
        connection = self._open()
        try:
            with connection:
                deleted = connection.execute("DELETE FROM history").rowcount
            connection.execute("VACUUM")
            # Empty the write-ahead log too, which can still hold recent text.
            connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            connection.close()
        return deleted
