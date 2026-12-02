import html as _html
import re
from datetime import datetime

import pandas as pd
import streamlit as st

from agent.helpdesk import MockHelpdesk
from agent.pipeline import process, CONFIG

st.set_page_config(page_title="TriageAI - Ticket Priority Agent", layout="wide", initial_sidebar_state="expanded")

# =====================================================================
# Helpers
# =====================================================================
def esc(x) -> str:
    """Escape user text before putting it into HTML (safety + no broken layout)."""
    return "" if x is None else _html.escape(str(x)).replace("$", "&#36;")


def html(block: str) -> None:
    """Render an HTML block. Lines are joined so Markdown doesn't treat indentation as code."""
    st.markdown(" ".join(line.strip() for line in block.strip().splitlines()), unsafe_allow_html=True)


def short_eta(mins) -> str:
    mins = int(mins or 0)
    if mins < 60:
        return f"{mins} min"
    hrs = mins // 60
    return f"{hrs} hr" if hrs == 1 else f"{hrs} hrs"


# priority -> (solid color, light background, text color)
PCOL = {
    "P1": ("#dc2626", "#fee2e2", "#b91c1c"),
    "P2": ("#ea580c", "#ffedd5", "#c2410c"),
    "P3": ("#ca8a04", "#fef9c3", "#a16207"),
    "P4": ("#16a34a", "#dcfce7", "#15803d"),
}
STATUS = {
    "assigned": ("assigned", "#f9fafb", "#374151"),
    "merged": ("merged", "#e5e7eb", "#4b5563"),
    "needs_human_review": ("human review", "#fce7f3", "#be185d"),
}


def pill(p) -> str:
    _, bg, fg = PCOL.get(p, ("#9ca3af", "#f3f4f6", "#4b5563"))
    return f'<span class="pill" style="background:{bg};color:{fg}">{esc(p)}</span>'


def status_pill(s) -> str:
    label, bg, fg = STATUS.get(s, (s, "#f3f4f6", "#374151"))
    return f'<span class="spill" style="background:{bg};color:{fg}">{esc(label)}</span>'


def sla_left(t: dict):
    """Returns (text, color, minutes_left) for the SLA countdown."""
    if t.get("status") == "merged" or not t.get("due_by"):
        return "—", "#9ca3af", None
    mins = (datetime.fromisoformat(t["due_by"]) - datetime.now()).total_seconds() / 60
    if mins < 0:
        return "BREACHED", "#dc2626", mins
    text = f"{int(mins)} min" if mins < 60 else f"{int(mins // 60)}h {int(mins % 60)}m"
    return text, ("#ca8a04" if mins < 15 else "#16a34a"), mins


def sorted_queue(tickets: list) -> list:
    order = {"P1": 1, "P2": 2, "P3": 3, "P4": 4}
    return sorted(tickets, key=lambda t: (order.get(t.get("priority"), 9), t.get("due_by") or "9999"))


def fmt_reason(r: str) -> str:
    """Make the agent's reasons easier to read: bold keywords and priorities, nicer arrows."""
    s = esc(r).replace("Severity keywords", "Keyword").replace("[", "").replace("]", "")
    s = s.replace("-&gt;", "→")
    s = re.sub(r"&#x27;(.*?)&#x27;", r'<b>"\1"</b>', s)
    s = re.sub(r"\b(P[1-4])\b", r"<b>\1</b>", s)
    s = re.sub(r"\b(Enterprise|Vip|Platinum)\b", r"<b>\1</b>", s)
    return s


