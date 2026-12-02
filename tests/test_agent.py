import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from agent.analyzer import contains
from agent.helpdesk import MockHelpdesk
from agent.pipeline import process


def make_hd(tmp_path):
    return MockHelpdesk(path=str(tmp_path / "q.json"))


def test_legal_threat_is_p1(tmp_path):
    t = process("From: a@x.com\nMessage: I will take legal action in consumer court", "email", make_hd(tmp_path))
    assert t["priority"] == "P1"
    assert t["category"] == "Legal/Compliance"
    assert t["department"] == "Legal & Compliance Team"


def test_double_charge_is_p2_billing(tmp_path):
    t = process("From: a@x.com\nMessage: I was charged twice for my subscription", "email", make_hd(tmp_path))
    assert t["priority"] == "P2"
    assert t["category"] == "Billing"


def test_vip_elevated_one_tier(tmp_path):
    t = process("From: a@x.com\nTier: Enterprise\nMessage: I was charged twice for my subscription", "email", make_hd(tmp_path))
    assert t["priority"] == "P1"
    assert t["is_vip"] is True


def test_status_query_is_p4(tmp_path):
    t = process("From: a@x.com\nMessage: What is the status of my order?", "web_form", make_hd(tmp_path))
    assert t["priority"] == "P4"


def test_duplicate_across_channels_within_hour(tmp_path):
    hd = make_hd(tmp_path)
    first = process("From: a@x.com\nTime: 2026-12-02T10:00\nMessage: I was charged twice for my plan", "email", hd)
    second = process("From: a@x.com\nTime: 2026-12-02T10:20\nMessage: Got charged twice for my plan!", "web_form", hd)
    assert second["status"] == "merged"
    assert second["duplicate_of"] == first["ticket_id"]


def test_not_duplicate_after_window(tmp_path):
    hd = make_hd(tmp_path)
    process("From: a@x.com\nTime: 2026-12-02T10:00\nMessage: I was charged twice for my plan", "email", hd)
    later = process("From: a@x.com\nTime: 2026-12-02T12:00\nMessage: I was charged twice for my plan", "web_form", hd)
    assert later["status"] != "merged"


def test_fail_safe_too_short(tmp_path):
    t = process("From: a@x.com\nMessage: hmm", "email", make_hd(tmp_path))
    assert t["status"] == "needs_human_review"
    assert t["priority"] == "P2"


def test_fail_safe_non_english(tmp_path):
    t = process("From: a@x.com\nMessage: mera paisa do baar kat gaya, jaldi wapas karo", "email", make_hd(tmp_path))
    assert t["status"] == "needs_human_review"


def test_sarcasm_still_caught_by_keywords(tmp_path):
    t = process("From: a@x.com\nMessage: Great, I got charged twice. Just wonderful.", "email", make_hd(tmp_path))
    assert t["priority"] == "P2"


def test_word_boundary_bug_fixed():
    assert contains("i have an issue", "sue") is False
    assert contains("i will sue you", "sue") is True


def test_ack_always_sent(tmp_path):
    hd = make_hd(tmp_path)
    process("From: a@x.com\nMessage: The app crashes on upload", "email", hd)
    assert len(hd.outbox) == 1
    assert "first response within" in hd.outbox[0]["message"]