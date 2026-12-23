import json
import math

from database.database import execute_query
from llm.embeddings import embed


def cosine(a, b):
    """How alike two vectors point: 1 means the same direction, 0 means unrelated."""
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.hypot(*a) * math.hypot(*b))


def save_missing():
    """Embed every task that doesn't have a vector yet, and store it as JSON text."""
    # Only tasks with no row in task_embeddings, so running this twice does no extra work.
    missing = execute_query("SELECT id, description FROM tasks WHERE id NOT IN (SELECT task_id FROM task_embeddings)")
    for task_id, description in missing:
        execute_query(
            "INSERT INTO task_embeddings (task_id, vector) VALUES (?, ?)",
            (task_id, json.dumps(embed(description))),  # JSON turns the list of floats into text SQLite can store
        )


def similar_tasks(topic, limit=3):
    """The tasks whose descriptions are closest in meaning to the topic, as (id, description) pairs."""
    if not topic:  # no topic in the question, so there is nothing to compare
        return []
    q = embed(topic)  # the same model that stored the task vectors, so the numbers are comparable
    rows = execute_query(
        "SELECT t.id, t.description, e.vector FROM tasks t JOIN task_embeddings e ON e.task_id = t.id"
    )
    # Sort by similarity to the topic, most alike first, then keep the top few.
    ranked = sorted(rows, key=lambda row: cosine(q, json.loads(row[2])), reverse=True)
    return [(task_id, description) for task_id, description, _ in ranked[:limit]]


if __name__ == "__main__":
    save_missing()
