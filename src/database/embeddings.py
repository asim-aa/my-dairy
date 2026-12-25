import json
import math

from database.database import execute_query
from llm.embeddings import embed


def cosine(a, b):
    """How alike two vectors point: 1 means the same direction, 0 means unrelated."""
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.hypot(*a) * math.hypot(*b))


def task_text(description, tags):
    """The text stored and embedded for a task: the description, plus its tags when it has any."""
    return f"{description}: {tags}" if tags else description


def save_missing():
    """Embed every task that doesn't have a vector yet, and store it as JSON text."""
    # Only tasks with no row in task_embeddings, so running this twice does no extra work.
    missing = execute_query("SELECT id, description, tags FROM tasks WHERE id NOT IN (SELECT task_id FROM task_embeddings)")
    for task_id, description, tags in missing:
        execute_query(
            "INSERT INTO task_embeddings (task_id, vector) VALUES (?, ?)",
            (task_id, json.dumps(embed(task_text(description, tags)))),  # JSON turns the list of floats into text SQLite can store
        )


# A task counts as related when its similarity is at least this high. Chosen by measuring: the lowest score of an
# expected task was about 0.31, and the nearest unrelated task scored about 0.28. Lower it and unrelated tasks get in.
MIN_SIMILARITY = 0.30
# A task must also score within this much of the best match. Chosen with scripts/rag_eval.py: any margin roughly
# doubles precision on the held-out questions, and 0.20 gives the best recall of the margins that do. 1.0 would mean no limit.
MARGIN = 0.20


def scored_tasks(topic):
    """Every task with its similarity to the topic, most alike first, as (id, description, score) triples."""
    if not topic:  # no topic in the question, so there is nothing to compare
        return []
    q = embed(topic)  # the same model that stored the task vectors, so the numbers are comparable
    rows = execute_query(
        "SELECT t.id, t.description, e.vector FROM tasks t JOIN task_embeddings e ON e.task_id = t.id"
    )
    scored = [(task_id, description, cosine(q, json.loads(vector))) for task_id, description, vector in rows]
    return sorted(scored, key=lambda task: task[2], reverse=True)


def select_related(scored, floor=None, margin=None):
    """Keep the tasks that are related: score at least `floor`, and within `margin` of the best score.

    `scored` is (id, description, score) triples, best first. The margin keeps a task from being picked just
    because it clears the floor when something else matches the topic much better.
    """
    floor = MIN_SIMILARITY if floor is None else floor
    margin = MARGIN if margin is None else margin
    best = scored[0][2] if scored else 0
    return [task for task in scored if task[2] >= floor and task[2] >= best - margin]


def similar_tasks(topic):
    """The tasks close in meaning to the topic, most alike first, as (id, description, score) triples."""
    return select_related(scored_tasks(topic))


if __name__ == "__main__":
    save_missing()
