import json
import math

from database.database import execute_query
from llm.embeddings import embed


def cosine(a, b):
    """How alike two vectors point: 1 means the same direction, 0 means unrelated."""
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.hypot(*a) * math.hypot(*b))


def save_missing():
    """Embed every task that doesn't have a vector yet."""
    missing = execute_query("SELECT id, description FROM tasks WHERE id NOT IN (SELECT task_id FROM task_embeddings)")
    for task_id, description in missing:
        execute_query(
            "INSERT INTO task_embeddings (task_id, vector) VALUES (?, ?)",
            (task_id, json.dumps(embed(description))),
        )


def similar_tasks(question, limit=3):
    """The tasks whose descriptions are closest in meaning to the question, as (id, description) pairs."""
    q = embed(question)
    rows = execute_query(
        "SELECT t.id, t.description, e.vector FROM tasks t JOIN task_embeddings e ON e.task_id = t.id"
    )
    ranked = sorted(rows, key=lambda row: cosine(q, json.loads(row[2])), reverse=True)
    return [(task_id, description) for task_id, description, _ in ranked[:limit]]


if __name__ == "__main__":
    save_missing()
