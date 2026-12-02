import json
import os
from datetime import datetime, timedelta

from .ingest import parse_raw_ticket
from .analyzer import analyze
from .classifier import classify_category, assign_priority, compute_confidence
from .dedupe import find_duplicate

# Load the config relative to this file, so it works locally AND on Streamlit Cloud
_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "config", "sla_config.json")
with open(_CONFIG_PATH, encoding="utf-8") as f:
    CONFIG = json.load(f)

HUMAN_REVIEW_MINS = 120


def eta_text(mins: int) -> str:
    if mins < 60:
        return f"{mins} minutes"
    hours = mins // 60
    return f"{hours} hour" + ("s" if hours > 1 else "")


def process(raw: str, channel: str, helpdesk) -> dict:
    """Full agent run: ingest -> analyze -> classify -> dedupe -> prioritize -> route -> act."""
    now = datetime.now()

    # 1. INGEST
    t = parse_raw_ticket(raw, channel)
    t["received_at"] = now.isoformat(timespec="seconds")

    # SAFETY NET A: empty or near-empty message
    if len(t["message"].strip()) < 5:
        return _human_review(t, helpdesk, "Message too short to classify", now)

    # 2. ANALYZE
    signals = analyze(t["message"], CONFIG)

    # 3. CATEGORIZE
    category, cat_conf = classify_category(t["message"], CONFIG)
    t["category"] = category

    # 4. DEDUPE (extra credit): same customer, any channel, within 1 hour
    original, similarity = find_duplicate(t, helpdesk.list_tickets(), CONFIG)
    if original:
        t.update(
            status="merged",
            duplicate_of=original["ticket_id"],
            priority=original.get("priority"),
            priority_label=original.get("priority_label"),
            department=original.get("department"),
            is_vip=original.get("is_vip", False),
            due_by=original.get("due_by"),
            reasons=[f"Duplicate of {original['ticket_id']} "
                     f"(same customer, {original['channel']} -> {channel}, similarity {similarity})"],
            acknowledgement=(f"Hi, we have already received your request "
                             f"({original['ticket_id']}) and our team is working on it. "
                             f"We've linked this message to it, so there's no need to resend."),
        )
        helpdesk.create_or_update(t)
        helpdesk.send_ack(t)
        return t

    # 5. PRIORITIZE (+ VIP bump)
    priority, is_vip, reasons = assign_priority(signals, t["customer_tier"], CONFIG)
    confidence = compute_confidence(cat_conf, signals)

    # SAFETY NET B: low confidence -> human, but never block a P1
    if confidence < CONFIG["min_confidence_for_auto_route"] and priority != "P1":
        return _human_review(t, helpdesk, f"Low confidence ({confidence}) - unclear ticket", now, signals)

    # 6. ROUTE + 7. ACT
    sla = CONFIG["priorities"][priority]
    department = CONFIG["departments"][category]
    t.update(
        priority=priority,
        priority_label=sla["label"],
        department=department,
        is_vip=is_vip,
        sentiment=signals["sentiment"],
        confidence=confidence,
        signals=signals,
        reasons=reasons,
        sla_first_response_mins=sla["first_response_mins"],
        due_by=(now + timedelta(minutes=sla["first_response_mins"])).isoformat(timespec="seconds"),
        status="assigned",
        acknowledgement=(f"Hi, thanks for contacting us. Your ticket {t['ticket_id']} has been "
                         f"logged as {sla['label']} priority ({priority}) and assigned to our "
                         f"{department}. You can expect a first response within "
                         f"{eta_text(sla['first_response_mins'])}."),
    )
    helpdesk.create_or_update(t)
    helpdesk.send_ack(t)
    return t


def _human_review(t: dict, helpdesk, why: str, now: datetime, signals: dict = None) -> dict:
    """Fail-safe: when unsure, don't guess low. Default to P2 and send to a human."""
    t.update(
        priority="P2",
        priority_label="High (pending review)",
        category=t.get("category", "Unclassified"),
        department="Triage Desk (Human Review)",
        status="needs_human_review",
        signals=signals,
        sentiment=signals["sentiment"] if signals else None,
        sla_first_response_mins=HUMAN_REVIEW_MINS,
        due_by=(now + timedelta(minutes=HUMAN_REVIEW_MINS)).isoformat(timespec="seconds"),
        reasons=[why, "Defaulted to P2 so it is not buried in the queue"],
        acknowledgement=(f"Hi, we have received your ticket {t['ticket_id']}. A support "
                         f"specialist will review it personally and respond within 2 hours."),
    )
    helpdesk.create_or_update(t)
    helpdesk.send_ack(t)
    return t
