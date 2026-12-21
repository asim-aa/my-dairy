import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def conn():
    db = sqlite3.connect(":memory:")
    db.executescript((ROOT / "src/database/schema.sql").read_text())
    yield db
    db.close()


def test_new_task_is_open_by_default(conn):
    conn.execute("INSERT INTO tasks (description) VALUES ('Buy milk')")
    assert conn.execute("SELECT status FROM tasks").fetchone() == ("open",)


def test_status_must_be_open_or_closed(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO tasks (description, status) VALUES ('Buy milk', 'maybe')")
