"""Offline evaluation: run the agent on hand-labeled tickets and measure how often it is right.

Labels in data/eval_tickets.json were written from the business rules (what a support lead
would expect), NOT copied from the agent's output, so the score is honest.
"REVIEW" means the safe answer is to send the ticket to a human.
"""
import json
import os
import tempfile

from .helpdesk import MockHelpdesk
from .pipeline import process

EVAL_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "eval_tickets.json")
LABELS = ["P1", "P2", "P3", "P4", "REVIEW"]


def load_cases(path: str = EVAL_PATH) -> list:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _predict(case: dict) -> dict:
    """Run one ticket through the agent on its own, fresh queue (so dedupe can't interfere)."""
    hd = MockHelpdesk(path=os.path.join(tempfile.gettempdir(), "triage_eval_queue.json"))
    raw = f"From: eval{case['id']}@test.com\nTier: {case['tier']}\nMessage: {case['message']}"
    t = process(raw, "email", hd)
    predicted = "REVIEW" if t["status"] == "needs_human_review" else t["priority"]
    return {"predicted_priority": predicted, "predicted_category": t.get("category"),
            "reason": " | ".join(t.get("reasons", []))}


def _within_one(a: str, b: str) -> bool:
    if a == b:
        return True
    if "REVIEW" in (a, b):
        return False
    return abs(int(a[1]) - int(b[1])) <= 1


def run_evaluation(cases: list = None) -> dict:
    cases = cases if cases is not None else load_cases()
    rows = []
    for c in cases:
        p = _predict(c)
        exp_p, exp_c = c["expected_priority"], c["expected_category"]
        rows.append({
            **c, **p,
            "priority_ok": p["predicted_priority"] == exp_p,
            # category only matters when a team should get the ticket
            "category_ok": None if exp_p == "REVIEW" else p["predicted_category"] == exp_c,
            "within_one": _within_one(p["predicted_priority"], exp_p),
        })

    def rate(values):
        values = [v for v in values if v is not None]
        return round(sum(values) / len(values), 3) if values else 0.0

    p1_rows = [r for r in rows if r["expected_priority"] == "P1"]
    confusion = {e: {p: 0 for p in LABELS} for e in LABELS}
    for r in rows:
        confusion[r["expected_priority"]][r["predicted_priority"]] += 1

    return {
        "n": len(rows),
        "priority_accuracy": rate([r["priority_ok"] for r in rows]),
        "category_accuracy": rate([r["category_ok"] for r in rows]),
        "within_one_tier": rate([r["within_one"] for r in rows]),
        # the most important number: how many real P1s did we catch?
        "p1_recall": rate([r["predicted_priority"] == "P1" for r in p1_rows]),
        "confusion": confusion,
        "rows": rows,
    }
