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
    assert [task_id for task_id, _, _ in embeddings.similar_tasks("demo")] == [8]


def test_task_text_adds_tags_only_when_there_are_some():
    assert embeddings.task_text("Buy milk", "groceries, food") == "Buy milk: groceries, food"
    assert embeddings.task_text("Buy milk", None) == "Buy milk"


def test_similar_tasks_returns_scores_in_order_and_applies_the_cutoff(client, monkeypatch):
    def graded_embed(text):
        """Buy milk matches the topic exactly, Pay rent partly (score 0.6), everything else not at all."""
        if text.startswith("Buy milk") or text == "topic":
            return [1.0, 0.0]
        return [0.6, 0.8] if text.startswith("Pay rent") else [0.0, 1.0]

    monkeypatch.setattr(embeddings, "embed", graded_embed)
    embeddings.save_missing()
    found = embeddings.similar_tasks("topic")
    assert [(task_id, round(score, 2)) for task_id, _, score in found] == [(1, 1.0), (5, 0.6)]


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