# =====================================================================
# Styles  (forces the white + grey look, even if the browser is in dark mode)
# =====================================================================
html("""
<style>
html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {background:#ffffff !important; color:#1f2937 !important;}
[data-testid="stHeader"] {background:transparent !important;}
footer {visibility:hidden;}
[data-testid="stExpandSidebarButton"] svg, [data-testid="stSidebarCollapseButton"] svg {color:#374151 !important; fill:#374151 !important;}
.block-container {padding-top:2.2rem !important; padding-bottom:3rem !important; max-width:1320px;}
[data-testid="stMarkdownContainer"] {color:#1f2937;}

[data-testid="stSidebar"], [data-testid="stSidebarContent"] {background:#f9fafb !important;}
[data-testid="stSidebar"] {border-right:1px solid #e5e7eb;}
[data-testid="stSidebar"] .stButton > button {justify-content:flex-start !important;}

[data-testid="stWidgetLabel"] p, [data-testid="stWidgetLabel"] label {color:#6b7280 !important; font-size:13px !important; font-weight:500 !important;}
[data-baseweb="select"] > div {background:#ffffff !important; border:1px solid #d1d5db !important; border-radius:10px !important;}
[data-baseweb="select"] div, [data-baseweb="select"] span, [data-baseweb="select"] input {color:#1f2937 !important;}
[data-baseweb="select"] svg {fill:#6b7280 !important;}
[data-baseweb="popover"] ul, [data-baseweb="menu"], [role="listbox"] {background:#ffffff !important;}
[role="option"] {background:#ffffff !important; color:#1f2937 !important;}
[role="option"]:hover, [aria-selected="true"][role="option"] {background:#f3f4f6 !important;}
[data-baseweb="textarea"], [data-baseweb="base-input"] {background:#ffffff !important; border-color:#d1d5db !important; border-radius:10px !important;}
.stTextArea textarea {background:#ffffff !important; color:#1f2937 !important; -webkit-text-fill-color:#1f2937 !important; font-family:Consolas, "Courier New", monospace !important; font-size:13.5px !important; line-height:1.7 !important; padding:14px 16px !important;}
[data-baseweb="tag"] {background:#e5e7eb !important; border-radius:6px !important;}
[data-baseweb="tag"] span {color:#1f2937 !important;}

.stButton > button, .stDownloadButton > button {border-radius:10px !important; font-weight:600 !important; min-height:44px; box-shadow:none !important;}
.stButton > button p, .stDownloadButton > button p {font-size:15px !important; font-weight:600 !important; color:inherit !important;}
button[data-testid="stBaseButton-primary"], .stButton > button[kind="primary"] {background:#1f2937 !important; border:1px solid #1f2937 !important; color:#ffffff !important;}
button[data-testid="stBaseButton-primary"]:hover, .stButton > button[kind="primary"]:hover {background:#111827 !important;}
button[data-testid="stBaseButton-secondary"], .stButton > button[kind="secondary"], .stDownloadButton > button {background:#ffffff !important; border:1px solid #d1d5db !important; color:#374151 !important;}
button[data-testid="stBaseButton-secondary"]:hover, .stDownloadButton > button:hover {border-color:#9ca3af !important; background:#f9fafb !important;}

[data-testid="stButtonGroup"] button {background:#ffffff !important; border:1px solid #d1d5db !important; color:#6b7280 !important; min-height:38px; padding:0 18px !important;}
[data-testid="stButtonGroup"] button p {color:inherit !important; font-size:14px !important;}
[data-testid="stBaseButton-segmented_controlActive"] {background:#1f2937 !important; border-color:#1f2937 !important; color:#ffffff !important;}

.stTabs [data-baseweb="tab-list"] {gap:6px;}
.stTabs [data-baseweb="tab"] {color:#9ca3af !important; padding:10px 18px !important; background:transparent !important;}
.stTabs [data-baseweb="tab"] p {font-size:15px !important; font-weight:600 !important; color:inherit !important;}
.stTabs [aria-selected="true"] {color:#111827 !important;}
.stTabs [data-baseweb="tab-highlight"] {background:#374151 !important; height:2px !important;}
.stTabs [data-baseweb="tab-border"] {background:#e5e7eb !important;}

[data-testid="stExpander"] details {background:#ffffff !important; border:1px solid #d1d5db !important; border-radius:10px !important;}
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary p, [data-testid="stExpander"] summary span {color:#374151 !important; font-weight:600 !important;}
[data-testid="stExpander"] svg {fill:#6b7280 !important; color:#6b7280 !important;}
[data-testid="stFileUploaderDropzone"] {background:#f9fafb !important; border:1px dashed #d1d5db !important; border-radius:10px !important;}
[data-testid="stFileUploaderDropzone"] span, [data-testid="stFileUploaderDropzone"] small, [data-testid="stFileUploaderDropzone"] p {color:#6b7280 !important;}
[data-testid="stFileUploaderFile"] * {color:#374151 !important;}

/* ---------- custom components ---------- */
.logo {display:flex; align-items:center; gap:10px; font-weight:800; font-size:19px; color:#111827; margin:4px 0 6px;}
.logo .mark {width:36px; height:36px; border-radius:10px; background:#374151; color:#ffffff; display:grid; place-items:center; font-size:17px; font-weight:800;}
.side-h {font-size:11px; letter-spacing:.12em; color:#9ca3af; text-transform:uppercase; margin:22px 0 10px; font-weight:700;}
.sla-row {display:grid; grid-template-columns:52px 1fr auto; align-items:center; padding:9px 0; border-bottom:1px solid #eceef1; font-size:14px; color:#374151;}
.sla-row:last-child {border-bottom:none;}
.note {font-size:13px; color:#6b7280; line-height:1.8;}
.note b {color:#374151; font-weight:600;}
.dot {display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:7px; vertical-align:middle;}

.hero {background:#f3f4f6; border:1px solid #e5e7eb; border-left:6px solid #4b5563; border-radius:16px; padding:24px 30px; display:flex; justify-content:space-between; align-items:center;}
.hero-t {font-size:28px; font-weight:800; color:#111827; letter-spacing:-.01em;}
.hero-s {color:#6b7280; font-size:15px; margin-top:6px;}
.live {background:#f0fdf4; color:#15803d; border:1px solid #bbf7d0; padding:7px 16px; border-radius:999px; font-size:14px; font-weight:600; white-space:nowrap;}

.kpis {display:grid; grid-template-columns:repeat(5, 1fr); gap:14px; margin:20px 0 8px;}
.kpi {background:#f3f4f6; border:1px solid #e5e7eb; border-radius:14px; padding:16px 20px;}
.kpi .l {font-size:13px; color:#6b7280;}
.kpi .v {font-size:32px; font-weight:800; color:#111827; margin-top:6px; line-height:1.1;}
.kpi .s {font-size:13px; margin-top:6px;}

.st-key-card_in, .st-key-card_out, .st-key-card_queue, .st-key-card_q2, .st-key-chart_a, .st-key-chart_b, .st-key-chart_c, .st-key-chart_d
  {background:#f3f4f6; border:1px solid #e5e7eb; border-radius:16px; padding:22px 24px;}
.card-h {font-size:17px; font-weight:700; color:#111827; margin-bottom:6px;}
.card-h small {font-size:13px; color:#9ca3af; font-weight:500; margin-left:6px;}

.verdict {display:flex; gap:20px; align-items:center; padding:18px; border-radius:14px; background:#ffffff; border:1px solid #e5e7eb;}
.pbig {width:88px; height:88px; min-width:88px; border-radius:18px; display:grid; place-items:center; font-size:30px; font-weight:900; color:#ffffff;}
.v-t {font-size:22px; font-weight:700; color:#111827;}
.v-s {font-size:14px; color:#6b7280; margin-top:3px;}
.chips {display:flex; flex-wrap:wrap; gap:8px; margin-top:12px;}
.chip {font-size:12.5px; padding:4px 12px; border-radius:999px; background:#ffffff; border:1px solid #e5e7eb; color:#374151;}
.chip.vip {background:#fefce8; border-color:#fde68a; color:#a16207; font-weight:600;}
.chip.warn {background:#fdf2f8; border-color:#fbcfe8; color:#be185d; font-weight:600;}
.meters {display:grid; grid-template-columns:1fr 1fr; gap:18px; margin:18px 0 12px;}
.m-t {font-size:13px; color:#6b7280; display:flex; justify-content:space-between;}
.bar {height:8px; background:#e5e7eb; border-radius:9px; margin-top:7px; overflow:hidden;}
.bar i {display:block; height:100%; border-radius:9px;}
.lbl {font-size:13px; color:#6b7280; margin:12px 0 8px;}
.steps {border-left:2px solid #e5e7eb; margin-left:7px; padding-left:18px;}
.step {position:relative; font-size:14px; margin-bottom:11px; color:#4b5563;}
.step b {color:#111827;}
.step:before {content:""; position:absolute; left:-25px; top:4px; width:12px; height:12px; border-radius:50%; background:#6b7280; border:2px solid #f3f4f6;}
.mail {margin-top:14px; background:#ffffff; border:1px solid #e5e7eb; border-radius:12px; overflow:hidden;}
.mail .hd {padding:10px 16px; background:#f9fafb; font-size:13px; color:#6b7280; display:flex; justify-content:space-between; border-bottom:1px solid #e5e7eb;}
.mail .bd {padding:14px 16px; font-size:14px; line-height:1.65; color:#374151;}
.mail .bd b {color:#111827;}
.empty {background:#ffffff; border:1px dashed #d1d5db; border-radius:12px; padding:44px 20px; text-align:center; color:#9ca3af; font-size:14px;}
.okmsg {background:#f0fdf4; border:1px solid #bbf7d0; color:#15803d; border-radius:10px; padding:9px 12px; font-size:13px; margin-top:8px;}

.qt {width:100%; border-collapse:separate; border-spacing:0; font-size:14px; background:#ffffff; border:1px solid #e5e7eb; border-radius:12px; overflow:hidden; margin-top:8px;}
.qt th {text-align:left; font-size:11px; letter-spacing:.08em; text-transform:uppercase; color:#6b7280; padding:12px 14px; background:#e5e7eb; font-weight:700;}
.qt td {padding:13px 14px; border-top:1px solid #eef0f2; color:#374151; vertical-align:middle;}
.qt tr:hover td {background:#fafafa;}
.pill {font-size:12px; font-weight:700; padding:4px 10px; border-radius:7px; display:inline-block;}
.spill {font-size:12px; padding:4px 11px; border-radius:999px; display:inline-block; border:1px solid #e5e7eb;}
.vtag {font-size:10px; font-weight:700; padding:2px 6px; border-radius:5px; background:#fefce8; color:#a16207; border:1px solid #fde68a; margin-left:6px;}
.mono {font-family:Consolas, monospace; color:#4b5563;}

/* ---------- fixes: button text, segmented control, selectbox, tabs ---------- */
button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primary"] *,
.stButton > button[kind="primary"], .stButton > button[kind="primary"] * {color:#ffffff !important;}
button[data-testid="stBaseButton-secondary"] *, .stDownloadButton > button * {color:#374151 !important;}
[data-testid="stButtonGroup"] button * {color:#6b7280 !important;}
[data-testid="stButtonGroup"] button[data-testid="stBaseButton-segmented_controlActive"],
[data-testid="stButtonGroup"] button[aria-checked="true"],
[data-testid="stButtonGroup"] button[aria-pressed="true"] {background:#1f2937 !important; border-color:#1f2937 !important;}
[data-testid="stButtonGroup"] button[data-testid="stBaseButton-segmented_controlActive"] *,
[data-testid="stButtonGroup"] button[aria-checked="true"] *,
[data-testid="stButtonGroup"] button[aria-pressed="true"] * {color:#ffffff !important;}
[data-testid="stSelectbox"] div, [data-testid="stMultiSelect"] div {background-color:#ffffff !important; color:#1f2937 !important; border-color:#d1d5db !important;}
[data-testid="stSelectbox"] input, [data-testid="stSelectbox"] span {color:#1f2937 !important;}
[data-testid="stSelectbox"] svg, [data-testid="stMultiSelect"] svg {fill:#6b7280 !important; color:#6b7280 !important;}
[data-testid="stMultiSelect"] [data-baseweb="tag"] {background-color:#e5e7eb !important;}
[data-baseweb="popover"] div, [data-baseweb="popover"] li, [data-baseweb="popover"] ul {background-color:#ffffff !important; color:#1f2937 !important;}
[data-baseweb="popover"] li:hover, [data-baseweb="popover"] [aria-selected="true"] {background-color:#f3f4f6 !important;}
.stTabs [role="tab"] {color:#9ca3af !important; background:transparent !important;}
.stTabs [role="tab"] * {color:inherit !important; font-size:15px !important; font-weight:600 !important;}
.stTabs [role="tab"][aria-selected="true"] {color:#111827 !important; box-shadow: inset 0 -2px 0 #374151 !important;}
.stTabs [data-baseweb="tab-highlight"] {background-color:#374151 !important;}
</style>
""")


