import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A test client on a fresh copy of schema + sample data, never on database.db."""
    db = tmp_path / "test.db"
    monkeypatch.setenv("MY_DAIRY_DB", str(db))
    conn = sqlite3.connect(db)
    conn.executescript(
        (ROOT / "src/database/schema.sql").read_text()
        + (ROOT / "src/database/sample-data.sql").read_text()
    )
    conn.close()
    from server.sever import app

    return TestClient(app)
