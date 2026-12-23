"""Market data views: quotes, movers, sectors, regime, screener, comparison, asset overview, dashboard."""

from __future__ import annotations

import json
from typing import Any

from ..core import indicators as ind
from . import ai_service, fundamentals_service, model_service, news_service, picks_service, profile_service, replay_service, scan_service

_METRIC_CACHE: dict[tuple[str, str, str], dict[str, Any]] = {}

RANGES = {"1m": 21, "3m": 63, "6m": 126, "1y": 252, "3y": 756, "5y": 1260, "max": 100000}


def _rows_to_instruments(db: Any) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in db.query("SELECT * FROM instruments ORDER BY symbol"):
        meta = json.loads(r.get("metadata_json") or "{}")
        r["meta"] = meta
        ac = meta.get("asset_class") or ("CRYPTO" if r["market"] == "CRYPTO" else "STOCK")
        r["asset_class"] = ac
        r["demo"] = bool(meta.get("demo"))
        r["sector"] = r.get("sector") or ("Crypto" if r["market"] == "CRYPTO" else "Other")
        out[r["id"]] = r
    return out


def _light_metrics(candles: list[Any]) -> dict[str, Any]:
    if len(candles) < 2:
        return {"price": None}
    closes = [float(c.close) for c in candles]
    last, prev = closes[-1], closes[-2]
    out: dict[str, Any] = {
        "price": round(last, 4),
        "prev_close": round(prev, 4),
        "change": round(last - prev, 4),
        "change_pct": round((last / prev - 1.0) * 100.0, 2) if prev else None,
        "as_of": candles[-1].open_time.strftime("%Y-%m-%d"),
        "volume": float(candles[-1].volume),
        "avg_volume_20": round(sum(float(c.volume) for c in candles[-20:]) / min(20, len(candles)), 2),
    }
    s20 = ind.sma_series(closes, 20)[-1] if len(closes) >= 20 else None
    s50 = ind.sma_series(closes, 50)[-1] if len(closes) >= 50 else None
    s200 = ind.sma_series(closes, 200)[-1] if len(closes) >= 200 else None
    rsi = ind.rsi_series(closes, 14)[-1] if len(closes) >= 15 else None
    volz = ind.volume_zscore_series(candles, 20)[-1] if len(candles) >= 20 else None
    out.update(
        {
            "sma20": round(s20, 4) if s20 else None,
            "sma50": round(s50, 4) if s50 else None,
            "sma200": round(s200, 4) if s200 else None,
            "rsi14": round(rsi, 2) if rsi is not None else None,
            "volume_z": round(volz, 2) if volz is not None else None,
            "trend": "UP" if (s20 and s50 and last > s20 and s20 > s50) else ("DOWN" if (s20 and s50 and last < s20 and s20 < s50) else "SIDEWAYS"),
        }
    )
    for key, bars in (("1w", 5), ("1m", 21), ("3m", 63), ("6m", 126), ("1y", 252), ("3y", 756), ("5y", 1260)):
        out[f"return_{key}_pct"] = round((last / closes[-1 - bars] - 1.0) * 100.0, 2) if len(closes) > bars and closes[-1 - bars] > 0 else None
    return out


def _instrument_metrics(db: Any, inst_row: dict[str, Any]) -> dict[str, Any]:
    last = db.query_one("SELECT MAX(open_time) AS t FROM candles WHERE instrument_id=? AND timeframe='1d'", (inst_row["id"],))
    # Include the database path so metrics from another database file are never served.
    key = (str(getattr(db, "path", "")), inst_row["id"], str(last["t"]) if last and last["t"] else "")
    cached = _METRIC_CACHE.get(key)
    if cached is not None:
        return cached
    candles = scan_service.load_candles(db, inst_row["id"])
    m = _light_metrics(candles)
    _METRIC_CACHE[key] = m
    return m


def _latest_labels(db: Any) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for r in scan_service.latest_recommendations(db, limit=500):
        out[r["instrument_id"]] = {"label": r["label"], "score": r.get("score"), "confidence": r.get("confidence"), "rule_id": r.get("rule_id")}
    return out


