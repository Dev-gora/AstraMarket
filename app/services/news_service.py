"""News and headline sentiment: Google News RSS fetch, keyword scoring, local storage."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ..adapters.data import news as news_adapter
from ..adapters.data.http_client import GuardedHttpClient
from ..core import sentiment as sentiment_core
from ..core.models import iso, utcnow


def _news_id(instrument_id: str, external_id: str) -> str:
    return "news_" + hashlib.sha256(f"{instrument_id}:{external_id}".encode("utf-8")).hexdigest()[:20]


def refresh_news(db: Any, instrument: Any, *, limit: int = 10, client: GuardedHttpClient | None = None) -> dict[str, Any]:
    """Fetch recent headlines for one instrument and store new items. Returns stored count and sentiment."""
    query = f"{instrument.name} {instrument.symbol.split('_')[0]}"
    if instrument.market == "CRYPTO":
        query = f"{instrument.name} crypto price"
    elif instrument.metadata.get("asset_class") == "INDEX":
        query = "Nifty 50 stock market"
    else:
        query = f"{instrument.name} share price"
    own = client is None
    client = client or GuardedHttpClient(timeout=20.0, max_retries=1)
    inserted = 0
    fetched = 0
    try:
        resp = client.get(news_adapter.NEWS_SEARCH_URL, params=news_adapter.news_params(query))
        items = news_adapter.parse_rss(resp.text, limit=limit)
        fetched = len(items)
        now = iso(utcnow())
        with db.transaction() as conn:
            for it in items:
                title = it["title"]
                score = sentiment_core.score_text(title + " " + (it.get("summary") or ""))
                label = sentiment_core.sentiment_label(score, 1)
                cur = conn.execute(
                    "INSERT OR IGNORE INTO news_items (id, instrument_id, external_id, title, publisher, link, published_at, summary, sentiment_score, sentiment_label, fetched_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        _news_id(instrument.id, it["external_id"]),
                        instrument.id,
                        it["external_id"],
                        title,
                        it.get("publisher"),
                        it.get("link"),
                        it.get("published_at"),
                        it.get("summary"),
                        score,
                        label,
                        now,
                    ),
                )
                inserted += cur.rowcount
        db.execute(
            "INSERT OR IGNORE INTO source_health (source) VALUES ('GOOGLE_NEWS')"
        )
        db.execute(
            "UPDATE source_health SET status='OK', last_success_at=?, last_error=NULL, failure_count=0 WHERE source='GOOGLE_NEWS'",
            (now,),
        )
    except Exception as exc:
        db.execute("INSERT OR IGNORE INTO source_health (source) VALUES ('GOOGLE_NEWS')")
        db.execute(
            "UPDATE source_health SET status='DEGRADED', last_error_at=?, last_error=?, failure_count=failure_count+1 WHERE source='GOOGLE_NEWS'",
            (iso(utcnow()), str(exc)[:300]),
        )
        return {"instrument_id": instrument.id, "fetched": fetched, "inserted": inserted, "error": str(exc), "sentiment": get_news(db, instrument.id, limit=limit)["sentiment"]}
    finally:
        if own:
            client.close()
    return {"instrument_id": instrument.id, "fetched": fetched, "inserted": inserted, "sentiment": get_news(db, instrument.id, limit=limit)["sentiment"]}


def get_news(db: Any, instrument_id: str, *, limit: int = 12) -> dict[str, Any]:
    rows = db.query(
        "SELECT id, instrument_id, title, publisher, link, published_at, summary, sentiment_score, sentiment_label, fetched_at FROM news_items WHERE instrument_id=? ORDER BY rowid DESC LIMIT ?",
        (instrument_id, limit),
    )
    agg = sentiment_core.aggregate(rows)
    return {"items": rows, "sentiment": agg, "note": "Headlines come from Google News RSS. Tone is a keyword score, not a prediction."}


def latest_news(db: Any, limit: int = 20) -> list[dict[str, Any]]:
    rows = db.query(
        "SELECT n.*, i.symbol, i.name AS instrument_name FROM news_items n LEFT JOIN instruments i ON i.id=n.instrument_id ORDER BY n.rowid DESC LIMIT ?",
        (limit,),
    )
    return rows


def store_news_note() -> dict[str, str]:
    return json.loads(json.dumps({"source": "GOOGLE_NEWS_RSS", "method": "keyword sentiment v1"}))