# =====================================================================
# State
# =====================================================================
if "hd" not in st.session_state:
    st.session_state.hd = MockHelpdesk(path="data/queue.json")
    st.session_state.last = None
    st.session_state.csv_msg = ""
hd = st.session_state.hd

SAMPLES = pd.read_json("data/sample_tickets.json").to_dict("records")


# =====================================================================
# Sidebar
# =====================================================================
with st.sidebar:
    html('<div class="logo"><div class="mark">T</div>TriageAI</div>')
    html('<div class="side-h">Actions</div>')

    if st.button("Run all 10 sample tickets", type="primary", width="stretch"):
        hd.reset()
        for s in SAMPLES:
            st.session_state.last = process(s["raw"], s["channel"], hd)

    with st.expander("Upload tickets (CSV)"):
        uploaded = st.file_uploader("CSV columns: email, tier, channel, timestamp, message",
                                    type=["csv"], label_visibility="visible")
        if uploaded is not None and st.button("Process CSV", width="stretch"):
            df_up = pd.read_csv(uploaded)

            def val(row, col, default):
                return str(row[col]) if col in row and pd.notna(row[col]) else default

            for _, row in df_up.iterrows():
                raw = (f"From: {val(row, 'email', '')}\nTier: {val(row, 'tier', 'Standard')}\n"
                       f"Time: {val(row, 'timestamp', '')}\nMessage: {val(row, 'message', '')}")
                st.session_state.last = process(raw, val(row, "channel", "email"), hd)
            st.session_state.csv_msg = f"Processed {len(df_up)} tickets from CSV"
        if st.session_state.csv_msg:
            html(f'<div class="okmsg">{esc(st.session_state.csv_msg)}</div>')

    if st.button("Reset queue", width="stretch"):
        hd.reset()
        st.session_state.last = None
        st.session_state.csv_msg = ""

    html('<div class="side-h">SLA targets</div>')
    html("".join(
        f'<div class="sla-row">{pill(p)}<span style="text-align:center">{esc(v["label"])}</span>'
        f'<span>{short_eta(v["first_response_mins"])}</span></div>'
        for p, v in CONFIG["priorities"].items()
    ))

    html(f"""
    <div class="side-h">Rules</div>
    <div class="note">
      <b>VIP tiers (+1 priority)</b><br>{esc(' · '.join(CONFIG['vip_tiers']))}<br>
      <b>Duplicate window</b><br>{CONFIG['duplicate_window_mins']} minutes, any channel<br>
      <b>Human review</b><br>below {int(CONFIG['min_confidence_for_auto_route'] * 100)}% confidence
    </div>
    """)


