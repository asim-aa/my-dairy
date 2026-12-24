import os
import sqlite3

import pytest

from database import embeddings
from test_chat import ALL_TASKS


def assert_answer_includes(resp, expected):
    """The answer must mention every expected task. Other related tasks may also appear."""
    text = resp.json()["answer"]
    mentioned = {name for name in ALL_TASKS if name in text}
    assert expected <= mentioned, f"missing: {expected - mentioned}"


def fake_embed(text):
    """Two fixed dimensions: 'demo or presentation' points one way, everything else the other."""
    text = text.lower()
    return [1.0, 0.0] if "demo" in text or "presentation" in text else [0.0, 1.0]


def test_save_missing_stores_one_vector_per_task(client, monkeypatch):
    monkeypatch.setattr(embeddings, "embed", fake_embed)
    embeddings.save_missing()
    count = sqlite3.connect(os.environ["MY_DAIRY_DB"]).execute("SELECT COUNT(*) FROM task_embeddings").fetchone()
    assert count == (20,)


def test_similar_tasks_keeps_only_the_related_task(client, monkeypatch):
    monkeypatch.setattr(embeddings, "embed", fake_embed)
    embeddings.save_missing()
    assert [task_id for task_id, _ in embeddings.similar_tasks("demo")] == [8]


def test_similar_tasks_with_no_topic_returns_nothing(client, monkeypatch):
    monkeypatch.setattr(embeddings, "embed", fake_embed)
    assert embeddings.similar_tasks("") == []


live = pytest.mark.skipif(os.environ.get("RUN_LIVE") != "1", reason="set RUN_LIVE=1 to call OpenAI")


@live
@pytest.mark.live
def test_live_demo_question_finds_presentation(client):
    embeddings.save_missing()
    resp = client.post("/chat", json={"prompt": "are there any Demo task"})
    assert resp.status_code == 200
    assert_answer_includes(resp, {"Prepare presentation slides"})


# RAG test cases: each question must find its expected tasks by meaning, not just the same words.
# The check is 'must include', so related extras don't fail the test.
RAG_CASES = [
    ("Find tasks related to grocery shopping", {"Buy milk"}),
    ("What tasks involve financial obligations?", {"Pay rent", "Review project budget"}),
    ("Find tasks related to communicating with customers", {"Schedule client meeting", "Send invoice"}),
    ("What tasks involve preparing business materials?", {"Finish report", "Prepare presentation slides", "Draft newsletter content"}),
    ("Find tasks related to IT infrastructure maintenance", {"Backup database", "Update website content"}),
]


@live
@pytest.mark.live
@pytest.mark.parametrize("question, expected", RAG_CASES)
def test_live_rag_questions_find_related_tasks(client, question, expected):
    embeddings.save_missing()
    resp = client.post("/chat", json={"prompt": question})
    assert resp.status_code == 200
    assert_answer_includes(resp, expected)
