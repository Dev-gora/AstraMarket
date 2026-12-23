"""Single-instrument analysis pipeline (pure): data gate -> technical score -> risk -> decision -> explanation.

Version: analysis-1.0.0

The pipeline uses only the candles passed in. No network, no database.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Sequence

from . import indicators as ind
from .decision import DecisionInput, decide, explanation_record
from .models import Candle, Instrument
from .risk import PlanConfig, build_plan

ANALYSIS_VERSION = "analysis-1.0.0"
MIN_HISTORY_BARS = 60
WARMUP_BARS = 60
REQUIRED_GROUPS_STOCK = ("technical", "fundamental", "sentiment", "ml", "market_context")
REQUIRED_GROUPS_CRYPTO = ("technical", "sentiment", "ml", "market_context")


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _ai_summary_lines(ai: dict[str, Any] | None) -> list[str]:
    """Plain-language lines for the AI layer. No invented numbers; probabilities only when calibrated."""
    if not isinstance(ai, dict):
        return []
    lines: list[str] = []
    ml_ctx = ai.get("ml")
    if isinstance(ml_ctx, dict) and ml_ctx.get("up_probability") is not None:
        h = int(ml_ctx.get("horizon_bars") or 5)
        prob = float(ml_ctx["up_probability"])
        if ml_ctx.get("calibrated"):
            lines.append(
                f"Model estimate for {h} sessions: {prob * 100:.0f}% chance of a higher close. "
                f"Test calibration error {float(ml_ctx.get('calibration_error') or 0) * 100:.1f}%. This is a statistical estimate, not a promise. "
                f"Model {ml_ctx.get('model_version')}."
            )
        else:
            lines.append(
                f"Model {ml_ctx.get('model_version')} sees {prob * 100:.0f}% up odds for {h} sessions, "
                "but its test calibration is weak, so no calibrated probability is shown."
            )
    ctx = ai.get("market_context")
    if isinstance(ctx, dict) and ctx.get("note"):
        lines.append(f"Market context: {ctx['note']}")
    news = ai.get("news")
    if isinstance(news, dict) and int(news.get("count") or 0) > 0:
        lines.append(
            f"News tone: {news.get('label')} from {news.get('count')} headlines (keyword score {float(news.get('score') or 0):+.2f}). It is rough, not a forecast."
        )
    return lines


def technical_score(candles: Sequence[Candle], market: str = "IN_STOCK") -> dict[str, Any]:
    """Deterministic technical score in [-100, 100] using only the given closed candles."""
    if len(candles) < MIN_HISTORY_BARS:
        return {
            "status": "INSUFFICIENT_DATA",
            "reason": "INSUFFICIENT_DATA",
            "score": None,
            "components": None,
            "setup": None,
            "trigger_met": False,
            "entry_zone_missed": False,
            "structure_stop": None,
            "atr": None,
            "summary": None,
            "evidence": [],
        }
    summary = ind.latest_summary(candles)
    closes = [float(c.close) for c in candles]
    close = closes[-1]
    highs = [float(c.high) for c in candles]
    lows = [float(c.low) for c in candles]
    sma20, sma50, sma200 = summary["sma20"], summary["sma50"], summary["sma200"]
    evidence: list[dict[str, str]] = []

    # ---- trend
    trend_pts = 0.0
    trend_max = 0.0
    if sma20 is not None:
        trend_max += 20
        trend_pts += 20 if close > sma20 else -20
    if sma20 is not None and sma50 is not None:
        trend_max += 20
        trend_pts += 20 if sma20 > sma50 else -20
    if sma200 is not None and sma50 is not None:
        trend_max += 20
        trend_pts += 20 if sma50 > sma200 else -20
    adx, pdi, mdi = summary["adx14"], summary["plus_di"], summary["minus_di"]
    if adx is not None and pdi is not None and mdi is not None:
        trend_max += 20
        if adx >= 20:
            trend_pts += 20 if pdi >= mdi else -20
    if sma50 is not None and len(closes) >= 11:
        prev50 = ind.sma_series(closes[:-10], 50)[-1]
        if prev50 is not None:
            trend_max += 20
            trend_pts += 20 if sma50 > prev50 else -20
    trend = _clamp(trend_pts / trend_max * 100.0, -100, 100) if trend_max > 0 else 0.0

    # ---- momentum
    rsi, hist, roc = summary["rsi14"], summary["macd_hist"], summary["roc12"]
    mom_pts = 0.0
    mom_max = 0.0
    if rsi is not None:
        mom_max += 40
        mom_pts += _clamp((rsi - 50.0) * 0.8, -40, 40)
    if hist is not None:
        mom_max += 30
        mom_pts += 30 if hist > 0 else -30
    if roc is not None:
        mom_max += 30
        mom_pts += _clamp(roc * 3.0, -30, 30)
    momentum = _clamp(mom_pts / mom_max * 100.0, -100, 100) if mom_max > 0 else 0.0

    # ---- volume
    vol_z = summary["volume_z"]
    obv = ind.obv_series(candles)
    vwap = summary["vwap"]
    vol_pts = 0.0
    vol_max = 0.0
    if vol_z is not None:
        vol_max += 30
        vol_pts += _clamp(vol_z * 15.0, -30, 30)
    if len(obv) >= 11:
        vol_max += 35
        vol_pts += 35 if obv[-1] > obv[-11] else -35
    if vwap is not None:
        vol_max += 35
        vol_pts += 35 if close > vwap else -35
    volume = _clamp(vol_pts / vol_max * 100.0, -100, 100) if vol_max > 0 else 0.0

    score = 0.45 * trend + 0.35 * momentum + 0.20 * volume
    score = round(_clamp(score, -100, 100), 2)

    evidence.append({"group": "technical", "text": f"Trend component {trend:+.0f} out of 100.", "value": f"{trend:.1f}"})
    evidence.append(
        {"group": "technical", "text": f"Momentum component {momentum:+.0f} out of 100.", "value": f"{momentum:.1f}"}
    )
    evidence.append({"group": "technical", "text": f"Volume component {volume:+.0f} out of 100.", "value": f"{volume:.1f}"})

    # ---- setup classification
    prior10_high = max(highs[-11:-1]) if len(highs) > 11 else None
    prior20_high = max(highs[-21:-1]) if len(highs) > 21 else None
    uptrend = (sma200 is not None and close > sma200 and sma50 is not None and sma50 >= sma20) or (
        sma50 is not None and sma20 is not None and close > sma50 and sma50 >= sma20 and trend >= 20
    )
    setup: str | None = None
    setup_ok = False
    trigger_met = False
    entry_zone_missed = False
    trigger_price: float | None = None
    zone_high: float | None = None
    chase = 0.03 if market == "CRYPTO" else 0.02

    if uptrend and prior20_high is not None and close > prior20_high and (vol_z or 0) >= 1.0:
        setup = "BREAKOUT"
        setup_ok = True
        trigger_price = prior20_high
        trigger_met = True
        zone_high = trigger_price * (1 + chase)
    elif uptrend and sma20 is not None and sma50 is not None and sma50 * 0.98 <= close <= sma20 * 1.02 and rsi is not None and 35 <= rsi <= 60:
        setup = "PULLBACK_IN_UPTREND"
        setup_ok = True
        trigger_price = sma20
        prev_high = highs[-2] if len(highs) > 1 else close
        trigger_met = close >= prev_high * 0.999 or (rsi > 40 and close > sma50)
        zone_high = sma20 * 1.02
    elif uptrend and prior10_high is not None:
        setup = "TREND_FOLLOWING"
        setup_ok = True
        trigger_price = prior10_high
        zone_high = trigger_price * (1 + chase)
        trigger_met = close >= trigger_price * 0.985 or (sma20 is not None and close > sma20)
    if setup is not None and zone_high is not None and close > zone_high:
        entry_zone_missed = True

    atr = summary["atr14"]
    structure_stop = None
    if atr is not None:
        low20 = min(lows[-20:])
        structure_stop = low20 - 0.5 * atr
    return {
        "status": "OK",
        "reason": None,
        "score": score,
        "components": {"trend": round(trend, 2), "momentum": round(momentum, 2), "volume": round(volume, 2)},
        "setup": setup,
        "setup_ok": setup_ok,
        "trigger_met": trigger_met,
        "entry_zone_missed": entry_zone_missed,
        "trigger_price": round(trigger_price, 4) if trigger_price is not None else None,
        "entry_zone_high": round(zone_high, 4) if zone_high is not None else None,
        "structure_stop": round(structure_stop, 4) if structure_stop is not None else None,
        "atr": round(atr, 4) if atr is not None else None,
        "summary": summary,
        "evidence": evidence,
    }


def compute_confidence(
    score: float,
    module_scores: list[tuple[float, float]],
    coverage_pct: float,
    *,
    track_record: float = 50.0,
    calibration: float = 50.0,
) -> dict[str, Any]:
    """Confidence (0-100) per PREDICTION spec 7.2.

    module_scores is a list of (score, weight) pairs for modules that were available.
    Each part is 0-100. Confidence never exceeds coverage by more than 10 points.
    """
    if module_scores:
        total_w = sum(w for _, w in module_scores) or 1.0
        vals = [s for s, _ in module_scores]
        is_weighted = all(w > 0 for _, w in module_scores)
        if len(vals) >= 2 and is_weighted:
            hi = max(vals)
            lo = min(vals)
            spread = hi - lo
        else:
            spread = 0.0
        agree = 100.0 * (1.0 - spread / 200.0)
        _ = total_w
    else:
        agree = 0.0
    strength = min(abs(score) / 70.0, 1.0) * 100.0
    parts = {
        "coverage": round(_clamp(coverage_pct, 0.0, 100.0), 2),
        "agreement": round(_clamp(agree, 0.0, 100.0), 2),
        "strength": round(strength, 2),
        "track_record": round(_clamp(track_record, 0.0, 100.0), 2),
        "calibration": round(_clamp(calibration, 0.0, 100.0), 2),
    }
    conf = 0.25 * parts["coverage"] + 0.25 * parts["agreement"] + 0.15 * parts["strength"] + 0.20 * parts["track_record"] + 0.15 * parts["calibration"]
    conf = min(conf, coverage_pct + 10.0)
    return {"confidence": round(_clamp(conf, 0.0, 100.0), 2), "parts": parts}


def analyse_candles(
    instrument: Instrument,
    candles: Sequence[Candle],
    settings: dict[str, Any],
    *,
    as_of: str | None = None,
    held: bool = False,
    data_status: str | None = None,
    held_state: dict[str, Any] | None = None,
    ai_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the full pure pipeline and return a storable record dict."""
    held_state = held_state or {}
    is_crypto = instrument.market == "CRYPTO"
    required_groups = REQUIRED_GROUPS_CRYPTO if is_crypto else REQUIRED_GROUPS_STOCK
    currency = "USDT" if is_crypto else "INR"
    entry_price = candles[-1].close if candles else None
    as_of = as_of or (candles[-1].open_time.isoformat().replace("+00:00", "Z") if candles else None)

    base: dict[str, Any] = {
        "analysis_version": ANALYSIS_VERSION,
        "instrument_id": instrument.id,
        "symbol": instrument.symbol,
        "market": instrument.market,
        "currency": currency,
        "as_of": as_of,
        "entry": str(entry_price) if entry_price is not None else None,
        "score": None,
        "confidence": None,
        "confidence_parts": None,
        "coverage": 0.0,
        "module_scores": {},
        "weights_used": {},
        "missing_groups": list(required_groups),
        "probability": None,
        "ev": None,
        "break_even_pct": None,
        "risk_plan": None,
        "setup": None,
        "atr": None,
        "invalidation": None,
        "evidence": [],
        "ai": ai_context,
    }

    def finish_system(status: str, detail: str) -> dict[str, Any]:
        base["data_status"] = status
        base["score"] = None
        decision = decide(DecisionInput(held=held, market=instrument.market, data_status=status))
        record = dict(base)
        record["decision"] = decision.to_dict()
        record["label"] = decision.label
        record["reasons"] = decision.reasons
        record["rule_id"] = decision.rule_id
        record["explanation"] = explanation_record(decision, {**record, "invalidation": detail})
        return record

    if data_status in ("DATA_UNAVAILABLE", "INSUFFICIENT_DATA", "DATA_STALE"):
        return finish_system(data_status, "Refresh the data and run the scan again.")
    if len(candles) < MIN_HISTORY_BARS:
        return finish_system("INSUFFICIENT_DATA", "Load more daily price history for this instrument.")
    if entry_price is None or entry_price <= 0:
        return finish_system("DATA_UNAVAILABLE", "The price data is not valid.")

    tech = technical_score(candles, instrument.market)
    if tech["status"] != "OK":
        return finish_system("INSUFFICIENT_DATA", "Load more daily price history for this instrument.")

    # Technical data is always present. The AI layer adds model, market context and news groups when available.
    available_groups = ["technical"]
    module_scores: dict[str, float] = {"technical": float(tech["score"])}
    group_weights: dict[str, float] = {"technical": 0.35 if not is_crypto else 0.45}
    ai = ai_context if isinstance(ai_context, dict) else None
    ml_ctx = ai.get("ml") if ai else None
    ctx_ctx = ai.get("market_context") if ai else None
    news_ctx = ai.get("news") if ai else None
    if isinstance(ml_ctx, dict) and ml_ctx.get("score") is not None:
        available_groups.append("ml")
        module_scores["ml"] = float(ml_ctx["score"])
        group_weights["ml"] = 0.30
    if isinstance(ctx_ctx, dict) and ctx_ctx.get("score") is not None:
        available_groups.append("market_context")
        module_scores["market_context"] = float(ctx_ctx["score"])
        group_weights["market_context"] = 0.20
    if isinstance(news_ctx, dict) and int(news_ctx.get("count") or 0) > 0 and news_ctx.get("score") is not None:
        available_groups.append("sentiment")
        module_scores["sentiment"] = round(_clamp(float(news_ctx["score"]) * 100.0, -100.0, 100.0), 2)
        group_weights["sentiment"] = 0.15
    coverage = len(available_groups) / len(required_groups)
    missing = [g for g in required_groups if g not in available_groups]
    if len(module_scores) == 1:
        blended_score = float(tech["score"])
        weights_used: dict[str, float] = {"technical": 1.0}
    else:
        total_w = sum(group_weights[g] for g in available_groups) or 1.0
        weights_used = {g: round(group_weights[g] / total_w, 4) for g in available_groups}
        blended_score = round(sum(module_scores[g] * weights_used[g] for g in available_groups), 2)
    conf = compute_confidence(
        blended_score,
        [(module_scores[g], group_weights[g]) for g in available_groups],
        coverage * 100.0,
    )
    atr = Decimal(str(tech["atr"])) if tech["atr"] else None
    risk_cfg_settings = settings.get("risk", {})
    single_cap = risk_cfg_settings.get("single_crypto_cap_pct" if is_crypto else "single_stock_cap_pct")
    plan_cfg = PlanConfig(
        market=instrument.market,
        currency=currency,
        tick=instrument.tick_size,
        step=instrument.qty_step,
        min_qty=instrument.min_qty,
        min_value=instrument.min_value,
        capital=Decimal(risk_cfg_settings.get("capital_usdt" if is_crypto else "capital_inr", "1000" if is_crypto else "100000")),
        risk_pct=Decimal(risk_cfg_settings.get("risk_per_trade_pct", "0.5")),
        include_costs_in_budget=bool(risk_cfg_settings.get("include_costs_in_budget", False)),
        max_stop_pct=Decimal(risk_cfg_settings.get("crypto_max_stop_pct" if is_crypto else "stock_max_stop_pct", "10" if is_crypto else "8")),
        single_cap_pct=Decimal(single_cap) if single_cap is not None else None,
        heat_cap_pct=Decimal(risk_cfg_settings.get("heat_cap_pct", "6")),
        sector_cap_pct=Decimal(risk_cfg_settings.get("sector_cap_pct", "30")),
        crypto_cap_pct=Decimal(risk_cfg_settings.get("crypto_total_cap_pct", "25")),
    )
    resistances = None
    if tech["summary"]:
        levels = ind.resistance_levels(candles[:-1], lookback=60, pivot=3)
        resistances = [Decimal(str(x)) for x in levels] if levels else None
    plan = None
    if atr is not None and atr > 0:
        plan = build_plan(
            entry_price,
            atr,
            plan_cfg,
            structure_stop=Decimal(str(tech["structure_stop"])) if tech["structure_stop"] else None,
            resistances=resistances,
        )
    plan_ok = bool(plan and plan.get("actionable"))
    plan_reason = None if plan_ok else (plan or {}).get("reason", "STOP_TOO_WIDE_FOR_SAFE_SIZE")
    rr_primary = None
    net_rr = None
    targets = None
    stop_price = None
    if plan and plan.get("targets"):
        targets = plan["targets"]
        rr_primary = float(targets["rr_primary"])
        if plan.get("rr") and plan["rr"].get("net_rr_primary") is not None:
            net_rr = float(plan["rr"]["net_rr_primary"])
    if plan and plan.get("stop", {}).get("stop"):
        stop_price = plan["stop"]["stop"]

    score = blended_score
    confidence = float(conf["confidence"])
    base.update(
        {
            "score": score,
            "confidence": confidence,
            "confidence_parts": conf["parts"],
            "coverage": round(coverage, 4),
            "module_scores": module_scores,
            "weights_used": weights_used,
            "missing_groups": missing,
            "probability": None,
            "ev": None,
            "stress_ev": None,
            "break_even_pct": plan.get("break_even_pct") if plan else None,
            "risk_plan": plan,
            "setup": tech["setup"],
            "atr": str(atr) if atr is not None else None,
            "explanation": None,
        }
    )
    if stop_price:
        base["invalidation"] = f"A daily close below the stop at {stop_price} cancels the idea."
    elif tech["structure_stop"]:
        base["invalidation"] = f"A daily close below {tech['structure_stop']:.2f} cancels the idea."
    else:
        base["invalidation"] = "A new scan replaces this view when the data changes."
    evidence = tech["evidence"]
    if ai is None:
        evidence = evidence + [
            {
                "group": "data",
                "text": f"Only technical data is available ({int(coverage * 100)}% coverage). Fundamental, news and model checks are missing.",
                "value": str(round(coverage, 2)),
            }
        ]
    else:
        if isinstance(ml_ctx, dict) and ml_ctx.get("score") is not None:
            evidence = evidence + [
                {
                    "group": "ml",
                    "text": f"Model {ml_ctx.get('model_version')} gives an up probability of {float(ml_ctx.get('up_probability', 0)) * 100:.0f}% for {ml_ctx.get('horizon_bars')} sessions.",
                    "value": str(ml_ctx.get("score")),
                }
            ]
        if isinstance(ctx_ctx, dict) and ctx_ctx.get("score") is not None:
            evidence = evidence + [{"group": "market_context", "text": ctx_ctx.get("note") or "Market context.", "value": str(ctx_ctx.get("score"))}]
        if isinstance(news_ctx, dict) and int(news_ctx.get("count") or 0) > 0:
            evidence = evidence + [
                {
                    "group": "sentiment",
                    "text": f"News tone is {news_ctx.get('label')} from {news_ctx.get('count')} headlines (keyword score).",
                    "value": str(module_scores.get("sentiment")),
                }
            ]
        evidence = evidence + [
            {
                "group": "data",
                "text": f"Data coverage {int(round(coverage * 100))}%. Missing groups: {', '.join(missing) if missing else 'none'}.",
                "value": str(round(coverage, 2)),
            }
        ]
    base["evidence"] = evidence
    base["ai_summary"] = _ai_summary_lines(ai)

    decision = decide(
        DecisionInput(
            held=held,
            market=instrument.market,
            score=score,
            confidence=confidence,
            setup_ok=bool(tech["setup_ok"]),
            trigger_met=bool(tech["trigger_met"]),
            entry_zone_missed=bool(tech["entry_zone_missed"]),
            rr_primary=rr_primary,
            net_rr_primary=net_rr,
            risk_plan_ok=plan_ok,
            risk_reason=plan_reason,
            stop_hit=bool(held_state.get("stop_hit", False)),
            invalidation_hit=bool(held_state.get("invalidation_hit", False)),
            price_below_avg_cost=bool(held_state.get("price_below_avg_cost", False)),
            add_count=int(held_state.get("add_count", 0)),
            add_trigger_met=bool(held_state.get("add_trigger_met", False)),
            drawdown_block=bool(held_state.get("drawdown_block", False)),
            suitability_fail=instrument.status != "ACTIVE" and "INSTRUMENT_SUSPENDED" or None,
        )
    )

    sizing = plan.get("sizing") if plan and plan.get("sizing") else {}
    base["stop"] = stop_price
    base["target_1"] = targets["target_1"] if targets else None
    base["target_2"] = targets["target_2"] if targets else None
    base["rr_primary"] = targets["rr_primary"] if targets else None
    base["units"] = sizing.get("units") if sizing else None
    base["max_loss"] = sizing.get("max_loss_at_stop") if sizing else None
    base["costs_estimate"] = sizing.get("costs_estimate") if sizing else None
    base["entry_zone_low"] = str(tech["trigger_price"]) if tech.get("trigger_price") else None
    base["entry_zone_high"] = str(tech["entry_zone_high"]) if tech.get("entry_zone_high") else None
    base["delta"] = None

    base["decision"] = decision.to_dict()
    base["label"] = decision.label
    base["reasons"] = decision.reasons
    base["rule_id"] = decision.rule_id
    base["conviction"] = decision.conviction
    base["urgency"] = decision.urgency
    base["sub_flags"] = decision.sub_flags
    base["explanation"] = explanation_record(decision, base)
    base["data_status"] = "OK"
    return base
