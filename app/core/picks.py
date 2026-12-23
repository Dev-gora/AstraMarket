"""AI Stock Picks core (pure): strategy rules, conviction, plain-language texts, outcome tracking.

Version: picks-1.0.0

No network and no database access here. The service layer supplies stored analysis records,
candles and corporate actions. Rules are deterministic and use only data up to the pick date.
Conviction is an agreement score, never a probability of profit.
"""

from __future__ import annotations

from typing import Any, Sequence

from . import costs as cost_core
from . import indicators as ind
from .money import D

PICKS_VERSION = "picks-1.0.0"

DATA_FRESHNESS = "EOD_DAILY"
DATA_FRESHNESS_NOTE = (
    "Recommendations use stored daily end-of-day bars (Yahoo Finance). Prices are delayed and "
    "are not live intraday quotes. A new bar can change the data and the view."
)

HORIZON_BUCKETS = {
    "SHORT": "Short term (up to 10 sessions)",
    "SWING": "Swing (11 to 20 sessions)",
    "POSITIONAL": "Positional (21 to 60 sessions)",
    "LONG": "Long term (over 60 sessions)",
}

# The order here is the display order of recommendation categories.
STRATEGY_ORDER = [
    "TODAYS_BEST",
    "SHORT_TERM",
    "SWING",
    "DELIVERY",
    "LONG_TERM",
    "BREAKOUT",
    "MOMENTUM",
    "UNDERVALUED",
    "DIVIDEND",
    "NEAR_SUPPORT",
    "AVOID",
    "HOLDINGS_ATTENTION",
]

STRATEGIES: dict[str, dict[str, Any]] = {
    "TODAYS_BEST": {
        "title": "Today's Best Opportunities",
        "horizon_bars": 0,
        "horizon_text": "Depends on the strategy of each pick",
        "horizon_bucket": None,
        "risk_level": "MIXED",
        "available": True,
        "note": "The highest-conviction buy and watch setups across all strategies. No fixed number is forced; if no setup is good enough, the list is empty.",
    },
    "SHORT_TERM": {
        "title": "Short-Term Trading Opportunities",
        "horizon_bars": 8,
        "horizon_text": "5 to 10 trading sessions (about 1 to 2 weeks)",
        "horizon_bucket": "SHORT",
        "risk_level": "HIGH",
        "available": True,
        "note": "Strong short-term momentum and trend strength. Needs active monitoring; higher risk.",
    },
    "SWING": {
        "title": "Swing Trading Picks",
        "horizon_bars": 15,
        "horizon_text": "2 to 4 weeks (10 to 20 sessions)",
        "horizon_bucket": "SWING",
        "risk_level": "MEDIUM-HIGH",
        "available": True,
        "note": "Pullbacks or steady advances inside an established short-term uptrend.",
    },
    "DELIVERY": {
        "title": "Delivery Investment Ideas",
        "horizon_bars": 30,
        "horizon_text": "1 to 2 months (20 to 40 sessions)",
        "horizon_bucket": "POSITIONAL",
        "risk_level": "MEDIUM",
        "available": True,
        "note": "Trend-following delivery ideas with a 1 to 2 month view.",
    },
    "LONG_TERM": {
        "title": "Long-Term Investment Candidates",
        "horizon_bars": 180,
        "horizon_text": "6 to 12 months (about 120 to 250 sessions)",
        "horizon_bucket": "LONG",
        "risk_level": "MEDIUM",
        "available": True,
        "note": "Long-term trend leaders. Company fundamentals are not loaded in this release, so the fundamental side is not checked. Treat these as trend candidates, not complete investment cases.",
    },
    "BREAKOUT": {
        "title": "Breakout Candidates",
        "horizon_bars": 10,
        "horizon_text": "1 to 3 weeks (5 to 15 sessions)",
        "horizon_bucket": "SHORT",
        "risk_level": "HIGH",
        "available": True,
        "note": "Price is within reach of its 52-week or 20-day high with a strong trend. Failed breakouts can fall fast.",
    },
    "MOMENTUM": {
        "title": "Momentum Stocks",
        "horizon_bars": 20,
        "horizon_text": "2 to 6 weeks (10 to 30 sessions)",
        "horizon_bucket": "SWING",
        "risk_level": "MEDIUM-HIGH",
        "available": True,
        "note": "Strong price momentum and relative strength against the NIFTY 50. Strong moves can also reverse quickly.",
    },
    "UNDERVALUED": {
        "title": "Undervalued Stocks",
        "horizon_bars": 0,
        "horizon_text": "-",
        "horizon_bucket": None,
        "risk_level": "N/A",
        "available": False,
        "note": "Valuation data (P/E, P/B, book value, earnings) is not loaded, so the app cannot judge whether a stock is cheap or expensive. This category shows nothing instead of guessing.",
    },
    "DIVIDEND": {
        "title": "Dividend Opportunities",
        "horizon_bars": 250,
        "horizon_text": "6 to 12 months (income plus trend)",
        "horizon_bucket": "LONG",
        "risk_level": "LOW-MEDIUM",
        "available": True,
        "note": "Dividend yield is the sum of stored cash dividends in the last 12 months divided by the last close. It is before tax and is not a promise of future payouts.",
    },
    "NEAR_SUPPORT": {
        "title": "Stocks Near Support",
        "horizon_bars": 12,
        "horizon_text": "1 to 4 weeks (5 to 20 sessions)",
        "horizon_bucket": "SWING",
        "risk_level": "MEDIUM",
        "available": True,
        "note": "Price is close to a recent price floor (20-day low, 60-day low or the 200-session average). A floor can break; wait for a steady close before acting.",
    },
    "AVOID": {
        "title": "Stocks to Avoid",
        "horizon_bars": 20,
        "horizon_text": "No position. Review again in about 1 month (20 sessions)",
        "horizon_bucket": "SWING",
        "risk_level": "HIGH",
        "available": True,
        "note": "Weak trend and negative checks. Avoid new positions until the picture improves. Avoid calls are tracked separately to see if the price fell.",
    },
    "HOLDINGS_ATTENTION": {
        "title": "Existing Holdings Requiring Attention",
        "horizon_bars": 0,
        "horizon_text": "Review now",
        "horizon_bucket": "SWING",
        "risk_level": "MIXED",
        "available": True,
        "note": "Holdings from your Portfolio where the AI view is weak or suggests reducing or exiting. Actions on holdings are separate from new-purchase ideas.",
    },
}

