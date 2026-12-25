import pytest

from database import embeddings
from llm import tools
from test_embeddings import fake_embed


def ids(rows):
    return [row["id"] for row in rows]


def test_query_tasks_with_no_filters_returns_every_task(client):
    assert len(tools.query_tasks()) == 20


def test_query_tasks_filters_combine(client):
    closed = tools.query_tasks(status="closed")
    assert closed and all(row["status"] == "closed" for row in closed)
    ali = tools.query_tasks(assignee="ali")  # case does not matter
    assert ali and all(row["assignee"] == "Ali" for row in ali)
    both = tools.query_tasks(status="open", assignee="Ali")
    assert both and all(row["status"] == "open" and row["assignee"] == "Ali" for row in both)
    assert len(both) < len(ali)  # Ali has at least one closed task, so the second filter removed something


def test_query_tasks_by_ids_and_dates(client):
    assert ids(tools.query_tasks(ids=[3, 1])) == [1, 3]
    dated = tools.query_tasks(due_from="2000-01-01", due_to="2000-01-02")
    assert dated == []


def test_query_tasks_rejects_a_bad_status(client):
    with pytest.raises(ValueError):
        tools.query_tasks(status="done")


def test_query_tasks_treats_values_as_data_not_sql(client):
    assert tools.query_tasks(assignee="x' OR '1'='1") == []


def test_search_tasks_returns_ids_and_scores(client, monkeypatch):
    monkeypatch.setattr(embeddings, "embed", fake_embed)
    embeddings.save_missing()
    found = tools.search_tasks("demo")
    assert ids(found) == [8] and found[0]["score"] == 1.0
