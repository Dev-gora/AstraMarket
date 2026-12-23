"""Decision table v2 (PREDICTION spec section 10) and the explanation builder.

Version: decision-2.0.0, explanation-1.0.0
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

DECISION_VERSION = "decision-2.0.0"
EXPLANATION_VERSION = "explanation-1.0.0"

HONEST_NOTE = "This is a learning tool, not investment advice. Forecasts can be wrong."

BANNED_WORDS = [
    "guaranteed",
    "guarantee",
    "sure shot",
    "assured",
    "certain",
    "certainly",
    "will rise",
    "will fall",
    "will go up",
    "will make",
    "risk-free",
    "no risk",
    "cannot lose",
    "can't lose",
    "safe bet",
    "100%",
    "always wins",
    "double your money",
    "multibagger",
    "moonshot",
    "act now",
    "last chance",
]


def find_banned_words(text: str) -> list[str]:
    lowered = text.lower()
    found: list[str] = []
    for phrase in BANNED_WORDS:
        pattern = r"(?<![a-z])" + re.escape(phrase.lower()) + r"(?![a-z])"
        if re.search(pattern, lowered):
            found.append(phrase)
    # "sure" is banned as a standalone word too (not duplicated when "sure shot" already matched).
    if "sure shot" not in found and re.search(r"(?<![a-z])sure(?![a-z])", lowered):
        found.append("sure")
    return sorted(set(found))


@dataclass
class DecisionInput:
    held: bool = False
    market: str = "IN_STOCK"
    data_status: str | None = None
    suitability_fail: str | None = None
    stop_hit: bool = False
    invalidation_hit: bool = False
    critical_event: bool = False
    major_red_flag: bool = False
    score: float | None = None
    confidence: float | None = None
    event_wait: bool = False
    regime_cap: bool = False
    setup_ok: bool = False
    trigger_met: bool = False
    entry_zone_missed: bool = False
    rr_primary: float | None = None
    net_rr_primary: float | None = None
    risk_plan_ok: bool = True
    risk_reason: str | None = None
    limits_block: bool = False
    drawdown_block: bool = False
    ev: float | None = None
    stress_ev: float | None = None
    price_below_avg_cost: bool = False
    add_trigger_met: bool = True
    add_count: int = 0
    add_limits_ok: bool = True
    add_rr_ok: bool = True
    add_plan_reason: str | None = None


@dataclass
class Decision:
    label: str
    rule_id: str
    reasons: list[str] = field(default_factory=list)
    conviction: str | None = None
    urgency: str | None = None
    sub_flags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _thresholds(market: str) -> dict[str, float]:
    bump = 5.0 if market == "CRYPTO" else 0.0
    return {
        "c_buy": 55.0 + bump,
        "c_high": 65.0 + bump,
        "c_more": 60.0 + bump,
        "c_sell": 55.0 + bump,
        "c_ignore": 55.0 + bump,
    }


def decide(inp: DecisionInput) -> Decision:
    t = _thresholds(inp.market)

    # R-01..R-03: system states win over every label.
    if inp.data_status == "DATA_UNAVAILABLE":
        return Decision("DATA_UNAVAILABLE", "R-01", ["DATA_UNAVAILABLE"])
    if inp.data_status == "INSUFFICIENT_DATA":
        return Decision("INSUFFICIENT_DATA", "R-02", ["INSUFFICIENT_DATA"])
    if inp.data_status == "DATA_STALE":
        return Decision("DATA_STALE", "R-03", ["DATA_STALE"])

    s = float(inp.score if inp.score is not None else 0.0)
    c = float(inp.confidence if inp.confidence is not None else 0.0)

    # R-04: suitability gates.
    if inp.suitability_fail:
        if inp.held:
            return Decision("SELL", "R-04", ["SUITABILITY_EXIT", inp.suitability_fail], urgency="HIGH")
        return Decision("IGNORE", "R-04", [inp.suitability_fail], conviction=None)

    # R-05: risk overrides.
    if inp.stop_hit:
        if inp.held:
            return Decision("SELL", "R-05", ["STOP_HIT", "RISK_OVERRIDE"], urgency="HIGH")
        return Decision("IGNORE", "R-05", ["NEGATIVE_OUTLOOK", "STOP_HIT"])
    if inp.invalidation_hit:
        if inp.held:
            return Decision("SELL", "R-05", ["INVALIDATION_HIT", "RISK_OVERRIDE"], urgency="HIGH")
        return Decision("IGNORE", "R-05", ["NEGATIVE_OUTLOOK", "INVALIDATION_HIT"])
    if inp.critical_event:
        if inp.held:
            return Decision("SELL", "R-05", ["CRITICAL_EVENT", "RISK_OVERRIDE"], urgency="HIGH")
        return Decision("IGNORE", "R-05", ["CRITICAL_EVENT"])

    # R-06: major red flag.
    if inp.major_red_flag:
        if inp.held:
            return Decision("PARTIAL SELL", "R-06", ["MAJOR_RED_FLAG", "RISK_OVERRIDE"], urgency="NORMAL")
        return Decision("WATCHLIST", "R-06", ["MAJOR_RED_FLAG"], conviction="LOW")

    # R-07..R-13: score bands.
    if s <= -70 and c >= t["c_high"]:
        if inp.held:
            return Decision("SELL", "R-07", ["NEGATIVE_OUTLOOK"], conviction="HIGH", urgency="HIGH")
        return Decision("IGNORE", "R-07", ["NEGATIVE_OUTLOOK"], conviction="HIGH")
    if -70 < s <= -40 and c >= t["c_sell"]:
        if inp.held:
            return Decision("SELL", "R-08", ["NEGATIVE_OUTLOOK"], urgency="NORMAL")
        return Decision("IGNORE", "R-08", ["NEGATIVE_OUTLOOK"])
    if -40 < s <= -15 and c >= 50:
        if inp.held:
            return Decision("PARTIAL SELL", "R-09", ["NEGATIVE_OUTLOOK"], urgency="NORMAL")
        return Decision("IGNORE", "R-09", ["NEGATIVE_OUTLOOK"])
    if -15 <= s < 15:
        if inp.held:
            return Decision("HOLD", "R-10", ["NEUTRAL"])
        return Decision("NO TRADE", "R-10", ["NEUTRAL"])
    if 15 <= s < 40:
        if c >= 50:
            if inp.held:
                return Decision("HOLD", "R-11", ["WATCH_FOR_ADD"])
            return Decision("WATCHLIST", "R-11", ["SETUP_FORMING"])
        if inp.held:
            return Decision("HOLD", "R-12", ["LOW_CONFIDENCE"])
        return Decision("NO TRADE", "R-12", ["LOW_CONFIDENCE"])
    if s <= -15:
        # Below the confidence band for a negative score.
        if inp.held:
            return Decision("HOLD", "R-13", ["LOW_CONFIDENCE"])
        return Decision("NO TRADE", "R-13", ["LOW_CONFIDENCE"])

    # S >= 40 (positive bands).
    if not inp.held:
        if inp.drawdown_block:
            return Decision("NO TRADE", "R-14A", ["DRAWDOWN_CONTROL"])
        if inp.event_wait:
            return Decision("WATCHLIST", "R-14B", ["EVENT_WAIT"])
        if inp.regime_cap:
            return Decision("WATCHLIST", "R-14C", ["REGIME_CAP"])
        if not inp.setup_ok or not inp.trigger_met or inp.entry_zone_missed:
            if inp.entry_zone_missed:
                return Decision("NO TRADE", "R-14D", ["ENTRY_ZONE_MISSED", "TRIGGER_NEEDED"])
            return Decision("WATCHLIST", "R-14D", ["TRIGGER_NEEDED"])
        if c < t["c_buy"]:
            return Decision("WATCHLIST", "R-14E", ["LOW_CONFIDENCE"])
        if inp.rr_primary is None or inp.rr_primary < 1.5 or inp.net_rr_primary is None or inp.net_rr_primary < 1.3:
            return Decision("WATCHLIST", "R-14F", ["POOR_RR"])
        if not inp.risk_plan_ok:
            return Decision("WATCHLIST", "R-14G", [inp.risk_reason or "STOP_TOO_WIDE_FOR_SAFE_SIZE"])
        if inp.limits_block:
            return Decision("NO TRADE", "R-14H", ["LIMIT_BLOCKED"])
        if inp.ev is not None and inp.ev <= 0:
            return Decision("NO TRADE", "R-14I", ["NEGATIVE_EXPECTED_VALUE"])
        if inp.stress_ev is not None and inp.stress_ev <= 0:
            return Decision("WATCHLIST", "R-14I", ["NEGATIVE_EV_UNDER_STRESS"])
        high = (
            s >= 70
            and c >= t["c_high"]
            and inp.rr_primary >= 2.0
            and inp.net_rr_primary >= 1.7
            and not inp.major_red_flag
            and (inp.stress_ev is None or inp.stress_ev > 0)
        )
        conviction = "HIGH" if high else ("MEDIUM" if s >= 55 else "LOW")
        reasons = ["POSITIVE_SCORE", "ENTRY_CONDITIONS_MET", "RISK_OK"]
        return Decision("BUY", "R-15", reasons, conviction=conviction)

    # Held: BUY MORE path.
    if inp.drawdown_block:
        return Decision("HOLD", "R-16A", ["DRAWDOWN_CONTROL"])
    if inp.price_below_avg_cost:
        return Decision("HOLD", "R-16B", ["ADD_BELOW_AVERAGE_COST"])
    if inp.add_count >= 2:
        return Decision("HOLD", "R-16B", ["ADD_LIMIT_REACHED"])
    if not inp.add_trigger_met:
        return Decision("HOLD", "R-16B", ["ADD_NO_TRIGGER"])
    if s < 55 or c < t["c_more"]:
        return Decision("HOLD", "R-16C", ["CONVICTION_NOT_ENOUGH_TO_ADD"])
    if inp.event_wait:
        return Decision("HOLD", "R-16D", ["EVENT_WAIT"])
    if inp.regime_cap:
        return Decision("HOLD", "R-16D", ["REGIME_CAP"])
    if not inp.add_rr_ok:
        return Decision("HOLD", "R-16E", ["POOR_RR"])
    if not inp.risk_plan_ok:
        return Decision("HOLD", "R-16E", [inp.add_plan_reason or "STOP_TOO_WIDE_FOR_SAFE_SIZE"])
    if not inp.add_limits_ok:
        return Decision("HOLD", "R-16F", ["ADD_BLOCKED_BY_LIMIT"])
    if inp.ev is not None and inp.ev <= 0:
        return Decision("HOLD", "R-16G", ["NEGATIVE_EXPECTED_VALUE"])
    if inp.stress_ev is not None and inp.stress_ev <= 0:
        return Decision("HOLD", "R-16G", ["NEGATIVE_EV_UNDER_STRESS"])
    high = s >= 70 and c >= t["c_high"] and inp.rr_primary is not None and inp.rr_primary >= 2.0
    return Decision("BUY MORE", "R-17", ["POSITIVE_SCORE", "ADD_CONDITIONS_MET", "RISK_OK"], conviction="HIGH" if high else "MEDIUM")


VERDICT_TEXT = {
    "BUY": "BUY - the checks lean positive and the risk is acceptable.",
    "BUY MORE": "BUY MORE - adding a limited amount fits your plan and your risk limits.",
    "HOLD": "HOLD - keep what you own. No strong reason to add or to sell now.",
    "PARTIAL SELL": "PARTIAL SELL - risk rose or the view weakened. Sell part of the position and protect the rest.",
    "SELL": "SELL - exit the position. The stop was hit, the idea was proven wrong, or the view is clearly negative.",
    "WATCHLIST": "WATCHLIST - interesting, but not ready. Wait for the stated trigger before buying.",
    "IGNORE": "IGNORE - this instrument does not fit the app rules or the outlook is clearly negative. Do not buy.",
    "NO TRADE": "NO TRADE - the conditions are not good enough to act right now.",
    "DATA_STALE": "DATA STALE - the data is too old to make a decision. Refresh the data first.",
    "INSUFFICIENT_DATA": "INSUFFICIENT DATA - there is not enough history to make a decision.",
    "DATA_UNAVAILABLE": "DATA UNAVAILABLE - a data source failed. Try again later.",
}

WHAT_IT_MEANS = {
    "BUY": "A BUY means the checks lean positive and the plan defines where you would get out.",
    "BUY MORE": "A BUY MORE means you already own this and adding a limited amount fits your limits. The app never adds to a losing position.",
    "HOLD": "A HOLD means keep what you own. Your stop and target stay in place.",
    "PARTIAL SELL": "A PARTIAL SELL means sell part of the position and keep the rest.",
    "SELL": "A SELL means close the position. A stop-loss is a planned exit price that limits loss.",
    "WATCHLIST": "A WATCHLIST item is not a buy now. It becomes interesting only when the trigger is met.",
    "IGNORE": "An IGNORE item failed a rule or has a clearly negative outlook.",
    "NO TRADE": "NO TRADE means do nothing for now. The reasons are listed below.",
    "DATA_STALE": "This screen cannot decide with old data.",
    "INSUFFICIENT_DATA": "This screen cannot decide without enough price history.",
    "DATA_UNAVAILABLE": "This screen cannot decide because a data source failed.",
}

REASON_TEXT = {
    "DATA_UNAVAILABLE": "A required data source failed.",
    "INSUFFICIENT_DATA": "There is not enough price history.",
    "DATA_STALE": "The latest data is older than the freshness rule allows.",
    "SUITABILITY_EXIT": "This instrument no longer fits the app rules.",
    "NOT_ALLOWED_MARKET": "This market is not allowed.",
    "INSTRUMENT_SUSPENDED": "Trading in this instrument is suspended.",
    "LOW_LIQUIDITY": "Too little daily trading to buy or sell safely.",
    "LISTING_TOO_NEW": "This instrument is listed too recently.",
    "PENNY_STOCK": "The price is below the minimum allowed.",
    "NEGATIVE_OUTLOOK": "The checks lean clearly negative.",
    "CRITICAL_EVENT": "A serious negative event was reported.",
    "MAJOR_RED_FLAG": "A major company warning sign was found.",
    "STOP_HIT": "The price reached the planned stop level.",
    "INVALIDATION_HIT": "The reason for the idea is no longer true.",
    "NEUTRAL": "The signals point both ways.",
    "SETUP_FORMING": "A setup is forming but is not ready.",
    "WATCH_FOR_ADD": "Keep the position. No add is allowed now.",
    "LOW_CONFIDENCE": "The checks do not agree strongly enough.",
    "EVENT_WAIT": "Company results are due soon, so new entries wait.",
    "REGIME_CAP": "The overall market trend is weak, so new entries wait.",
    "TRIGGER_NEEDED": "The entry trigger has not been met yet.",
    "ENTRY_ZONE_MISSED": "The price moved past the entry zone. Do not chase it.",
    "POOR_RR": "The possible reward is small compared with the risk.",
    "STOP_TOO_WIDE_FOR_SAFE_SIZE": "The stop is too wide for a safe position size.",
    "POSITION_TOO_SMALL": "The allowed position is below the smallest tradable size.",
    "LIMIT_BLOCKED": "A portfolio limit blocked this trade.",
    "ADD_BLOCKED_BY_LIMIT": "A portfolio limit blocks adding more.",
    "NEGATIVE_EXPECTED_VALUE": "The expected value is not positive.",
    "NEGATIVE_EV_UNDER_STRESS": "The expected value turns negative when costs are doubled.",
    "ADD_BELOW_AVERAGE_COST": "Price is below your average cost. The app never averages down.",
    "ADD_NO_TRIGGER": "There is no fresh add trigger.",
    "ADD_LIMIT_REACHED": "This position already reached the add limit.",
    "CONVICTION_NOT_ENOUGH_TO_ADD": "The view is not strong enough to add more.",
    "DRAWDOWN_CONTROL": "A drawdown control is active. New entries wait.",
    "RISK_OVERRIDE": "A risk rule overrides the score.",
    "POSITIVE_SCORE": "The checks lean positive.",
    "ENTRY_CONDITIONS_MET": "The entry conditions are met.",
    "RISK_OK": "The risk plan passes the checks.",
    "ADD_CONDITIONS_MET": "The add conditions are met.",
}


def explanation_text(decision: Decision, record: dict[str, Any]) -> str:
    """Build a plain-language explanation from the stored record. No invented numbers."""
    label = decision.label
    lines: list[str] = []
    lines.append(VERDICT_TEXT.get(label, label))
    lines.append(WHAT_IT_MEANS.get(label, ""))
    reasons = [REASON_TEXT.get(r, r.replace("_", " ").capitalize() + ".") for r in decision.reasons]
    lines.append("Why: " + " ".join(reasons))

    if record.get("score") is not None:
        lines.append(
            f"Overall score: {float(record['score']):.1f} out of 100 (a blend of the checks that were available)."
        )
    if record.get("confidence") is not None:
        lines.append(
            f"Confidence: {float(record['confidence']):.0f} out of 100. Confidence shows how strongly the checks agree. It is not a chance of profit."
        )
    if record.get("coverage") is not None:
        lines.append(
            f"Data coverage: {float(record['coverage']) * 100:.0f}% of the usual check groups. Missing groups lower confidence."
        )
    for ai_line in record.get("ai_summary") or []:
        lines.append(str(ai_line))
    if record.get("entry") is not None and record.get("stop") is not None:
        lines.append(
            f"If you buy near {record['entry']} and the stop at {record['stop']} is hit, the planned loss is about {record.get('max_loss', 'not set')} {record.get('currency', 'INR')}."
        )
        lines.append("A stop-loss is a planned exit price. Gaps can fill below the stop.")
    if record.get("target_1") is not None and record.get("target_2") is not None:
        lines.append(
            f"Targets: {record['target_1']} and {record['target_2']}. Reward to risk to the second target is {record.get('rr_primary', 'not set')} before costs."
        )
    if record.get("rr_primary") is not None and record.get("break_even_pct") is not None:
        lines.append(
            f"Break-even win rate: {record['break_even_pct']}%. You need to be right more often than this to cover costs over many trades."
        )
    if record.get("probability") is None:
        lines.append("No calibrated probability is shown. There are not enough scored outcomes yet.")
    else:
        lines.append("A calibrated probability is shown from past similar cases. It is an estimate, not a promise.")
    if record.get("setup"):
        lines.append(f"Setup: {str(record['setup']).replace('_', ' ').lower()}.")
    if record.get("atr") is not None:
        lines.append(f"Typical daily swing (ATR): {record['atr']}. This is past movement, not a forecast.")
    lines.append("What could go wrong: prices can gap past the stop, news can change quickly, and the available data groups are limited.")
    if record.get("invalidation"):
        lines.append(f"What would change this view: {str(record['invalidation']).rstrip('.')}.")
    if record.get("as_of"):
        lines.append(f"Based on stored prices up to {record['as_of']}.")
    lines.append(HONEST_NOTE)
    text = "\n".join(line for line in lines if line)
    bad = find_banned_words(text)
    if bad:  # pragma: no cover - guard against template edits
        raise ValueError(f"Explanation contains banned wording: {bad}")
    return text


def explanation_record(decision: Decision, record: dict[str, Any]) -> dict[str, Any]:
    return {
        "text": explanation_text(decision, record),
        "version": EXPLANATION_VERSION,
        "decision_version": DECISION_VERSION,
    }
