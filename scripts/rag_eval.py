"""Measure retrieval quality and choose the cutoff and margin.

Usage: PYTHONPATH=src .venv/bin/python scripts/rag_eval.py
Chooses the settings on the "dev" questions, then scores the "heldout" questions once with them.
Calls OpenAI (a topic call and an embedding call per question, SAMPLES times each). Uses the real database.
"""
import json
import os
from pathlib import Path

os.environ.setdefault("LANGSMITH_TRACING", "false")  # evaluation runs stay out of LangSmith

from database.embeddings import MARGIN, MIN_SIMILARITY, scored_tasks, select_related
from llm.text2sql import topic_of

CASES = json.loads((Path(__file__).resolve().parents[1] / "tests" / "rag_eval_cases.json").read_text())
SAMPLES = 3  # the topic wording changes between runs, so each question is tried this many times
FLOORS = [round(0.24 + 0.02 * i, 2) for i in range(9)]  # 0.24 to 0.40
MARGINS = [1.0, 0.20, 0.15, 0.12, 0.10, 0.08, 0.06]  # 1.0 = no margin, listed first so it wins ties


def collect(cases):
    """For each question and sample: the relevant task names, and all tasks with their scores."""
    return [
        (case["question"], set(case["relevant"]), scored_tasks(topic_of(case["question"])))
        for case in cases
        for _ in range(SAMPLES)
    ]


def count(runs, floor, margin):
    """True positives, false positives and false negatives over all runs with these settings."""
    tp = fp = fn = 0
    for _, relevant, scored in runs:
        picked = [description for _, description, _ in select_related(scored, floor, margin)]
        found = {name for name in relevant if any(d.startswith(name) for d in picked)}
        tp += len(found)
        fn += len(relevant) - len(found)
        fp += sum(1 for d in picked if not any(d.startswith(name) for name in relevant))
    return tp, fp, fn


def rates(tp, fp, fn):
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def show(label, runs, floor, margin):
    precision, recall, f1 = rates(*count(runs, floor, margin))
    print(f"{label}: floor {floor:.2f} margin {margin:.2f} -> precision {precision:.2f}  recall {recall:.2f}  F1 {f1:.2f}", flush=True)


if __name__ == "__main__":
    dev = collect([c for c in CASES if c["split"] == "dev"])
    heldout = collect([c for c in CASES if c["split"] == "heldout"])

    settings = [(floor, margin) for margin in MARGINS for floor in FLOORS]
    ranked = sorted(settings, key=lambda s: rates(*count(dev, *s))[2], reverse=True)  # stable: ties keep list order
    print("Best settings on the dev questions:")
    for floor, margin in ranked[:6]:
        show("  dev", dev, floor, margin)
    best = ranked[0]
    print(f"\nCurrent settings: floor {MIN_SIMILARITY:.2f} margin {MARGIN:.2f}")

    print("\nHeld-out questions (scored once, never used to choose):")
    show("  at the best dev settings", heldout, *best)
    show("  at the current settings ", heldout, MIN_SIMILARITY, MARGIN)
    print("\nHeld-out misses and extras at the best dev settings:")
    for question, relevant, scored in heldout[::SAMPLES]:
        picked = [d for _, d, _ in select_related(scored, *best)]
        missing = [n for n in relevant if not any(d.startswith(n) for d in picked)]
        extra = [d[:26] for d in picked if not any(d.startswith(n) for n in relevant)]
        if missing or extra:
            print(f"  {question[:50]!r} missing={missing} extra={extra}")
