"""AI Stock Picks service: daily discovery, permanent records, tracking and performance.

Reuses the existing scanner (scan_service.run_scan -> ai_service.analyse_instrument) and the
shared cost model. Picks are immutable rows: updates and outcomes are appended to history
tables. No data is fabricated: missing fundamentals and valuation data are reported as missing.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from ..core import picks as picks_core
from ..core.models import iso, utcnow
from ..core.money import D
from . import ai_service, profile_service, scan_service

TITLE_ORDER = picks_core.STRATEGY_ORDER
FINAL_OUTCOME_STATUSES = ("TARGET_1_HIT", "STOP_HIT", "EXPIRED", "ENTRY_MISSED", "SUPERSEDED", "CLOSED")
MARKET_CAP_NOTE = "Market capitalisation is not loaded in this release. The filter is shown for completeness and does not filter anything yet."
MANAGED_FUND_NOTE = "Prices are daily end-of-day closes from stored Yahoo Finance bars. Nothing here is live intraday data."


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


def _now() -> str:
    return iso(utcnow())


def _load(value: Any, default: Any) -> Any:
    if value in (None, ""):
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _latest_candle_date(db: Any) -> str | None:
    row = db.query_one("SELECT MAX(open_time) AS t FROM candles WHERE source='YAHOO' AND timeframe='1d'")
    return row["t"] if row and row.get("t") else None


def _currency(market: str) -> str:
    return "USDT" if market == "CRYPTO" else "INR"


def _dividend_ttm(db: Any, instrument_id: str, last_day: str) -> float:
    """Sum of stored cash dividends with ex-date in the 12 months up to the last stored bar."""
    try:
        cutoff = f"{int(last_day[:4]) - 1}{last_day[4:10]}"
    except (TypeError, ValueError):
        return 0.0
    rows = db.query(
        "SELECT value FROM corporate_actions WHERE instrument_id=? AND action_type='DIVIDEND' AND ex_date > ? AND ex_date <= ?",
        (instrument_id, cutoff, last_day[:10]),
    )
    total = 0.0
    for r in rows:
        try:
            total += float(r["value"])
        except (TypeError, ValueError):
            continue
    return round(total, 4)


def _trend_details(f: dict[str, Any]) -> tuple[str, str]:
    p, s20, s50, s200 = f.get("price"), f.get("sma20"), f.get("sma50"), f.get("sma200")
    if p and s20 and s50 and s200 and p > s20 > s50 > s200:
        return "UP", "Strong uptrend: price above the 20-, 50- and 200-session averages, stacked in order."
    if p and s50 and s200 and p > s50 > s200:
        return "UP", "Uptrend: price above the 50- and 200-session averages, with the 50 above the 200."
    if p and s20 and s50 and s200 and p < s20 < s50 < s200:
        return "DOWN", "Strong downtrend: price below the 20-, 50- and 200-session averages, stacked downward."
    if p and s50 and p < s50 and (s200 is None or p < s200):
        return "DOWN", "Downtrend: price below the 50- and 200-session averages."
    return "SIDEWAYS", "Mixed or sideways trend: price is not clearly above or below its averages."


_RISK_RANK = {"LOW": 0, "LOW-MEDIUM": 1, "MEDIUM": 2, "MEDIUM-HIGH": 3, "HIGH": 4, "VERY_HIGH": 5}


def _risk_level(strategy: str, f: dict[str, Any]) -> str:
    base = picks_core.STRATEGIES.get(strategy, {}).get("risk_level", "MEDIUM")
    vol = {"LOW": "LOW", "MEDIUM": "MEDIUM", "HIGH": "HIGH", "VERY_HIGH": "VERY_HIGH"}.get(_vol_risk(f), "MEDIUM")
    return vol if _RISK_RANK.get(vol, 0) > _RISK_RANK.get(base, 0) else base


def _vol_risk(f: dict[str, Any]) -> str:
    atr = f.get("atr") or 0.0
    price = f.get("price") or 0.0
    pct = (atr / price * 100.0) if price else 0.0
    if pct >= 3.0:
        return "VERY_HIGH"
    if pct >= 2.0:
        return "HIGH"
    if pct >= 1.0:
        return "MEDIUM"
    return "LOW"


def _base_pick_row(inst: Any, rec: dict[str, Any], facts: dict[str, Any], verdict: dict[str, Any], regime: str | None) -> dict[str, Any]:
    """Build the immutable pick record (without DB ids) from analysis, facts and the verdict."""
    action = verdict["action"]
    strategy = verdict["strategy"]
    spec = picks_core.STRATEGIES[strategy]
    price = float(facts.get("price") or rec.get("entry") or 0.0)
    atr = facts.get("atr")
    stop = rec.get("stop")
    t1 = rec.get("target_1")
    t2 = rec.get("target_2")
    stop_f = float(stop) if stop not in (None, "") else None
    t1_f = float(t1) if t1 not in (None, "") else None
    t2_f = float(t2) if t2 not in (None, "") else None
    risk = picks_core.risk_metrics(price, stop_f, t1_f, t2_f, market=inst.market) if action != "AVOID" else {}
    entry_low = entry_high = None
    if action in ("BUY", "WATCH"):
        entry_low, entry_high = picks_core.entry_range(price, atr, float(inst.tick_size or "0.05"), stop_f)
    trend_code, trend_text = _trend_details(facts)
    texts = picks_core.build_texts(
        symbol=inst.symbol,
        strategy=strategy,
        action=action,
        rec={**rec, "blockers": verdict.get("blockers", [])},
        facts=facts,
        risk=risk,
        entry_low=entry_low,
        entry_high=entry_high,
        stop=stop_f,
        t1=t1_f,
        t2=t2_f,
        horizon_text=spec["horizon_text"],
        regime=regime,
        regime_text=None,
    )
    ai = rec.get("ai") if isinstance(rec.get("ai"), dict) else {}
    forecasts = []
    for fc in ai.get("forecasts") or []:
        forecasts.append(
            {
                "horizon_bars": fc.get("horizon_bars"),
                "horizon_label": fc.get("horizon_label"),
                "direction_bias": fc.get("direction_bias"),
                "expected_return_pct": fc.get("expected_return_pct"),
                "up_probability": fc.get("up_probability"),
                "calibrated": fc.get("calibrated"),
                "calibration_error": fc.get("calibration_error"),
                "model_version": fc.get("model_version"),
                "algorithm": fc.get("algorithm"),
                "promoted": fc.get("promoted"),
            }
        )
    promoted_versions = [fc["model_version"] for fc in forecasts if fc.get("promoted")]
    category_list = list(verdict.get("categories") or [strategy])
    if strategy not in category_list:
        category_list.insert(0, strategy)
    conviction = picks_core.conviction_score(action, rec, facts)
    return {
        "instrument_id": inst.id,
        "symbol": inst.symbol,
        "name": inst.name,
        "sector": inst.sector,
        "strategy": strategy,
        "categories": category_list,
        "is_best": 0,
        "action": action,
        "tracked_kind": verdict["tracked_kind"],
        "conviction": conviction,
        "combined_score": float(rec["score"]) if rec.get("score") is not None else None,
        "confidence": float(rec["confidence"]) if rec.get("confidence") is not None else None,
        "coverage": float(rec["coverage"]) if rec.get("coverage") is not None else None,
        "analysis_label": rec.get("label"),
        "rule_id": rec.get("rule_id"),
        "price_at_pick": str(round(price, 4)),
        "data_as_of": str(rec.get("as_of") or "")[:10],
        "market_regime": regime,
        "entry_low": str(entry_low) if entry_low is not None else None,
        "entry_high": str(entry_high) if entry_high is not None else None,
        "stop": str(stop) if stop not in (None, "") else None,
        "target_1": str(t1) if t1 not in (None, "") else None,
        "target_2": str(t2) if t2 not in (None, "") else None,
        "rr_gross": risk.get("rr_gross"),
        "rr_net": risk.get("rr_net"),
        "risk_pct": risk.get("risk_pct"),
        "downside_pct": risk.get("downside_pct"),
        "holding_period": spec["horizon_text"],
        "horizon_bars": int(spec["horizon_bars"] or 20),
        "horizon_bucket": spec["horizon_bucket"] or "SWING",
        "risk_level": _risk_level(strategy, facts),
        "trend": trend_code,
        "technical_trend": trend_text,
        "fundamental_quality": picks_core.FUNDAMENTAL_TEXT,
        "dividend_yield_pct": facts.get("div_yield"),
        "thesis": texts["thesis"],
        "why_selected": texts["why_selected"],
        "expectation": texts["expectation"],
        "what_could_go_wrong": texts["what_could_go_wrong"],
        "entry_conditions": texts["entry_conditions"],
        "invalidation": texts["invalidation"],
        "costs": {
            "round_trip_estimate_pct": risk.get("cost_estimate_pct"),
            "downside_incl_costs_pct": risk.get("downside_pct"),
            "target_1_net_pct": risk.get("target_1_net_pct"),
            "target_2_net_pct": risk.get("target_2_net_pct"),
            "note": "Cost estimates use the shared India equity delivery cost preset plus slippage on about Rs 1,00,000 notional. Real fills can be worse.",
        },
        "evidence": {
            "reasons": verdict.get("reasons", []),
            "blockers": verdict.get("blockers", []),
            "module_scores": rec.get("module_scores") or {},
            "group_weights": rec.get("weights_used") or {},
            "missing_groups": rec.get("missing_groups") or [],
            "coverage": rec.get("coverage"),
            "analysis_label": rec.get("label"),
            "analysis_explanation": (rec.get("explanation") or {}).get("text"),
        },
        "indicators": {
            "rsi14": facts.get("rsi"),
            "adx14": facts.get("adx"),
            "macd_hist": facts.get("macd_hist"),
            "sma20": facts.get("sma20"),
            "sma50": facts.get("sma50"),
            "sma200": facts.get("sma200"),
            "atr": facts.get("atr"),
            "high_52w": facts.get("high_52w"),
            "low_52w": facts.get("low_52w"),
            "range_pos_52w": facts.get("pos52"),
            "volume_z": facts.get("volume_z"),
            "high_20": facts.get("high_20"),
            "low_20": facts.get("low_20"),
            "low_60": facts.get("low_60"),
            "return_1w_pct": facts.get("ret_1w"),
            "return_1m_pct": facts.get("ret_1m"),
            "return_3m_pct": facts.get("ret_3m"),
            "return_1y_pct": facts.get("ret_1y"),
            "return_3y_pct": facts.get("ret_3y"),
            "relative_strength_20d_pct": facts.get("rs20"),
            "sector_change_1m_pct": facts.get("sector_change_1m_pct"),
            "dividend_yield_pct": facts.get("div_yield"),
            "dividend_ttm": facts.get("div_ttm"),
        },
        "news": {
            "label": facts.get("news_label"),
            "score": facts.get("news_score"),
            "count": facts.get("news_count"),
            "note": "Keyword tone from stored Google News RSS headlines. Rough, not a forecast.",
        },
        "model": {
            "forecasts": forecasts,
            "promoted_versions": promoted_versions,
            "note": "Only models that passed the promotion checks on unseen test data enter the score. Unpromoted research forecasts are shown with a label and do not change the score.",
        },
    }


def _insert_pick(db: Any, run_id: str, row: dict[str, Any], *, previous_pick_id: str | None = None, change_note: str | None = None, created_at: str | None = None) -> str:
    pick_id = _id("pick")
    db.execute(
        """
        INSERT INTO stock_picks (
            id, run_id, instrument_id, symbol, name, sector, strategy, categories_json, is_best, action,
            tracked_kind, conviction, combined_score, confidence, coverage, analysis_label, rule_id,
            price_at_pick, data_as_of, market_regime, entry_low, entry_high, stop, target_1, target_2,
            rr_gross, rr_net, risk_pct, downside_pct, holding_period, horizon_bars, horizon_bucket,
            risk_level, trend, technical_trend, fundamental_quality, dividend_yield_pct, thesis,
            why_selected, expectation, what_could_go_wrong, entry_conditions, invalidation,
            costs_json, evidence_json, indicators_json, news_json, model_json, previous_pick_id,
            change_note, created_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            pick_id,
            run_id,
            row.get("instrument_id"),
            row["symbol"],
            row["name"],
            row.get("sector"),
            row["strategy"],
            json.dumps(row.get("categories") or []),
            int(row.get("is_best") or 0),
            row["action"],
            row["tracked_kind"],
            row["conviction"],
            row.get("combined_score"),
            row.get("confidence"),
            row.get("coverage"),
            row.get("analysis_label"),
            row.get("rule_id"),
            row["price_at_pick"],
            row["data_as_of"],
            row.get("market_regime"),
            row.get("entry_low"),
            row.get("entry_high"),
            row.get("stop"),
            row.get("target_1"),
            row.get("target_2"),
            row.get("rr_gross"),
            row.get("rr_net"),
            row.get("risk_pct"),
            row.get("downside_pct"),
            row["holding_period"],
            int(row.get("horizon_bars") or 20),
            row["horizon_bucket"],
            row["risk_level"],
            row.get("trend"),
            row.get("technical_trend"),
            row["fundamental_quality"],
            row.get("dividend_yield_pct"),
            row["thesis"],
            row["why_selected"],
            row["expectation"],
            row["what_could_go_wrong"],
            row["entry_conditions"],
            row["invalidation"],
            json.dumps(row.get("costs") or {}),
            json.dumps(row.get("evidence") or {}),
            json.dumps(row.get("indicators") or {}),
            json.dumps(row.get("news") or {}),
            json.dumps(row.get("model") or {}),
            previous_pick_id,
            change_note,
            created_at or _now(),
        ),
    )
    return pick_id


