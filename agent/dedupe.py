from datetime import datetime, timedelta
from difflib import SequenceMatcher

from .analyzer import found


def _issue_keywords(message: str, config: dict) -> set:
    """The specific problem words in a message, e.g. {'charged twice', 'refund'}."""
    text = message.lower()
    return {k for kws in config["severity_keywords"].values() for k in kws if found(text, k)}


def find_duplicate(ticket: dict, queue: list, config: dict):
    """Same customer + within the time window + clearly the SAME problem = duplicate.
    'Same problem' means: similar text, OR same category AND at least one shared issue keyword.
    So two DIFFERENT billing problems from one customer stay as separate tickets.
    Works across channels (email vs web_form). Returns (original_ticket, similarity) or (None, 0)."""
    window = timedelta(minutes=config["duplicate_window_mins"])
    t_time = datetime.fromisoformat(ticket["timestamp"])
    t_keywords = _issue_keywords(ticket["message"], config)

    for existing in queue:
        if existing.get("status") in ("merged", "closed"):
            continue  # only compare against open original tickets
        if existing["customer_email"] != ticket["customer_email"]:
            continue
        if abs(t_time - datetime.fromisoformat(existing["timestamp"])) > window:
            continue

        similarity = SequenceMatcher(
            None, ticket["message"].lower(), existing["message"].lower()
        ).ratio()
        same_category = existing.get("category") == ticket.get("category")
        shared_issue = bool(t_keywords & _issue_keywords(existing["message"], config))

        if similarity >= config["duplicate_similarity_threshold"] or (same_category and shared_issue):
            return existing, round(similarity, 2)

    return None, 0.0