def enrich_instruments(db: Any, *, include_demo: bool = False) -> list[dict[str, Any]]:
    labels = _latest_labels(db)
    out: list[dict[str, Any]] = []
    for iid, row in _rows_to_instruments(db).items():
        if row["demo"] and not include_demo:
            continue
        m = _instrument_metrics(db, row)
        item = {
            "id": iid,
            "symbol": row["symbol"],
            "name": row["name"],
            "market": row["market"],
            "exchange": row["exchange"],
            "currency": row["currency"],
            "sector": row["sector"],
            "asset_class": row["asset_class"],
            "status": row["status"],
            "demo": row["demo"],
            "price": m.get("price"),
            "change": m.get("change"),
            "change_pct": m.get("change_pct"),
            "as_of": m.get("as_of"),
            "return_1w_pct": m.get("return_1w_pct"),
            "return_1m_pct": m.get("return_1m_pct"),
            "return_3m_pct": m.get("return_3m_pct"),
            "return_1y_pct": m.get("return_1y_pct"),
            "rsi14": m.get("rsi14"),
            "trend": m.get("trend"),
            "volume": m.get("volume"),
            "avg_volume_20": m.get("avg_volume_20"),
            "volume_z": m.get("volume_z"),
        }
        if iid in labels:
            item.update(labels[iid])
        else:
            item["label"] = None
        out.append(item)
    return out


def movers(db: Any, limit: int = 5) -> dict[str, Any]:
    rows = [r for r in enrich_instruments(db) if r.get("price") is not None and not r["demo"]]
    with_change = [r for r in rows if r.get("change_pct") is not None]
    gainers = sorted(with_change, key=lambda r: -r["change_pct"])[:limit]
    losers = sorted(with_change, key=lambda r: r["change_pct"])[:limit]
    by_value = sorted([r for r in rows if r.get("volume")], key=lambda r: -(r["volume"] * r["price"]))[:limit]
    unusual = sorted([r for r in rows if r.get("volume_z") is not None and r["volume_z"] >= 2.0], key=lambda r: -r["volume_z"])[:limit]
    return {
        "top_gainers": gainers,
        "top_losers": losers,
        "volume_leaders": by_value,
        "unusual_volume": unusual,
        "note": "Moves use the latest stored daily close against the close one session earlier.",
    }


def sector_performance(db: Any) -> list[dict[str, Any]]:
    rows = [r for r in enrich_instruments(db) if r["market"] == "IN_STOCK" and r["asset_class"] == "STOCK"]
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(r["sector"] or "Other", []).append(r)
    out = []
    for sector, items in groups.items():
        def avg(key: str) -> float | None:
            vals = [i[key] for i in items if i.get(key) is not None]
            return round(sum(vals) / len(vals), 2) if vals else None

        out.append(
            {
                "sector": sector,
                "count": len(items),
                "change_1d_pct": avg("change_pct"),
                "return_1w_pct": avg("return_1w_pct"),
                "return_1m_pct": avg("return_1m_pct"),
                "return_3m_pct": avg("return_3m_pct"),
                "return_1y_pct": avg("return_1y_pct"),
                "advancing": sum(1 for i in items if (i.get("change_pct") or 0) > 0),
                "declining": sum(1 for i in items if (i.get("change_pct") or 0) < 0),
                "symbols": [i["symbol"] for i in sorted(items, key=lambda x: -(x.get("change_pct") or 0))[:5]],
            }
        )
    out.sort(key=lambda s: -(s["change_1d_pct"] if s["change_1d_pct"] is not None else -999))
    return out


def market_regime(db: Any) -> dict[str, Any]:
    index_row = None
    for row in _rows_to_instruments(db).values():
        if row["market"] == "IN_INDEX" and not row["demo"]:
            index_row = row
            break
    if not index_row:
        return {"regime": "UNKNOWN", "note": "The NIFTY 50 index data is not loaded."}
    candles = scan_service.load_candles(db, index_row["id"])
    m = _light_metrics(candles)
    if m.get("price") is None or m.get("sma50") is None:
        return {"regime": "UNKNOWN", "note": "Not enough index history to judge the market regime."}
    price, s20, s50, s200 = m["price"], m.get("sma20"), m["sma50"], m.get("sma200")
    closes = [float(c.close) for c in candles]
    rets = [closes[i] / closes[i - 1] - 1.0 for i in range(max(1, len(closes) - 20), len(closes))]
    vol = (sum((r - sum(rets) / len(rets)) ** 2 for r in rets) / len(rets)) ** 0.5 if rets else 0.0
    if s200 and price > s200 and s20 and s50 and s20 > s50:
        regime = "UPTREND"
        text = "The index is above its 200-session average and the short average is above the medium average."
    elif s200 and price < s200 and s20 and s50 and s20 < s50:
        regime = "DOWNTREND"
        text = "The index is below its 200-session average and the short average is below the medium average."
    elif vol > 0.015:
        regime = "VOLATILE"
        text = "The index is choppy with wide daily moves. Breakouts fail more often in this state."
    else:
        regime = "SIDEWAYS"
        text = "The index has no clear direction. Range moves are common."
    return {
        "regime": regime,
        "text": text,
        "index": {"symbol": index_row["symbol"], "name": index_row["name"], **{k: m.get(k) for k in ("price", "change", "change_pct", "as_of", "sma20", "sma50", "sma200", "rsi14", "trend", "return_1w_pct", "return_1m_pct", "return_1y_pct")}},
        "volatility_20d": round(vol, 4),
    }


