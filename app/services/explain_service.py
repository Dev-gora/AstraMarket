"""Asset AI explanation service: answers the standard research questions from stored data.

Every answer keeps three buckets separate:
- facts: verified stored data (prices, indicators, reported statements, news tone, stored forecasts)
- interpretation: rule-based reading of those facts (the app's analytical view)
- forecasts: model outputs and risk-plan scenarios, which can be wrong
The app has no live news understanding and no revenue data; it says so instead of guessing.
"""

from __future__ import annotations

from typing import Any

from . import profile_service, screener_service

QUESTION_LIST = [
    {"key": "why_moving", "title": "Why is this stock going up or down?"},
    {"key": "worth_buying", "title": "Is it worth buying right now?"},
    {"key": "why_bias", "title": "Why is the AI bullish or bearish?"},
    {"key": "risks", "title": "What are the risks?"},
    {"key": "valuation", "title": "Is it overvalued or undervalued?"},
    {"key": "chart", "title": "What does its chart indicate?"},
    {"key": "scenarios", "title": "What are its future scenarios?"},
    {"key": "peers", "title": "How does it compare with competitors?"},
    {"key": "suitability", "title": "Is it suitable for my portfolio?"},
    {"key": "recommendation", "title": "Why is the AI recommending BUY, HOLD, SELL or WATCH?"},
]

LABELS_NOTE = (
    "Facts are stored data (prices, indicators, reported financials, news tone, stored model output). "
    "Interpretation is a rule-based reading of those facts. Forecasts are model or risk-plan projections "
    "and can be wrong. This is research, not investment advice."
)


def _pct(value: Any, digits: int = 2) -> str:
    if value is None:
        return "not available"
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "not available"
    return f"{v:+.{digits}f}%"


def _num(value: Any, digits: int = 2) -> str:
    if value is None:
        return "not available"
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return "not available"


def _inr(value: Any) -> str:
    if value is None:
        return "not available"
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "not available"
    if abs(v) >= 1e7:
        return f"Rs {v / 1e7:,.2f} crore"
    if abs(v) >= 1e5:
        return f"Rs {v / 1e5:,.2f} lakh"
    return f"Rs {v:,.0f}"


def _verdict(db: Any, instrument_id: str, an: dict[str, Any]) -> dict[str, Any]:
    """Current stored pick (if any) and an effective action for the explanation."""
    pick = db.query_one(
        """SELECT p.*, COALESCE((SELECT o.status FROM pick_outcomes o WHERE o.pick_id=p.id ORDER BY o.rowid DESC LIMIT 1), 'ACTIVE') AS last_status
           FROM stock_picks p WHERE p.instrument_id=? ORDER BY p.rowid DESC LIMIT 1""",
        (instrument_id,),
    )
    current = bool(pick and pick.get("last_status") in (None, "ACTIVE"))
    label = (an.get("label") or "").upper()
    if current:
        action = pick["action"]
        source = "AI Stock Picks record"
    elif label in ("BUY", "BUY MORE"):
        action, source = "BUY", "shared AI analysis label"
    elif label == "WATCHLIST":
        action, source = "WATCH", "shared AI analysis label"
    elif label in ("SELL", "PARTIAL SELL", "IGNORE"):
        action, source = "AVOID", "shared AI analysis label"
    else:
        action, source = "NO TRADE", "shared AI analysis label"
    return {"pick": pick if current else None, "last_pick_any": pick, "action": action, "source": source, "current": current}


def _model_forecasts(forecasts: list[dict[str, Any]]) -> list[str]:
    out: list[str] = []
    for f in (forecasts or [])[:3]:
        promoted = "in the score (promoted)" if f.get("promoted") else "research only, NOT promoted, does not change the score"
        prob = f.get("up_probability")
        prob_text = f", calibrated up chance {float(prob) * 100:.1f}%" if (promoted_ok(f) and prob is not None) else ""
        out.append(
            f"{f.get('horizon_label') or str(f.get('horizon_bars')) + ' sessions'}: direction {f.get('direction_bias') or 'na'}, "
            f"expected return {_pct(f.get('expected_return_pct'))}{prob_text}; model {f.get('model_version') or 'na'} ({promoted})."
        )
    return out


