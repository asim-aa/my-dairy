import os
import sqlite3

import pytest

from database import embeddings
from test_chat import assert_answer_names


def fake_embed(text):
    """Two fixed dimensions: 'demo or presentation' points one way, everything else the other."""
    text = text.lower()
    return [1.0, 0.0] if "demo" in text or "presentation" in text else [0.0, 1.0]


def test_save_missing_stores_one_vector_per_task(client, monkeypatch):
    monkeypatch.setattr(embeddings, "embed", fake_embed)
    embeddings.save_missing()
    count = sqlite3.connect(os.environ["MY_DAIRY_DB"]).execute("SELECT COUNT(*) FROM task_embeddings").fetchone()
    assert count == (15,)


def test_similar_tasks_finds_the_closest_meaning(client, monkeypatch):
    monkeypatch.setattr(embeddings, "embed", fake_embed)
    embeddings.save_missing()
    assert embeddings.similar_tasks("demo", limit=1)[0][1] == "Prepare presentation slides"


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
    assert_answer_names(resp, {"Prepare presentation slides"})
