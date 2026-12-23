"""Google News RSS parser for headline discovery (free public feed)."""

from __future__ import annotations

import hashlib
import html
import re
import xml.etree.ElementTree as ET
from typing import Any

NEWS_SEARCH_URL = "https://news.google.com/rss/search"
_TAG = re.compile(r"<[^>]+>")


def _clean(text: str | None) -> str:
    if not text:
        return ""
    return html.unescape(_TAG.sub(" ", text)).strip()


def parse_rss(xml_text: str, limit: int = 12) -> list[dict[str, Any]]:
    """Parse RSS items into simple news rows. Malformed XML raises ValueError."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError("News feed is not valid XML") from exc
    out: list[dict[str, Any]] = []
    for item in root.iter("item"):
        title = _clean(item.findtext("title"))
        link = (item.findtext("link") or "").strip()
        if not title or not link:
            continue
        publisher = _clean(item.findtext("source"))
        if not publisher and " - " in title:
            publisher = title.rsplit(" - ", 1)[-1].strip()
        published = (item.findtext("pubDate") or "").strip()
        external_id = hashlib.sha256(link.encode("utf-8")).hexdigest()[:24]
        out.append(
            {
                "external_id": external_id,
                "title": title,
                "link": link,
                "publisher": publisher or None,
                "published_at": published or None,
                "summary": _clean(item.findtext("description"))[:400] or None,
            }
        )
        if len(out) >= limit:
            break
    return out


def news_params(query: str) -> dict[str, str]:
    return {"q": query, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"}