# =====================================================================
# Header + KPI placeholder
# =====================================================================
html("""
<div class="hero">
  <div>
    <div class="hero-t">Support Ticket Priority Agent</div>
    <div class="hero-s">Analyze → Categorize → Prioritize (P1–P4) → Route → Acknowledge — in under a second.</div>
  </div>
  <div class="live"><span class="dot" style="background:#16a34a"></span>Agent online</div>
</div>
""")

kpi_slot = st.container()  # filled at the end, so numbers include the latest click


# =====================================================================
# Render helpers
# =====================================================================
def _subtitle(t: dict) -> str:
    if t["status"] == "merged":
        return f'↳ merged into {esc(t.get("duplicate_of"))}'
    return (f'→ {esc(t.get("department"))} · first response within '
            f'{short_eta(t.get("sla_first_response_mins", 120))}')


def _chips(t: dict) -> str:
    chips = []
    if t.get("is_vip"):
        chips.append(f'<span class="chip vip">{esc(t.get("customer_tier"))} VIP</span>')
    channel = "Email" if t.get("channel") == "email" else "Web form"
    chips.append(f'<span class="chip">{channel}</span>')
    chips.append(f'<span class="chip">{esc(t.get("ticket_id"))}</span>')
    if t["status"] == "merged":
        chips.append('<span class="chip">Duplicate</span>')
    if t["status"] == "needs_human_review":
        chips.append('<span class="chip warn">Needs human review</span>')
    return "".join(chips)