def _insert_outcome(db: Any, pick_id: str, result: dict[str, Any]) -> str:
    oid = _id("pout")
    db.execute(
        """
        INSERT INTO pick_outcomes (id, pick_id, evaluated_at, data_as_of, status, outcome, exit_date, exit_price,
            bars_held, return_pct, net_return_pct, r_multiple, mfe_pct, mae_pct, current_price,
            current_return_pct, entry_touched, note)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            oid,
            pick_id,
            _now(),
            result.get("data_as_of") or "",
            result.get("status") or "ACTIVE",
            result.get("outcome") or "OPEN",
            result.get("exit_date"),
            str(result["exit_price"]) if result.get("exit_price") is not None else None,
            result.get("bars_held"),
            result.get("return_pct"),
            result.get("net_return_pct"),
            result.get("r_multiple"),
            result.get("mfe_pct"),
            result.get("mae_pct"),
            str(result["current_price"]) if result.get("current_price") is not None else None,
            result.get("current_return_pct"),
            1 if result.get("entry_touched") else (0 if result.get("entry_touched") is False else None),
            result.get("note") or "",
        ),
    )
    return oid


def _insert_update(db: Any, pick_id: str, update_type: str, reason: str, *, old: Any = None, new: Any = None, price: Any = None, data_as_of: str | None = None) -> str:
    uid = _id("pupd")
    db.execute(
        "INSERT INTO pick_updates (id, pick_id, update_type, old_json, new_json, reason, price, data_as_of) VALUES (?,?,?,?,?,?,?,?)",
        (
            uid,
            pick_id,
            update_type,
            json.dumps(old) if old is not None else None,
            json.dumps(new) if new is not None else None,
            reason,
            str(price) if price not in (None, "") else None,
            data_as_of,
        ),
    )
    return uid


def _bars_after(db: Any, instrument_id: str | None, after_day: str) -> list[dict[str, Any]]:
    if not instrument_id:
        return []
    candles = scan_service.load_candles(db, instrument_id)
    out: list[dict[str, Any]] = []
    for c in candles:
        day = c.open_time.strftime("%Y-%m-%d")
        if day > after_day[:10]:
            out.append({"date": day, "high": float(c.high), "low": float(c.low), "close": float(c.close)})
    return out


def _pick_for_eval(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "price_at_pick": row["price_at_pick"],
        "stop": row.get("stop"),
        "target_1": row.get("target_1"),
        "target_2": row.get("target_2"),
        "entry_high": row.get("entry_high"),
        "horizon_bars": row.get("horizon_bars"),
        "tracked_kind": row.get("tracked_kind"),
        "action": row.get("action"),
        "data_as_of": row.get("data_as_of"),
    }


def _latest_outcome(db: Any, pick_id: str) -> dict[str, Any] | None:
    return db.query_one("SELECT * FROM pick_outcomes WHERE pick_id=? ORDER BY rowid DESC LIMIT 1", (pick_id,))


def _closing_result(row: dict[str, Any], bars: list[dict[str, Any]], status: str, note: str) -> dict[str, Any]:
    """Result at the latest available close for a pick that is being closed by a newer run."""
    entry = float(row["price_at_pick"])
    latest_close = float(bars[-1]["close"]) if bars else entry
    gross = round((latest_close / entry - 1.0) * 100.0, 2)
    kind = row.get("tracked_kind")
    net = picks_core.round_trip_net_pct("IN_STOCK", entry, latest_close) if kind == "SETUP" else gross
    net = round(net, 2)
    highs = [float(b["high"]) for b in bars] or [entry]
    lows = [float(b["low"]) for b in bars] or [entry]
    if kind == "SETUP":
        mfe = round((max(highs) - entry) / entry * 100.0, 2)
        mae = round((min(lows) - entry) / entry * 100.0, 2)
    else:
        mfe = round((entry - min(lows)) / entry * 100.0, 2)
        mae = round((max(highs) - entry) / entry * 100.0, 2)
    if kind == "SETUP":
        outcome = "SUCCESS" if net > 0 else ("FAILURE" if net < 0 else "NEUTRAL")
    elif kind == "AVOID":
        outcome = "SUCCESS" if gross < 0 else "FAILURE"
    else:
        outcome = "NEUTRAL"
    risk_pct = (entry - float(row["stop"])) / entry * 100.0 if row.get("stop") and float(row["stop"]) < entry else None
    return {
        "status": status,
        "outcome": outcome,
        "exit_date": bars[-1]["date"] if bars else str(row.get("data_as_of") or "")[:10],
        "exit_price": round(latest_close, 2),
        "bars_held": len(bars),
        "return_pct": gross,
        "net_return_pct": net,
        "r_multiple": round(net / risk_pct, 2) if (kind == "SETUP" and risk_pct) else None,
        "mfe_pct": mfe,
        "mae_pct": mae,
        "current_price": round(latest_close, 2),
        "current_return_pct": gross,
        "entry_touched": None,
        "data_as_of": bars[-1]["date"] if bars else str(row.get("data_as_of") or "")[:10],
        "note": note,
    }


# ---------------------------------------------------------------- evaluation


def evaluate_open_picks(db: Any) -> dict[str, Any]:
    """Evaluate open picks against daily bars stored after each pick date. Append-only."""
    rows = db.query(
        """
        SELECT p.* FROM stock_picks p
        WHERE p.tracked_kind IN ('SETUP','AVOID','HOLDING')
          AND COALESCE((SELECT o.status FROM pick_outcomes o WHERE o.pick_id = p.id ORDER BY o.rowid DESC LIMIT 1), 'ACTIVE') = 'ACTIVE'
        ORDER BY p.rowid
        """
    )
    evaluated = 0
    updated = 0
    decided = 0
    for row in rows:
        if not row.get("instrument_id"):
            continue
        evaluated += 1
        bars = _bars_after(db, row["instrument_id"], row["data_as_of"])
        if not bars:
            continue
        result = picks_core.evaluate_pick(_pick_for_eval(row), bars, market="IN_STOCK")
        latest = _latest_outcome(db, row["id"])
        new_data = (result.get("data_as_of") or "") > (latest.get("data_as_of") or "") if latest else True
        status_changed = bool(latest and (latest.get("status") != result.get("status") or latest.get("outcome") != result.get("outcome")))
        mfe_changed = bool(latest and (abs(float(latest.get("mfe_pct") or 0) - float(result.get("mfe_pct") or 0)) >= 0.05 or abs(float(latest.get("mae_pct") or 0) - float(result.get("mae_pct") or 0)) >= 0.05))
        cur_changed = bool(latest and abs(float(latest.get("current_price") or 0) - float(result.get("current_price") or 0)) >= 0.005)
        if latest is None or status_changed or new_data or mfe_changed or cur_changed:
            _insert_outcome(db, row["id"], result)
            updated += 1
            if status_changed and result.get("status") in FINAL_OUTCOME_STATUSES:
                decided += 1
    return {"evaluated": evaluated, "updated": updated, "decided": decided}


# ---------------------------------------------------------------- refresh


def _material_changes(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """Material changes that justify a new pick row (old rows are never edited)."""
    changes: list[str] = []
    if old.get("action") != new.get("action"):
        changes.append(f"action changed from {old.get('action')} to {new.get('action')}")
    if old.get("strategy") != new.get("strategy"):
        changes.append(f"strategy changed from {old.get('strategy')} to {new.get('strategy')}")
    if old.get("tracked_kind") != new.get("tracked_kind"):
        changes.append("pick type changed")
    for key, label in (("stop", "stop"), ("target_1", "first target"), ("target_2", "second target")):
        a, b = old.get(key), new.get(key)
        if a in (None, "") and b in (None, ""):
            continue
        if a in (None, "") != (b in (None, "")):
            changes.append(f"{label} added or removed")
            continue
        try:
            av, bv = float(a), float(b)
        except (TypeError, ValueError):
            continue
        if av > 0 and abs(bv - av) / av > 0.02:
            changes.append(f"{label} moved from {av:.2f} to {bv:.2f}")
    return changes


def _row_for_db(row: dict[str, Any]) -> dict[str, Any]:
    return {**row, "categories_json": json.dumps(row.get("categories") or [])}


def refresh_picks(db: Any, settings: dict[str, Any], *, run_scan_first: bool = True) -> dict[str, Any]:
    """Evaluate open picks, run the shared scanner, build and store the new pick run.

    Old picks are never changed. Unchanged views stay on their original pick row; material
    changes create a new row linked by previous_pick_id and append history events.
    """
    from . import screener_service  # local import to avoid a circular module import

    eval_summary = evaluate_open_picks(db)
    scan_summary = None
    if run_scan_first:
        scan_summary = scan_service.run_scan(db, settings, return_records=True)
        records = scan_summary.pop("records", [])
    else:
        records = []
        for inst in scan_service.load_instruments(db):
            meta = inst.metadata or {}
            if inst.market != "IN_STOCK" or meta.get("asset_class") != "STOCK" or meta.get("demo"):
                continue
            candles = scan_service.load_candles(db, inst.id)
            if not candles:
                continue
            rec = ai_service.analyse_instrument(db, inst, settings, held=False, live=False)
            records.append({"record": rec, "instrument": inst, "candles": candles})

    regime_info = screener_service.market_regime(db)
    regime = regime_info.get("regime") if regime_info else None
    sector_rows = {s["sector"]: s for s in screener_service.sector_performance(db)}
    run_id = _id("pkrun")
    created_at = _now()
    proposed: list[dict[str, Any]] = []
    universe = 0
    analysed = 0
    eligible: dict[str, dict[str, Any]] = {}
    for item in records:
        inst = item["instrument"]
        meta = inst.metadata or {}
        if inst.market != "IN_STOCK" or meta.get("asset_class") != "STOCK" or meta.get("demo"):
            continue
        universe += 1
        rec = item["record"]
        candles = item.get("candles") or []
        if rec.get("data_status") != "OK" or not candles:
            continue
        analysed += 1
        eligible[inst.id] = item
        last_day = candles[-1].open_time.strftime("%Y-%m-%d")
        dividend_ttm = _dividend_ttm(db, inst.id, last_day)
        sec = sector_rows.get(inst.sector or "") or {}
        facts = picks_core.facts_from_candles(candles, rec, dividend_ttm=dividend_ttm, sector_change_1m_pct=sec.get("return_1m_pct"))
        verdict = picks_core.assess_candidate(rec, facts, regime)
        if not verdict:
            continue
        proposed.append(_base_pick_row(inst, rec, facts, verdict, regime))

    # Best opportunities: top conviction buy/watch setups, a variable number, never forced.
    setups = sorted([p for p in proposed if p["tracked_kind"] == "SETUP" and p["action"] in ("BUY", "WATCH")], key=lambda p: (-p["conviction"], p["symbol"]))
    best = [p for p in setups if p["conviction"] >= 55.0][:5]
    for p in best:
        p["is_best"] = 1
        if "TODAYS_BEST" not in p["categories"]:
            p["categories"].insert(0, "TODAYS_BEST")

    # Holdings needing attention (separate from new-purchase setups).
    holding_rows = _holding_attention_rows(db, settings, regime, sector_rows, eligible)
    proposed.extend(holding_rows)

    # Previous open picks (latest outcome is missing or ACTIVE).
    open_rows = db.query(
        """
        SELECT p.*, COALESCE((SELECT o.status FROM pick_outcomes o WHERE o.pick_id = p.id ORDER BY o.rowid DESC LIMIT 1), 'ACTIVE') AS last_status
        FROM stock_picks p ORDER BY p.rowid
        """
    )
    prior_open: dict[str, dict[str, Any]] = {}
    for r in open_rows:
        if r.get("last_status") != "ACTIVE":
            continue
        key = f"{r['symbol']}:HOLDING" if r["tracked_kind"] == "HOLDING" else f"{r['symbol']}:MARKET"
        prior_open[key] = r  # latest row wins (rows are ordered by rowid)

    inserted = 0
    kept = 0
    superseded = 0
    matched: set[str] = set()
    new_pick_ids: list[str] = []
    latest_bars_cache: dict[str, list[dict[str, Any]]] = {}
    # Insert the run first so picks can reference it.
    db.execute(
        "INSERT INTO pick_runs (id, created_at, data_as_of, market_regime, regime_text, universe, analysed, counts_json, scan_run_id, note) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (run_id, created_at, (_latest_candle_date(db) or "")[:10] or None, regime, regime_info.get("text"), universe, analysed, "{}", scan_summary.get("run_id") if scan_summary else None, picks_core.DATA_FRESHNESS_NOTE),
    )
    try:
        for row in proposed:
            key = f"{row['symbol']}:HOLDING" if row["tracked_kind"] == "HOLDING" else f"{row['symbol']}:MARKET"
            matched.add(key)
            prior = prior_open.get(key)
            if prior:
                changes = _material_changes(prior, row)
                if not changes:
                    kept += 1
                    continue
                note = "Superseded by a newer pick: " + "; ".join(changes) + "."
                new_id = _insert_pick(db, run_id, row, previous_pick_id=prior["id"], change_note=note, created_at=created_at)
                inserted += 1
                superseded += 1
                new_pick_ids.append(new_id)
                bars = latest_bars_cache.setdefault(prior["symbol"], _bars_after(db, prior.get("instrument_id"), prior["data_as_of"]))
                _insert_update(db, prior["id"], "SUPERSEDED", note, old={"action": prior["action"], "strategy": prior["strategy"], "stop": prior["stop"], "target_1": prior["target_1"], "target_2": prior["target_2"]}, new={"pick_id": new_id, "action": row["action"], "strategy": row["strategy"], "stop": row["stop"], "target_1": row["target_1"], "target_2": row["target_2"]}, price=row["price_at_pick"], data_as_of=row["data_as_of"])
                _insert_outcome(db, prior["id"], _closing_result(prior, bars, "SUPERSEDED", note))
            else:
                new_id = _insert_pick(db, run_id, row, created_at=created_at)
                inserted += 1
                new_pick_ids.append(new_id)
            _insert_outcome(db, new_id, {"status": "ACTIVE", "outcome": "OPEN", "data_as_of": row["data_as_of"], "current_price": row["price_at_pick"], "current_return_pct": 0.0, "mfe_pct": 0.0, "mae_pct": 0.0, "note": "New pick. Tracking starts from the next stored bar."})
        # Close prior open picks that no longer meet any rule.
        dropped = 0
        for key, prior in prior_open.items():
            if key in matched:
                continue
            reason = "Closed: the stock no longer meets the rules for any category in the newest scan."
            bars = _bars_after(db, prior.get("instrument_id"), prior["data_as_of"])
            close_price = bars[-1]["close"] if bars else float(prior["price_at_pick"])
            _insert_update(db, prior["id"], "DROPPED", reason, old={"action": prior["action"], "strategy": prior["strategy"]}, new=None, price=close_price, data_as_of=(bars[-1]["date"] if bars else str(prior["data_as_of"])[:10]))
            _insert_outcome(db, prior["id"], _closing_result(prior, bars, "CLOSED", reason))
            dropped += 1
        by_action: dict[str, int] = {}
        by_strategy: dict[str, int] = {}
        for row in proposed:
            by_action[row["action"]] = by_action.get(row["action"], 0) + 1
            by_strategy[row["strategy"]] = by_strategy.get(row["strategy"], 0) + 1
        counts = {
            "proposed": len(proposed),
            "setups": sum(1 for r in proposed if r["tracked_kind"] == "SETUP"),
            "buys": sum(1 for r in proposed if r["action"] == "BUY"),
            "watches": sum(1 for r in proposed if r["action"] == "WATCH"),
            "avoids": sum(1 for r in proposed if r["action"] == "AVOID"),
            "holdings_attention": sum(1 for r in proposed if r["tracked_kind"] == "HOLDING"),
            "best": sum(1 for r in proposed if r.get("is_best")),
            "by_action": by_action,
            "by_strategy": by_strategy,
            "new_picks": inserted,
            "kept_picks": kept,
            "superseded": superseded,
            "closed": dropped,
        }
        # pick_runs is not append-only; store final counts on the run row.
        db.execute("UPDATE pick_runs SET counts_json=? WHERE id=?", (json.dumps(counts), run_id))
    except Exception:
        raise
    return {
        "run_id": run_id,
        "status": "DONE",
        "created_at": created_at,
        "data_as_of": (_latest_candle_date(db) or "")[:10],
        "market_regime": regime,
        "regime_text": regime_info.get("text"),
        "universe": universe,
        "analysed": analysed,
        "counts": counts,
        "evaluation": eval_summary,
        "scan": {"run_id": scan_summary.get("run_id"), "labels": scan_summary.get("labels"), "errors": scan_summary.get("errors")} if scan_summary else None,
        "data_freshness": picks_core.DATA_FRESHNESS,
        "note": picks_core.DATA_FRESHNESS_NOTE,
    }


def _holding_attention_rows(
    db: Any,
    settings: dict[str, Any],
    regime: str | None,
    sector_rows: dict[str, Any],
    eligible: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build HOLDING picks for Indian stock holdings whose AI view needs attention."""
    holdings = [h for h in profile_service._holding_rows(db) if h.get("instrument_id") and h.get("asset_class") == "STOCK"]
    if not holdings:
        return []
    out: list[dict[str, Any]] = []
    for h in holdings:
        inst_row = db.query_one("SELECT * FROM instruments WHERE id=?", (h["instrument_id"],))
        if not inst_row:
            continue
        inst = scan_service.row_to_instrument(inst_row)
        if (inst.metadata or {}).get("demo"):
            continue
        item = eligible.get(inst.id)
        if item:
            rec, candles = item["record"], item["candles"]
        else:
            candles = scan_service.load_candles(db, inst.id)
            if not candles:
                continue
            rec = ai_service.analyse_instrument(db, inst, settings, held=True, live=False)
        if rec.get("data_status") != "OK" or not candles:
            continue
        label = rec.get("label") or ""
        score = float(rec.get("score") or 0.0)
        action = {"SELL": "EXIT", "PARTIAL SELL": "REDUCE"}.get(label, "HOLD")
        if action == "HOLD" and not (score < 0 or label in ("NO TRADE", "IGNORE")):
            continue
        last_day = candles[-1].open_time.strftime("%Y-%m-%d")
        facts = picks_core.facts_from_candles(candles, rec, dividend_ttm=_dividend_ttm(db, inst.id, last_day), sector_change_1m_pct=(sector_rows.get(inst.sector or "") or {}).get("return_1m_pct"))
        if facts.get("price") is None:
            continue
        facts["score"] = score
        avg = float(D(h["avg_cost"]))
        price = float(facts["price"])
        pnl_pct = round((price / avg - 1.0) * 100.0, 2) if avg else None
        stop_f = float(rec["stop"]) if rec.get("stop") not in (None, "") else None
        t1_f = float(rec["target_1"]) if rec.get("target_1") not in (None, "") else None
        t2_f = float(rec["target_2"]) if rec.get("target_2") not in (None, "") else None
        risk = picks_core.risk_metrics(price, stop_f, t1_f, t2_f, market=inst.market)
        trend_code, trend_text = _trend_details(facts)
        why = (
            f"You hold {h['quantity']} {inst.symbol} at an average cost of {avg:,.2f} (current P&L {pnl_pct:+.2f}%). "
            f"The AI view is {label} with blended score {score:.1f}: "
            + ((rec.get('explanation') or {}).get('text', '').split('\n')[0] if rec.get('explanation') else '')
        )
        thesis = " ".join(t for t in [f"Price {price:,.2f}.", facts_text_short(facts), f"AI view {label}; holding action {action}."] if t)
        expectation = {
            "EXIT": "The view is clearly weak. Consider closing the holding and protecting the remaining capital. Keep the levels below as reference, not as a promise.",
            "REDUCE": "The view weakened. Consider selling part of the holding and keeping the rest with a stop. Keep the levels below as reference.",
            "HOLD": "No strong reason to add or sell right now. Watch the level below; a weakening view can change the action in the next run.",
        }[action]
        risk_txt = (
            f"A stop-loss at {stop_f:,.2f} is a plan level, not a cap on loss. Prices can gap below it. "
            if stop_f
            else ""
        ) + "Company fundamentals are not loaded. News tone is a keyword count. The broad market can pull the stock down."
        cost_json = {
            "round_trip_estimate_pct": risk.get("cost_estimate_pct"),
            "downside_incl_costs_pct": risk.get("downside_pct"),
            "note": "Holding actions are not new trades. Cost figures are estimates for a fresh round trip on about Rs 1,00,000 notional.",
        }
        out.append(
            {
                "instrument_id": inst.id,
                "symbol": inst.symbol,
                "name": inst.name,
                "sector": inst.sector,
                "strategy": "HOLDINGS_ATTENTION",
                "categories": ["HOLDINGS_ATTENTION"],
                "is_best": 0,
                "action": action,
                "tracked_kind": "HOLDING",
                "conviction": picks_core.conviction_score(action if action != "HOLD" else "WATCH", rec, facts),
                "combined_score": score,
                "confidence": float(rec["confidence"]) if rec.get("confidence") is not None else None,
                "coverage": float(rec["coverage"]) if rec.get("coverage") is not None else None,
                "analysis_label": label,
                "rule_id": rec.get("rule_id"),
                "price_at_pick": str(round(price, 4)),
                "data_as_of": last_day,
                "market_regime": regime,
                "entry_low": None,
                "entry_high": None,
                "stop": str(rec["stop"]) if rec.get("stop") not in (None, "") else None,
                "target_1": str(rec["target_1"]) if rec.get("target_1") not in (None, "") else None,
                "target_2": str(rec["target_2"]) if rec.get("target_2") not in (None, "") else None,
                "rr_gross": risk.get("rr_gross"),
                "rr_net": risk.get("rr_net"),
                "risk_pct": risk.get("risk_pct"),
                "downside_pct": risk.get("downside_pct"),
                "holding_period": "Review now. Review again on the next picks refresh.",
                "horizon_bars": 20,
                "horizon_bucket": "SWING",
                "risk_level": _risk_level("HOLDINGS_ATTENTION", facts),
                "trend": trend_code,
                "technical_trend": trend_text,
                "fundamental_quality": picks_core.FUNDAMENTAL_TEXT,
                "dividend_yield_pct": facts.get("div_yield"),
                "thesis": thesis,
                "why_selected": why,
                "expectation": expectation,
                "what_could_go_wrong": risk_txt,
                "entry_conditions": "No new purchase. This is an action for a holding you already own in Portfolio.",
                "invalidation": rec.get("invalidation") or "A daily close below the reference stop would weaken the view further.",
                "costs": cost_json,
                "evidence": {
                    "reasons": rec.get("reasons") or [],
                    "blockers": [],
                    "module_scores": rec.get("module_scores") or {},
                    "group_weights": rec.get("weights_used") or {},
                    "missing_groups": rec.get("missing_groups") or [],
                    "coverage": rec.get("coverage"),
                    "analysis_label": label,
                    "analysis_explanation": (rec.get("explanation") or {}).get("text"),
                    "holding_quantity": h["quantity"],
                    "holding_avg_cost": h["avg_cost"],
                    "holding_pnl_pct": pnl_pct,
                },
                "indicators": {
                    "rsi14": facts.get("rsi"),
                    "adx14": facts.get("adx"),
                    "macd_hist": facts.get("macd_hist"),
                    "sma20": facts.get("sma20"),
                    "sma50": facts.get("sma50"),
                    "sma200": facts.get("sma200"),
                    "atr": facts.get("atr"),
                    "high_52w": facts.get("high_52w"),
                    "low_52w": facts.get("low_52w"),
                    "range_pos_52w": facts.get("pos52"),
                    "volume_z": facts.get("volume_z"),
                    "return_1w_pct": facts.get("ret_1w"),
                    "return_1m_pct": facts.get("ret_1m"),
                    "return_3m_pct": facts.get("ret_3m"),
                    "return_1y_pct": facts.get("ret_1y"),
                    "relative_strength_20d_pct": facts.get("rs20"),
                },
                "news": {"label": facts.get("news_label"), "score": facts.get("news_score"), "count": facts.get("news_count"), "note": "Keyword tone from stored Google News RSS headlines. Rough, not a forecast."},
                "model": {"forecasts": [], "promoted_versions": [], "note": "Models do not override the holding action."},
            }
        )
    return out


def facts_text_short(f: dict[str, Any]) -> str:
    parts: list[str] = []
    if f.get("rsi") is not None:
        parts.append(f"RSI {float(f['rsi']):.1f}.")
    if f.get("adx") is not None:
        parts.append(f"ADX {float(f['adx']):.1f}.")
    if f.get("rs20") is not None:
        parts.append(f"20-session move vs NIFTY 50 {float(f['rs20']):+.1f}%.")
    if f.get("pos52") is not None:
        parts.append(f"52-week range position {float(f['pos52']) * 100:.0f}%.")
    return " ".join(parts)


# ---------------------------------------------------------------- read APIs


def _latest_run(db: Any) -> dict[str, Any] | None:
    row = db.query_one("SELECT * FROM pick_runs ORDER BY rowid DESC LIMIT 1")
    if not row:
        return None
    row = dict(row)
    row["counts"] = _load(row.pop("counts_json", None), {})
    return row


_PICK_JOIN = """
    SELECT p.*,
           o.status AS o_status, o.outcome AS o_outcome, o.exit_date AS o_exit_date, o.exit_price AS o_exit_price,
           o.bars_held AS o_bars_held, o.return_pct AS o_return_pct, o.net_return_pct AS o_net_return_pct,
           o.r_multiple AS o_r_multiple, o.mfe_pct AS o_mfe_pct, o.mae_pct AS o_mae_pct,
           o.current_price AS o_current_price, o.current_return_pct AS o_current_return_pct,
           o.data_as_of AS o_data_as_of, o.note AS o_note, o.entry_touched AS o_entry_touched,
           o.evaluated_at AS o_evaluated_at
    FROM stock_picks p
    LEFT JOIN pick_outcomes o ON o.rowid = (SELECT o2.rowid FROM pick_outcomes o2 WHERE o2.pick_id = p.id ORDER BY o2.rowid DESC LIMIT 1)
"""


def _row_out(row: dict[str, Any], *, full: bool = False) -> dict[str, Any]:
    categories = _load(row.get("categories_json"), [])
    outcome = None
    if row.get("o_status"):
        outcome = {
            "status": row.get("o_status"),
            "outcome": row.get("o_outcome"),
            "exit_date": row.get("o_exit_date"),
            "exit_price": float(row["o_exit_price"]) if row.get("o_exit_price") not in (None, "") else None,
            "bars_held": row.get("o_bars_held"),
            "return_pct": row.get("o_return_pct"),
            "net_return_pct": row.get("o_net_return_pct"),
            "r_multiple": row.get("o_r_multiple"),
            "mfe_pct": row.get("o_mfe_pct"),
            "mae_pct": row.get("o_mae_pct"),
            "current_price": float(row["o_current_price"]) if row.get("o_current_price") not in (None, "") else None,
            "current_return_pct": row.get("o_current_return_pct"),
            "data_as_of": row.get("o_data_as_of"),
            "note": row.get("o_note"),
            "entry_touched": bool(row.get("o_entry_touched")) if row.get("o_entry_touched") is not None else None,
            "evaluated_at": row.get("o_evaluated_at"),
        }
    spec = picks_core.STRATEGIES.get(row["strategy"], {})
    item: dict[str, Any] = {
        "id": row["id"],
        "run_id": row["run_id"],
        "instrument_id": row.get("instrument_id"),
        "symbol": row["symbol"],
        "name": row["name"],
        "sector": row.get("sector"),
        "strategy": row["strategy"],
        "strategy_title": spec.get("title", row["strategy"]),
        "categories": categories,
        "is_best": bool(row.get("is_best")),
        "action": row["action"],
        "tracked_kind": row["tracked_kind"],
        "conviction": row["conviction"],
        "combined_score": row.get("combined_score"),
        "confidence": row.get("confidence"),
        "coverage": row.get("coverage"),
        "analysis_label": row.get("analysis_label"),
        "price_at_pick": float(row["price_at_pick"]),
        "data_as_of": row.get("data_as_of"),
        "market_regime": row.get("market_regime"),
        "entry_low": float(row["entry_low"]) if row.get("entry_low") not in (None, "") else None,
        "entry_high": float(row["entry_high"]) if row.get("entry_high") not in (None, "") else None,
        "stop": float(row["stop"]) if row.get("stop") not in (None, "") else None,
        "target_1": float(row["target_1"]) if row.get("target_1") not in (None, "") else None,
        "target_2": float(row["target_2"]) if row.get("target_2") not in (None, "") else None,
        "rr_gross": row.get("rr_gross"),
        "rr_net": row.get("rr_net"),
        "risk_pct": row.get("risk_pct"),
        "downside_pct": row.get("downside_pct"),
        "holding_period": row.get("holding_period"),
        "horizon_bars": row.get("horizon_bars"),
        "horizon_bucket": row.get("horizon_bucket"),
        "risk_level": row.get("risk_level"),
        "trend": row.get("trend"),
        "technical_trend": row.get("technical_trend"),
        "fundamental_quality": row.get("fundamental_quality"),
        "dividend_yield_pct": row.get("dividend_yield_pct"),
        "thesis": row.get("thesis"),
        "created_at": row.get("created_at"),
        "previous_pick_id": row.get("previous_pick_id"),
        "change_note": row.get("change_note"),
        "outcome": outcome,
        "is_open": (row.get("o_status") in (None, "ACTIVE")),
        "is_current": bool(row.get("_is_current", False)),
    }
    if full:
        item.update(
            {
                "why_selected": row.get("why_selected"),
                "expectation": row.get("expectation"),
                "what_could_go_wrong": row.get("what_could_go_wrong"),
                "entry_conditions": row.get("entry_conditions"),
                "invalidation": row.get("invalidation"),
                "costs": _load(row.get("costs_json"), {}),
                "evidence": _load(row.get("evidence_json"), {}),
                "indicators": _load(row.get("indicators_json"), {}),
                "news": _load(row.get("news_json"), {}),
                "model": _load(row.get("model_json"), {}),
                "strategy_note": spec.get("note"),
                "horizon_text": spec.get("horizon_text"),
                "action_text": picks_core.ACTION_TEXT.get(row["action"], ""),
            }
        )
    return item


def _current_rows(db: Any, run_id: str | None) -> list[dict[str, Any]]:
    """Picks that are open plus every pick created in the latest run."""
    rows = db.query(_PICK_JOIN + " ORDER BY p.rowid DESC")
    out: list[dict[str, Any]] = []
    for r in rows:
        is_current = r.get("o_status") in (None, "ACTIVE") or (run_id is not None and r.get("run_id") == run_id)
        if not is_current:
            continue
        r["_is_current"] = True
        out.append(r)
    return out


def _run_meta(db: Any, run: dict[str, Any] | None) -> dict[str, Any]:
    latest = _latest_candle_date(db)
    if not run:
        return {"available": False, "data_as_of": (latest or "")[:10] or None, "data_freshness": picks_core.DATA_FRESHNESS, "data_note": picks_core.DATA_FRESHNESS_NOTE, "needs_refresh": bool(latest)}
    return {
        "available": True,
        "id": run["id"],
        "created_at": run.get("created_at"),
        "data_as_of": run.get("data_as_of"),
        "market_regime": run.get("market_regime"),
        "regime_text": run.get("regime_text"),
        "universe": run.get("universe"),
        "analysed": run.get("analysed"),
        "counts": run.get("counts"),
        "latest_data_date": (latest or "")[:10] or None,
        "needs_refresh": bool(latest and run.get("data_as_of") and (latest[:10] > str(run.get("data_as_of"))[:10])),
        "data_freshness": picks_core.DATA_FRESHNESS,
        "data_note": picks_core.DATA_FRESHNESS_NOTE,
    }


def _strategy_filters(rows: list[dict[str, Any]], run: dict[str, Any] | None) -> list[dict[str, Any]]:
    by_strategy: dict[str, int] = {}
    for r in rows:
        for cat in r.get("categories") or [r["strategy"]]:
            by_strategy[cat] = by_strategy.get(cat, 0) + 1
    out = []
    for key in TITLE_ORDER:
        spec = picks_core.STRATEGIES[key]
        out.append(
            {
                "key": key,
                "title": spec["title"],
                "available": spec["available"],
                "note": spec["note"],
                "horizon_text": spec["horizon_text"],
                "risk_level": spec["risk_level"],
                "count": by_strategy.get(key, 0) if spec["available"] else 0,
                "unavailable_reason": None if spec["available"] else spec["note"],
            }
        )
    return out


def list_picks(db: Any, settings: dict[str, Any], filters: dict[str, Any] | None = None) -> dict[str, Any]:
    """Current picks with filters. Uses stored records only; no scan is run here."""
    f = filters or {}
    run = _latest_run(db)
    rows = _current_rows(db, run["id"] if run else None)
    items = [_row_out(r) for r in rows]
    total_all = len(items)
    # category counts before other filters
    cat_counts: dict[str, int] = {}
    for it in items:
        for cat in it["categories"] or [it["strategy"]]:
            cat_counts[cat] = cat_counts.get(cat, 0) + 1
        if it["is_best"]:
            cat_counts["TODAYS_BEST"] = cat_counts.get("TODAYS_BEST", 0)
    cat_counts["TODAYS_BEST"] = sum(1 for it in items if it["is_best"])
    cat_counts["SHORT_TERM"] = sum(1 for it in items if it["strategy"] == "SHORT_TERM")
    cat_counts["SWING"] = sum(1 for it in items if it["strategy"] == "SWING")
    cat_counts["DELIVERY"] = sum(1 for it in items if it["strategy"] == "DELIVERY")
    cat_counts["LONG_TERM"] = sum(1 for it in items if it["strategy"] == "LONG_TERM")
    cat_counts["BREAKOUT"] = sum(1 for it in items if it["strategy"] == "BREAKOUT")
    cat_counts["MOMENTUM"] = sum(1 for it in items if it["strategy"] == "MOMENTUM")
    cat_counts["DIVIDEND"] = sum(1 for it in items if it["strategy"] == "DIVIDEND")
    cat_counts["NEAR_SUPPORT"] = sum(1 for it in items if it["strategy"] == "NEAR_SUPPORT")
    cat_counts["AVOID"] = sum(1 for it in items if it["strategy"] == "AVOID")
    cat_counts["HOLDINGS_ATTENTION"] = sum(1 for it in items if it["strategy"] == "HOLDINGS_ATTENTION")

    def keep(it: dict[str, Any]) -> bool:
        strategy = f.get("strategy")
        if strategy:
            key = str(strategy).upper()
            if key == "TODAYS_BEST":
                if not it["is_best"]:
                    return False
            elif it["strategy"] != key:
                return False
        if f.get("action") and it["action"] != str(f["action"]).upper():
            return False
        if f.get("horizon") and it["horizon_bucket"] != str(f["horizon"]).upper():
            return False
        if f.get("risk") and it["risk_level"] != str(f["risk"]).upper():
            return False
        if f.get("sector") and (it.get("sector") or "").lower() != str(f["sector"]).lower():
            return False
        if f.get("q"):
            q = str(f["q"]).lower()
            if q not in (it["symbol"] + " " + it["name"] + " " + (it.get("sector") or "")).lower():
                return False
        for key, cmp_fn in (("min_confidence", lambda v: it["confidence"] is not None and it["confidence"] >= v), ("min_conviction", lambda v: it["conviction"] >= v), ("min_price", lambda v: it["price_at_pick"] >= v), ("max_price", lambda v: it["price_at_pick"] <= v)):
            raw = f.get(key)
            if raw not in (None, ""):
                try:
                    if not cmp_fn(float(raw)):
                        return False
                except (TypeError, ValueError):
                    pass
        return True

    filtered = [it for it in items if keep(it)]

    def sort_key(it: dict[str, Any]):
        action_rank = {"BUY": 0, "WATCH": 1, "HOLD": 2, "REDUCE": 3, "EXIT": 4, "AVOID": 5}.get(it["action"], 9)
        if str(f.get("strategy") or "").upper() == "AVOID" or it["action"] == "AVOID":
            return (action_rank, -it["conviction"], it["symbol"])
        return (action_rank, -it["conviction"], it["symbol"])

    filtered.sort(key=sort_key)
    limit = int(f.get("limit") or 200)
    filtered = filtered[: max(1, min(limit, 500))]
    sectors = sorted({it["sector"] for it in items if it.get("sector")})
    risks = sorted({it["risk_level"] for it in items if it.get("risk_level")})
    actions = sorted({it["action"] for it in items})
    run_meta = _run_meta(db, run)
    return {
        "run": run_meta,
        "picks": filtered,
        "total": len(filtered),
        "total_current": total_all,
        "filters": {
            "sectors": sectors,
            "risk_levels": risks,
            "actions": actions,
            "horizons": [{"key": k, "title": v} for k, v in picks_core.HORIZON_BUCKETS.items()],
            "strategies": _strategy_filters(items, run),
            "market_cap": {"available": False, "note": MARKET_CAP_NOTE},
        },
        "categories": [
            {**spec, "key": key, "count": cat_counts.get(key, 0) if spec["available"] else 0}
            for key, spec in ((k, picks_core.STRATEGIES[k]) for k in TITLE_ORDER)
        ],
        "conviction_note": "AI conviction (0 to 100) shows how strongly the independent checks agree: analysis confidence, evidence strength, reward-to-risk quality and data coverage. It is not a probability of profit.",
        "data_freshness": picks_core.DATA_FRESHNESS,
        "data_note": picks_core.DATA_FRESHNESS_NOTE,
        "paper_only": True,
    }


def _position_sizing(profile: dict[str, Any], settings: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
    cash = float(D(profile.get("available_cash_inr") or "0"))
    risk_cfg = settings.get("risk", {})
    risk_pct = float(D(str(risk_cfg.get("risk_per_trade_pct") or "0.5")))
    cap_pct = float(D(str(risk_cfg.get("single_stock_cap_pct") or "20")))
    entry = float(item["price_at_pick"])
    stop = item.get("stop")
    base = {
        "available_cash": round(cash, 2),
        "risk_per_trade_pct": risk_pct,
        "single_stock_cap_pct": cap_pct,
        "entry": entry,
        "stop": stop,
        "can_size": False,
        "note": "",
    }
    if item["action"] in ("AVOID",):
        return {**base, "note": "No position is suggested for an avoid idea."}
    if item["action"] in ("HOLD", "REDUCE", "EXIT"):
        return {**base, "note": "Holding action: sizing is not shown for a position you already own. Check Portfolio for your weights."}
    if cash <= 0:
        return {**base, "note": "No investable INR cash is set. Add available cash in Settings & Profile to see a position size."}
    if not stop or stop >= entry:
        return {**base, "note": "A valid stop level is needed before the app can size a position."}
    risk_amount = cash * risk_pct / 100.0
    per_share = entry - stop
    units_risk = int(risk_amount // per_share) if per_share > 0 else 0
    units_cap = int((cash * cap_pct / 100.0) // entry)
    units_afford = int(cash // entry)
    units = max(0, min(units_risk, units_cap, units_afford))
    if units <= 0:
        return {**base, "note": "At the current cash and risk limits, one share would exceed the per-trade risk or cap. No size is suggested."}
    value = units * entry
    planned = units * per_share
    try:
        rt = picks_core.cost_core.round_trip_cost(D(str(units)), D(str(round(entry, 2))), D(str(round(stop, 2))), "IN_STOCK")
        costs_at_stop = float(D(rt["total_all_in"]))
    except Exception:
        costs_at_stop = 0.0
    return {
        **base,
        "can_size": True,
        "risk_amount": round(risk_amount, 2),
        "units": units,
        "position_value": round(value, 2),
        "position_weight_pct": round(value / cash * 100.0, 2),
        "planned_loss_at_stop": round(planned, 2),
        "planned_loss_with_costs": round(planned + costs_at_stop, 2),
        "planned_loss_pct_of_cash": round((planned + costs_at_stop) / cash * 100.0, 2),
        "note": "Size uses your available INR cash, the per-trade risk limit and the single-stock cap from settings. A stop-loss is a planned exit, not a cap on loss: a gap can fill lower.",
    }


def _suitability(db: Any, settings: dict[str, Any], profile: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
    tol = profile.get("risk_tolerance") or "MEDIUM"
    risk_level = item.get("risk_level") or "MEDIUM"
    notes: list[str] = []
    fits = True
    if tol == "LOW" and risk_level in ("HIGH", "MEDIUM-HIGH", "VERY_HIGH"):
        fits = False
        notes.append(f"Your profile says low risk tolerance. This idea is rated {risk_level} risk and can swing widely.")
    elif tol == "LOW":
        notes.append(f"Your profile says low risk tolerance. This idea is rated {risk_level} risk; keep the size small.")
    elif tol == "MEDIUM" and risk_level in ("HIGH", "VERY_HIGH"):
        notes.append(f"Your profile says medium risk tolerance. This idea is rated {risk_level} risk; use a smaller size than your normal idea.")
    if item["strategy"] in ("SHORT_TERM", "BREAKOUT") and tol == "LOW":
        notes.append("Short-term and breakout ideas need active monitoring.")
    holdings = [h for h in profile_service._holding_rows(db) if h.get("asset_class") == "STOCK" and h.get("asset_class") != "CRYPTO"]
    held = [h for h in holdings if h.get("symbol") == item["symbol"]]
    if held and item["tracked_kind"] == "SETUP":
        notes.append("You already hold this stock. Adding more raises concentration; the holding action in Portfolio takes priority over a new buy.")
    sector = item.get("sector")
    if sector and holdings:
        prices: list[tuple[float, str]] = []
        sector_value = 0.0
        total = 0.0
        for h in holdings:
            if not h.get("instrument_id"):
                continue
            row = db.query_one("SELECT close FROM candles WHERE instrument_id=? AND timeframe='1d' ORDER BY open_time DESC LIMIT 1", (h["instrument_id"],))
            if not row:
                continue
            val = float(D(h["quantity"])) * float(row["close"])
            prices.append((val, h["symbol"]))
            total += val
            if (h.get("sector") or "") == sector:
                sector_value += val
        weight = round(sector_value / total * 100.0, 1) if total > 0 else 0.0
        cap = float(D(str((settings.get("risk") or {}).get("sector_cap_pct") or "30")))
        if weight > 0:
            notes.append(f"Your stock holdings already have about {weight}% in {sector} (cap setting {cap:.0f}%).")
            if weight >= cap and sector:
                fits = False
                notes.append(f"Adding this stock would push {sector} above your sector cap.")
    if not notes:
        notes.append("No portfolio conflict was found on the basic checks.")
    notes.append("Suitability uses only your profile and stored holdings. It is not advice.")
    return {"fits_profile": fits, "risk_tolerance": tol, "notes": notes}


def pick_detail(db: Any, settings: dict[str, Any], pick_id: str) -> dict[str, Any] | None:
    row = db.query_one(_PICK_JOIN + " WHERE p.id = ?", (pick_id,))
    if not row:
        return None
    item = _row_out(row, full=True)
    run = db.query_one("SELECT * FROM pick_runs WHERE id=?", (row["run_id"],))
    if run:
        run = dict(run)
        run["counts"] = _load(run.pop("counts_json", None), {})
    profile = profile_service.get_profile(db)
    item["sizing"] = _position_sizing(profile, settings, item)
    item["suitability"] = _suitability(db, settings, profile, item)
    item["run"] = _run_meta(db, run)
    updates = db.query("SELECT * FROM pick_updates WHERE pick_id=? ORDER BY rowid", (pick_id,))
    item["history"] = [
        {
            "id": u["id"],
            "type": u["update_type"],
            "created_at": u["created_at"],
            "reason": u["reason"],
            "old": _load(u.get("old_json"), None),
            "new": _load(u.get("new_json"), None),
            "price": float(u["price"]) if u.get("price") not in (None, "") else None,
            "data_as_of": u.get("data_as_of"),
        }
        for u in updates
    ]
    outcomes = db.query("SELECT * FROM pick_outcomes WHERE pick_id=? ORDER BY rowid", (pick_id,))
    item["outcome_history"] = [
        {
            "evaluated_at": o["evaluated_at"],
            "data_as_of": o["data_as_of"],
            "status": o["status"],
            "outcome": o["outcome"],
            "exit_date": o["exit_date"],
            "exit_price": float(o["exit_price"]) if o.get("exit_price") not in (None, "") else None,
            "bars_held": o["bars_held"],
            "return_pct": o["return_pct"],
            "net_return_pct": o["net_return_pct"],
            "r_multiple": o["r_multiple"],
            "mfe_pct": o["mfe_pct"],
            "mae_pct": o["mae_pct"],
            "current_price": float(o["current_price"]) if o.get("current_price") not in (None, "") else None,
            "current_return_pct": o["current_return_pct"],
            "entry_touched": bool(o["entry_touched"]) if o.get("entry_touched") is not None else None,
            "note": o.get("note"),
        }
        for o in outcomes
    ]
    newer = db.query_one("SELECT id, action, created_at, change_note FROM stock_picks WHERE previous_pick_id=? ORDER BY rowid DESC LIMIT 1", (pick_id,))
    item["superseded_by"] = dict(newer) if newer else None
    if item.get("previous_pick_id"):
        prev = db.query_one("SELECT id, action, strategy, price_at_pick, data_as_of, created_at FROM stock_picks WHERE id=?", (item["previous_pick_id"],))
        item["previous_pick"] = dict(prev) if prev else None
    item["portfolio_action"] = item["action"] if item["tracked_kind"] == "HOLDING" else None
    item["paper_only"] = True
    item["note"] = "This is a research record, not an order. All trading in the app is simulated paper trading."
    return item


# ---------------------------------------------------------------- performance


def _metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate tracked outcomes for SETUP picks. Uses the latest outcome row per pick."""
    out = {"total": len(rows), "active": 0, "successful": 0, "unsuccessful": 0, "neutral": 0, "decided": 0, "win_rate_pct": None, "avg_return_pct": None, "avg_win_pct": None, "avg_loss_pct": None, "rr_achieved": None, "avg_r_multiple": None, "avg_mfe_pct": None, "avg_mae_pct": None}
    decided_nets: list[float] = []
    wins: list[float] = []
    losses: list[float] = []
    rs: list[float] = []
    mfes: list[float] = []
    maes: list[float] = []
    for r in rows:
        status = r.get("o_status")
        outcome = r.get("o_outcome")
        if status is None or status == "ACTIVE" or outcome == "OPEN":
            out["active"] += 1
            continue
        net = r.get("o_net_return_pct")
        if outcome == "SUCCESS":
            out["successful"] += 1
        elif outcome == "FAILURE":
            out["unsuccessful"] += 1
        else:
            out["neutral"] += 1
        if net is not None and outcome in ("SUCCESS", "FAILURE"):
            decided_nets.append(float(net))
            if float(net) > 0:
                wins.append(float(net))
            elif float(net) < 0:
                losses.append(float(net))
            out["decided"] += 1
            if r.get("o_r_multiple") is not None:
                rs.append(float(r["o_r_multiple"]))
        if r.get("o_mfe_pct") is not None:
            mfes.append(float(r["o_mfe_pct"]))
        if r.get("o_mae_pct") is not None:
            maes.append(float(r["o_mae_pct"]))
    if out["decided"] > 0:
        out["win_rate_pct"] = round(out["successful"] / out["decided"] * 100.0, 2)
        out["avg_return_pct"] = round(sum(decided_nets) / len(decided_nets), 2) if decided_nets else None
    if wins:
        out["avg_win_pct"] = round(sum(wins) / len(wins), 2)
    if losses:
        out["avg_loss_pct"] = round(sum(losses) / len(losses), 2)
    if wins and losses and out["avg_loss_pct"]:
        out["rr_achieved"] = round((sum(wins) / len(wins)) / abs(sum(losses) / len(losses)), 2)
    if rs:
        out["avg_r_multiple"] = round(sum(rs) / len(rs), 2)
    if mfes:
        out["avg_mfe_pct"] = round(sum(mfes) / len(mfes), 2)
    if maes:
        out["avg_mae_pct"] = round(sum(maes) / len(maes), 2)
    return out


def performance(db: Any, settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Recommendation performance dashboard from permanent pick records."""
    rows = db.query(_PICK_JOIN + " ORDER BY p.rowid DESC")
    setup_rows = [r for r in rows if r["tracked_kind"] == "SETUP"]
    avoid_rows = [r for r in rows if r["tracked_kind"] == "AVOID"]
    holding_rows = [r for r in rows if r["tracked_kind"] == "HOLDING"]
    metrics = _metrics(setup_rows)
    # By strategy (primary strategy of each setup pick).
    by_strategy = []
    for key in TITLE_ORDER:
        if key in ("TODAYS_BEST", "AVOID", "HOLDINGS_ATTENTION", "UNDERVALUED"):
            continue
        subset = [r for r in setup_rows if r["strategy"] == key]
        m = _metrics(subset)
        by_strategy.append({"strategy": key, "title": picks_core.STRATEGIES[key]["title"], **m})
    # By holding period bucket.
    by_horizon = []
    for key, title in picks_core.HORIZON_BUCKETS.items():
        subset = [r for r in setup_rows if r["horizon_bucket"] == key]
        by_horizon.append({"horizon_bucket": key, "title": title, **_metrics(subset)})
    # By market condition at the time of the pick.
    regimes: dict[str, list[dict[str, Any]]] = {}
    for r in setup_rows:
        regimes.setdefault(r.get("market_regime") or "UNKNOWN", []).append(r)
    by_regime = [{"market_regime": k, **_metrics(v)} for k, v in sorted(regimes.items())]
    # Avoid calls.
    avoid_decided = [r for r in avoid_rows if r.get("o_status") not in (None, "ACTIVE")]
    avoid_correct = sum(1 for r in avoid_decided if r.get("o_outcome") == "SUCCESS")
    avoid = {
        "total": len(avoid_rows),
        "active": sum(1 for r in avoid_rows if r.get("o_status") in (None, "ACTIVE")),
        "decided": len(avoid_decided),
        "correct": avoid_correct,
        "correct_rate_pct": round(avoid_correct / len(avoid_decided) * 100.0, 2) if avoid_decided else None,
        "avg_net_return_pct": round(sum(float(r.get("o_net_return_pct") or 0) for r in avoid_decided) / len(avoid_decided), 2) if avoid_decided else None,
        "note": "An avoid call is correct when the price fell by the review date.",
    }
    holdings = {
        "total": len(holding_rows),
        "active": sum(1 for r in holding_rows if r.get("o_status") in (None, "ACTIVE")),
        "note": "Holding actions are tracked for reference only and are not counted in the setup win rate.",
    }
    active_total = sum(1 for r in rows if r.get("o_status") in (None, "ACTIVE"))
    def settled_card(r: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": r["id"], "symbol": r["symbol"], "action": r["action"], "strategy": r["strategy"],
            "strategy_title": picks_core.STRATEGIES.get(r["strategy"], {}).get("title", r["strategy"]),
            "status": r.get("o_status"), "net_return_pct": float(r.get("o_net_return_pct") or 0.0),
            "r_multiple": r.get("o_r_multiple"), "exit_date": r.get("o_exit_date"),
        }
    wins = [settled_card(r) for r in rows if r["tracked_kind"] == "SETUP" and r.get("o_outcome") == "SUCCESS"]
    losses = [settled_card(r) for r in rows if r["tracked_kind"] == "SETUP" and r.get("o_outcome") == "FAILURE"]
    result = {
        "generated_at": _now(),
        "since": min((r["created_at"] for r in rows), default=None),
        "latest_pick_at": max((r["created_at"] for r in rows), default=None),
        "totals": {
            "total_recommendations": len(setup_rows) + len(avoid_rows) + len(holding_rows),
            "setup_picks": len(setup_rows),
            "avoid_picks": len(avoid_rows),
            "holdings_attention_picks": len(holding_rows),
            "active_recommendations": active_total,
            "successful": metrics["successful"],
            "unsuccessful": metrics["unsuccessful"],
            "decided": metrics["decided"],
        },
        "setups": metrics,
        "avoid_calls": avoid,
        "holdings_attention": holdings,
        "best_wins": sorted(wins, key=lambda x: -x["net_return_pct"])[:3],
        "worst_losses": sorted(losses, key=lambda x: x["net_return_pct"])[:3],
        "by_strategy": by_strategy,
        "by_holding_period": by_horizon,
        "by_market_condition": by_regime,
        "warnings": [
            "These results come from live pick tracking inside this app: picks are recorded when generated and scored later from stored end-of-day bars. They are not a backtest and not real trades.",
            "Cost estimates (brokerage, taxes, slippage) are included in net returns. Real fills can be worse.",
            "Win rate counts settled results only (first target hit, stop hit, horizon end, or closed when the view changed). Open picks are not in the win rate.",
            "Small samples are noisy. Treat any win rate based on fewer than 30 settled setups as a rough early reading, not a proven edge.",
            "No unsuccessful pick is deleted, and old pick rows are never changed. Later events are appended to history.",
        ],
        "paper_only": True,
    }
    return result


def dashboard_block(db: Any, settings: dict[str, Any]) -> dict[str, Any]:
    """Compact picks summary for the home screen. Reads stored records only."""
    run = _latest_run(db)
    run_meta = _run_meta(db, run)
    if not run:
        return {
            "available": False,
            "run": run_meta,
            "best": [],
            "setups": [],
            "avoid": [],
            "holdings_attention": [],
            "counts": {},
            "message": "No stock picks yet. Update market data and press Refresh picks to run the daily scan.",
            "data_freshness": picks_core.DATA_FRESHNESS,
            "data_note": picks_core.DATA_FRESHNESS_NOTE,
        }
    rows = _current_rows(db, run["id"])
    items = [_row_out(r) for r in rows]
    setups = [it for it in items if it["tracked_kind"] == "SETUP" and it["action"] in ("BUY", "WATCH")]
    best = sorted([it for it in setups if it["is_best"]], key=lambda it: (-it["conviction"], it["symbol"]))[:5]
    avoid = sorted([it for it in items if it["strategy"] == "AVOID"], key=lambda it: (-it["conviction"], it["symbol"]))[:4]
    attention = sorted([it for it in items if it["strategy"] == "HOLDINGS_ATTENTION"], key=lambda it: (-it["conviction"], it["symbol"]))[:4]
    counts = {
        "buys": sum(1 for it in setups if it["action"] == "BUY"),
        "watches": sum(1 for it in setups if it["action"] == "WATCH"),
        "avoid": sum(1 for it in items if it["strategy"] == "AVOID"),
        "holdings_attention": sum(1 for it in items if it["strategy"] == "HOLDINGS_ATTENTION"),
        "best": len(best),
        "by_strategy": {},
    }
    for it in items:
        counts["by_strategy"][it["strategy"]] = counts["by_strategy"].get(it["strategy"], 0) + 1
    if best:
        message = f"{counts['buys']} BUY and {counts['watches']} WATCH setup(s) are active today. The top ideas are shown first."
    elif setups:
        message = "No high-conviction setup today. A few watch setups are below; none is strong enough for the best list."
    else:
        message = "There are no suitable BUY or WATCH setups that meet the rules right now. The app does not force picks."
    compact = lambda it: {k: it.get(k) for k in ("id", "instrument_id", "symbol", "name", "sector", "strategy", "strategy_title", "action", "conviction", "confidence", "price_at_pick", "entry_low", "entry_high", "stop", "target_1", "target_2", "rr_gross", "rr_net", "risk_pct", "downside_pct", "holding_period", "risk_level", "trend", "thesis", "thesis", "dividend_yield_pct", "data_as_of", "outcome", "is_best")}  # noqa: E731
    return {
        "available": True,
        "run": run_meta,
        "best": [compact(it) for it in best],
        "setups": [compact(it) for it in sorted(setups, key=lambda it: (-it["conviction"], it["symbol"]))[:8]],
        "avoid": [compact(it) for it in avoid],
        "holdings_attention": [compact(it) for it in attention],
        "counts": counts,
        "message": message,
        "filters_hint": "Open AI Stock Picks for filters by horizon, risk, sector, strategy, confidence and price range.",
        "conviction_note": "AI conviction shows how strongly the checks agree. It is not a probability of profit.",
        "data_freshness": picks_core.DATA_FRESHNESS,
        "data_note": picks_core.DATA_FRESHNESS_NOTE,
        "paper_only": True,
    }


def all_strategy_meta() -> list[dict[str, Any]]:
    return [{"key": k, **picks_core.STRATEGIES[k]} for k in TITLE_ORDER]
