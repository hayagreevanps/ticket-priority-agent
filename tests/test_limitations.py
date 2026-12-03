import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from agent.analyzer import negated
from agent.helpdesk import MockHelpdesk
from agent.pipeline import process


def make_hd(tmp_path):
    return MockHelpdesk(path=str(tmp_path / "q.json"))


# ---------- Fix 1: negation ----------
def test_negation_detected():
    assert negated("this is not urgent at all", "urgent") is True
    assert negated("i don't want to sue anyone", "sue") is True
    assert negated("this is urgent", "urgent") is False
    assert negated("the app is not working", "not working") is False  # keyword contains the negation


def test_not_urgent_is_not_bumped(tmp_path):
    t = process("From: a@x.com\nMessage: Not urgent, just a question about the app settings",
                "email", make_hd(tmp_path))
    assert t["signals"]["urgency_hits"] == []
    assert t["priority"] in ("P3", "P4")


def test_no_legal_action_is_not_p1(tmp_path):
    t = process("From: a@x.com\nMessage: I am not planning any legal action, I just need my invoice",
                "email", make_hd(tmp_path))
    assert t["priority"] != "P1"


def test_real_legal_threat_still_p1(tmp_path):
    t = process("From: a@x.com\nMessage: I will take legal action in consumer court", "email", make_hd(tmp_path))
    assert t["priority"] == "P1"


# ---------- Fix 2: stricter duplicate detection ----------
def test_different_billing_problems_not_merged(tmp_path):
    hd = make_hd(tmp_path)
    process("From: a@x.com\nTime: 2026-12-02T10:00\nMessage: I was charged twice for my subscription",
            "email", hd)
    second = process("From: a@x.com\nTime: 2026-12-02T10:10\nMessage: Where can I download my invoice?",
                     "web_form", hd)
    assert second["status"] != "merged"


def test_same_problem_reworded_still_merged(tmp_path):
    hd = make_hd(tmp_path)
    first = process("From: a@x.com\nTime: 2026-12-02T10:00\n"
                    "Message: Our company card was charged twice for the annual plan. Please refund urgently.",
                    "email", hd)
    second = process("From: a@x.com\nTime: 2026-12-02T10:25\n"
                     "Message: Hello, we got charged twice for our annual plan, need a refund.", "web_form", hd)
    assert second["status"] == "merged"
    assert second["duplicate_of"] == first["ticket_id"]