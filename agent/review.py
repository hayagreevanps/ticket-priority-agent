"""Human-in-the-loop review.

When the agent is not confident, the ticket goes to human review. This module:
  1. "emails" a review request to a team member (simulated inbox)
  2. applies the reviewer's decision: approve / change priority / close as not valid
  3. logs every human correction to data/feedback.json, so the rules can be improved later
"""
import json
import os
import uuid
from datetime import datetime, timedelta

from .pipeline import CONFIG, eta_text

FEEDBACK_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "feedback.json")
CATEGORIES = list(CONFIG["departments"].keys())


def request_review(ticket: dict, helpdesk, reviewer_email: str) -> dict:
    """Send a review request to the team member's inbox."""
    review = {
        "review_id": f"REV-{uuid.uuid4().hex[:5].upper()}",
        "token": uuid.uuid4().hex[:16],  # secret part of the email link
        "ticket_id": ticket["ticket_id"],
        "to": reviewer_email,
        "subject": f"Review needed: {ticket['ticket_id']} from {ticket['customer_email']}",
        "customer": ticket["customer_email"],
        "tier": ticket.get("customer_tier"),
        "channel": ticket.get("channel"),
        "message": ticket.get("message"),
        "agent_priority": ticket.get("priority"),
        "agent_reason": (ticket.get("reasons") or [""])[0],
        "sent_at": datetime.now().isoformat(timespec="seconds"),
        "status": "pending",
    }
    helpdesk.review_inbox.append(review)
    ticket["review_id"] = review["review_id"]
    ticket["reviewer"] = reviewer_email
    helpdesk.create_or_update(ticket)
    return review


def resolve_review(review: dict, ticket: dict, helpdesk, decision: str,
                   priority: str = None, category: str = None, note: str = "") -> dict:
    """Apply the reviewer's decision.

    decision = "approve" -> keep the agent's priority (P2), assign to a team
               "change"  -> reviewer sets the correct priority + category
               "close"   -> not a valid query (spam / test / gibberish), close the ticket
    """
    now = datetime.now()
    reviewer = review["to"]
    agent_priority = ticket.get("priority")

    if decision == "close":
        ticket.update(
            status="closed",
            department="Closed (not a valid query)",
            due_by=None,
            reviewed_by=reviewer,
            acknowledgement=(f"Hi, a support specialist reviewed your ticket {ticket['ticket_id']} "
                             f"but could not find a support request in it. If you need help, "
                             f"please reply with a few more details and we'll get right on it."),
        )
        ticket.setdefault("reasons", []).append(f"Human review by {reviewer}: closed as not a valid query")
    else:
        if decision == "approve":
            priority = agent_priority
            category = ticket.get("category")
        if category not in CONFIG["departments"]:
            category = "General Inquiry"
        sla = CONFIG["priorities"][priority]
        department = CONFIG["departments"][category]
        ticket.update(
            status="assigned",
            priority=priority,
            priority_label=sla["label"],
            category=category,
            department=department,
            sla_first_response_mins=sla["first_response_mins"],
            due_by=(now + timedelta(minutes=sla["first_response_mins"])).isoformat(timespec="seconds"),
            reviewed_by=reviewer,
            acknowledgement=(f"Hi, a support specialist has reviewed your ticket {ticket['ticket_id']}. "
                             f"It is now {sla['label']} priority ({priority}) with our {department}. "
                             f"You can expect a first response within {eta_text(sla['first_response_mins'])}."),
        )
        verb = "approved" if decision == "approve" else "changed to"
        ticket.setdefault("reasons", []).append(
            f"Human review by {reviewer}: {verb} {priority} · {category}")

    if note:
        ticket["review_note"] = note
    helpdesk.create_or_update(ticket)
    helpdesk.send_ack(ticket)

    review.update(status=decision, resolved_at=now.isoformat(timespec="seconds"),
                  final_priority=ticket.get("priority") if decision != "close" else None,
                  final_category=ticket.get("category") if decision != "close" else None,
                  note=note)
    _log_feedback(review, agent_priority)
    return ticket


def _log_feedback(review: dict, agent_priority: str) -> None:
    """Every human correction is stored, so keyword rules can be tuned from real data."""
    try:
        data = []
        if os.path.exists(FEEDBACK_PATH):
            with open(FEEDBACK_PATH, encoding="utf-8") as f:
                data = json.load(f)
        data.append({
            "ticket_id": review["ticket_id"],
            "reviewer": review["to"],
            "decision": review["status"],
            "agent_priority": agent_priority,
            "final_priority": review.get("final_priority"),
            "final_category": review.get("final_category"),
            "note": review.get("note", ""),
            "message": review.get("message"),
            "time": review.get("resolved_at"),
        })
        os.makedirs(os.path.dirname(FEEDBACK_PATH), exist_ok=True)
        with open(FEEDBACK_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except OSError:
        pass  # feedback logging must never break the app
