from agent.helpdesk import MockHelpdesk
from agent.pipeline import process

hd = MockHelpdesk(path="data/test_queue.json")

tickets = [
    ("email", "From: priya@acme.com\nTier: Enterprise\nTime: 2026-12-02T10:00\nMessage: I was charged twice for my subscription this month."),
    ("web_form", "From: priya@acme.com\nTier: Enterprise\nTime: 2026-12-02T10:20\nMessage: Hello, I got charged twice for my subscription!"),
    ("email", "From: rahul@gmail.com\nTime: 2026-12-02T11:00\nMessage: I will take legal action in consumer court if my data is not deleted."),
    ("email", "From: anu@gmail.com\nTime: 2026-12-02T11:05\nMessage: What is the status of my order?"),
    ("web_form", "From: kiran@gmail.com\nTime: 2026-12-02T11:10\nMessage: hmm"),
    ("email", "From: ravi@gmail.com\nTime: 2026-12-02T11:15\nMessage: mera paisa do baar kat gaya, jaldi wapas karo"),
]

for channel, raw in tickets:
    t = process(raw, channel, hd)
    print(f"{t['ticket_id']} | {channel:8} | {t['priority']} | {t.get('category')} | {t['status']} | {t['department']}")
    print("    reasons:", t.get("reasons"))
    print("    ack:", t["acknowledgement"])
    print()

print("Queue size:", len(hd.list_tickets()), "| Acks sent:", len(hd.outbox))