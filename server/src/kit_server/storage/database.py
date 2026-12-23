"""Opening the database and keeping its tables up to date.

Each entry in MIGRATIONS runs once, in order; SQLite's `user_version` records how many have
run. Add new tables or columns by appending a migration, never by editing an old one.
"""

import sqlite3
from pathlib import Path

MIGRATIONS: tuple[str, ...] = (
    # 1: history of answered questions (M1-04)
    """
    CREATE TABLE history (
        id INTEGER PRIMARY KEY,
        asked_at TEXT NOT NULL,          -- ISO 8601, UTC, e.g. 2026-12-16T18:10:00Z
        session_id TEXT NOT NULL,
        transcript TEXT NOT NULL,
        answer TEXT NOT NULL,
        cost_usd REAL NOT NULL
    );
    """,
    # 2: the project notebook (M3-05): projects, their notes, and which project is current
    """
    CREATE TABLE projects (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL UNIQUE COLLATE NOCASE,
        created_at TEXT NOT NULL         -- ISO 8601, UTC
    );
    CREATE TABLE notes (
        id INTEGER PRIMARY KEY,
        project_id INTEGER NOT NULL REFERENCES projects (id) ON DELETE CASCADE,
        text TEXT NOT NULL,
        noted_at TEXT NOT NULL           -- ISO 8601, UTC
    );
    CREATE INDEX notes_by_project ON notes (project_id, id);
    -- One row: the project new notes go to. NULL until Sam starts one.
    CREATE TABLE notebook_state (
        only_row INTEGER PRIMARY KEY CHECK (only_row = 1),
        current_project_id INTEGER REFERENCES projects (id) ON DELETE SET NULL
    );
    INSERT INTO notebook_state (only_row, current_project_id) VALUES (1, NULL);
    """,
)


def connect(path: Path) -> sqlite3.Connection:
    """Open the database, creating it and running any pending migrations."""
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    try:
        # WAL lets reads continue while a write happens; foreign keys are off by default.
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA foreign_keys = ON")
        # Overwrite deleted text with zeros, so "delete" means gone from the file, not hidden.
        connection.execute("PRAGMA secure_delete = ON")
        _migrate(connection)
    except BaseException:
        connection.close()  # don't leave a half-opened database behind (e.g. a failed migration)
        raise
    return connection


def _migrate(connection: sqlite3.Connection) -> None:
    (version,) = connection.execute("PRAGMA user_version").fetchone()
    if version > len(MIGRATIONS):
        raise RuntimeError(
            f"The database is at schema version {version}, newer than this server knows "
            f"({len(MIGRATIONS)}). Run a newer server, or restore a backup."
        )
    for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
        with connection:
            connection.executescript(f"BEGIN; {script} PRAGMA user_version = {number}; COMMIT;")