def candles_slice(db: Any, instrument_id: str, range_key: str = "1y") -> list[dict[str, Any]]:
    bars = RANGES.get((range_key or "1y").lower(), RANGES["1y"])
    candles = scan_service.load_candles(db, instrument_id)
    if bars < len(candles):
        candles = candles[-bars:]
    return [
        {
            "t": c.open_time.strftime("%Y-%m-%d"),
            "o": float(c.open),
            "h": float(c.high),
            "l": float(c.low),
            "c": float(c.close),
            "v": float(c.volume),
        }
        for c in candles
    ]


def _volatility(candles: list[Any], bars: int = 252) -> float | None:
    closes = [float(c.close) for c in candles[-bars:]]
    if len(closes) < 20:
        return None
    rets = [closes[i] / closes[i - 1] - 1.0 for i in range(1, len(closes)) if closes[i - 1] > 0]
    if not rets:
        return None
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / len(rets)
    return round((var ** 0.5) * (252 ** 0.5) * 100.0, 2)


def _max_drawdown(candles: list[Any], bars: int = 252) -> float | None:
    closes = [float(c.close) for c in candles[-bars:]]
    if not closes:
        return None
    peak = closes[0]
    dd = 0.0
    for c in closes:
        peak = max(peak, c)
        if peak > 0:
            dd = max(dd, (peak - c) / peak * 100.0)
    return round(dd, 2)


def screen(db: Any, filters: dict[str, Any] | None = None) -> dict[str, Any]:
    f = filters or {}
    rows = enrich_instruments(db)

    def num(key: str) -> float | None:
        val = f.get(key)
        if val in (None, ""):
            return None
        try:
            return float(val)
        except (TypeError, ValueError):
            return None

    def keep(r: dict[str, Any]) -> bool:
        if f.get("market") and r["market"] != str(f["market"]).upper():
            return False
        if f.get("asset_class") and r["asset_class"] != str(f["asset_class"]).upper():
            return False
        if f.get("sector") and (r["sector"] or "").lower() != str(f["sector"]).lower():
            return False
        if f.get("label") and (r.get("label") or "") != str(f["label"]).upper():
            return False
        if f.get("trend") and r.get("trend") != str(f["trend"]).upper():
            return False
        change = r.get("change_pct")
        if num("min_change") is not None and (change is None or change < num("min_change")):
            return False
        if num("max_change") is not None and (change is None or change > num("max_change")):
            return False
        rsi = r.get("rsi14")
        if num("rsi_min") is not None and (rsi is None or rsi < num("rsi_min")):
            return False
        if num("rsi_max") is not None and (rsi is None or rsi > num("rsi_max")):
            return False
        if num("min_price") is not None and (r.get("price") is None or r["price"] < num("min_price")):
            return False
        if num("max_price") is not None and (r.get("price") is None or r["price"] > num("max_price")):
            return False
        vz = r.get("volume_z")
        if num("min_volume_z") is not None and (vz is None or vz < num("min_volume_z")):
            return False
        if f.get("q"):
            q = str(f["q"]).lower()
            if q not in (r["symbol"] + " " + r["name"] + " " + (r["sector"] or "")).lower():
                return False
        return True

    result = [r for r in rows if keep(r)]
    sort_by = str(f.get("sort_by") or "change_pct")
    allowed_sort = {"change_pct", "price", "rsi14", "volume", "volume_z", "return_1w_pct", "return_1m_pct", "return_3m_pct", "return_1y_pct", "score", "symbol", "volume_value"}
    if sort_by not in allowed_sort:
        sort_by = "change_pct"
    reverse = str(f.get("sort_dir") or "desc").lower() != "asc"
    if sort_by == "symbol":
        result.sort(key=lambda r: r["symbol"], reverse=reverse)
    elif sort_by == "score":
        result.sort(key=lambda r: (r.get("score") if r.get("score") is not None else -1e9), reverse=reverse)
    elif sort_by == "volume_value":
        result.sort(key=lambda r: ((r.get("volume") or 0) * (r.get("price") or 0)), reverse=reverse)
    else:
        result.sort(key=lambda r: (r.get(sort_by) if r.get(sort_by) is not None else (-1e18 if reverse else 1e18)), reverse=reverse)
    limit = int(f.get("limit") or 100)
    sectors = sorted({r["sector"] for r in rows if r.get("sector")})
    labels = sorted({r["label"] for r in rows if r.get("label")})
    return {
        "rows": result[: max(1, min(limit, 500))],
        "total": len(result),
        "universe": len(rows),
        "filters": {"sectors": sectors, "labels": labels},
        "presets": [
            {"id": "momentum", "name": "Strong momentum", "filters": {"trend": "UP", "min_change": 1, "sort_by": "change_pct"}},
            {"id": "oversold", "name": "Oversold (RSI under 35)", "filters": {"rsi_max": 35, "sort_by": "rsi14", "sort_dir": "asc"}},
            {"id": "volume", "name": "Unusual volume", "filters": {"min_volume_z": 1.5, "sort_by": "volume_z"}},
            {"id": "ai_buy", "name": "AI BUY ideas", "filters": {"label": "BUY", "sort_by": "score"}},
            {"id": "ai_watch", "name": "AI watchlist", "filters": {"label": "WATCHLIST", "sort_by": "score"}},
        ],
    }


