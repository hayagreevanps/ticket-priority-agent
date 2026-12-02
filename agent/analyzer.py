import re
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

_vader = SentimentIntensityAnalyzer()

URGENCY_WORDS = ["urgent", "asap", "immediately", "right now", "emergency", "critical"]

def contains(text: str, keyword: str) -> bool:
    """Whole-word match that allows common endings (charge -> charged, crash -> crashes).
    Prevents false hits like 'sue' inside 'issue' or 'app' inside 'appreciate'."""
    pattern = r"\b" + re.escape(keyword) + r"(s|es|d|ed|ing)?\b"
    return re.search(pattern, text) is not None

def analyze(message: str, config: dict) -> dict:
    """Extract sentiment, severity keywords and urgency signals from a message."""
    text = message.lower()

    # 1. Sentiment: VADER compound score from -1 (very negative) to +1 (very positive)
    sentiment = _vader.polarity_scores(message)["compound"]
    if sentiment <= -0.3:
        label = "negative"
    elif sentiment >= 0.3:
        label = "positive"
    else:
        label = "neutral"

    # 2. Severity keywords per priority level (from the config file)
    matched = {}
    for priority, keywords in config["severity_keywords"].items():
        hits = [k for k in keywords if contains(text, k)]
        if hits:
            matched[priority] = hits

    # 3. Urgency cues
    words = message.split()
    caps_words = [w for w in words if w.isupper() and len(w) > 2]
    caps_ratio = len(caps_words) / max(len(words), 1)
    urgency_hits = [w for w in URGENCY_WORDS if contains(text, w)]
    shouting = caps_ratio > 0.3 or message.count("!") >= 3

    return {
        "sentiment": round(sentiment, 3),
        "sentiment_label": label,
        "matched_keywords": matched,
        "urgency_hits": urgency_hits,
        "shouting": shouting,
        "word_count": len(re.findall(r"\w+", message)),
    }