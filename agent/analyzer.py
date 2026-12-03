import re
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

_vader = SentimentIntensityAnalyzer()

URGENCY_WORDS = ["urgent", "asap", "immediately", "right now", "emergency", "critical"]

# Words that flip the meaning of what follows: "not urgent", "no need to sue", "never hacked"
NEGATIONS = r"(?:not|no|never|isn't|isnt|wasn't|wasnt|don't|dont|without|nothing)"


def contains(text: str, keyword: str) -> bool:
    """Whole-word match that allows common endings (charge -> charged, crash -> crashes).
    Prevents false hits like 'sue' inside 'issue' or 'app' inside 'appreciate'."""
    pattern = r"\b" + re.escape(keyword) + r"(s|es|d|ed|ing)?\b"
    return re.search(pattern, text) is not None


def negated(text: str, keyword: str) -> bool:
    """True when the keyword only appears right after a negation word (up to 2 words before),
    e.g. 'this is not urgent', 'I don't want to sue', 'no data breach happened'."""
    if keyword.split()[0] in ("not", "no", "cannot", "can't"):
        return False  # keywords like "not working" already contain the negation
    kw = re.escape(keyword) + r"(s|es|d|ed|ing)?\b"
    all_hits = len(re.findall(r"\b" + kw, text))
    neg_hits = len(re.findall(r"\b" + NEGATIONS + r"\s+(?:\w+\s+){0,2}" + kw, text))
    return all_hits > 0 and neg_hits >= all_hits


def found(text: str, keyword: str) -> bool:
    """Keyword is present AND not cancelled by a negation."""
    return contains(text, keyword) and not negated(text, keyword)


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

    # 2. Severity keywords per priority level (from the config file), ignoring negated ones
    matched = {}
    for priority, keywords in config["severity_keywords"].items():
        hits = [k for k in keywords if found(text, k)]
        if hits:
            matched[priority] = hits

    # 3. Urgency cues ("not urgent" is NOT urgency)
    words = message.split()
    caps_words = [w for w in words if w.isupper() and len(w) > 2]
    caps_ratio = len(caps_words) / max(len(words), 1)
    urgency_hits = [w for w in URGENCY_WORDS if found(text, w)]
    shouting = caps_ratio > 0.3 or message.count("!") >= 3

    return {
        "sentiment": round(sentiment, 3),
        "sentiment_label": label,
        "matched_keywords": matched,
        "urgency_hits": urgency_hits,
        "shouting": shouting,
        "word_count": len(re.findall(r"\w+", message)),
    }