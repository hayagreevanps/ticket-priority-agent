import json
import pandas as pd
import streamlit as st

from agent.helpdesk import MockHelpdesk
from agent.pipeline import process, CONFIG

st.set_page_config(page_title="Ticket Priority Agent", page_icon="🎫", layout="wide")

# ---------- state: one fresh helpdesk per browser session ----------
if "hd" not in st.session_state:
    st.session_state.hd = MockHelpdesk(path="data/queue.json")
    st.session_state.last = None
hd = st.session_state.hd

with open("data/sample_tickets.json", encoding="utf-8") as f:
    SAMPLES = json.load(f)

ICON = {"P1": "🔴", "P2": "🟠", "P3": "🟡", "P4": "🟢"}

# ---------- header ----------
st.title("🎫 Support Ticket Priority Classifier Agent")
st.caption("Ingests raw tickets → analyzes sentiment and severity → assigns category, P1–P4 priority "
           "and department → updates the helpdesk queue → sends an acknowledgement with an ETA.")

# ---------- sidebar ----------
with st.sidebar:
    st.header("⚙️ Controls")
    if st.button("▶️ Run all 10 sample tickets"):
        hd.reset()
        for s in SAMPLES:
            st.session_state.last = process(s["raw"], s["channel"], hd)
        st.success("Processed all samples")
    if st.button("🗑️ Reset queue"):
        hd.reset()
        st.session_state.last = None
    st.divider()
    st.subheader("SLA targets")
    st.dataframe(pd.DataFrame(CONFIG["priorities"]).T, width="stretch")
    st.caption(f"VIP tiers (+1 priority): {', '.join(CONFIG['vip_tiers'])}")
    st.caption(f"Duplicate window: {CONFIG['duplicate_window_mins']} min")

# ---------- input + result ----------
left, right = st.columns(2)

with left:
    st.subheader("1️⃣ Incoming ticket")
    pick = st.selectbox("Load a sample", ["(write your own)"] + [s["name"] for s in SAMPLES])
    sample = next((s for s in SAMPLES if s["name"] == pick), None)
    default_raw = sample["raw"] if sample else "From: you@example.com\nTier: Standard\nTime: \nMessage: "
    default_ch = sample["channel"] if sample else "email"

    channel = st.radio("Channel", ["email", "web_form"],
                       index=0 if default_ch == "email" else 1, horizontal=True, key=f"ch_{pick}")
    raw = st.text_area("Raw ticket text", default_raw, height=200, key=f"raw_{pick}")
    st.caption("Format: From / Tier (Standard, Enterprise, VIP) / Time (YYYY-MM-DDTHH:MM, optional) / Message")

    if st.button("🚀 Process ticket", type="primary"):
        st.session_state.last = process(raw, channel, hd)

with right:
    st.subheader("2️⃣ Agent decision")
    t = st.session_state.last
    if not t:
        st.info("Process a ticket to see the result here.")
    else:
        status = t["status"]
        if status == "merged":
            st.warning(f"🔁 Duplicate detected: merged into **{t['duplicate_of']}**")
        elif status == "needs_human_review":
            st.error("🛟 Fail-safe triggered: sent to human review")

        c1, c2, c3 = st.columns(3)
        c1.metric("Priority", f"{ICON.get(t.get('priority'), '⚪')} {t.get('priority')}")
        c2.metric("Category", t.get("category", "-"))
        c3.metric("VIP", "Yes ⭐" if t.get("is_vip") else "No")
        st.write(f"**Assigned to:** {t.get('department')}")
        if t.get("sentiment") is not None:
            st.write(f"**Sentiment:** {t['sentiment']}  ·  **Confidence:** {t.get('confidence')}")

        st.write("**Why this decision:**")
        for r in t.get("reasons", []):
            st.write(f"- {r}")

        st.write("**📨 Acknowledgement sent to customer:**")
        st.success(t["acknowledgement"])
        with st.expander("Full updated ticket object (JSON)"):
            st.json(t)

# ---------- queue ----------
st.divider()
st.subheader("3️⃣ Helpdesk queue (sorted by priority, then time)")
if hd.tickets:
    df = pd.DataFrame(hd.tickets)
    cols = ["ticket_id", "priority", "category", "department", "status", "channel",
            "customer_email", "customer_tier", "timestamp", "duplicate_of"]
    df = df.reindex(columns=cols).sort_values(["priority", "timestamp"])
    df["priority"] = df["priority"].map(lambda p: f"{ICON.get(p, '⚪')} {p}")
    st.dataframe(df.fillna(""), width="stretch", hide_index=True)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total tickets", len(hd.tickets))
    m2.metric("P1 critical", sum(x.get("priority") == "P1" and x["status"] != "merged" for x in hd.tickets))
    m3.metric("Duplicates merged", sum(x["status"] == "merged" for x in hd.tickets))
    m4.metric("Needs human review", sum(x["status"] == "needs_human_review" for x in hd.tickets))
else:
    st.info("Queue is empty.")

st.subheader("4️⃣ Sent acknowledgements (outbox)")
if hd.outbox:
    st.dataframe(pd.DataFrame(hd.outbox), width="stretch", hide_index=True)