def _correlation(a: list[float], b: list[float]) -> float | None:
    n = min(len(a), len(b))
    if n < 20:
        return None
    x, y = a[-n:], b[-n:]
    mx, my = sum(x) / n, sum(y) / n
    cov = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y))
    vx = sum((xi - mx) ** 2 for xi in x) ** 0.5
    vy = sum((yi - my) ** 2 for yi in y) ** 0.5
    if vx == 0 or vy == 0:
        return None
    return round(cov / (vx * vy), 3)


def compare(db: Any, instrument_ids: list[str], settings: dict[str, Any] | None = None) -> dict[str, Any]:
    rows_map = _rows_to_instruments(db)
    out = []
    returns: dict[str, dict[str, float]] = {}
    for iid in instrument_ids[:6]:
        row = rows_map.get(iid)
        if not row:
            continue
        candles = scan_service.load_candles(db, iid)
        m = _instrument_metrics(db, row)
        summary = ind.latest_summary(candles) if candles else {}
        daily: dict[str, float] = {}
        closes = [float(c.close) for c in candles]
        for i in range(max(1, len(candles) - 252), len(candles)):
            if closes[i - 1] > 0:
                daily[candles[i].open_time.strftime("%Y-%m-%d")] = closes[i] / closes[i - 1] - 1.0
        returns[iid] = daily
        out.append(
            {
                "id": iid,
                "symbol": row["symbol"],
                "name": row["name"],
                "sector": row["sector"],
                "asset_class": row["asset_class"],
                "price": m.get("price"),
                "change_pct": m.get("change_pct"),
                "return_1w_pct": m.get("return_1w_pct"),
                "return_1m_pct": m.get("return_1m_pct"),
                "return_3m_pct": m.get("return_3m_pct"),
                "return_1y_pct": m.get("return_1y_pct"),
                "rsi14": m.get("rsi14"),
                "trend": m.get("trend"),
                "return_6m_pct": m.get("return_6m_pct"),
                "return_3y_pct": m.get("return_3y_pct"),
                "adx14": _round(summary.get("adx14")),
                "volatility_1y_pct": _volatility(candles),
                "max_drawdown_1y_pct": _max_drawdown(candles),
            }
        )
        # Fundamentals, risk and AI side for the comparison table. Missing data stays None.
        item = out[-1]
        if row["asset_class"] == "STOCK":
            fsum = fundamentals_service.summary(db, iid, price=m.get("price"), as_of_day=m.get("as_of"))
            ratios = fsum.get("ratios") or {}
            item["fundamentals"] = {"available": fsum.get("available"), "ratios": ratios, "flags": fsum.get("flags") or {}, "missing": fsum.get("missing") or []}
        else:
            ratios = {}
            item["fundamentals"] = {"available": False, "ratios": {}, "flags": {}, "missing": ["Company financial statements do not apply to this asset class."]}
        item.update(
            {
                "market_cap": ratios.get("market_cap"),
                "pe": ratios.get("pe"),
                "pb": ratios.get("pb"),
                "roe_pct": ratios.get("roe_pct"),
                "debt_to_equity": ratios.get("debt_to_equity"),
                "eps": ratios.get("eps"),
                "dividend_yield_pct": ratios.get("dividend_yield_pct"),
                "net_income_growth_yoy_pct": ratios.get("net_income_growth_yoy_pct"),
                "operating_income_growth_yoy_pct": ratios.get("operating_income_growth_yoy_pct"),
                "net_income_cagr_3y_pct": ratios.get("net_income_cagr_3y_pct"),
                "current_ratio": ratios.get("current_ratio"),
                "technical_detail": {
                    "rsi14": _round(summary.get("rsi14")),
                    "macd_hist": _round(summary.get("macd_hist")),
                    "adx14": _round(summary.get("adx14")),
                    "sma20": _round(summary.get("sma20")),
                    "sma50": _round(summary.get("sma50")),
                    "sma200": _round(summary.get("sma200")),
                    "range_pos_52w": _round(summary.get("range_pos_52w")),
                    "atr14": _round(summary.get("atr14")),
                },
            }
        )
        try:
            ins = ai_service.asset_insight(db, scan_service.row_to_instrument(row), settings or _default_settings())
            forecasts = (ins.get("ai") or {}).get("forecasts") or []
            item["ai_view"] = {"label": ins.get("label"), "rule_id": ins.get("rule_id"), "score": ins.get("score"), "confidence": ins.get("confidence"), "coverage": ins.get("coverage"), "reasons": ins.get("reasons"), "explanation_text": ins.get("explanation_text"), "stop": ins.get("stop"), "target_1": ins.get("target_1"), "target_2": ins.get("target_2"), "rr_primary": ins.get("rr_primary"), "invalidation": ins.get("invalidation")}
            item["ai_forecasts"] = [{"horizon_label": f.get("horizon_label"), "direction_bias": f.get("direction_bias"), "expected_return_pct": f.get("expected_return_pct"), "up_probability": f.get("up_probability"), "calibrated": f.get("calibrated"), "model_version": f.get("model_version"), "promoted": f.get("promoted")} for f in forecasts[:3]]
        except Exception:
            item["ai_view"] = None
            item["ai_forecasts"] = []
    ids = list(returns.keys())
    correlations = []
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = returns[ids[i]], returns[ids[j]]
            common = sorted(set(a) & set(b))
            corr = _correlation([a[d] for d in common], [b[d] for d in common]) if len(common) >= 20 else None
            correlations.append({"a": rows_map[ids[i]]["symbol"], "b": rows_map[ids[j]]["symbol"], "correlation_1y": corr, "common_days": len(common)})
    return {"assets": out, "correlations": correlations, "note": "Correlation near 1 means the assets moved together over the last year. Fundamentals come from stored reported statements; missing values are shown as empty."}


