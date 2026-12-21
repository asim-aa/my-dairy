import os
from datetime import date, timedelta

import pytest

from server import sever

ALL_TASKS = {
    "Buy milk",
    "Finish report",
    "Call dentist",
    "Write diary entry",
    "Pay rent",
    "Send invoice",
    "Team standup notes",
}
# Each row is [id, description, due_date, created_at]
def descriptions(resp):
    return {row[1] for row in resp.json()["rows"]}


@pytest.fixture
def fake_llm(monkeypatch):
    """Replace the model with fixed SQL, so these tests check the endpoint and database, not the model."""
    monkeypatch.setenv("LANGSMITH_TRACING", "false")  # keep offline runs out of LangSmith

    def use(sql):
        monkeypatch.setattr(sever, "text_to_sql", lambda question: sql)
        monkeypatch.setattr(sever, "rows_to_text", lambda question, rows: "fake answer")

    return use


@pytest.mark.parametrize(
    "sql, expected",
    [
        ("SELECT * FROM tasks;", ALL_TASKS),
        (f"SELECT * FROM tasks WHERE due_date = '{date.today()}';", {"Team standup notes"}),
        (f"SELECT * FROM tasks WHERE due_date = '{date.today() - timedelta(days=1)}';", {"Send invoice"}),
    ],
)
def test_chat_returns_rows_for_sql(client, fake_llm, sql, expected):
    fake_llm(sql)
    resp = client.post("/chat", json={"prompt": "anything"})
    assert resp.status_code == 200
    assert descriptions(resp) == expected


def test_bad_sql_returns_400(client, fake_llm):
    fake_llm("SELECT * FROM missing_table;")
    resp = client.post("/chat", json={"prompt": "anything"})
    assert resp.status_code == 400


def test_missing_prompt_is_rejected(client):
    assert client.post("/chat", json={}).status_code == 422


live = pytest.mark.skipif(os.environ.get("RUN_LIVE") != "1", reason="set RUN_LIVE=1 to call OpenAI")


@live
@pytest.mark.live
@pytest.mark.parametrize(
    "prompt, expected",
    [
        ("List my kaams", ALL_TASKS),
        ("List my tasks due today", {"Team standup notes"}),
        ("kal ka kaam", {"Send invoice"}),
        ("mere kaam dikhao", ALL_TASKS),
    ],
)
def test_live_model_answers_test_cases(client, prompt, expected):
    resp = client.post("/chat", json={"prompt": prompt})
    assert resp.status_code == 200
    assert descriptions(resp) == expected