def _mood(sentiment: float) -> str:
    if sentiment <= -0.3:
        return "negative"
    if sentiment >= 0.3:
        return "positive"
    return "neutral"


def _sentiment_meter(sentiment):
    """Returns (text, color, bar width %) for the sentiment meter."""
    if sentiment is None:
        return "—", "#9ca3af", 0
    mood = _mood(sentiment)
    color = {"negative": "#ea580c", "positive": "#16a34a", "neutral": "#6b7280"}[mood]
    return f"{sentiment:+.2f} {mood}", color, int((sentiment + 1) / 2 * 100)


def _confidence_color(conf: float) -> str:
    if conf >= 0.7:
        return "#16a34a"
    if conf >= 0.4:
        return "#ca8a04"
    return "#dc2626"


def _confidence_meter(conf):
    """Returns (text, color, bar width %) for the confidence meter."""
    if conf is None:
        return "—", "#9ca3af", 0
    return f"{int(conf * 100)}%", _confidence_color(conf), int(conf * 100)


def render_decision(t: dict) -> None:
    p = t.get("priority", "P4")
    solid = PCOL.get(p, ("#9ca3af",))[0]
    s_txt, s_col, s_w = _sentiment_meter(t.get("sentiment"))
    c_txt, c_col, c_w = _confidence_meter(t.get("confidence"))
    steps = "".join(f'<div class="step">{fmt_reason(r)}</div>' for r in t.get("reasons", []))
    sent = esc((t.get("received_at") or "")[11:16])

    html(f"""
    <div class="verdict" style="border-left:5px solid {solid}">
      <div class="pbig" style="background:{solid}">{esc(p)}</div>
      <div>
        <div class="v-t">{esc(t.get("priority_label", ""))} · {esc(t.get("category", ""))}</div>
        <div class="v-s">{_subtitle(t)}</div>
        <div class="chips">{_chips(t)}</div>
      </div>
    </div>
    <div class="meters">
      <div><div class="m-t"><span>Sentiment</span><span style="color:{s_col}">{s_txt}</span></div>
           <div class="bar"><i style="width:{s_w}%;background:#9ca3af"></i></div></div>
      <div><div class="m-t"><span>Confidence</span><span style="color:{c_col}">{c_txt}</span></div>
           <div class="bar"><i style="width:{c_w}%;background:#4b5563"></i></div></div>
    </div>
    <div class="lbl">Why this decision</div>
    <div class="steps">{steps}</div>
    <div class="mail">
      <div class="hd"><span>To: {esc(t.get("customer_email"))}</span><span>Sent {sent}</span></div>
      <div class="bd">{esc(t.get("acknowledgement"))}</div>
    </div>
    """)