def _default_settings() -> dict[str, Any]:
    try:
        from ..config import load_settings

        return load_settings()
    except Exception:
        return {}


def _suitability(profile: dict[str, Any], inst: dict[str, Any], held: bool) -> dict[str, Any]:
    notes: list[str] = []
    fits = True
    ac = inst["asset_class"]
    tol = profile.get("risk_tolerance", "MEDIUM")
    if ac == "CRYPTO" and tol == "LOW":
        fits = False
        notes.append("Your profile says low risk tolerance. Crypto can swing widely, so it may not suit you.")
    elif ac == "CRYPTO":
        notes.append("Crypto is high risk. Keep the share small in a mixed portfolio.")
    if ac == "ETF" and tol == "LOW":
        notes.append("ETFs spread money across many holdings, which can fit a careful profile.")
    if ac == "INDEX":
        notes.append("An index is a benchmark, not a directly traded product here.")
    if held:
        notes.append("You already hold this asset. The portfolio section gives the holding action (hold, reduce or exit).")
    else:
        notes.append("This view is about a new purchase. It does not know your other holdings unless you add them in Portfolio.")
    if tol == "LOW":
        notes.append("With low risk tolerance, keep position sizes small and use the stop plan.")
    return {"fits_profile": fits, "risk_tolerance": tol, "notes": notes}


