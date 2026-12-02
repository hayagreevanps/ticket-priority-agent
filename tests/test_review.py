import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from agent.helpdesk import MockHelpdesk
from agent.pipeline import process
from agent.review import request_review, resolve_review


def setup(tmp_path, message="mera paisa do baar kat gaya, jaldi wapas karo"):
    hd = MockHelpdesk(path=str(tmp_path / "q.json"))
    t = process(f"From: ravi@gmail.com\nMessage: {message}", "email", hd)
    assert t["status"] == "needs_human_review"
    review = request_review(t, hd, "lead@company.com")
    return hd, t, review


def test_review_request_sent_to_team_member(tmp_path):
    hd, t, review = setup(tmp_path)
    assert review["to"] == "lead@company.com"
    assert review["status"] == "pending"
    assert len(hd.review_inbox) == 1


def test_approve_assigns_ticket(tmp_path):
    hd, t, review = setup(tmp_path)
    resolve_review(review, t, hd, "approve")
    assert t["status"] == "assigned"
    assert t["priority"] == "P2"
    assert t["reviewed_by"] == "lead@company.com"
    assert review["status"] == "approve"


def test_change_sets_new_priority_and_department(tmp_path):
    hd, t, review = setup(tmp_path)
    resolve_review(review, t, hd, "change", "P1", "Billing", "double charge in Hindi")
    assert t["priority"] == "P1"
    assert t["department"] == "Billing Operations"
    assert "first response within 30 minutes" in t["acknowledgement"]


def test_close_as_not_valid(tmp_path):
    hd, t, review = setup(tmp_path, "hmm")
    resolve_review(review, t, hd, "close")
    assert t["status"] == "closed"
    assert t["due_by"] is None
    assert "more details" in hd.outbox[-1]["message"]