# Primary strategy priority for one stock: the first match wins.
PRIMARY_PRIORITY = ["BREAKOUT", "SHORT_TERM", "NEAR_SUPPORT", "DIVIDEND", "MOMENTUM", "SWING", "DELIVERY", "LONG_TERM"]

ACTION_TEXT = {
    "BUY": "BUY - the checks agree and the risk plan is acceptable. Act only inside the entry range.",
    "WATCH": "WATCH - a setup is forming but the conditions are not fully met yet. Wait for the stated entry condition.",
    "HOLD": "HOLD - keep what you own and watch the stated levels.",
    "REDUCE": "REDUCE - the view weakened. Consider selling part of the holding.",
    "EXIT": "EXIT - the view is clearly weak. Consider closing the holding.",
    "AVOID": "AVOID - do not start a new position. The trend and checks are negative.",
}

FUNDAMENTAL_TEXT = (
    "Not loaded. Company fundamentals (earnings, P/E, debt, book value) are not part of this "
    "release, so fundamental quality is not scored. The view rests on price trend, market "
    "context, news tone and risk checks."
)

UNDERVALUED_NOTE = STRATEGIES["UNDERVALUED"]["note"]


def _r(value: Any, digits: int = 2) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- facts and action


def facts_from_candles(
    candles: Sequence[Any],
    rec: dict[str, Any],
    *,
    dividend_ttm: float | None = None,
    sector_change_1m_pct: float | None = None,
) -> dict[str, Any]:
    """Build the numeric fact sheet from stored candles and the analysis record."""
    summary = ind.latest_summary(candles) if candles else {}
    closes = [float(c.close) for c in candles]
    highs = [float(c.high) for c in candles]
    lows = [float(c.low) for c in candles]
    price = closes[-1] if closes else None
    ai = rec.get("ai") if isinstance(rec.get("ai"), dict) else {}
    ctx = ai.get("market_context") if isinstance(ai.get("market_context"), dict) else {}
    news = ai.get("news") if isinstance(ai.get("news"), dict) else {}
    mods = rec.get("module_scores") or {}
    atr = float(rec["atr"]) if rec.get("atr") not in (None, "") else (summary.get("atr14") or 0.0)
    high20 = max(highs[-20:]) if len(highs) >= 20 else None
    low20 = min(lows[-20:]) if len(lows) >= 20 else None
    low60 = min(lows[-60:]) if len(lows) >= 60 else None
    high52 = summary.get("high_52w")
    low52 = summary.get("low_52w")
    pos52 = summary.get("range_pos_52w")
    div_ttm = float(dividend_ttm or 0.0)
    div_yield = round(div_ttm / price * 100.0, 2) if price and div_ttm > 0 else 0.0
    return {
        "price": _r(price),
        "rsi": _r(summary.get("rsi14")),
        "adx": _r(summary.get("adx14")),
        "macd_hist": _r(summary.get("macd_hist"), 4),
        "sma20": _r(summary.get("sma20")),
        "sma50": _r(summary.get("sma50")),
        "sma200": _r(summary.get("sma200")),
        "atr": _r(atr),
        "high_52w": _r(high52),
        "low_52w": _r(low52),
        "pos52": _r(pos52, 4),
        "volume_z": _r(summary.get("volume_z")),
        "high_20": _r(high20),
        "low_20": _r(low20),
        "low_60": _r(low60),
        "low_ref": _r(min([x for x in (low20, low60) if x is not None])) if (low20 or low60) else None,
        "ret_1w": _r((price / closes[-6] - 1) * 100) if price and len(closes) > 6 else None,
        "ret_1m": _r((price / closes[-22] - 1) * 100) if price and len(closes) > 22 else None,
        "ret_3m": _r((price / closes[-64] - 1) * 100) if price and len(closes) > 64 else None,
        "ret_1y": _r((price / closes[-253] - 1) * 100) if price and len(closes) > 253 else None,
        "ret_3y": _r((price / closes[-757] - 1) * 100) if price and len(closes) > 757 else None,
        "rs20": _r(ctx.get("relative_strength_20d_pct")),
        "benchmark_score": _r(ctx.get("benchmark_score")),
        "sector_change_1m_pct": _r(sector_change_1m_pct),
        "news_label": news.get("label"),
        "news_score": _r(news.get("score"), 3),
        "news_count": int(news.get("count") or 0),
        "div_ttm": _r(div_ttm),
        "div_yield": div_yield,
        "tech_score": _r(mods.get("technical")),
        "context_score": _r(mods.get("market_context")),
        "sentiment_score": _r(mods.get("sentiment")),
        "ml_score": _r(mods.get("ml")),
    }