def asset_overview(db: Any, instrument_id: str, settings: dict[str, Any], *, range_key: str = "1y") -> dict[str, Any] | None:
    rows_map = _rows_to_instruments(db)
    inst_row = rows_map.get(instrument_id)
    if not inst_row:
        return None
    inst = scan_service.row_to_instrument(inst_row)
    candles = scan_service.load_candles(db, instrument_id)
    profile = profile_service.get_profile(db)
    held_ids = {r["instrument_id"] for r in profile_service._holding_rows(db) if r["instrument_id"]}
    paper_ids = {r["instrument_id"] for r in db.query("SELECT DISTINCT instrument_id FROM paper_positions WHERE CAST(quantity AS REAL) > 0")}
    held = instrument_id in held_ids or instrument_id in paper_ids
    base = {
        "instrument": {
            "id": inst.id,
            "symbol": inst.symbol,
            "name": inst.name,
            "market": inst.market,
            "exchange": inst.exchange,
            "currency": inst.currency,
            "sector": inst_row["sector"],
            "asset_class": inst_row["asset_class"],
            "status": inst.status,
            "ticker": (inst.metadata or {}).get("yahoo_symbol"),
            "isin": (inst.metadata or {}).get("isin"),
            "demo": bool(inst.metadata.get("demo")),
        },
        "watchlists": profile_service.watchlist_for_instrument(db, instrument_id),
        "held": held,
        "paper_only": True,
    }
    if len(candles) < 2:
        return {**base, "data_available": False, "note": "No price history is stored for this instrument yet. Run a data update."}
    m = _instrument_metrics(db, inst_row)
    summary = ind.latest_summary(candles)
    last_bar = candles[-1]
    prev_bar = candles[-2]
    tech = {
        "rsi14": _round(summary.get("rsi14")),
        "macd": _round(summary.get("macd")),
        "macd_signal": _round(summary.get("macd_signal")),
        "macd_hist": _round(summary.get("macd_hist")),
        "sma20": _round(summary.get("sma20")),
        "sma50": _round(summary.get("sma50")),
        "sma200": _round(summary.get("sma200")),
        "ema20": _round(summary.get("ema20")),
        "adx14": _round(summary.get("adx14")),
        "plus_di": _round(summary.get("plus_di")),
        "minus_di": _round(summary.get("minus_di")),
        "atr14": _round(summary.get("atr14")),
        "bb_upper": _round(summary.get("bb_upper")),
        "bb_mid": _round(summary.get("bb_mid")),
        "bb_lower": _round(summary.get("bb_lower")),
        "stoch_k": _round(summary.get("stoch_k")),
        "stoch_d": _round(summary.get("stoch_d")),
        "vwap": _round(summary.get("vwap")),
        "high_52w": _round(summary.get("high_52w")),
        "low_52w": _round(summary.get("low_52w")),
        "range_pos_52w": _round(summary.get("range_pos_52w")),
        "volume_z": _round(summary.get("volume_z")),
        "obv": _round(summary.get("obv")),
    }
    record = ai_service.analyse_instrument(db, inst, settings, held=held)
    ai_ctx = record.get("ai") or {}
    forecasts = ai_ctx.get("forecasts") or []
    scenarios = None
    if record.get("stop") is not None and record.get("target_2") is not None:
        scenarios = {
            "bullish": {"text": f"Price holds above entry and moves toward {record.get('target_2')}.", "level": record.get("target_2")},
            "neutral": {"text": f"Price moves sideways between {record.get('stop')} and {record.get('target_1')}.", "level": record.get("target_1")},
            "bearish": {"text": f"Price falls to the stop at {record.get('stop')}. A close below it cancels the idea.", "level": record.get("stop")},
            "note": "Scenarios are levels from the risk plan, not price targets promised by a model.",
        }
    analysis = {
        "label": record.get("label"),
        "rule_id": record.get("rule_id"),
        "reasons": record.get("reasons"),
        "score": record.get("score"),
        "confidence": record.get("confidence"),
        "confidence_parts": record.get("confidence_parts"),
        "coverage": record.get("coverage"),
        "module_scores": record.get("module_scores"),
        "weights_used": record.get("weights_used"),
        "missing_groups": record.get("missing_groups"),
        "entry": record.get("entry"),
        "entry_zone_low": record.get("entry_zone_low"),
        "entry_zone_high": record.get("entry_zone_high"),
        "stop": record.get("stop"),
        "target_1": record.get("target_1"),
        "target_2": record.get("target_2"),
        "rr_primary": record.get("rr_primary"),
        "units": record.get("units"),
        "max_loss": record.get("max_loss"),
        "break_even_pct": record.get("break_even_pct"),
        "atr": record.get("atr"),
        "setup": record.get("setup"),
        "invalidation": record.get("invalidation"),
        "explanation_text": (record.get("explanation") or {}).get("text"),
        "evidence": record.get("evidence"),
        "data_status": record.get("data_status"),
        "ai": ai_ctx,
    }
    sector_rows = {s["sector"]: s for s in sector_performance(db)}
    similar = []
    for r in enrich_instruments(db):
        if r["id"] == instrument_id:
            continue
        same = (r["asset_class"] == inst_row["asset_class"] and r["sector"] == inst_row["sector"]) if inst_row["asset_class"] != "CRYPTO" else r["market"] == "CRYPTO"
        if same:
            similar.append(r)
    similar.sort(key=lambda r: -(r.get("change_pct") or 0))
    # Fundamentals summary (reported statements from the stored cache) or an honest not-loaded note.
    if inst_row["asset_class"] == "STOCK":
        fundamentals = fundamentals_service.summary(db, instrument_id, price=m.get("price"), as_of_day=m.get("as_of"))
    else:
        fundamentals = {
            "available": False,
            "status": "NOT_APPLICABLE",
            "source": "none",
            "note": "Company financial statements and valuation ratios do not apply to this asset class.",
            "ratios": {},
            "annual": [],
            "quarterly": [],
            "missing": [],
            "shareholding": {"available": False, "note": "Shareholding pattern data is not available from the connected free sources."},
        }
    peers = []
    for r in similar[:6]:
        peer: dict[str, Any] = {k: r.get(k) for k in ("id", "symbol", "name", "sector", "asset_class", "price", "change_pct", "return_1m_pct", "return_1y_pct", "rsi14", "trend", "label")}
        if inst_row["asset_class"] == "STOCK":
            pf = fundamentals_service.summary(db, r["id"], price=r.get("price"), as_of_day=r.get("as_of"))
            pr = pf.get("ratios") or {}
            peer.update({"pe": pr.get("pe"), "pb": pr.get("pb"), "roe_pct": pr.get("roe_pct"), "market_cap": pr.get("market_cap"), "dividend_yield_pct": pr.get("dividend_yield_pct"), "net_income_growth_yoy_pct": pr.get("net_income_growth_yoy_pct")})
        peers.append(peer)
    actions = db.query("SELECT action_type, ex_date, value, source FROM corporate_actions WHERE instrument_id=? ORDER BY ex_date DESC LIMIT 20", (instrument_id,))
    return {
        **base,
        "data_available": True,
        "quote": {
            "price": m.get("price"),
            "prev_close": m.get("prev_close"),
            "change": m.get("change"),
            "change_pct": m.get("change_pct"),
            "as_of": m.get("as_of"),
            "open": float(last_bar.open),
            "high": float(last_bar.high),
            "low": float(last_bar.low),
            "close": float(last_bar.close),
            "volume": float(last_bar.volume),
            "prev_close_bar": float(prev_bar.close),
            "currency": inst.currency,
        },
        "performance": {
            "1w_pct": m.get("return_1w_pct"),
            "1m_pct": m.get("return_1m_pct"),
            "3m_pct": m.get("return_3m_pct"),
            "6m_pct": m.get("return_6m_pct"),
            "1y_pct": m.get("return_1y_pct"),
            "3y_pct": m.get("return_3y_pct"),
            "5y_pct": m.get("return_5y_pct"),
            "volatility_1y_pct": _volatility(candles),
            "max_drawdown_1y_pct": _max_drawdown(candles),
        },
        "volume_analysis": {
            "latest_volume": float(last_bar.volume),
            "avg_volume_20": m.get("avg_volume_20"),
            "volume_z": m.get("volume_z"),
            "volume_trend": "HIGH" if (m.get("volume_z") or 0) >= 1.5 else ("LOW" if (m.get("volume_z") or 0) <= -1.5 else "NORMAL"),
        },
        "technical": tech,
        "chart": {"range": range_key, "timeframes_available": ["1d"], "note": "Charts use stored daily bars. Intraday timeframes are not loaded.", "candles": candles_slice(db, instrument_id, range_key)},
        "analysis": analysis,
        "forecasts": forecasts,
        "scenarios": scenarios,
        "fundamentals": fundamentals,
        "news": news_service.get_news(db, instrument_id, limit=12),
        "sector": sector_rows.get(inst_row["sector"]),
        "similar_assets": similar[:6],
        "peers": peers,
        "corporate_actions": actions,
        "shareholding": fundamentals.get("shareholding"),
        "data_freshness": {"label": "EOD_DAILY", "note": "Prices are stored daily end-of-day bars, not live intraday quotes."},
        "suitability": _suitability(profile, inst_row, held),
        "accounting": {"bought_on": None},
    }


