# 🎫 Support Ticket Priority Classifier Agent

An agent that triages raw customer support tickets: it analyzes sentiment and severity, assigns a **category**, **SLA priority (P1–P4)** and **department**, updates a mock helpdesk queue, and sends an **acknowledgement with an estimated response time**.

**🔗 Live demo:** https://ticket-priority-agent-vbvude34dhkthqbuxumav7.streamlit.app/
**🎥 Demo video:** _add link here_

## Problem
Support desks get backlogs where critical escalations (legal threats, double charges, churn risks) get buried under routine status queries. This agent routes every ticket instantly so the highest-risk ones are handled first.

## How it works
```
Raw ticket (email / web form)
  → 1. Ingest      parse into a standard ticket object
  → 2. Analyze     VADER sentiment + severity keywords + urgency cues (caps, "!!!", "urgent")
  → 3. Categorize  Billing / Technical / Account / Legal-Compliance / General Inquiry
  → 4. Dedupe      same customer, any channel, within 60 min → merge
  → 5. Prioritize  keywords set base P1–P4 → sentiment/urgency bump → VIP bump (+1 tier)
  → 6. Route       category → department
  → 7. Act         update helpdesk queue + send acknowledgement with SLA ETA
  → Safety net     unclear / low-confidence tickets → Human Review at P2
```

### Priority rules
| Priority | Triggers | First response |
|---|---|---|
| P1 Critical | Legal action, consumer court, GDPR, fraud, data breach, outage | 30 min |
| P2 High | Double charge, refund, can't log in, cancel subscription, very angry | 2 hours |
| P3 Medium | Bugs, errors, crashes, "not working" | 8 hours |
| P4 Low | Status queries, how-to questions, feature requests | 24 hours |

- **Sentiment/urgency bump:** very negative, "urgent" or shouting raises P3/P4 by one tier.
- **VIP bump (extra credit):** Enterprise / VIP / Platinum customers are raised one tier (capped at P1).
- **Duplicate detection (extra credit):** same email + within 60 min + similar text or same category → merged with `duplicate_of`, and the customer gets an "already received" message instead of a second ETA.

All rules, keywords, SLAs and thresholds live in `config/sla_config.json`, so they can be changed without touching the code.

### Why hybrid rules + sentiment instead of a pure LLM?
High-risk cases (legal, billing) must be **predictable and auditable**. Keywords guarantee these are never missed; sentiment handles tone. Every decision includes human-readable **reasons**.

## Fail-safe behaviour
If a ticket is too short or the agent's confidence is low (e.g. a non-English message), it does **not** guess a low priority. It routes the ticket to a **Triage Desk (Human Review)** at **P2** and sends a neutral acknowledgement.

## Project structure
```
agent/
  ingest.py      raw text → ticket object
  analyzer.py    sentiment, keywords, urgency
  classifier.py  category, priority, VIP bump, confidence
  dedupe.py      cross-channel duplicate detection
  helpdesk.py    mock Zendesk-style queue (list / update / send_ack)
  pipeline.py    orchestrates the full flow + fail-safe
config/sla_config.json   SLA + keyword configuration
data/sample_tickets.json 10 test tickets covering every path
app.py                   Streamlit UI
tests/test_agent.py      11 pytest tests
```

## Run locally
```bash
git clone https://github.com/hayagreevanps/ticket-priority-agent.git
cd ticket-priority-agent
python -m venv venv
venv\Scripts\activate        # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```
Open http://localhost:8501 and click **"Run all 10 sample tickets"**.

## Tests
```bash
pytest -v
```
Covers: legal → P1, double charge → P2, VIP bump, status → P4, cross-channel duplicates, duplicate time window, both fail-safes, sarcasm, the word-boundary bug, and acknowledgements.

## Known limitations & future work
- English keywords only → non-English goes to human review (safe, but not automated). Next: a multilingual model.
- Keyword lists need tuning from real data → add a feedback loop where team leads correct priorities.
- SLA ETA ignores business hours/holidays.
- Mock helpdesk → swap `MockHelpdesk` for the real Zendesk/Freshdesk API (same method names).
