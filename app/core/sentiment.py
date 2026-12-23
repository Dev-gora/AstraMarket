"""Simple, transparent news sentiment scoring (pure, lexicon based).

This is a keyword method, not a trained NLP model. It is shown to the user only
as a rough headline tone with the method named.
Version: sentiment-1.0.0
"""

from __future__ import annotations

import re
from typing import Any, Sequence

SENTIMENT_VERSION = "sentiment-1.0.0"

POSITIVE = {
    "beat", "beats", "beaten", "profit", "profits", "growth", "grow", "grew", "surge", "surges", "jump", "jumps",
    "rise", "rises", "rally", "rallies", "gain", "gains", "upgrade", "upgraded", "buy", "outperform", "strong",
    "record", "high", "dividend", "bonus", "win", "wins", "won", "expansion", "expands", "improve", "improves",
    "positive", "boost", "boosts", "bullish", "soar", "soars", "breakout", "approval", "approved", "deal",
}
NEGATIVE = {
    "miss", "misses", "missed", "loss", "losses", "fall", "falls", "fell", "drop", "drops", "dropped", "plunge",
    "plunges", "slump", "slumps", "decline", "declines", "downgrade", "downgraded", "sell", "weak", "weakness",
    "concern", "concerns", "probe", "investigation", "fraud", "lawsuit", "penalty", "fine", "cut", "cuts",
    "layoff", "layoffs", "negative", "bearish", "crash", "crashes", "warn", "warning", "pressure", "default",
    "recall", "ban", "banned", "slip", "slips", "tumble", "tumbles",
}
_NEGATORS = {"not", "no", "never", "without", "isn't", "wasn't", "don't", "doesn't"}


def score_text(text: str) -> float:
    """Return a tone score in [-1, 1] from the balance of positive and negative words."""
    words = re.findall(r"[a-z']+", (text or "").lower())
    if not words:
        return 0.0
    pos = neg = 0
    for i, w in enumerate(words):
        polarity = 1 if w in POSITIVE else (-1 if w in NEGATIVE else 0)
        if polarity == 0:
            continue
        if i > 0 and words[i - 1] in _NEGATORS:
            polarity = -polarity
        if polarity > 0:
            pos += 1
        else:
            neg += 1
    total = pos + neg
    if total == 0:
        return 0.0
    return round((pos - neg) / total, 4)


def sentiment_label(score: float | None, count: int = 1) -> str:
    if score is None or count == 0:
        return "NO_NEWS"
    if score >= 0.2:
        return "POSITIVE"
    if score <= -0.2:
        return "NEGATIVE"
    return "NEUTRAL"


def aggregate(items: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate stored news items into one sentiment view for an asset."""
    scored = [i for i in items if i.get("sentiment_score") is not None]
    if not scored:
        return {
            "version": SENTIMENT_VERSION,
            "count": 0,
            "score": 0.0,
            "label": "NO_NEWS",
            "positive": 0,
            "negative": 0,
            "neutral": 0,
            "note": "No recent news was found. Sentiment is not used.",
        }
    avg = sum(float(i["sentiment_score"]) for i in scored) / len(scored)
    label = sentiment_label(avg, len(scored))
    return {
        "version": SENTIMENT_VERSION,
        "count": len(scored),
        "score": round(avg, 4),
        "label": label,
        "positive": sum(1 for i in scored if (i.get("sentiment_label") or sentiment_label(float(i["sentiment_score"]))) == "POSITIVE"),
        "negative": sum(1 for i in scored if (i.get("sentiment_label") or sentiment_label(float(i["sentiment_score"]))) == "NEGATIVE"),
        "neutral": sum(1 for i in scored if (i.get("sentiment_label") or sentiment_label(float(i["sentiment_score"]))) == "NEUTRAL"),
        "note": "Tone comes from a simple keyword count on recent headlines. It is rough and not a forecast.",
    }