def _round(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value), 4)
    except (TypeError, ValueError):
        return None


def dashboard(db: Any, settings: dict[str, Any]) -> dict[str, Any]:
    rows = enrich_instruments(db)
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["asset_class"]] = counts.get(r["asset_class"], 0) + 1
    last = db.query_one("SELECT MAX(open_time) AS t FROM candles WHERE source='YAHOO'")
    mov = movers(db, limit=5)
    sectors = sector_performance(db)
    regime = market_regime(db)
    watchlists = profile_service.list_watchlists(db)
    watch_ids = [it["instrument_id"] for w in watchlists for it in w["items"]]
    row_map = {r["id"]: r for r in rows}
    watch_items = [row_map[i] for i in watch_ids if i in row_map]
    pf = profile_service.portfolio(db, settings)
    recs = scan_service.latest_recommendations(db, limit=100)
    order = {"BUY": 0, "BUY MORE": 1, "WATCHLIST": 2, "HOLD": 3, "PARTIAL SELL": 4, "SELL": 5, "NO TRADE": 6, "IGNORE": 7}
    recs_sorted = sorted(recs, key=lambda r: order.get(r["label"], 9))
    insights = [
        {
            "prediction_id": r["prediction_id"],
            "instrument_id": r["instrument_id"],
            "symbol": r["symbol"],
            "name": r["name"],
            "label": r["label"],
            "score": r.get("score"),
            "confidence": r.get("confidence"),
            "rule_id": r.get("rule_id"),
        }
        for r in recs_sorted[:10]
    ]
    news = news_service.latest_news(db, limit=8)
    active_models = model_service.list_versions(db, limit=50)
    active = [v for v in active_models if v["status"] == "ACTIVE"]
    replay_sum = replay_service.latest_summary(db)
    return {
        "counts": counts,
        "universe_total": len(rows),
        "data_as_of": last["t"] if last else None,
        "markets": {"index": regime, "movers": mov, "sectors": sectors[:6], "sectors_bottom": sectors[-3:] if len(sectors) > 3 else []},
        "watchlist": {"items": watch_items[:12], "watchlists": [{"id": w["id"], "name": w["name"], "count": len(w["items"])} for w in watchlists]},
        "portfolio": {
            "INR": _portfolio_brief(pf["currencies"].get("INR")),
            "USDT": _portfolio_brief(pf["currencies"].get("USDT")),
            "protected_savings": pf.get("protected_savings"),
        },
        "ai_insights": insights,
        "picks": picks_service.dashboard_block(db, settings),
        "recommendations_count": len(recs),
        "news": news,
        "models": {
            "active": [{"model_key": v["model_key"], "version": v["version"], "algorithm": v["algorithm"], "horizon_bars": v["horizon_bars"]} for v in active],
            "active_count": len(active),
            "replay": replay_sum,
        },
        "paper_only": True,
    }


def _portfolio_brief(bucket: dict[str, Any] | None) -> dict[str, Any] | None:
    if not bucket:
        return None
    a = bucket["analytics"]
    return {
        "currency": bucket["currency"],
        "holdings_value": a["total_holdings_value"],
        "available_cash": a["available_cash"],
        "holdings_count": a["holdings_count"],
        "health": a["health"],
        "insights": bucket["holding_insights"][:5],
    }
