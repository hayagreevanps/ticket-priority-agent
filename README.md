# TriageAI: Support Ticket Priority Classifier Agent

An agent that triages raw customer support tickets the moment they arrive. It reads the ticket, works out how urgent it is, picks the right team, updates the helpdesk queue, and sends the customer an acknowledgement with an estimated response time. When it is not sure, it does not guess: it emails a human reviewer.

**Live demo:** https://ticket-priority-agent-vbvude34dhkthqbuxumav7.streamlit.app/

**Demo video:** https://youtu.be/LkZflGJmpjQ

---

## The problem
Support desks get backlogs where critical escalations (legal threats, double charges, churn risks) get buried under routine status queries. Team leads need instant, reliable routing so the riskiest tickets are handled first.

## What the agent does
```
Raw ticket (email / web form / CSV upload)
  1. Ingest       parse into a standard ticket object
  2. Analyze      VADER sentiment + severity keywords + urgency cues (caps, "!!!", "urgent")
                  negation aware: "not urgent" and "I don't want to sue" are NOT escalated
  3. Categorize   Billing / Technical / Account / Legal-Compliance / General Inquiry
  4. Dedupe       same customer, any channel, within 60 min, same problem -> merged
  5. Prioritize   keywords set base P1-P4 -> sentiment/urgency bump -> VIP bump (+1 tier)
  6. Route        category -> department, SLA deadline from the JSON config
  7. Act          update helpdesk queue + send acknowledgement with ETA
  Safety net      unclear / low-confidence ticket -> P2 + review request emailed to a team member
```

### Output: the updated ticket object
```json
{
  "ticket_id": "TKT-C3F701",
  "channel": "email",
  "customer_email": "priya@acmecorp.com",
  "customer_tier": "Enterprise",
  "priority": "P1",
  "priority_label": "Critical",
  "category": "Billing",
  "department": "Billing Operations",
  "is_vip": true,
  "status": "assigned",
  "due_by": "2026-12-03T10:45:00",
  "reasons": ["Severity keywords ['charged twice'] -> P2", "Enterprise customer -> elevated one tier to P1"],
  "acknowledgement": "Hi, thanks for contacting us. Your ticket TKT-C3F701 has been logged as Critical priority (P1) and assigned to our Billing Operations. You can expect a first response within 30 minutes."
}
```
In the app, open **Agent decision → Updated ticket object (JSON)** to see it for any ticket.

### Priority rules (from `config/sla_config.json`)
| Priority | Triggers | First response |
|---|---|---|
| P1 Critical | Legal action, consumer court, GDPR, regulator, fraud, data breach, hacked, outage | 30 min |
| P2 High | Double charge, refund, payment failed, can't log in, cancel subscription, very angry | 2 hours |
| P3 Medium | Bugs, errors, crashes, "not working", slow | 8 hours |
| P4 Low | Status queries, how-to questions, feature requests | 24 hours |

- **Sentiment / urgency bump:** very negative, "urgent" or shouting raises P3/P4 by one tier (anger alone never creates a P1).
- **VIP bump (extra credit):** Enterprise / VIP / Platinum customers go up one tier, capped at P1.
- **Duplicate detection (extra credit):** same email + within 60 minutes + (similar text, or same category and a shared problem keyword) -> merged with `duplicate_of`. The customer gets "we already have your request" instead of a second ETA. Two *different* problems from one customer stay separate.

All SLAs, keywords, departments, VIP tiers and thresholds live in `config/sla_config.json`, so a support lead can change them without touching code.

## Human in the loop
When a ticket is too short, unreadable or low confidence (for example a Hindi message), the agent:
1. sets it to **P2** so it is not buried, and sends a neutral acknowledgement
2. emails a **review request** to the team member entered in the sidebar, with links to **Approve**, **Change priority/category** or **Close as not a valid query**
3. applies the reviewer's decision to the queue and sends the customer an updated message
4. logs every human correction to `data/feedback.json`, so the rules can be improved from real data

