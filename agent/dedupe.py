from datetime import datetime, timedelta
from difflib import SequenceMatcher


def find_duplicate(ticket: dict, queue: list, config: dict):
    """Same customer + within the time window + similar text or same category = duplicate.
    Works across channels (email vs web_form). Returns (original_ticket, similarity) or (None, 0)."""
    window = timedelta(minutes=config["duplicate_window_mins"])
    t_time = datetime.fromisoformat(ticket["timestamp"])

    for existing in queue:
        if existing.get("status") == "merged":
            continue  # only compare against original tickets
        if existing["customer_email"] != ticket["customer_email"]:
            continue
        if abs(t_time - datetime.fromisoformat(existing["timestamp"])) > window:
            continue

        similarity = SequenceMatcher(
            None, ticket["message"].lower(), existing["message"].lower()
        ).ratio()
        same_category = existing.get("category") == ticket.get("category")

        if similarity >= config["duplicate_similarity_threshold"] or same_category:
            return existing, round(similarity, 2)

    return None, 0.0