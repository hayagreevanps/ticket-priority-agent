import json
import os
from datetime import datetime


class MockHelpdesk:
    """Simulates a Zendesk/Freshdesk-style REST API with an in-memory queue
    that is also saved to a JSON file."""

    def __init__(self, path: str = "data/queue.json", load_existing: bool = False):
        self.path = path
        self.tickets = []
        self.outbox = []        # acknowledgement messages "sent" to customers
        self.review_inbox = []  # review requests "emailed" to team members
        if load_existing and os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.tickets = json.load(f)

    # GET /api/v2/tickets
    def list_tickets(self) -> list:
        return self.tickets

    # GET /api/v2/tickets/{id}
    def get_ticket(self, ticket_id: str):
        return next((t for t in self.tickets if t["ticket_id"] == ticket_id), None)

    # PUT /api/v2/tickets/{id}
    def create_or_update(self, ticket: dict) -> dict:
        self.tickets = [t for t in self.tickets if t["ticket_id"] != ticket["ticket_id"]]
        self.tickets.append(ticket)
        self._save()
        return ticket

    # POST /api/v2/tickets/{id}/comments  (acknowledgement to the customer)
    def send_ack(self, ticket: dict) -> None:
        self.outbox.append({
            "to": ticket["customer_email"],
            "ticket_id": ticket["ticket_id"],
            "message": ticket["acknowledgement"],
            "sent_at": datetime.now().isoformat(timespec="seconds"),
        })

    def reset(self) -> None:
        self.tickets, self.outbox, self.review_inbox = [], [], []
        self._save()

    def _save(self) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.tickets, f, indent=2)