def _up_stack(f: dict[str, Any]) -> bool:
    p, s20, s50 = f.get("price"), f.get("sma20"), f.get("sma50")
    return bool(p and s20 and s50 and p > s20 > s50)


def _long_stack(f: dict[str, Any]) -> bool:
    p, s50, s200 = f.get("price"), f.get("sma50"), f.get("sma200")
    return bool(p and s50 and s200 and p > s50 and s50 > s200)


def _near_support(f: dict[str, Any]) -> bool:
    p, rsi, score = f.get("price"), f.get("rsi"), f.get("score")
    if not p:
        return False
    near_low = False
    low_ref = f.get("low_ref")
    if low_ref and p >= low_ref * 0.97 and p <= low_ref * 1.035:
        near_low = True
    s200 = f.get("sma200")
    near_200 = bool(s200 and abs(p - s200) / s200 <= 0.02 and (f.get("sma50") or 0) and (f.get("ret_3m") or 0) > -10)
    return (near_low or near_200) and (rsi is not None and rsi <= 50) and (score is not None and score >= -15)


def _buy_blockers(rec: dict[str, Any], f: dict[str, Any], regime: str | None) -> list[str]:
    """Every independent check that blocks a BUY. A BUY needs zero blockers."""
    blockers: list[str] = []
    score = float(rec.get("score") or 0.0)
    conf = float(rec.get("confidence") or 0.0)
    if score < 45:
        blockers.append("SCORE_BELOW_45")
    if conf < 55:
        blockers.append("CONFIDENCE_BELOW_55")
    if (f.get("tech_score") is None) or f["tech_score"] < 50:
        blockers.append("TECHNICAL_WEAK")
    # A second independent group must support the view; one group alone is never enough.
    supportive_second = any(
        v is not None and v >= 20 for v in (f.get("context_score"), f.get("sentiment_score"), f.get("ml_score"))
    )
    if not supportive_second:
        blockers.append("NO_SECOND_GROUP_SUPPORT")
    rsi = f.get("rsi")
    if rsi is None or rsi > 70 or rsi < 45:
        blockers.append("RSI_OUTSIDE_45_70")
    if not _up_stack(f) and not _long_stack(f):
        blockers.append("TREND_STACK_BROKEN")
    adx = f.get("adx")
    if adx is None or adx < 20:
        blockers.append("ADX_BELOW_20")
    rr = rec.get("rr_primary")
    if rr is None or float(rr) < 1.8:
        blockers.append("REWARD_RISK_BELOW_1_8")
    stop = rec.get("stop")
    price = f.get("price")
    if stop is None or not price:
        blockers.append("NO_RISK_PLAN")
    else:
        stop_dist = (float(price) - float(stop)) / float(price)
        if stop_dist <= 0 or stop_dist > 0.10:
            blockers.append("STOP_DISTANCE_OUT_OF_RANGE")
    if (regime or "").upper() == "DOWNTREND":
        blockers.append("MARKET_DOWNTREND")
    if f.get("news_label") == "NEGATIVE":
        blockers.append("NEGATIVE_NEWS_TONE")
    pos52 = f.get("pos52")
    if pos52 is not None and pos52 < 0.45:
        blockers.append("LOWER_HALF_OF_52W_RANGE")
    return blockers