Without email set up, the same review cards appear in the **Review inbox** tab.

## Evaluation
The **Evaluation** tab runs the agent on 40 hand-labeled tickets in `data/eval_tickets.json`. The labels were written from the business rules, not copied from the agent's output.

| Metric | Result |
|---|---|
| Priority accuracy | ~90% |
| P1 recall (critical tickets caught) | ~89% (8 of 9) |
| Within one tier | ~92% |
| Category accuracy | ~72% |

The tab shows a confusion matrix and every mistake together with the agent's own reasoning.

## Fails safely
- **Unreadable input:** "hmm", "?????" or a Hindi/Hinglish message like "mera paisa do baar kat gaya" matches no English keywords, so confidence falls below 0.4. The agent does **not** guess P4: it routes to human review at P2 and emails a reviewer.
- **Sarcasm:** "Great, I got charged twice. Just wonderful." fools VADER (positive score), but the keyword layer still assigns P2 Billing.
- **Known miss:** "Someone took money from my account without my permission" contains no fraud keyword, so it gets P4. This is the clearest limit of keyword rules and the reason an LLM layer is the next step.

## Project structure
```
app.py                     Streamlit UI (Triage, Queue, Review inbox, Outbox, Analytics, Evaluation)
agent/
  ingest.py                raw text -> ticket object
  analyzer.py              sentiment, keywords, urgency, negation
  classifier.py            category, priority, VIP bump, confidence
  dedupe.py                cross-channel duplicate detection
  pipeline.py              orchestrates the flow + fail-safe + SLA deadline
  helpdesk.py              mock Zendesk-style queue (list / update / send_ack)
  review.py                human review: request, approve / change / close, feedback log
  mailer.py                real email over SMTP (Gmail App Password), never crashes the agent
  evaluate.py              accuracy on the labeled test set
config/sla_config.json     SLA + keyword configuration
data/sample_tickets.json   10 demo tickets covering every path
data/sample_upload.csv     example CSV for bulk upload
data/eval_tickets.json     40 labeled evaluation tickets
tests/                     24 pytest tests
.streamlit/config.toml     light theme
```

## Run locally
```bash
git clone https://github.com/hayagreevanps/ticket-priority-agent.git
cd ticket-priority-agent
python -m venv venv
venv\Scripts\activate          # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```
Open http://localhost:8501 and click **Run all 10 sample tickets**.

### Optional: real review emails
Create `.streamlit/secrets.toml` (it is in `.gitignore`, never commit it):
```toml
SMTP_USER = "your-gmail@gmail.com"
SMTP_PASSWORD = "your-16-letter-gmail-app-password"
APP_URL = "http://localhost:8501"
```
Use a Gmail **App Password** (Google Account → Security → 2-Step Verification → App passwords), not your normal password. On Streamlit Cloud, paste the same lines under **Manage app → Settings → Secrets** with `APP_URL` set to the live link.

## Tests
```bash
pytest -v
```
24 tests cover priorities, VIP bump, duplicates inside and outside the window, different problems not merged, negation, sarcasm, both fail-safes, the word-boundary bug, acknowledgements, the human review flow, and the evaluation quality bar.

## Design choices
- **Hybrid rules + sentiment instead of a pure LLM:** legal and billing cases must be predictable, auditable and instant. Every decision carries human-readable reasons.
- **When unsure, escalate, never guess low:** wrongly ignoring a ticket costs more than a human spending 30 seconds on it.
- **Helpdesk behind an interface:** `MockHelpdesk` mirrors Zendesk's API, so swapping in the real API changes one class.

## Limitations and next steps
- English keywords only; category accuracy is the weakest part (~72%). Next: an LLM for category and borderline tickets, with the rules kept in charge of P1, measured on the same 40 tickets.
- Data lives in memory; it resets when the app restarts. Next: a hosted database (e.g. Supabase/Postgres).
- ETA ignores business hours; no automatic escalation when an SLA is breached yet.
- Ingestion is paste / CSV; next: poll a support inbox (IMAP) or a web-form webhook.
