import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from agent.evaluate import run_evaluation, load_cases


def test_eval_set_is_labeled():
    cases = load_cases()
    assert len(cases) >= 40
    assert all(c["expected_priority"] in ("P1", "P2", "P3", "P4", "REVIEW") for c in cases)


def test_agent_meets_quality_bar():
    ev = run_evaluation()
    assert ev["priority_accuracy"] >= 0.75   # most tickets get the right priority
    assert ev["p1_recall"] >= 0.85           # critical tickets are almost never missed
    assert ev["within_one_tier"] >= 0.85


def test_unreadable_tickets_go_to_review():
    ev = run_evaluation()
    review_rows = [r for r in ev["rows"] if r["expected_priority"] == "REVIEW"]
    assert all(r["predicted_priority"] == "REVIEW" for r in review_rows)