def _volatility_risk(f: dict[str, Any]) -> str:
    atr = f.get("atr") or 0.0
    price = f.get("price") or 0.0
    atr_pct = (atr / price * 100.0) if price else 0.0
    if atr_pct >= 3.0:
        return "VERY_HIGH"
    if atr_pct >= 2.0:
        return "HIGH"
    if atr_pct >= 1.0:
        return "MEDIUM"
    return "LOW"


def _classify_positive(action: str, rec: dict[str, Any], f: dict[str, Any]) -> list[str]:
    """Return every positive strategy the candidate fits, in priority order. Empty means no setup."""
    score = float(rec.get("score") or 0.0)
    rsi, adx = f.get("rsi"), f.get("adx")
    ret1m, ret3m, ret1y, rs20 = f.get("ret_1m"), f.get("ret_3m"), f.get("ret_1y"), f.get("rs20")
    pos52, volz = f.get("pos52"), f.get("volume_z")
    div_yield = f.get("div_yield") or 0.0
    price, h20 = f.get("price"), f.get("high_20")
    fits: list[str] = []
    if None not in (rsi, adx, pos52, price, h20) and pos52 >= 0.90 and price >= 0.97 * h20 and adx >= 20 and rsi <= 75 and score >= 25 and (_up_stack(f) or _long_stack(f)):
        fits.append("BREAKOUT")
    if None not in (rsi, adx, ret1m, rs20) and adx >= 25 and 55 <= rsi <= 70 and ret1m >= 3 and rs20 >= 5 and score >= 30 and ((volz or 0) >= 0.5 or (f.get("ret_1w") or 0) >= 2):
        fits.append("SHORT_TERM")
    if _near_support(f):
        fits.append("NEAR_SUPPORT")
    if div_yield >= 2.5 and score >= 15 and (f.get("price") or 0) > (f.get("sma50") or 1e18) and (_up_stack(f) or _long_stack(f)):
        fits.append("DIVIDEND")
    if None not in (rsi, ret1m, rs20) and rsi >= 55 and ret1m >= 3 and rs20 >= 3 and _up_stack(f) and score >= 20 and (adx or 0) >= 18:
        fits.append("MOMENTUM")
    if None not in (rsi, adx) and _up_stack(f) and 45 <= rsi <= 68 and adx >= 18 and score >= 15:
        fits.append("SWING")
    if None not in (ret1m, ret3m) and _long_stack(f) and ret1m > 0 and ret3m > 0 and score >= 15:
        fits.append("DELIVERY")
    if None not in (ret1y,) and price and f.get("sma200") and f.get("sma50") and price > f["sma200"] and f["sma50"] > f["sma200"] and ret1y > 0 and score >= 15 and (rsi or 0) <= 80:
        fits.append("LONG_TERM")
    return fits


def assess_candidate(rec: dict[str, Any], f: dict[str, Any], regime: str | None) -> dict[str, Any] | None:
    """Decide the pick action and primary strategy for one analysed stock.

    Returns None when the stock is neutral and no setup exists. Never forces a BUY.
    """
    if rec.get("data_status") != "OK":
        return None
    score = rec.get("score")
    conf = rec.get("confidence")
    if score is None or conf is None:
        return None
    score = float(score)
    conf = float(conf)
    label = rec.get("label") or ""
    f = dict(f)
    f["score"] = score
    tech = f.get("tech_score") or 0.0
    rs20 = f.get("rs20") or 0.0
    avoid = label == "IGNORE" or score <= -15 or (tech <= -40 and rs20 < -5)
    if avoid:
        reasons = ["NEGATIVE_OUTLOOK"]
        if score <= -15:
            reasons.append("BLENDED_SCORE_NEGATIVE")
        if tech <= -40:
            reasons.append("TECHNICAL_WEAK")
        if rs20 < 0:
            reasons.append("LAGGING_BENCHMARK")
        return {
            "action": "AVOID",
            "strategy": "AVOID",
            "categories": ["AVOID"],
            "tracked_kind": "AVOID",
            "reasons": reasons,
            "blockers": [],
        }
    blockers = _buy_blockers(rec, f, regime)
    if label in ("BUY", "BUY MORE") or not blockers:
        action = "BUY"
    elif score >= 15 and conf >= 50:
        action = "WATCH"
    elif _near_support(f):
        action = "WATCH"
    else:
        return None
    fits = _classify_positive(action, rec, f)
    if not fits:
        if action == "WATCH" and not _near_support(f):
            return None
        # A BUY or near-support WATCH needs a concrete strategy. Fall back to the trend it has.
        if _up_stack(f):
            fits = ["SWING"]
        elif _long_stack(f):
            fits = ["DELIVERY"]
        else:
            return None
    strategy = next((s for s in PRIMARY_PRIORITY if s in fits), fits[0])
    reasons: list[str] = []
    if not blockers:
        reasons.append("ALL_BUY_CHECKS_PASSED")
    else:
        reasons.extend(blockers)
    return {
        "action": action,
        "strategy": strategy,
        "categories": fits,
        "tracked_kind": "SETUP",
        "reasons": reasons,
        "blockers": blockers,
    }


