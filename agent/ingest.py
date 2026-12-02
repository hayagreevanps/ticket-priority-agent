import re
import uuid
from datetime import datetime


def _grab(raw: str, field: str):
    """Find a line like 'From: abc@x.com' and return the value after the colon."""
    match = re.search(rf"^{field}\s*:\s*(.+)$", raw, re.IGNORECASE | re.MULTILINE)
    return match.group(1).strip() if match else None


def parse_raw_ticket(raw: str, channel: str = "email") -> dict:
    """Convert raw ticket text (email or web form) into a standard ticket dict."""
    # 1. Customer email
    email = _grab(raw, "From") or _grab(raw, "Email")
    if not email:
        found = re.search(r"[\w\.\-]+@[\w\.\-]+\.\w+", raw)
        email = found.group(0) if found else "unknown@unknown"

    # 2. Message body (everything after 'Message:'; if missing, use the full text)
    msg_match = re.search(r"^Message\s*:\s*(.*)", raw, re.IGNORECASE | re.MULTILINE | re.DOTALL)
    message = msg_match.group(1).strip() if msg_match else raw.strip()

    # 3. Timestamp
    ts = _grab(raw, "Time") or _grab(raw, "Timestamp")
    try:
        timestamp = datetime.fromisoformat(ts) if ts else datetime.now()
    except ValueError:
        timestamp = datetime.now()

    # 4. Customer tier
    tier = (_grab(raw, "Tier") or "Standard").title()

    return {
        "ticket_id": f"TKT-{uuid.uuid4().hex[:6].upper()}",
        "channel": channel,
        "customer_email": email.lower(),
        "customer_tier": tier,
        "timestamp": timestamp.isoformat(),
        "message": message,
        "status": "unassigned",
    }