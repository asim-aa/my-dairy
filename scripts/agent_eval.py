"""Compare the workflow (/chat) with the agent (/agent) on the same questions.

Usage: PYTHONPATH=src .venv/bin/python scripts/agent_eval.py
For each question both paths answer once. A task counts as "named" when its full description is in the answer.
Recall = expected tasks named. Precision = named tasks that were expected. Also counts model calls and seconds.
Calls OpenAI and uses the real database. Questions are read-only, so nothing is changed.
"""
import json
import os
import time
import uuid
from pathlib import Path

os.environ.setdefault("LANGSMITH_TRACING", "false")

from database.database import execute_query
from llm import text2sql
from llm.agent import run_agent

CASES = json.loads((Path(__file__).resolve().parents[1] / "tests" / "rag_eval_cases.json").read_text())
# Questions that mix a subject with another filter, which the workflow cannot do (a subject overrides the filter).
MIXED = [
    ("Show finance tasks assigned to Ali", ["Pay electricity bill", "Send invoice"]),
    ("Which finance tasks are still open?", ["Pay rent", "Review project budget", "Pay electricity bill", "Renew car insurance"]),
    ("Show finished finance tasks", ["Send invoice"]),
    ("Customer tasks assigned to Sara", ["Schedule client meeting"]),
]
QUESTIONS = [(c["question"], c["relevant"]) for c in CASES if c["split"] == "dev" and c["relevant"]] + MIXED
DESCRIPTIONS = [d for (d,) in execute_query("SELECT description FROM tasks")]

calls = 0
real_ask = text2sql.ask


def counting_ask(system, user):
    global calls
    calls += 1
    return real_ask(system, user)


text2sql.ask = counting_ask


def workflow(question):
    global calls
    calls = 0
    rows = execute_query(text2sql.text_to_sql(question))
    return text2sql.rows_to_text(question, rows), calls


def agent(question):
    result = run_agent(question, uuid.uuid4().hex)
    return result["answer"], result["model_calls"]


def score(answer, relevant):
    named = {d for d in DESCRIPTIONS if d in answer}
    expected = {d for d in DESCRIPTIONS if any(d.startswith(name) for name in relevant)}
    hit = len(named & expected)
    return hit / len(expected), (hit / len(named) if named else 1.0)


totals = {"workflow": [0, 0, 0, 0], "agent": [0, 0, 0, 0]}
print(f"{'question':58} {'path':9} {'recall':>6} {'prec':>5} {'calls':>5} {'secs':>5}")
for question, relevant in QUESTIONS:
    for name, path in (("workflow", workflow), ("agent", agent)):
        start = time.perf_counter()
        answer, n = path(question)
        secs = time.perf_counter() - start
        recall, precision = score(answer, relevant)
        for i, value in enumerate((recall, precision, n, secs)):
            totals[name][i] += value
        print(f"{question[:58]:58} {name:9} {recall:6.2f} {precision:5.2f} {n:5d} {secs:5.1f}")
print()
for name, t in totals.items():
    n = len(QUESTIONS)
    print(f"{name:9} mean recall {t[0]/n:.2f}  mean precision {t[1]/n:.2f}  mean model calls {t[2]/n:.1f}  mean seconds {t[3]/n:.1f}")
