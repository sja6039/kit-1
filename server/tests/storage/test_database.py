import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from kit_server.storage.database import MIGRATIONS, connect


def test_creates_the_file_and_runs_every_migration(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "kit.db"

    with closing(connect(path)) as connection:
        assert path.exists()
        assert connection.execute("PRAGMA user_version").fetchone() == (len(MIGRATIONS),)
        tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_master")}
    assert "history" in tables


def test_reopening_runs_nothing_twice(tmp_path: Path) -> None:
    connect(tmp_path / "kit.db").close()

    # Would fail on "table already exists".
    with closing(connect(tmp_path / "kit.db")) as connection:
        assert connection.execute("PRAGMA user_version").fetchone() == (len(MIGRATIONS),)


def test_a_newer_database_stops_with_a_clear_message(tmp_path: Path) -> None:
    path = tmp_path / "kit.db"
    raw = sqlite3.connect(path)
    raw.execute(f"PRAGMA user_version = {len(MIGRATIONS) + 1}")
    raw.close()

    with pytest.raises(RuntimeError, match="newer than this server knows"):
        connect(path)
