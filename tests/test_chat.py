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
    "Prepare presentation slides",
    "Organize team building event",
    "Update website content",
    "Review project budget",
    "Schedule client meeting",
    "Clean office kitchen",
    "Backup database",
    "Draft newsletter content",
}


def assert_answer_names(resp, expected):
    """The answer text must mention exactly the expected tasks."""
    text = resp.json()["answer"]
    mentioned = {name for name in ALL_TASKS if name in text}
    assert mentioned == expected


@pytest.fixture
def fake_llm(monkeypatch):
    """Replace the model with fixed SQL, so these tests check the endpoint and database, not the model."""
    monkeypatch.setenv("LANGSMITH_TRACING", "false")  # keep offline runs out of LangSmith

    def use(sql):
        monkeypatch.setattr(sever, "text_to_sql", lambda question: sql)
        # Fake answer: one task name per line, so the test can see which rows reached the answer.
        monkeypatch.setattr(sever, "rows_to_text", lambda question, rows: "\n".join(row[1] for row in rows))

    return use


@pytest.mark.parametrize(
    "sql, expected",
    [
        ("SELECT * FROM tasks;", ALL_TASKS),
        (f"SELECT * FROM tasks WHERE due_date = '{date.today()}';", {"Team standup notes"}),
        (f"SELECT * FROM tasks WHERE due_date = '{date.today() - timedelta(days=1)}';", {"Send invoice"}),
        ("SELECT * FROM tasks WHERE assignee = 'Sara';",
         {"Buy milk", "Pay rent", "Prepare presentation slides", "Schedule client meeting"}),
        ("SELECT * FROM tasks WHERE status = 'closed';", {"Call dentist", "Send invoice", "Backup database"}),
        ("SELECT * FROM tasks WHERE status = 'open';",
         ALL_TASKS - {"Call dentist", "Send invoice", "Backup database"}),
        ("SELECT * FROM tasks WHERE description LIKE '%demo%' OR description LIKE '%presentation%';",
         {"Prepare presentation slides"}),
    ],
)
def test_chat_answer_contains_the_matching_tasks(client, fake_llm, sql, expected):
    fake_llm(sql)
    resp = client.post("/chat", json={"prompt": "anything"})
    assert resp.status_code == 200
    assert_answer_names(resp, expected)


def test_response_has_answer_and_sql_only(client, fake_llm):
    fake_llm("SELECT * FROM tasks;")
    body = client.post("/chat", json={"prompt": "anything"}).json()
    assert set(body) == {"answer", "sql"}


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
        ("Which tasks are done?", {"Call dentist", "Send invoice", "Backup database"}),
        ("are there any Demo task", {"Prepare presentation slides"}),
        ("Which tasks are not done yet?",
         ALL_TASKS - {"Call dentist", "Send invoice", "Backup database"}),
    ],
)
def test_live_model_answers_test_cases(client, prompt, expected):
    resp = client.post("/chat", json={"prompt": prompt})
    assert resp.status_code == 200
    assert_answer_names(resp, expected)