def promoted_ok(f: dict[str, Any]) -> bool:
    return bool(f.get("promoted")) and f.get("calibrated") is True


def explain_asset(db: Any, settings: dict[str, Any], instrument_id: str) -> dict[str, Any] | None:
    ov = screener_service.asset_overview(db, instrument_id, settings, range_key="6m")
    if ov is None:
        return None
    base = {
        "instrument": ov["instrument"],
        "data_available": bool(ov.get("data_available")),
        "labels_note": LABELS_NOTE,
        "questions": QUESTION_LIST,
    }
    if not ov.get("data_available"):
        return {**base, "answers": {}, "note": ov.get("note") or "No stored price history for this asset yet."}

    q = ov["quote"]
    tech = ov["technical"]
    perf = ov["performance"]
    vol = ov["volume_analysis"]
    an = ov["analysis"]
    ai = an.get("ai") or {}
    ctx = ai.get("market_context") or {}
    news_block = ov.get("news") or {}
    news_agg = news_block.get("sentiment") or {}
    fund = ov.get("fundamentals") or {}
    ratios = fund.get("ratios") or {}
    peers = ov.get("peers") or []
    scenarios = ov.get("scenarios")
    sector = ov.get("sector") or {}
    suit = ov.get("suitability") or {}
    forecasts = ov.get("forecasts") or []
    cls = ov["instrument"].get("asset_class")
    is_stock = cls == "STOCK"
    verdict = _verdict(db, instrument_id, an)
    pick = verdict["pick"]
    pick_ev = {}
    pick_why = ""
    if pick:
        import json

        try:
            pick_ev = json.loads(pick.get("evidence_json") or "{}")
        except ValueError:
            pick_ev = {}
        pick_why = pick.get("why_selected") or ""

    ev = an.get("evidence") or {}
    mods = an.get("module_scores") or {}
    reasons = an.get("reasons") or ev.get("reasons") or []
    missing_groups = an.get("missing_groups") or ev.get("groups_missing") or (
        an.get("evidence", {}).get("missing_groups") if isinstance(an.get("evidence"), dict) else None
    ) or []
    answers: dict[str, Any] = {}

    # 1. Why moving
    facts = [
        f"Last close {_num(q['price'])} {q['currency']} on {q['as_of']}; day change {_pct(q['change_pct'])}.",
        f"Returns: 1 week {_pct(perf.get('1w_pct'))}, 1 month {_pct(perf.get('1m_pct'))}, 3 months {_pct(perf.get('3m_pct'))}, 1 year {_pct(perf.get('1y_pct'))}.",
        f"Volume {_num(vol.get('latest_volume'), 0)} against a 20-session average of {_num(vol.get('avg_volume_20'), 0)} (z-score {_num(vol.get('volume_z'))}, {vol.get('volume_trend')}).",
    ]
    if ctx:
        facts.append(f"{ctx.get('benchmark_name') or 'Benchmark'} trend score {_num(ctx.get('benchmark_score'), 0)}; relative strength over 20 sessions {_pct(ctx.get('relative_strength_20d_pct'))}.")
    if is_stock and sector:
        facts.append(f"Sector ({sector.get('sector')}) moved {_pct(sector.get('change_1d_pct'))} today and {_pct(sector.get('return_1m_pct'))} in 1 month.")
    if news_agg.get("count"):
        facts.append(f"News tone {news_agg.get('label')} from {news_agg.get('count')} stored headlines (rough keyword score {_num(news_agg.get('score'))}).")
    else:
        facts.append("No stored headlines for this asset, so news is not part of this reading.")
    interp = []
    chg = q.get("change_pct")
    if chg is not None:
        direction = "up" if chg > 0 else ("down" if chg < 0 else "flat")
        why_bits = []
        if (vol.get("volume_z") or 0) >= 1.5:
            why_bits.append("on a clear volume spike")
        elif (vol.get("volume_z") or 0) <= -1.5:
            why_bits.append("on light volume")
        if ctx and ctx.get("relative_strength_20d_pct") is not None:
            rs = float(ctx["relative_strength_20d_pct"])
            why_bits.append("outperforming the NIFTY 50 recently" if rs > 2 else ("lagging the NIFTY 50 recently" if rs < -2 else "moving roughly with the NIFTY 50"))
        if sector and sector.get("change_1d_pct") is not None:
            sec = float(sector["change_1d_pct"])
            why_bits.append(f"while its sector is {'up' if sec > 0 else 'down' if sec < 0 else 'flat'} on the day")
        interp.append(f"The stock is {direction} {_pct(chg)} " + ", ".join(why_bits) + "." if why_bits else f"The stock is {direction} {_pct(chg)}.")
        if abs(float(chg)) >= 3 and (vol.get("volume_z") or 0) < 0.5:
            interp.append("The move is large without unusual volume, so it may be less broad-based.")
    interp.append("The app reads stored end-of-day data and a rough news tone. It cannot verify which single news item or trade caused the move; no cause is invented.")
    answers["why_moving"] = {"title": "Why is this stock going up or down?", "facts": facts, "interpretation": interp, "forecasts": _model_forecasts(forecasts) or ["No model forecast is stored for this asset."], "unavailable": [] if news_agg.get("count") else ["No stored headlines to link the move to a news event."]}

    # 2. Worth buying
    facts = [
        f"AI view: {an.get('label')} (rule {an.get('rule_id') or 'na'}); blended score {_num(an.get('score'), 1)} out of 100; confidence {_num(an.get('confidence'), 1)}; data coverage {_num((an.get('coverage') or 0) * 100, 0)}%.",
        f"Trend: {tech.get('rsi14') is not None and 'RSI ' + _num(tech.get('rsi14'), 1) or 'RSI not available'}; price {_num(q['price'])} vs SMA 20 {_num(tech.get('sma20'))}, SMA 50 {_num(tech.get('sma50'))}, SMA 200 {_num(tech.get('sma200'))}; ADX {_num(tech.get('adx14'), 1)}.",
    ]
    if an.get("stop") is not None and an.get("target_1") is not None:
        facts.append(f"Risk plan from the analysis: stop {_num(an.get('stop'))}, first target {_num(an.get('target_1'))}, second target {_num(an.get('target_2'))}, reward:risk {_num(an.get('rr_primary'))}.")
    else:
        facts.append("No complete risk plan (entry, stop, targets) is available for this asset right now.")
    if is_stock and fund.get("available"):
        facts.append(f"Fundamentals: P/E {_num(ratios.get('pe'))}, P/B {_num(ratios.get('pb'))}, ROE {_num(ratios.get('roe_pct'))}%, profit growth YoY {_pct(ratios.get('net_income_growth_yoy_pct'))}.")
    elif is_stock:
        facts.append("Fundamentals are not loaded, so valuation and profitability are not part of this reading.")
    if pick:
        facts.append(f"Active AI Stock Pick: {pick['action']} ({pick.get('strategy')}, conviction {_num(pick.get('conviction'), 1)}). Conviction is an agreement score, not a chance of profit.")
    interp = []
    action = verdict["action"]
    if action == "BUY":
        interp.append("The checks agree: the trend and at least one other independent group are supportive, momentum is not overbought, and the reward-to-risk after cost estimates is acceptable. Enter only inside the suggested range and use the stop as a plan, not a guarantee.")
    elif action == "WATCH":
        interp.append("A setup is forming, but not all BUY checks pass yet. Wait for the stated condition (price in the entry range, RSI cooling or the blocking check clearing) before acting.")
    elif action == "AVOID":
        interp.append("The checks are weak. A new purchase is not supported now. If you hold it, check the holding action in Portfolio.")
    else:
        interp.append("The app does not find a clear setup now. Doing nothing is a valid choice; the app does not force a recommendation.")
    if pick and pick_ev.get("blockers"):
        interp.append("Missing BUY checks: " + ", ".join(str(b).lower().replace("_", " ") for b in pick_ev["blockers"]) + ".")
    if "fits_profile" in suit:
        interp.append(suit.get("fits_profile") and "This idea fits your stated profile with the notes in Portfolio suitability." or "This idea does not fit your stated profile well.")
    interp.append("A stop-loss is a planned exit level. Prices can gap below it, so the real loss can be larger than planned. Cost estimates (brokerage, taxes, slippage) reduce net returns.")
    answers["worth_buying"] = {"title": "Is it worth buying right now?", "facts": facts, "interpretation": interp, "forecasts": [f"Effective app view: {action} (from the {verdict['source']})."] + (_model_forecasts(forecasts) or ["No model forecast is stored for this asset."]), "unavailable": [m for m in fund.get("missing", [])[:2]] if is_stock and not fund.get("available") else []}

    # 3. Why bias
    facts = [f"Label {an.get('label')} from rule {an.get('rule_id') or 'na'}, blended score {_num(an.get('score'), 1)}, confidence {_num(an.get('confidence'), 1)}."]
    if mods:
        facts.append("Check groups in the score: " + "; ".join(f"{k} {_num(v, 1)}" for k, v in mods.items() if v is not None) + ".")
    facts.append("Missing groups: " + (", ".join(missing_groups) if missing_groups else "none") + f". Weights used: {an.get('weights_used') or 'not available'}.")
    if an.get("explanation_text"):
        facts.append("Stored analysis text: " + str(an["explanation_text"]).split("\n")[0])
    interp = []
    if an.get("score") is not None:
        sc = float(an["score"])
        interp.append("The blend leans " + ("bullish" if sc >= 15 else "bearish" if sc <= -15 else "neutral") + f" (score {sc:+.1f}).")
    if reasons:
        interp.append("Rule reasons: " + "; ".join(str(r).lower().replace("_", " ") for r in reasons[:6]) + ".")
    if "fundamental" in missing_groups:
        interp.append("Fundamentals are not in the blend, so the score rests on price trend, market context and news tone. That is why confidence stays limited.")
    interp.append("No single indicator or model decides the label; the score blends only the groups with real data.")
    answers["why_bias"] = {"title": "Why is the AI bullish or bearish?", "facts": facts, "interpretation": interp, "forecasts": _model_forecasts(forecasts) or ["No model forecast stored."], "unavailable": ["Fundamentals group (not loaded)."] if "fundamental" in missing_groups else []}

    # 4. Risks
    facts = [
        f"1-year volatility {_num(perf.get('volatility_1y_pct'))}%, max drawdown over 1 year {_num(perf.get('max_drawdown_1y_pct'))}%, ATR (14) {_num(tech.get('atr14'))}.",
        f"52-week position {_num((tech.get('range_pos_52w') or 0) * 100, 0) if tech.get('range_pos_52w') is not None else 'not available'}% of the range (low {_num(tech.get('low_52w'))}, high {_num(tech.get('high_52w'))}).",
    ]
    if tech.get("rsi14") is not None and float(tech["rsi14"]) >= 70:
        facts.append(f"RSI {_num(tech.get('rsi14'), 1)} is overbought; the move is stretched in the short term.")
    if tech.get("rsi14") is not None and float(tech["rsi14"]) <= 30:
        facts.append(f"RSI {_num(tech.get('rsi14'), 1)} is oversold; the fall may be sharp and a rebound is not assured.")
    if news_agg.get("label") == "NEGATIVE":
        facts.append(f"News tone is NEGATIVE from {news_agg.get('count')} stored headlines.")
    if is_stock and fund.get("available"):
        facts.append(f"Debt to equity {_num(ratios.get('debt_to_equity'))}, current ratio {_num(ratios.get('current_ratio'))}, profit growth YoY {_pct(ratios.get('net_income_growth_yoy_pct'))}.")
        if ratios.get("pe") is None:
            facts.append("P/E is not available (EPS is negative or shares are missing).")
        elif float(ratios["pe"]) > 40:
            facts.append(f"P/E {_num(ratios.get('pe'))} is high; growth must stay strong to justify it.")
    else:
        facts.append("Fundamentals (debt, earnings, cash flow) are not loaded, so business risks are not checked.")
    if pick and pick.get("what_could_go_wrong"):
        facts.append("Pick risk note: " + str(pick["what_could_go_wrong"]))
    if context_note := (ctx.get("note") if ctx else None):
        facts.append("Market context: " + str(context_note))
    interp = []
    if (perf.get("volatility_1y_pct") or 0) >= 35:
        interp.append("Price swings are wide relative to large-cap stocks; position size matters more than the entry price.")
    if tech.get("sma200") and q.get("price") is not None and float(q["price"]) < float(tech["sma200"]):
        interp.append("Price is below its 200-session average, which is a weak long-term trend structure.")
    interp.append("Risks that are always present: results can disappoint, sector or market regime can change, and gaps can jump past a stop-loss.")
    interp.append("Forecasts from unpromoted research models are shown for information only and did not beat simple baselines on test data.")
    answers["risks"] = {"title": "What are the risks?", "facts": facts, "interpretation": interp, "forecasts": _model_forecasts(forecasts) or ["No model forecast stored."], "unavailable": [] if (is_stock and fund.get("available")) else ["Business fundamentals and earnings quality (not loaded)."]}

    # 5. Valuation
    if is_stock and fund.get("available") and (ratios.get("pe") is not None or ratios.get("pb") is not None):
        facts = [
            f"P/E {_num(ratios.get('pe'))} (price {_num(ratios.get('price'))} / EPS {_num(ratios.get('eps'))}).",
            f"P/B {_num(ratios.get('pb'))} (book value per share {_num(ratios.get('book_value'))}).",
            f"ROE {_num(ratios.get('roe_pct'))}%, profit growth YoY {_pct(ratios.get('net_income_growth_yoy_pct'))}, 3-year profit CAGR {_pct(ratios.get('net_income_cagr_3y_pct'))}.",
            f"Market capitalisation {_inr(ratios.get('market_cap'))} (price x reported shares {_num(ratios.get('shares_outstanding'), 0)}).",
        ]
        interp = []
        peer_pe = [float(p["pe"]) for p in peers if p.get("pe") is not None and p["pe"] > 0]
        peer_pb = [float(p["pb"]) for p in peers if p.get("pb") is not None and p["pb"] > 0]
        if ratios.get("pe") is not None and len(peer_pe) >= 2:
            peer_med = sorted(peer_pe)[len(peer_pe) // 2]
            rel = "above" if float(ratios["pe"]) > peer_med * 1.1 else ("below" if float(ratios["pe"]) < peer_med * 0.9 else "close to")
            interp.append(f"P/E is {rel} the median of {len(peer_pe)} peers with a P/E ({_num(peer_med)}).")
        if ratios.get("pb") is not None and len(peer_pb) >= 2:
            peer_med = sorted(peer_pb)[len(peer_pb) // 2]
            rel = "above" if float(ratios["pb"]) > peer_med * 1.1 else ("below" if float(ratios["pb"]) < peer_med * 0.9 else "close to")
            interp.append(f"P/B is {rel} the peer median ({_num(peer_med)}).")
        if ratios.get("pe") is None:
            interp.append("P/E is not meaningful because EPS is not positive.")
        interp.append("This is a relative valuation reading from reported data. A full intrinsic value (DCF) needs revenue and cash-flow forecasts, which are not loaded; the app does not claim a stock is fairly valued.")
        if fund.get("flags", {}).get("value"):
            interp.append("The stock passes the app's simple value screen (P/E up to 25, P/B up to 4, ROE at least 8%). Cheap-looking stocks can still be value traps.")
        else:
            interp.append("The stock does not pass the app's simple value screen (it needs P/E up to 25, P/B up to 4 and ROE at least 8%).")
        answers["valuation"] = {"title": "Is it overvalued or undervalued?", "facts": facts, "interpretation": interp, "forecasts": [], "unavailable": ["Intrinsic value / DCF: revenue and management forecasts are not loaded.", "Shareholding pattern is not available from the connected free sources."]}
    else:
        answers["valuation"] = {
            "title": "Is it overvalued or undervalued?",
            "facts": ["Valuation ratios (P/E, P/B, EPS, book value) are not loaded for this asset."] if is_stock else [f"{cls} assets have no company financial statements, so P/E and P/B do not apply."],
            "interpretation": ["The app cannot judge overvalued or undervalued without reported earnings and book value. It does not guess."],
            "forecasts": [],
            "unavailable": ["Fundamentals are not loaded. Press 'Load fundamentals' on this page or run scripts/load_fundamentals.py."] if is_stock else ["Valuation ratios do not apply to this asset class."],
        }

    # 6. Chart
    above = []
    if tech.get("sma20") and q.get("price") is not None:
        above.append(("above" if float(q["price"]) > float(tech["sma20"]) else "below") + " the 20-session average")
    if tech.get("sma50") and q.get("price") is not None:
        above.append(("above" if float(q["price"]) > float(tech["sma50"]) else "below") + " the 50-session average")
    if tech.get("sma200") and q.get("price") is not None:
        above.append(("above" if float(q["price"]) > float(tech["sma200"]) else "below") + " the 200-session average")
    facts = [
        f"Price {_num(q['price'])} is " + ", ".join(above) + "." if above else f"Price {_num(q['price'])}.",
        f"RSI (14) {_num(tech.get('rsi14'), 1)}, MACD histogram {_num(tech.get('macd_hist'), 3)}, ADX (14) {_num(tech.get('adx14'), 1)} (above 25 means a strong trend).",
        f"20-day range {_num(tech.get('bb_lower'))} to {_num(tech.get('bb_upper'))} (Bollinger bands); 52-week range {_num(tech.get('low_52w'))} to {_num(tech.get('high_52w'))}.",
        f"Support/resistance reference levels: support {_num(_support(ov))}, resistance {_num(_resistance(ov))}.",
    ]
    chart_interp = []
    if tech.get("rsi14") is not None:
        rsi = float(tech["rsi14"])
        chart_interp.append("Momentum is " + ("overbought (RSI 70 or more); a pause or pullback is common" if rsi >= 70 else "oversold (RSI 30 or less); falls can extend before a base forms" if rsi <= 30 else "in a neutral zone (RSI 30 to 70)"))
    if tech.get("adx14") is not None:
        adx = float(tech["adx14"])
        chart_interp.append("Trend strength is " + ("strong" if adx >= 25 else "weak or range-bound") + f" (ADX {adx:.1f}).")
    if tech.get("macd_hist") is not None:
        chart_interp.append("MACD histogram is " + ("positive (short-term momentum improving)" if float(tech["macd_hist"]) > 0 else "negative (short-term momentum soft)"))
    if an.get("stop") is not None:
        chart_interp.append(f"The risk plan uses stop {_num(an.get('stop'))}, first target {_num(an.get('target_1'))} and second target {_num(an.get('target_2'))}.")
    chart_interp.append("Charts use stored daily bars. Intraday timeframes are not loaded.")
    forecasts_txt = []
    if scenarios:
        forecasts_txt.append(f"Bullish scenario: {scenarios['bullish']['text']} (level {_num(scenarios['bullish']['level'])}).")
        forecasts_txt.append(f"Neutral scenario: {scenarios['neutral']['text']} (level {_num(scenarios['neutral']['level'])}).")
        forecasts_txt.append(f"Bearish scenario: {scenarios['bearish']['text']} (level {_num(scenarios['bearish']['level'])}).")
    forecasts_txt.extend(_model_forecasts(forecasts))
    answers["chart"] = {"title": "What does its chart indicate?", "facts": facts, "interpretation": chart_interp, "forecasts": forecasts_txt or ["No scenario levels or model forecast available."], "unavailable": ["Intraday charts and live quotes (only daily end-of-day bars are stored)."]}

    # 7. Scenarios
    sc_f = []
    if scenarios:
        sc_f = [
            f"Bullish: {scenarios['bullish']['text']} Level {_num(scenarios['bullish']['level'])}.",
            f"Neutral: {scenarios['neutral']['text']} Level {_num(scenarios['neutral']['level'])}.",
            f"Bearish: {scenarios['bearish']['text']} Level {_num(scenarios['bearish']['level'])}.",
            str(scenarios.get("note") or "Scenarios are risk-plan levels, not promises."),
        ]
    else:
        sc_f = ["No risk-plan scenarios are available because no complete entry/stop/target plan was produced."]
    answers["scenarios"] = {"title": "What are its future scenarios?", "facts": [f"Latest close {_num(q['price'])} on {q['as_of']}; 1-year volatility {_num(perf.get('volatility_1y_pct'))}%."], "interpretation": ["Scenarios are conditional paths built from the risk plan levels. They are not predictions and no probability is attached."], "forecasts": sc_f + _model_forecasts(forecasts), "unavailable": ["Revenue and earnings forecasts are not loaded, so no fundamental scenario model is shown."] if is_stock else []}

    # 8. Peers
    peer_facts = []
    if peers:
        for p in peers[:6]:
            bits = [f"{p['symbol']} ({p.get('name')})"]
            if p.get("price") is not None:
                bits.append(f"price {_num(p.get('price'))}")
            bits.append(f"1y {_pct(p.get('return_1y_pct'))}")
            if p.get("pe") is not None:
                bits.append(f"P/E {_num(p.get('pe'))}")
            if p.get("roe_pct") is not None:
                bits.append(f"ROE {_num(p.get('roe_pct'))}%")
            if p.get("market_cap") is not None:
                bits.append(f"mcap {_inr(p.get('market_cap'))}")
            peer_facts.append("; ".join(bits) + ".")
    else:
        peer_facts = ["No peer stocks with stored data were found for this sector."]
    peer_interp = []
    if peers and perf.get("1y_pct") is not None:
        better = sum(1 for p in peers if p.get("return_1y_pct") is not None and float(perf["1y_pct"]) > float(p["return_1y_pct"]))
        peer_interp.append(f"Over 1 year this asset ranks above {better} of {len(peers)} listed peers by return.")
    if is_stock and fund.get("available"):
        peer_pe = [float(p["pe"]) for p in peers if p.get("pe") is not None and p["pe"] > 0]
        if ratios.get("pe") is not None and peer_pe:
            avg_pe = sum(peer_pe) / len(peer_pe)
            peer_interp.append(f"Valuation: P/E {_num(ratios.get('pe'))} vs peer average {_num(avg_pe)}.")
    else:
        peer_interp.append("Fundamentals of this stock are not loaded, so the comparison covers price performance, trend and risk only.")
    peer_interp.append("Peers are supported stocks in the same stored sector. This is not a complete industry map.")
    answers["peers"] = {"title": "How does it compare with competitors?", "facts": peer_facts, "interpretation": peer_interp, "forecasts": [], "unavailable": ["Full competitor set and segment-level financials are not available."]}

    # 9. Suitability
    prof = profile_service.get_profile(db)
    facts = [
        f"Your profile: risk tolerance {prof.get('risk_tolerance')}, investable INR cash Rs {_num(prof.get('available_cash_inr'), 0)}, held in portfolio: {'yes' if ov.get('held') else 'no'}.",
    ]
    if pick and pick.get("risk_level"):
        facts.append(f"Pick risk level {pick.get('risk_level')} ({pick.get('strategy')} strategy, holding period {pick.get('holding_period')}).")
    if fit := suit.get("notes"):
        facts.extend(fit)
    interp = ["Profile fit checks only your stated risk tolerance, cash and whether you already hold the asset. It does not know your full financial situation and is not advice."]
    if ov.get("held"):
        interp.append("You already hold this. Check the holding action in Portfolio before changing the position.")
    else:
        interp.append("For a new position, size it from your available cash and the per-trade risk limit in Settings & Profile. Paper trading is separate and uses simulated money.")
    if str(prof.get("risk_tolerance")) == "LOW" and cls in ("CRYPTO", "STOCK") and (pick and pick.get("risk_level") in ("HIGH", "VERY_HIGH")):
        interp.append("Your profile says LOW risk tolerance while this idea is high risk; a smaller size or skipping it fits your stated profile better.")
    answers["suitability"] = {"title": "Is it suitable for my portfolio?", "facts": facts, "interpretation": interp, "forecasts": [], "unavailable": []}

    # 10. Recommendation
    facts = []
    if pick:
        facts.append(f"Active AI Stock Pick: {pick['action']} from the {pick.get('strategy')} category, conviction {_num(pick.get('conviction'), 1)} out of 100 (agreement score, not a probability), generated {str(pick.get('created_at') or '')[:10]} at price {_num(pick.get('price_at_pick'))}.")
        if pick.get("stop") and pick.get("target_1"):
            facts.append(f"Plan: entry {_num(pick.get('entry_low'))} to {_num(pick.get('entry_high'))}, stop {_num(pick.get('stop'))}, targets {_num(pick.get('target_1'))} and {_num(pick.get('target_2'))}, reward:risk after costs {_num(pick.get('rr_net'))}.")
    else:
        facts.append("There is no active AI Stock Pick for this stock right now.")
    facts.append(f"Shared AI analysis label: {an.get('label')} (rule {an.get('rule_id') or 'na'}); score {_num(an.get('score'), 1)}; confidence {_num(an.get('confidence'), 1)}.")
    rec_interp = []
    if pick:
        rec_interp.append(pick_why or (pick.get("thesis") or ""))
        if pick_ev.get("blockers"):
            rec_interp.append("BUY is blocked by: " + ", ".join(str(b).lower().replace("_", " ") for b in pick_ev["blockers"]) + ".")
        elif pick["action"] == "BUY":
            rec_interp.append("Every independent BUY check passed: score, confidence, trend, momentum, a second supporting group, reward-to-risk, stop distance, market regime, news tone and 52-week position.")
        if pick["action"] == "AVOID":
            rec_interp.append(pick.get("thesis") or "The trend and evidence score are negative, so a new position is not supported.")
    else:
        rec_interp.append(str(an.get("explanation_text") or "No explanation text is stored for this analysis.").strip())
        rec_interp.append("The label comes from the shared decision table. A WATCHLIST label means interesting but not a buy now; NO TRADE and IGNORE mean the checks do not support a position.")
    rec_interp.append(f"Effective view in this answer: {verdict['action']} (from the {verdict['source']}). AI conviction and model confidence are not probabilities of profit.")
    answers["recommendation"] = {
        "title": "Why is the AI recommending BUY, HOLD, SELL or WATCH?",
        "facts": facts,
        "interpretation": rec_interp,
        "forecasts": _model_forecasts(forecasts) or ["No model forecast is stored for this asset."],
        "unavailable": [m for m in fund.get("missing", []) if "Shareholding" not in m][:2] if is_stock and not fund.get("available") else [],
    }

    return {
        **base,
        "effective_action": verdict["action"],
        "verdict_source": verdict["source"],
        "pick_id": pick["id"] if pick else None,
        "answers": answers,
        "order": [item["key"] for item in QUESTION_LIST],
    }


def _support(ov: dict[str, Any]) -> float | None:
    """Nearest stored support estimate: 52-week low when no other stored level exists."""
    an = ov.get("analysis") or {}
    ev = an.get("evidence") if isinstance(an.get("evidence"), dict) else {}
    for key in ("support", "support_20d_low"):
        if ev.get(key) is not None:
            return ev.get(key)
    tech = ov.get("technical") or {}
    return tech.get("low_52w")


def _resistance(ov: dict[str, Any]) -> float | None:
    an = ov.get("analysis") or {}
    ev = an.get("evidence") if isinstance(an.get("evidence"), dict) else {}
    for key in ("resistance", "resistance_20d_high"):
        if ev.get(key) is not None:
            return ev.get(key)
    tech = ov.get("technical") or {}
    return tech.get("high_52w")


def pick_verdict_for_symbol(db: Any, instrument_id: str) -> dict[str, Any] | None:
    """Small helper used by tests and UI: current pick for an instrument."""
    if not instrument_id:
        return None
    pick = db.query_one(
        "SELECT p.id, p.action, p.strategy, p.conviction FROM stock_picks p WHERE p.instrument_id=? AND COALESCE((SELECT o.status FROM pick_outcomes o WHERE o.pick_id=p.id ORDER BY o.rowid DESC LIMIT 1), 'ACTIVE')='ACTIVE' ORDER BY p.rowid DESC LIMIT 1",
        (instrument_id,),
    )
    return dict(pick) if pick else None
