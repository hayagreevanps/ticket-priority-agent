from .analyzer import found

ORDER = ["P1", "P2", "P3", "P4"]  # P1 = most urgent


def bump(priority: str, levels: int = 1) -> str:
    """Raise priority by N tiers, never above P1."""
    return ORDER[max(ORDER.index(priority) - levels, 0)]


def classify_category(message: str, config: dict):
    """Score each category by keyword hits (negated keywords don't count). Returns (category, confidence)."""
    text = message.lower()
    scores = {
        cat: sum(found(text, k) for k in kws)
        for cat, kws in config["category_keywords"].items()
    }

    # Legal/regulatory always wins: highest business risk
    if scores.get("Legal/Compliance", 0) > 0:
        return "Legal/Compliance", 0.9

    total = sum(scores.values())
    if total == 0:
        return "General Inquiry", 0.3  # nothing matched: low confidence

    best = max(scores, key=scores.get)
    return best, round(scores[best] / total, 2)


def assign_priority(signals: dict, tier: str, config: dict):
    """Rules: keywords set base priority -> sentiment/urgency bump -> VIP bump."""
    reasons = []
    matched = signals["matched_keywords"]

    # Rule 1: the highest-severity keyword found sets the base priority
    base = next((p for p in ORDER if p in matched), "P4")
    if matched:
        reasons.append(f"Severity keywords {matched[base]} -> {base}")
    else:
        reasons.append("No severity keywords -> default P4")
    priority = base

    # Rule 2: strong negativity / urgency lifts low tickets by one tier (max P2 from this rule)
    upset = signals["sentiment"] <= -0.5 or signals["urgency_hits"] or signals["shouting"]
    if upset and priority in ("P3", "P4"):
        priority = bump(priority)
        reasons.append(f"Negative sentiment / urgency detected -> raised to {priority}")

    # Rule 3 (extra credit): VIP / Enterprise customers get +1 tier
    is_vip = tier in config["vip_tiers"]
    if is_vip and priority != "P1":
        priority = bump(priority)
        reasons.append(f"{tier} customer -> elevated one tier to {priority}")

    return priority, is_vip, reasons


def compute_confidence(category_conf: float, signals: dict) -> float:
    """How sure are we? Low confidence -> send to a human instead of guessing."""
    conf = category_conf
    if signals["matched_keywords"]:
        conf += 0.2
    if signals["word_count"] < 4:
        conf -= 0.3  # too short to judge
    return round(min(max(conf, 0.0), 1.0), 2)