def conviction_score(action: str, rec: dict[str, Any], facts: dict[str, Any]) -> float:
    """AI conviction in [0, 100]: how strongly the independent checks agree.

    It combines analysis confidence, evidence strength, risk-reward quality and data coverage.
    It is NOT a probability of profit.
    """
    score = float(rec.get("score") or 0.0)
    conf = float(rec.get("confidence") or 0.0)
    rr = float(rec.get("rr_primary") or 0.0)
    coverage = float(rec.get("coverage") or 0.0)
    if action == "AVOID":
        strength = min(100.0, max(0.0, -score))
        rr_q = min(100.0, max(0.0, (facts.get("tech_score") or 0.0) * -1.0))
    else:
        strength = min(100.0, max(0.0, score))
        rr_q = min(100.0, max(0.0, rr * 33.3))
    value = 0.40 * conf + 0.35 * strength + 0.15 * rr_q + 0.10 * (coverage * 100.0)
    return round(max(0.0, min(100.0, value)), 1)


def _money(value: Any) -> str:
    if value is None:
        return "-"
    try:
        return f"{float(value):,.2f}"
    except (TypeError, ValueError):
        return "-"


def risk_metrics(price: float, stop: float | None, t1: float | None, t2: float | None, *, market: str = "IN_STOCK") -> dict[str, Any]:
    """Risk-reward numbers after cost estimates. Uses the shared cost model."""
    out: dict[str, Any] = {"rr_gross": None, "rr_net": None, "risk_pct": None, "downside_pct": None, "target_1_net_pct": None, "target_2_net_pct": None, "cost_estimate_pct": None}
    if not price or not stop or price <= stop:
        return out
    risk = price - stop
    out["risk_pct"] = round(risk / price * 100.0, 2)
    units = max(1, int(100000.0 / price)) if market == "IN_STOCK" else 1
    try:
        rt_stop = cost_core.round_trip_cost(D(str(units)), D(str(round(price, 2))), D(str(round(stop, 2))), market)
        rt_t1 = cost_core.round_trip_cost(D(str(units)), D(str(round(price, 2))), D(str(round(t1 or price, 2))), market)
        rt_t2 = cost_core.round_trip_cost(D(str(units)), D(str(round(price, 2))), D(str(round(t2 or price, 2))), market)
    except Exception:
        return out
    base = float(D(str(units)) * D(str(round(price, 2))))
    stop_all_in = float(rt_stop["total_all_in"])
    loss_amt = risk * units + stop_all_in
    out["downside_pct"] = round(loss_amt / base * 100.0, 2)
    out["cost_estimate_pct"] = round((float(rt_t1["total_all_in"]) + stop_all_in) / 2 / base * 100.0, 2)
    if t1 and t1 > price:
        gain = (t1 - price) * units - float(rt_t1["total_all_in"])
        loss = loss_amt
        out["rr_gross"] = round((t1 - price) / risk, 2)
        out["rr_net"] = round(gain / loss, 2) if loss > 0 else None
        out["target_1_net_pct"] = round(gain / (price * units) * 100.0, 2)
    if t2 and t2 > price:
        gain2 = (t2 - price) * units - float(rt_t2["total_all_in"])
        loss = loss_amt
        if out["rr_net"] is None and loss > 0:
            out["rr_net"] = round(gain2 / loss, 2)
        out["target_2_net_pct"] = round(gain2 / (price * units) * 100.0, 2)
    return out


def entry_range(price: float, atr: float | None, tick: float = 0.05, stop: float | None = None) -> tuple[float, float]:
    a = float(atr) if atr and atr > 0 else price * 0.02
    low = price - 0.5 * a
    high = price + 0.3 * a
    if stop is not None:
        low = max(low, stop + max(tick * 5, price * 0.005))
    low = max(tick, round(low, 2))
    high = round(max(high, low), 2)
    return low, high


# ---------------------------------------------------------------- texts