def render_queue(tickets: list) -> None:
    if not tickets:
        html('<div class="empty">Queue is empty — process a ticket or click “Run all 10 sample tickets”.</div>')
        return
    rows = []
    for t in sorted_queue(tickets):
        txt, color, _ = sla_left(t)
        dept = (f'↳ merged into {esc(t.get("duplicate_of"))}' if t["status"] == "merged"
                else esc(t.get("department")))
        vip = '<span class="vtag">VIP</span>' if t.get("is_vip") else ""
        rows.append(
            f'<tr><td>{pill(t.get("priority"))}</td>'
            f'<td class="mono">{esc(t.get("ticket_id"))}</td>'
            f'<td>{esc(t.get("customer_email"))}{vip}</td>'
            f'<td>{esc(t.get("category"))}</td><td>{dept}</td>'
            f'<td>{status_pill(t.get("status"))}</td>'
            f'<td style="color:{color};font-weight:600">{txt}</td></tr>'
        )
    html('<table class="qt"><tr><th>Priority</th><th>Ticket</th><th>Customer</th><th>Category</th>'
         '<th>Department</th><th>Status</th><th>SLA left</th></tr>' + "".join(rows) + "</table>")


def bar_chart(series: pd.Series, color: str) -> None:
    """Light-styled bar chart (ignores dark mode)."""
    import altair as alt
    df = series.rename_axis("label").reset_index(name="count")
    chart = (
        alt.Chart(df)
        .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6, color=color, size=38)
        .encode(x=alt.X("label:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("count:Q", title=None, axis=alt.Axis(tickMinStep=1)))
        .properties(height=240, background="#ffffff")
        .configure_view(strokeWidth=0)
        .configure_axis(labelColor="#4b5563", gridColor="#eef0f2", domainColor="#e5e7eb",
                        tickColor="#e5e7eb", labelFontSize=12)
    )
    st.altair_chart(chart, theme=None, use_container_width=True)


# =====================================================================
# Tabs
# =====================================================================
tab_triage, tab_queue, tab_outbox, tab_analytics, tab_eval = st.tabs(
    ["Triage", "Queue", "Outbox", "Analytics", "Evaluation"]
)

with tab_triage:
    left, right = st.columns([1, 1.15], gap="medium")

    with left, st.container(key="card_in"):
        html('<div class="card-h">Incoming ticket</div>')
        pick = st.selectbox("Load a sample", ["(write your own)"] + [s["name"] for s in SAMPLES])
        sample = next((s for s in SAMPLES if s["name"] == pick), None)
        default_raw = sample["raw"] if sample else "From: you@example.com\nTier: Standard\nTime: \nMessage: "
        default_ch = sample["channel"] if sample else "email"

        channel = st.segmented_control(
            "Channel", ["email", "web_form"], default=default_ch, key=f"ch_{pick}",
            format_func=lambda c: "Email" if c == "email" else "Web form",
        ) or "email"
        raw = st.text_area("Raw ticket", default_raw, height=190, key=f"raw_{pick}")
        if st.button("Process ticket", type="primary", width="stretch"):
            st.session_state.last = process(raw, channel, hd)

    with right, st.container(key="card_out"):
        html('<div class="card-h">Agent decision</div>')
        if st.session_state.last:
            render_decision(st.session_state.last)
        else:
            html('<div class="empty">Process a ticket to see the agent’s decision here.</div>')

    st.write("")
    with st.container(key="card_queue"):
        html('<div class="card-h">Live helpdesk queue <small>sorted by priority &amp; SLA</small></div>')
        render_queue(hd.tickets)

with tab_queue, st.container(key="card_q2"):
    html('<div class="card-h">All tickets <small>filter and export</small></div>')
    f1, f2 = st.columns(2)
    pf = f1.multiselect("Priority", ["P1", "P2", "P3", "P4"], default=["P1", "P2", "P3", "P4"])
    sf = f2.multiselect("Status", ["assigned", "merged", "needs_human_review"],
                        default=["assigned", "merged", "needs_human_review"])
    render_queue([t for t in hd.tickets if t.get("priority") in pf and t.get("status") in sf])
    if hd.tickets:
        st.write("")
        cols = ["ticket_id", "priority", "category", "department", "status", "channel",
                "customer_email", "customer_tier", "timestamp", "due_by", "duplicate_of", "acknowledgement"]
        csv = pd.DataFrame(hd.tickets).reindex(columns=cols).to_csv(index=False)
        st.download_button("Download queue as CSV", csv, "ticket_queue.csv", "text/csv")

with tab_outbox:
    if not hd.outbox:
        html('<div class="empty">No acknowledgements sent yet.</div>')
    for m in reversed(hd.outbox):
        html(f"""
        <div class="mail">
          <div class="hd"><span>To: {esc(m["to"])} · {esc(m["ticket_id"])}</span><span>{esc(m["sent_at"][11:19])}</span></div>
          <div class="bd">{esc(m["message"])}</div>
        </div>
        """)

with tab_analytics:
    active = [t for t in hd.tickets if t.get("status") != "merged"]
    if not active:
        html('<div class="empty">Run some tickets to see analytics.</div>')
    else:
        a1, a2 = st.columns(2, gap="medium")
        with a1, st.container(key="chart_a"):
            html('<div class="card-h">Tickets by priority</div>')
            bar_chart(pd.Series([t["priority"] for t in active]).value_counts()
                      .reindex(["P1", "P2", "P3", "P4"], fill_value=0), "#4b5563")
        with a2, st.container(key="chart_b"):
            html('<div class="card-h">Tickets by category</div>')
            bar_chart(pd.Series([t.get("category", "Unclassified") for t in active]).value_counts(), "#9ca3af")
        st.write("")
        a3, a4 = st.columns(2, gap="medium")
        with a3, st.container(key="chart_c"):
            html('<div class="card-h">Tickets by department</div>')
            bar_chart(pd.Series([t.get("department") for t in active]).value_counts(), "#6b7280")
        with a4, st.container(key="chart_d"):
            html('<div class="card-h">Tickets by channel</div>')
            bar_chart(pd.Series(["Email" if t.get("channel") == "email" else "Web form" for t in active])
                      .value_counts(), "#374151")

with tab_eval:
    html('<div class="empty">Coming next: accuracy of the agent on a labeled test set of tickets.</div>')


# =====================================================================
# KPIs (rendered last, shown at the top)
# =====================================================================
tickets = hd.tickets
open_t = [t for t in tickets if t.get("status") != "merged"]
p1 = sum(t.get("priority") == "P1" for t in open_t)
at_risk = sum(1 for t in open_t if (m := sla_left(t)[2]) is not None and m < 15)
dups = sum(t.get("status") == "merged" for t in tickets)
human = sum(t.get("status") == "needs_human_review" for t in tickets)

with kpi_slot:
    html(f"""
    <div class="kpis">
      <div class="kpi"><div class="l">Tickets in queue</div><div class="v">{len(tickets)}</div><div class="s" style="color:#6b7280">+{len(tickets)} this session</div></div>
      <div class="kpi"><div class="l"><span class="dot" style="background:#dc2626"></span>P1 critical</div><div class="v" style="color:#dc2626">{p1}</div><div class="s" style="color:#dc2626">respond in 30 min</div></div>
      <div class="kpi"><div class="l"><span class="dot" style="background:#ca8a04"></span>SLA at risk</div><div class="v" style="color:#ca8a04">{at_risk}</div><div class="s" style="color:#ca8a04">due in &lt; 15 min</div></div>
      <div class="kpi"><div class="l"><span class="dot" style="background:#6b7280"></span>Duplicates merged</div><div class="v" style="color:#4b5563">{dups}</div><div class="s" style="color:#6b7280">cross-channel</div></div>
      <div class="kpi"><div class="l"><span class="dot" style="background:#ea580c"></span>Human review</div><div class="v" style="color:#ea580c">{human}</div><div class="s" style="color:#ea580c">low confidence</div></div>
    </div>
    """)