def build_texts(
    *,
    symbol: str,
    strategy: str,
    action: str,
    rec: dict[str, Any],
    facts: dict[str, Any],
    risk: dict[str, Any],
    entry_low: float | None,
    entry_high: float | None,
    stop: float | None,
    t1: float | None,
    t2: float | None,
    horizon_text: str,
    regime: str | None,
    regime_text: str | None,
) -> dict[str, str]:
    price = facts.get("price") or 0.0
    rsi, adx = facts.get("rsi"), facts.get("adx")
    sma20, sma50, sma200 = facts.get("sma20"), facts.get("sma50"), facts.get("sma200")
    pos52 = facts.get("pos52")
    rs20 = facts.get("rs20")
    slow = [n for n, v in (("20-session", sma20), ("50-session", sma50), ("200-session", sma200)) if v is not None and price > v]
    fast = [n for n, v in (("20-session", sma20), ("50-session", sma50), ("200-session", sma200)) if v is not None and price <= v]
    parts: list[str] = []
    if len(slow) == 3:
        parts.append("Price is above its 20-, 50- and 200-session averages, so the trend is up on all three measures.")
    elif slow and fast:
        parts.append(f"Price is above its {' and '.join(slow)} average but below its {' and '.join(fast)} average, so the trend is mixed.")
    elif fast:
        parts.append(f"Price is below its {' and '.join(fast)} average, so the trend is weak.")
    if rsi is not None:
        if rsi >= 70:
            parts.append(f"RSI is {rsi:.1f}, which is overbought; the move is extended in the short term.")
        elif rsi <= 35:
            parts.append(f"RSI is {rsi:.1f}, which is near oversold levels.")
        else:
            parts.append(f"RSI is {rsi:.1f}.")
    if adx is not None:
        parts.append(f"ADX is {adx:.1f} ({'strong' if adx >= 25 else 'moderate' if adx >= 18 else 'weak'} trend strength).")
    if pos52 is not None:
        parts.append(f"The stock sits at {pos52 * 100:.0f}% of its 52-week range.")
    if rs20 is not None:
        parts.append(f"Over 20 sessions it moved {rs20:+.1f}% against the NIFTY 50.")
    news_label = facts.get("news_label")
    if news_label and facts.get("news_count"):
        parts.append(f"News tone is {news_label} from {int(facts['news_count'])} recent headlines (keyword score, rough).")
    if regime:
        parts.append(f"Market regime is {regime}.")
    thesis = " ".join(parts)

    cat_title = STRATEGIES.get(strategy, {}).get("title", strategy)
    score_txt = rec.get("score")
    conf_txt = rec.get("confidence")
    why = (
        f"Selected for {cat_title}. Blended evidence score is {float(score_txt or 0):.1f} out of 100 "
        f"and analysis confidence is {float(conf_txt or 0):.0f} out of 100. Check groups used: "
        f"{', '.join((rec.get('module_scores') or {}).keys()) or 'technical only'}. "
        f"Missing groups: {', '.join(rec.get('missing_groups') or []) or 'none'}. "
        f"{STRATEGIES.get(strategy, {}).get('note', '')}"
    ).strip()

    if action == "AVOID":
        expectation = (
            f"No position is suggested. The checks are negative (score {float(score_txt or 0):.1f}). "
            f"The app will track the price for about 20 sessions to see whether avoiding it was right."
        )
        entry_cond = "No entry. Wait until the trend and the evidence score turn positive."
    elif action == "BUY":
        expectation = (
            f"Base case: price holds above the stop at {_money(stop)} and moves toward the first target at {_money(t1)} "
            f"within {horizon_text}. Second target is {_money(t2)}. These are risk-plan levels, not promises. "
            f"Net reward to risk after cost estimates is about {risk.get('rr_net') if risk.get('rr_net') is not None else '-'} to 1."
        )
        entry_cond = (
            f"Suggested entry range is {_money(entry_low)} to {_money(entry_high)}. The last close is {_money(price)}. "
            "Prefer a price inside the range instead of chasing a large gap above it. A daily close below the stop cancels the idea."
        )
    elif action == "WATCH":
        extra = ""
        if rsi is not None and rsi > 70:
            extra = f" RSI is {rsi:.1f} (overbought). Wait for a pullback into the entry range or for the stock to digest the move."
        elif rec.get("blockers"):
            extra = " Waiting on: " + ", ".join(b.lower().replace("_", " ") for b in rec.get("blockers", [])[:3]) + "."
        expectation = (
            f"A setup is forming near {_money(price)}. It becomes actionable only when the entry condition is met. "
            f"Risk levels if it triggers: stop {_money(stop)}, first target {_money(t1)}, second target {_money(t2)}. "
            f"Planned horizon: {horizon_text}." + extra
        )
        entry_cond = (
            f"Wait for price to trade inside {_money(entry_low)} to {_money(entry_high)} with a steady close, and for the blocking "
            f"condition to clear.{extra} A close below {_money(stop)} cancels the setup."
        )
    else:
        expectation = "Holding action from your portfolio."
        entry_cond = "No new purchase. Follow the holding action in Portfolio."

    risks: list[str] = []
    if action == "AVOID":
        risks.append("A sharp reversal can happen at any time; an avoid call is not a prediction of a fall.")
    else:
        risks.append(f"A stop-loss at {_money(stop)} is a planned exit level, not a cap on loss. Prices can gap below it, so the real loss can be larger than the planned {risk.get('downside_pct') if risk.get('downside_pct') is not None else '-'}% (which includes cost estimates).")
    if rsi is not None and rsi > 70:
        risks.append("Momentum is overbought, so a pullback or a time-wise pause is common.")
    if strategy == "BREAKOUT":
        risks.append("Breakouts often fail. A fall back below the breakout level with volume would weaken the case.")
    if strategy == "DIVIDEND":
        risks.append("Dividends are not fixed. A payout can be cut, and the dividend yield uses past payouts, not future ones.")
    if strategy == "NEAR_SUPPORT":
        risks.append("Support is a zone, not a floor. If it breaks, the fall can continue.")
    risks.append("Company fundamentals are not loaded, so earnings, debt and valuation risks are not checked.")
    if regime and regime.upper() == "VOLATILE":
        risks.append("The market is choppy; false starts are more common.")
    if regime and regime.upper() == "DOWNTREND":
        risks.append("The broad market is in a downtrend, which pulls most stocks down.")
    risks.append("News tone is a keyword count, not an analysis of the business.")
    what_could_go_wrong = " ".join(risks)

    invalidation = (
        f"A daily close below {_money(stop)} cancels this view."
        if stop
        else "A new scan that no longer meets the rules closes this pick."
    )
    if action == "AVOID":
        invalidation = "A move back above the 50- and 200-session averages with a positive evidence score would cancel this avoid call."
    return {
        "thesis": thesis,
        "why_selected": why,
        "expectation": expectation,
        "what_could_go_wrong": what_could_go_wrong,
        "entry_conditions": entry_cond,
        "invalidation": invalidation,
        "action_text": ACTION_TEXT.get(action, ""),
    }


# ---------------------------------------------------------------- outcome tracking


def round_trip_net_pct(market: str, entry: float, exit_price: float, notional: float = 100000.0) -> float:
    """Net return after cost estimates (brokerage, taxes, slippage) for a round trip."""
    if not entry or entry <= 0:
        return 0.0
    units = max(1, int(notional / entry)) if market == "IN_STOCK" else 1
    rt = cost_core.round_trip_cost(D(str(units)), D(str(round(entry, 2))), D(str(round(exit_price, 2))), market)
    gross = (exit_price - entry) * units
    net = gross - float(D(rt["total_all_in"]))
    return round(net / (entry * units) * 100.0, 4)


def evaluate_pick(pick: dict[str, Any], bars_after: list[dict[str, Any]], *, market: str = "IN_STOCK") -> dict[str, Any]:
    """Track one pick against daily bars strictly after the pick's data date.

    bars_after: bars sorted by date, each {date, high, low, close}. Only bars after the pick date.
    For BUY/WATCH setups: exit at the stop (conservative when both levels touch on one bar),
    at the first target, or at the horizon end. Costs are applied to the net return.
    For AVOID picks: success means the price fell by the horizon end.
    For HOLDING picks: EXIT/REDUCE success means the price fell; HOLD is recorded for reference.
    """
    entry = float(pick["price_at_pick"])
    horizon = max(1, int(pick.get("horizon_bars") or 10))
    kind = pick.get("tracked_kind") or "SETUP"
    stop = float(pick["stop"]) if pick.get("stop") not in (None, "") else None
    t1 = float(pick["target_1"]) if pick.get("target_1") not in (None, "") else None
    entry_high = float(pick["entry_high"]) if pick.get("entry_high") not in (None, "") else None
    risk_pct = ((entry - stop) / entry * 100.0) if stop and stop < entry else None
    bars = bars_after or []
    last_close = float(bars[-1]["close"]) if bars else entry
    base: dict[str, Any] = {
        "status": "ACTIVE",
        "outcome": "OPEN",
        "exit_date": None,
        "exit_price": None,
        "bars_held": 0,
        "return_pct": 0.0,
        "net_return_pct": 0.0,
        "r_multiple": None,
        "mfe_pct": 0.0,
        "mae_pct": 0.0,
        "current_price": round(last_close, 2),
        "current_return_pct": round((last_close / entry - 1.0) * 100.0, 2),
        "entry_touched": None,
        "data_as_of": bars[-1]["date"] if bars else pick.get("data_as_of"),
        "note": "",
    }
    if not bars:
        base["note"] = "New pick. Tracking starts from the next stored bar."
        return base

    if kind in ("AVOID", "HOLDING"):
        window = bars[:horizon]
        closes = [float(b["close"]) for b in window]
        lows = [float(b["low"]) for b in window]
        highs = [float(b["high"]) for b in window]
        exit_price = closes[-1]
        gross = (exit_price / entry - 1.0) * 100.0
        base.update(
            {
                "exit_date": window[-1]["date"],
                "exit_price": round(exit_price, 2),
                "bars_held": len(window),
                "return_pct": round(gross, 2),
                "net_return_pct": round(gross, 2),
                "mfe_pct": round((entry - min(lows)) / entry * 100.0, 2),
                "mae_pct": round((max(highs) - entry) / entry * 100.0, 2),
                "current_price": round(exit_price, 2),
                "current_return_pct": round(gross, 2),
            }
        )
        if len(bars) >= horizon:
            base["status"] = "EXPIRED"
            if kind == "HOLDING":
                base["outcome"] = "NEUTRAL"
                base["note"] = "Holding reference result. Not counted in setup win rate."
            else:
                base["outcome"] = "SUCCESS" if gross < 0 else "FAILURE"
                base["note"] = "Avoid call was right if the price fell by the review date." if gross < 0 else "Avoid call was wrong: the price did not fall by the review date."
        else:
            base["note"] = "Active: review date has not been reached yet." if kind == "AVOID" else "Active reference tracking."
        return base

    # SETUP (BUY / WATCH) tracking from the pick price.
    window = bars[:horizon]
    exit_price = None
    exit_date = None
    status = "ACTIVE"
    outcome = "OPEN"
    bars_held = len(window)
    for i, b in enumerate(window):
        lo, hi = float(b["low"]), float(b["high"])
        if stop is not None and lo <= stop:
            exit_price, exit_date, status, outcome, bars_held = stop, b["date"], "STOP_HIT", "FAILURE", i + 1
            break
        if t1 is not None and hi >= t1:
            exit_price, exit_date, status, outcome, bars_held = t1, b["date"], "TARGET_1_HIT", "SUCCESS", i + 1
            break
    if exit_price is None and len(bars) >= horizon:
        exit_price, exit_date, status, bars_held = float(window[-1]["close"]), window[-1]["date"], "EXPIRED", horizon
    considered = window[:bars_held] if window else []
    highs = [float(b["high"]) for b in considered] or [entry]
    lows = [float(b["low"]) for b in considered] or [entry]
    mfe = round((max(highs) - entry) / entry * 100.0, 2)
    mae = round((min(lows) - entry) / entry * 100.0, 2)
    if exit_price is None:
        base.update(
            {
                "status": "ACTIVE",
                "outcome": "OPEN",
                "bars_held": bars_held,
                "mfe_pct": mfe,
                "mae_pct": mae,
                "current_price": round(last_close, 2),
                "current_return_pct": round((last_close / entry - 1.0) * 100.0, 2),
                "entry_touched": bool(entry_high is not None and any(float(b["low"]) <= entry_high for b in window)),
                "data_as_of": bars[-1]["date"],
                "note": "Active: neither the stop nor the first target has been reached yet.",
            }
        )
        return base
    gross = (exit_price / entry - 1.0) * 100.0
    net = round_trip_net_pct(market, entry, exit_price)
    if status == "EXPIRED":
        outcome = "SUCCESS" if net > 0 else ("FAILURE" if net < 0 else "NEUTRAL")
    base.update(
        {
            "status": status,
            "outcome": outcome,
            "exit_date": exit_date,
            "exit_price": round(exit_price, 2),
            "bars_held": bars_held,
            "return_pct": round(gross, 2),
            "net_return_pct": round(net, 2),
            "r_multiple": round(net / risk_pct, 2) if risk_pct and risk_pct > 0 else None,
            "mfe_pct": mfe,
            "mae_pct": mae,
            "current_price": round(exit_price, 2),
            "current_return_pct": round(gross, 2),
            "entry_touched": bool(entry_high is not None and any(float(b["low"]) <= entry_high for b in window)),
            "data_as_of": bars[-1]["date"],
            "note": {
                "TARGET_1_HIT": "First target reached. Tracking closes at the first target (conservative).",
                "STOP_HIT": "Stop level reached. Exit assumed at the stop; a gap can fill lower.",
                "EXPIRED": "Horizon ended without touching the stop or the first target. Result uses the close at the horizon end.",
            }.get(status, ""),
        }
    )
    return base


def classify_outcome_bucket(result: dict[str, Any]) -> str:
    """Short label used by the performance dashboard."""
    status = result.get("status")
    outcome = result.get("outcome")
    if status == "ACTIVE":
        return "ACTIVE"
    if outcome == "SUCCESS":
        return "SUCCESSFUL"
    if outcome == "FAILURE":
        return "UNSUCCESSFUL"
    return "NEUTRAL"
