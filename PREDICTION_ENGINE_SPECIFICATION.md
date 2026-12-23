# PREDICTION ENGINE SPECIFICATION — Recommendation, Probability, and Expected-Value System

Version: 1.0
Date: 2026-12-17
Status: Draft for design review
Companions: `MASTER_REQUIREMENTS.md`, `TECHNICAL_ARCHITECTURE.md`, `DATABASE_SCHEMA.md`, `AI_MODELS_SPECIFICATION.md`, `RISK_MANAGEMENT_SPECIFICATION.md`

---

## 1. Purpose and non-negotiable rules

This document specifies how the App turns data and model outputs into one plain recommendation for a user: the labels, entry conditions, probability estimation, expected value, decision rules, and beginner-friendly reasoning. The companion `RISK_MANAGEMENT_SPECIFICATION.md` defines every risk number (stops, targets, size, exposure, costs, gap risk).

Rules that bind the prediction engine:

1. **No guarantees.** The engine never says or implies that a trade will work, that money will be made, or that a price is certain. Words like "guaranteed", "sure", "assured", "risk-free", "will rise", "cannot lose", "safe bet" are banned from all output text (a test scans templates and generated text).
2. **No fabricated probabilities.** A probability is shown only when it comes from a calibrated, versioned source with a recorded sample count (section 6). Otherwise the engine states "probability not available" and does not compute expected value from invented numbers. It shows the **break-even win rate** implied by reward and cost instead.
3. **Every actionable recommendation has a reason trail.** Label, evidence, counter-evidence, entry conditions, risk numbers, what would change the view, and a plain-language explanation are stored with it.
4. **Beginner-first language.** Every recommendation explains its reasoning in simple English: short sentences, active voice, no jargon without an inline definition, money amounts in the user's currency.
5. **Deterministic and versioned.** Same inputs, settings, prices, and version give the same label and numbers. Thresholds and formulas carry versions; old records keep their snapshot.
6. **Positions change the meaning.** The engine knows whether the user holds the instrument (paper position or real holding flag) and chooses between `BUY` and `BUY MORE`, or `HOLD` and `NO TRADE`.
7. **Models advise; the decision table decides.** Model outputs are evidence. No single model can create BUY, BUY MORE, SELL, or PARTIAL SELL.
8. **Risk plan is mandatory for actionable labels.** BUY and BUY MORE are never shown without stop, targets, R:R, size, and maximum loss. If risk cannot be computed safely (stale data, stop too wide, min size too large), the label is downgraded (section 10).
9. **Point-in-time.** Decisions use only data available at `as_of` (see `TECHNICAL_ARCHITECTURE.md` section 5.2).
10. **Never overwritten.** Every recommendation, prediction, snapshot, and lifecycle event is append-only (see `DATABASE_SCHEMA.md` section 7).

---

## 2. Label set and reconciliation

### 2.1 Canonical labels (v2)

These eight user-facing labels are the complete action set. System statuses are shown instead of a label when no decision can be made.

| Label | Applies to | Plain meaning for a beginner | Typical next step |
|---|---|---|---|
| **BUY** | Not held | "The checks lean positive, the entry conditions are met or defined, and the risk is acceptable." | Consider a small first position within the size shown. |
| **BUY MORE** | Held (paper or real-life flag) | "You already own this, the view is still positive, and adding a limited amount fits your risk limits." | Consider a limited add-on at the stated conditions; never average down into a losing trade. |
| **HOLD** | Held | "Keep what you own. No strong reason to add or to sell now." | No trade; keep stop and target in place. |
| **PARTIAL SELL** | Held | "Risk rose or the view weakened. Sell part of the position (default half) and protect the rest." | Sell the stated fraction; tighten or move the stop as stated. |
| **SELL** | Held | "Exit the position. The stop was hit, the idea was proven wrong, or the view is clearly negative." | Sell the full paper position; review the journal. |
| **WATCHLIST** | Not held | "Interesting, but not ready. Wait for the stated trigger." | Add to watchlist; review when the trigger price/condition is met. |
| **IGNORE** | Not held (held instruments get SELL with a suitability reason) | "Not suitable for this App's rules, or the outlook is clearly negative. Do not buy." | No action; hidden from default lists unless "show ignored" is on. |
| **NO TRADE** | Not held | "The instrument is eligible, but right now the conditions are not good enough to act." | Do nothing; reasons are listed. |

System statuses (not labels): `DATA_STALE`, `INSUFFICIENT_DATA`, `DATA_UNAVAILABLE`.

Sub-flags attached to a label (never separate labels):
- **Conviction:** `HIGH`, `MEDIUM`, `LOW` (derived from score and confidence; shown as text).
- **Urgency (SELL):** `NORMAL`, `HIGH` (stop hit, red flag, invalidation).
- **EVENT_WAIT:** results due within 3 trading days; caps new entries at WATCHLIST/NO TRADE; exits still allowed.
- **LOW_CONFIDENCE:** confidence below threshold; new-entry labels downgrade.
- **RISK_OVERRIDE:** hard exit or exit-review event overrides score (see 10.6).
- **TRIGGERED:** a WATCHLIST entry whose trigger condition was met; re-evaluated at the next scan or trigger check.
- **TRIGGER_NEEDED:** entry conditions defined but not yet met (price above the buy zone for a pullback setup, or below the breakout level).

### 2.2 Relationship to `MASTER_REQUIREMENTS.md` labels (change note CN-01)

`MASTER_REQUIREMENTS.md` section 6.1 defined STRONG_BUY, BUY, WATCHLIST, HOLD, REDUCE, SELL, STRONG_SELL, AVOID, IGNORE plus system states. This specification simplifies them into the eight labels above so a beginner sees one meaning per action. Mapping for existing records, settings, and tests:

| Old label | New label | Note |
|---|---|---|
| STRONG_BUY | BUY with `conviction=HIGH` | Same thresholds (S ≥ 70, C ≥ 65, R:R ≥ 2.0, no red flags). |
| BUY | BUY | Unchanged logic; conviction MEDIUM or LOW-HIGH per score band. |
| BUY (held / add) from old table | BUY MORE | New label with add-on rules in section 11.5. |
| HOLD (held) | HOLD | Same. |
| HOLD (not held, neutral) | NO TRADE | Neutral non-held instruments are "do nothing", which is NO TRADE. |
| REDUCE | PARTIAL SELL | Default 50% exit; threshold -40 < S ≤ -15 with C ≥ 50 or red flag/limit rule. |
| SELL | SELL | Same; urgency HIGH for risk override. |
| STRONG_SELL | SELL with `urgency=HIGH`, `conviction=HIGH` | S ≤ -70, C ≥ 65 (crypto 70). |
| AVOID | IGNORE (outlook reason) | Negative outlook for not-held becomes IGNORE; suitability gates are also IGNORE. |
| WATCHLIST | WATCHLIST | Same; includes low-confidence and trigger-needed cases. |
| IGNORE | IGNORE | Suitability gates; reason codes unchanged. |
| System states | System states | Unchanged. |

This change note must be reflected in the requirements baseline at the next revision; old stored records keep their original text and labels and are displayed as recorded.

---

## 3. Inputs

| Input | Source | Used for |
|---|---|---|
| Instrument record (market, status, liquidity inputs, tick size, qty step, min value) | `instruments` | Eligibility gates, sizing |
| Freshness and data-quality status | `FreshnessEvaluator`, `instrument_quality` | System states, confidence coverage |
| Candles (adjusted; daily primary, weekly context, intraday optional) | `DataView` | Technical engine, risk stops/targets, gap history |
| Fundamentals snapshot | `DataView` (filing-time filtered) | Fundamental engine (stocks) |
| News matches and sentiment aggregates | `DataView` (published-time filtered) | Sentiment engine |
| Model outputs (baselines, classical, Kronos) with calibration | Forecast service / registry | ML score, probability, uncertainty |
| Market regime and benchmark data | Market context engine | Context adjustments, confidence |
| Calibration factors, scoreboards, track records | `calibration_factors`, `scoreboard_snapshots` | Confidence, probability, expected value |
| User profile: held context, risk profile, capital, limits, beginner mode | `user_profile`, `risk_profile_versions`, `v_existing_positions`, `paper_positions`, `v_cash_balances` | Position context, sizing, limit checks |
| Settings snapshot (weights, thresholds, horizons, deadbands, cost preset) | versioned settings | All thresholds; stored frozen with the record |
| Clock / market calendar | `ClockPort`, `MarketCalendar` | Validity windows, event wait, market status |
| Portfolio state (open risk, exposures, drawdown) | risk service | Limit checks, drawdown controls |

If a required input is missing or stale, the engine does not invent it. Coverage drops and the label follows the gates in section 10.

---

## 4. Pipeline (stage by stage)

The pipeline runs per instrument inside a scan, in a backtest (with `as_of = bar time`), or in replay. Each stage is a pure function where possible; all outputs are recorded.

```
Stage 0  Context build        settings snapshot, profile, portfolio state, clock, calendar
Stage 1  Data gate            freshness, availability, minimum history      -> system states
Stage 2  Eligibility gates    liquidity, age, price, status, quality,...     -> IGNORE
Stage 3  Market context       regime label, override flags, conviction tweaks
Stage 4  Engine scores        technical, fundamental, sentiment, ML(+Kronos) -> EngineResult[]
Stage 5  Setup & entry        setup type, entry zone, trigger condition, invalidation levels
Stage 6  Probability           calibrated probability if available; else none (honest)
Stage 7  Fusion               composite S, confidence C, penalties, weights used
Stage 8  Risk plan            stop, T1, T2, R:R, size, costs, limits        (risk spec)
Stage 9  Expected value       EV from calibrated probability + costs; else break-even win rate
Stage 10 Decision table       label, sub-flags, matched rule id, reason codes
Stage 11 Explanation          plain-language record built from stage outputs
Stage 12 Persist & ledger     recommendation, snapshot, events, predictions, forecasts
```

Short-circuits: a system state or IGNORE stops before Stage 5; an exit override (stop hit, invalidation, red flag on a held instrument) skips score fusion and goes to SELL/PARTIAL SELL with urgency. Stages 1–2 still write a complete record with no risk plan.

---

## 5. Setup classification and entry conditions

Entry conditions exist only for new-entry labels (BUY) and add-on labels (BUY MORE). Context labels (WATCHLIST, HOLD, IGNORE, NO TRADE, system states) still store the conditions that would change the view.

### 5.1 Setup types
| Setup | Meaning | Required evidence (all from Stage 4 metadata) |
|---|---|---|
| TREND_FOLLOWING | Trend is up and momentum agrees | Price above SMA200 (or structure higher highs), SMA50 ≥ SMA200 or rising, ADX ≥ 20 with +DI ≥ −DI, trend sub-score ≥ +20, no major bearish divergence |
| PULLBACK_IN_UPTREND | Uptrend is intact but price pulled back near support | Uptrend conditions hold; price within the pullback zone (support / SMA20–50 / Fibonacci 38–62% of last swing); momentum stabilising (RSI not collapsing below 40 or turning up); stop structure available |
| BREAKOUT | Price is at or above a defined resistance/pivot | Closing price above pivot resistance (or trigger level) with volume confirmation (volume ≥ 1.5× 20-day average or volume z-score ≥ 1), structure support below, R:R passes |
| REVERSAL | Trend is down/sideways and a turn is forming | Defined support held, bullish reversal evidence (higher low + momentum divergence or bullish reversal pattern), reversal confirmed by a close above a trigger level, strict small size, stop below the support |
| No setup | None of the above | Label cannot be BUY or BUY MORE. Can be WATCHLIST (setup forming) or NO TRADE/HOLD. |

Setup type, evidence, and the score contribution are stored on the record. A setup is never chosen for display only; the decision table uses it.

### 5.2 Entry price, entry zone, and trigger
- **Entry price** used for risk math is the latest final close on the primary timeframe (default) or the latest fresh quote when the user acts during market hours and the quote passes freshness. The record states which price was used and its timestamp.
- **Entry zone:**
  - TREND_FOLLOWING / BREAKOUT: zone from trigger level to trigger × (1 + chase limit). Default chase limit: stocks 2.0% above trigger, crypto 3.0% (configurable, versioned).
  - PULLBACK: zone from support level to support × (1 + pullback width). Default pullback width: stocks 2.0%, crypto 3.5%, capped by the current ATR (zone width ≤ 1.0 × ATR).
  - REVERSAL: zone from confirmation trigger to trigger × (1 + chase limit), only after the confirmation close.
- **Trigger conditions (specific and testable):**
  - Pullback: price enters zone AND a stabilisation clue appears on a closed bar (close above previous bar high, or RSI turning up from ≥ 35, or bullish reversal candle). LIMIT order in the zone is allowed if the user sets it; the trigger is re-checked.
  - Breakout: daily close above trigger level (stocks) or 4h close above trigger level (crypto medium), with volume confirmation. Intraday touches do not count by default.
  - Trend following: price closes above the 20-day high of the last 10 bars OR closes back above SMA20 after being below it, provided the trend conditions hold.
  - Reversal: close above the confirmation level (last swing high or SMA20) after a higher low.
- **Trigger status:** if the trigger is not met at scan time, the label is WATCHLIST with sub-flag `TRIGGER_NEEDED` (not BUY). If it is met, entry conditions are met and the label may be BUY.
- **Do not chase:** if price is already above entry zone high, the label is NO TRADE (reason `ENTRY_ZONE_MISSED`) until a new setup forms or price returns into the zone. There is no market entry above the chase limit.
- **Validity window:** new-entry WATCHLIST/BUY conditions expire after 10 trading days (stocks) or 14 calendar days (crypto) unless the scan refreshes them. Expired items become EXPIRED lifecycle status and are re-evaluated normally at the next scan.
- **Invalidation before entry:** any of these cancels a WATCHLIST/BUY trigger: close below the invalidation level (for example the support that defined the setup), a major red flag, results event entering the window, regime turning bad (index crosses below SMA200 with falling slope), data becoming stale. The record lists the invalidation level with the trigger.

### 5.3 Global entry preconditions for BUY
All must be true:
1. System state is not a status label (fresh, enough data, sources okay).
2. No suitability gate failed (otherwise IGNORE).
3. NOT EVENT_WAIT (results due within 3 trading days) and no CRITICAL event flag unresolved.
4. Market regime is not in a strong downtrend unless the setup is REVERSAL with extra confirmation (default: if index is below SMA200 and SMA200 is falling, BUY requires C one level higher or is capped at WATCHLIST; recorded).
5. Composite score and confidence meet the BUY thresholds in section 10.
6. A named setup exists and entry conditions are met (not TRIGGER_NEEDED, not ENTRY_ZONE_MISSED).
7. Risk plan valid: stop below entry, primary R:R ≥ gate, size ≥ minimum tradable, portfolio limits pass (or a smaller allowed size exists).
8. If a calibrated probability exists, expected value after costs is > 0 (section 9). If it is ≤ 0, the label is at most WATCHLIST/NO TRADE with reason `NEGATIVE_EXPECTED_VALUE`.
9. Crypto: BTC/market regime not in confirmed bear (BTC below SMA200 and falling) unless the label is capped at WATCHLIST (crypto bear rule from requirements 6.3) — recorded as a confidence reduction of 10 points and no HIGH conviction.

### 5.4 Entry preconditions for BUY MORE (add-on rules)
BUY MORE is intentionally stricter than BUY. All must hold:
1. The instrument is held (paper position or real-life flag); position was opened from an active BUY recommendation or is flagged as held.
2. The original thesis is intact: no stop hit, no invalidation, no PARTIAL SELL/SELL recommendation active, no major red flag.
3. Composite score S ≥ 55 and confidence C ≥ 60 (crypto 65), higher than the BUY bar because averaging up increases exposure.
4. Price is at or above the current position's average cost (no adding to a losing position; no averaging down). If price is below average cost, the only allowed actions are HOLD, PARTIAL SELL, or SELL.
5. A fresh add-on trigger is met: either price closed above the previous add-on/target level with trend intact, or a new pullback setup with its own trigger formed after the last add (at least 3 trading days later).
6. Add sizing cap: each add ≤ 50% of the original position's units; maximum 2 adds per position; combined position value ≤ single-position cap; combined open risk (all units at the working stop) ≤ per-trade risk limit and portfolio total risk limit.
7. Blended risk math is shown: new average cost, new total units, new working stop (kept or tightened, never loosened below the original stop unless the thesis changes and a new stop is justified and shown), risk per unit, total max loss, and new R multiple basis. The original recommendation record is never edited; the add is a new recommendation.
8. Entry conditions of section 5.2 apply to the add trigger itself.

If these fail while the position is fine, the label is HOLD (reason `ADD_CONDITIONS_NOT_MET`), not BUY MORE.

### 5.5 Acceptance criteria
- AC-E-01: A PULLBACK setup with price in zone and no stabilisation clue yields WATCHLIST `TRIGGER_NEEDED`, not BUY.
- AC-E-02: A BREAKOUT setup with trigger met on a close but volume below 1.5× average yields WATCHLIST with reason `VOLUME_NOT_CONFIRMED`.
- AC-E-03: Price 3.5% above the trigger for a stock (chase limit 2%) yields NO TRADE `ENTRY_ZONE_MISSED`.
- AC-E-04: A BUY More attempt below average cost is rejected and the label is HOLD with reason `ADD_BELOW_AVERAGE_COST`.
- AC-E-05: A held position with S=58, C=62, price above cost, add cap respected and limits passing yields BUY MORE; a third add is blocked.
- AC-E-06: Results due in 2 days caps a new entry at WATCHLIST with `EVENT_WAIT`; an existing stop breach still yields SELL.
- AC-E-07: Every BUY/BUY MORE record contains setup type, trigger rule, entry price used, entry zone, invalidation level, and validity window.
- AC-E-08: When the trigger is met for a WATCHLIST record, the next trigger check emits TRIGGERED and re-evaluates the label.

---

## 6. Probability estimation (honest, calibrated, or absent)

### 6.1 What a displayed probability means
The engine shows a probability only as **"estimated chance that the target is reached before the stop, based on past similar cases"** — never as a promise. It is optional output. Many recommendations will show no probability at all; that is expected and correct.

### 6.2 Allowed sources of probability (in order of preference)
1. **Calibrated direction/return model:** for the horizon, class probability of reaching the favorable outcome (section 6.3), from a champion model whose reliability was checked on unseen data and on ≥ 30 live outcomes; with calibration factor and sample count stored.
2. **Calibrated Kronos path statistics:** share of sampled paths whose final close crosses a threshold; accepted only if the model passed the skill gate and interval calibration, and then only as one input (not a sole probability source).
3. **Empirical track record of similar signals:** historical frequency of T2-before-stop (or T1-before-stop) for the same label + setup type + market + horizon bucket in the App's own ledger or walk-forward history, when that bucket has ≥ 30 scored cases. Track record is empirical frequency, not model extrapolation.

### 6.3 Deriving the two outcomes needed for EV
The risk plan defines: entry E, stop S, T1, T2. For probability purposes:
- `p_win` = estimated chance that **T2 is reached before the stop** (primary R:R outcome).
- `p_loss` = 1 − p_win for the simple two-outcome case (stop or any non-target horizon close treated as loss for EV conservatism; see 9.2).
- Partial T1 variant (three outcomes: T1-first then breakeven, T2-first, stop-first) is computed only when the engine has a calibrated probability for each of the three, or from a bucket with ≥ 30 cases per outcome; otherwise the simple two-outcome EV is shown with a note that T1 partial profit may improve results.
- Mapping from model probabilities: a 3-class direction model gives p_up, p_flat, p_down; the engine maps p_up adjusted by the probability that the move is large enough to reach the target (from the return quantile model's q50/q90 and the target distance) using a documented, versioned transform. If the transform cannot be estimated from validation data (sample too small), no probability is shown.

### 6.4 Calibration requirements (must all hold before display)
1. Calibration was fitted on validation data only; held-out test reliability was reported (ECE, Brier, curve) and passed the threshold (default ECE ≤ 0.10 or better than baseline Brier).
2. Live calibration from the ledger is tracked; if live ECE > 0.10 with ≥ 30 outcomes, the displayed probability is hidden until recalibrated (confidence also reduced).
3. Sample count is known and shown (for example "based on 41 similar past setups" or "model, 240 test samples").
4. Probability is clipped to [0.05, 0.95] for display; if the raw calibrated value falls outside the calibrated support, show that it is an extrapolation or hide it.
5. Probability is stored in the prediction snapshot with source, model/bucket id, calibration version, sample count, and timestamp.

### 6.5 Prohibited practices (tests enforce)
- Inventing a probability from a score (for example "score 62 means 62% chance") is forbidden.
- Showing "up probability" from a raw uncalibrated model, or from a single Kronos path, is forbidden.
- Showing a percentage with sample count < 30 is forbidden (the engine may show "not enough history yet").
- Treating confidence (0–100) as a probability is forbidden; the UI separates "confidence in this view" from "estimated chance of reaching the target".
- Using different probability definitions for EV and for display is forbidden; one stored probability per outcome type per record.

### 6.6 When probability is unavailable
The record stores `probability: null` with reason (`NO_MODEL`, `MODEL_FAILED_SKILL_GATE`, `CALIBRATION_FAILED`, `SMALL_SAMPLE`, `NO_TRACK_RECORD`). The UI shows the **break-even win rate** instead: "For this reward and these costs you need to be right more than X% of the time just to break even." No EV number is shown.

### 6.7 Acceptance criteria
- AC-P-01: With no trained model and no bucket ≥ 30, the record has probability null with a reason, and the UI shows only the break-even win rate.
- AC-P-02: A displayed probability has source id, calibration version, sample count, and is within [0.05, 0.95]; a test scans every rendered record for these fields.
- AC-P-03: A model with live ECE > 0.10 and ≥ 30 outcomes has its probability hidden and confidence reduced.
- AC-P-04: The same stored probability value is used for EV and for display (single field).
- AC-P-05: A test fails if generated text or scores map a score directly to a percentage without a calibrated source.

---

## 7. Score fusion and confidence

### 7.1 Module scores
Each engine returns `score` in [-100, +100], `coverage` in [0, 100], evidence items. Default weights (versioned, editable in Advanced; stored in the snapshot):

| Module | Stocks | Crypto |
|---|---|---|
| Technical | 35% | 45% |
| Fundamental | 30% | 0% (redistributed) |
| Sentiment | 15% | 20% |
| ML forecast (classical + Kronos) | 20% | 25% |
| Market context | 0% | 10% |

- Missing/unavailable module weight is redistributed proportionally and recorded in `weights_used_json`.
- `S_raw = sum(w_i × s_i) / sum(w_i)`.
- Conflict penalty: if two or more modules with weight ≥ 15% have opposite signs with magnitude ≥ 30, multiply by 0.75 toward zero. Store both `S_raw` and `S`.
- Horizon adjustment: for SWING, part of the fundamental weight moves to technical (50% of its weight), recorded. Crypto Short uses higher technical weight per config.
- All module scores must come from stored engine metadata; the engine never re-derives them.

### 7.2 Confidence (not a probability)
`C = 0.25×coverage + 0.25×agreement + 0.15×strength + 0.20×track_record + 0.15×calibration`, each 0–100:
- coverage: share of required data present and fresh.
- agreement: `100 × (1 − spread/200)` over weighted module scores.
- strength: `min(|S|/70, 1) × 100`.
- track_record: rolling hit rate of the same label + horizon + market + bucket; neutral 50 until ≥ 30 outcomes.
- calibration: `clip(100 × (1 − 2×Brier), 0, 100)` for model outputs; neutral 50 until ≥ 30 outcomes.

Rule: confidence cannot exceed coverage by more than 10 points. Confidence words: LOW < 55, MEDIUM 55–70, HIGH > 70 (crypto thresholds +5 where stated in section 10). Confidence is always labelled "confidence", never "probability".

### 7.3 Track records and bucket definition
Track-record buckets use the App's own ledger and walk-forward history, keyed by label + setup type + market + horizon (+ confidence band where sample allows). Buckets with < 30 outcomes report neutral 50 and "not enough history yet". Old records keep the bucket definition they used. This prevents cherry-picked or tiny-sample statistics from influencing confidence or probability.

---

## 8. Risk plan hand-off and R:R

The prediction engine calls the risk engine (see `RISK_MANAGEMENT_SPECIFICATION.md`) and receives a `RiskPlan`. R:R definitions used by the decision table:

- `R_unit = entry − stop` (long-only; must be > 0).
- `rr_t1 = (T1 − entry) / R_unit`; `rr_primary = (T2 − entry) / R_unit`.
- `net_rr_primary` = reward net of estimated round-trip costs and slippage divided by risk including costs (formula in risk spec section 7).
- Gates: BUY requires `rr_primary ≥ 1.5` (net of costs still ≥ 1.3); HIGH conviction requires `rr_primary ≥ 2.0` and net ≥ 1.7. BUY MORE requires `rr_primary ≥ 1.5` on the add tranche with its own stop. WATCHLIST allows any R:R but the reason states when it is below 1.5.
- R:R is never calculated with an assumed favorable exit price. Targets come from the rule set (structure or R multiple) only.

If the risk plan is invalid (stop ≥ entry, stop too wide, min order > allowed size, limit breach with no smaller valid size), the label cannot be BUY or BUY MORE. It becomes WATCHLIST (setup forming or stop too wide / size too small) or NO TRADE (limits fully used, entry zone missed), with a reason code.

---

## 9. Expected value (EV) and break-even win rate

### 9.1 Two-outcome EV in R units
For a trade with reward `Rr = rr_primary` (in R units) and estimated `p_win` (calibrated chance T2 is reached before stop):

- Costs in R units: `c_R = round_trip_cost_estimate / (units × R_unit)` (brokerage, taxes, exchange fees, GST, stamp duty, DP charges, plus modeled slippage).
- `EV_R = p_win × (Rr − c_R) − (1 − p_win) × (1 + c_R)`.
- `EV_currency = EV_R × units × R_unit`.
- Positive EV requires `EV_R > 0`. If `EV_R ≤ 0`, no new-entry label; reason `NEGATIVE_EXPECTED_VALUE`.

### 9.2 Break-even win rate (shown even when probability is unavailable)
Set `EV_R = 0` and solve: `p_be = (1 + c_R) / (1 + Rr)`. The UI shows this as a plain sentence: "For this reward and these costs you need to be right more than X% of the time just to break even. Being right less often loses money over many trades." This is arithmetic from the trade's own numbers, not a probability estimate, so it is always allowed.

### 9.3 Three-outcome (partial T1) variant
When calibrated probabilities exist for three outcomes (T1 first then breakeven, T2 first, stop first), with `p1 + p2 + p_stop = 1` and T1 partial default 50%:
`EV_R = p2 × (Rr − c_R) + p1 × (0.5 × rr_t1 − c_R) + p_stop × (−1 − c_R)` (approximation with stop at breakeven after T1; fees for both legs are included in c_R). Otherwise the two-outcome model is used with a note that partial profit at T1 is not included.

### 9.4 Honest limits of EV
- EV is an estimate conditioned on the stored probability and costs. It is not a promise, not a target, and not a reason to increase size.
- If probability is absent, EV is absent (`ev: null`); only the break-even win rate and R:R are shown.
- EV never drives position size (sizing is fixed-fractional risk based on the stop; see risk spec).
- Uncertainty: when probability has a wide confidence interval (wide calibration bin), EV is shown as a range (low/base/high from the interval) or hidden if the interval crosses zero; a range crossing zero shows "not clearly positive".
- Cost sensitivity: EV is also computed at 2× costs and 2× slippage (stress EV). If stress EV ≤ 0, the recommendation is capped at WATCHLIST with reason `NEGATIVE_EV_UNDER_STRESS`.

### 9.5 Worked example (hypothetical, illustrative only)
Capital ₹100,000; risk per trade 0.5% = ₹500. Entry ₹500, stop ₹470 → R/share ₹30 → units = floor(500/30) = 16 (position value ₹8,000). T1 ₹545 (1.5R), T2 ₹575 (2.5R). Estimated round-trip costs plus slippage ₹38 → `c_R = 38 / (16 × 30) = 0.079R`.
- Break-even win rate: `(1 + 0.079) / (1 + 2.5) = 1.079 / 3.5 = 30.8%`.
- Suppose calibration allows a probability of 41% (with 60+ scored cases in the bucket, ECE ≤ 0.10): `EV_R = 0.41 × (2.5 − 0.079) − 0.59 × 1.079 = 0.9926 − 0.6366 = +0.356R`; `EV_currency = 0.356 × 480 = ₹171` expected.
- The explanation says: "The App estimates about a 41% chance of reaching the target before the stop, based on 60+ similar past setups. You need more than 30.8% to cover costs. If the target is hit you could gain about ₹1,200 before costs; if the stop is hit you lose about ₹480 plus costs. These are estimates, not promises."
- If no calibrated probability exists, the UI shows only the break-even 30.8% and R:R 2.5, and no EV number.

### 9.6 Acceptance criteria
- AC-EV-01: Given Rr=2.5 and c_R=0.079, the displayed break-even win rate is 30.8% (within rounding), independent of any probability.
- AC-EV-02: With probability null, `ev` is null and no currency EV appears; a test scans the rendered payload.
- AC-EV-03: With p_win=41% and the example numbers, EV_R = +0.356R ± 0.001 and EV currency = ₹171 ± ₹1.
- AC-EV-04: If EV_R ≤ 0 with calibrated probability, the label is not BUY/BUY MORE and reason `NEGATIVE_EXPECTED_VALUE` is stored.
- AC-EV-05: Stress EV at 2× costs ≤ 0 caps the label at WATCHLIST with reason `NEGATIVE_EV_UNDER_STRESS`.
- AC-EV-06: EV interval crossing zero is displayed as "not clearly positive" and does not allow HIGH conviction.
- AC-EV-07: Changing risk-per-trade or capital changes units, `c_R`, and EV currency consistently; the risk plan, EV, and explanation show the same numbers.

---

## 10. Decision table (v2, deterministic)

Evaluated in this order. First match wins. Every row stores its rule id (`R-xx`). Confidence thresholds show stocks first and crypto in brackets where they differ. `C_buy` = 55 (crypto 60), `C_high` = 65 (crypto 70), `C_more` = 60 (crypto 65), `C_sell` = 55 (crypto 60), `C_ignore` = 55 (crypto 60).

### 10.1 System states (before labels)
| Order | Condition | Result |
|---|---|---|
| R-01 | Data source failed for required data | `DATA_UNAVAILABLE` |
| R-02 | Not enough history / required category missing | `INSUFFICIENT_DATA` |
| R-03 | Required data older than freshness rule | `DATA_STALE` |

### 10.2 Eligibility gates and overrides
| Order | Condition | Not held | Held |
|---|---|---|---|
| R-04 | Suitability gate fails (not allowed market/segment; suspended/delisted; no trade in 5 sessions; 20-day traded value below floor; listing age < 180d stocks / < 90d crypto; stock price < ₹10; stablecoin/leveraged/non-allowed quote; quality score < 60) | `IGNORE` (reason code recorded) | `SELL` with urgency `HIGH`, reason `SUITABILITY_EXIT` (note if trading is restricted) |
| R-05 | Stop hit, invalidation condition met, or CRITICAL fraud/hack/insolvency event | `IGNORE` with reason `NEGATIVE_OUTLOOK` / `CRITICAL_EVENT` | `SELL`, urgency `HIGH`, `RISK_OVERRIDE` |
| R-06 | Major red flag (pledge > 25%, negative net worth, audit qualification, 3 years negative OCF, crypto hack ≤ 30 days) without stop/invalidation | `WATCHLIST` capped, reason `MAJOR_RED_FLAG` | `PARTIAL SELL`, reason `RISK_OVERRIDE`, `MAJOR_RED_FLAG` |

### 10.3 Score bands (after R-04..R-06)
| Order | Condition | Not held | Held |
|---|---|---|---|
| R-07 | S ≤ −70, C ≥ `C_high` | `IGNORE` (`NEGATIVE_OUTLOOK`, high conviction) | `SELL`, urgency `HIGH`, conviction `HIGH` |
| R-08 | −70 < S ≤ −40, C ≥ `C_sell` | `IGNORE` (`NEGATIVE_OUTLOOK`) | `SELL`, urgency `NORMAL` |
| R-09 | −40 < S ≤ −15, C ≥ 50 | `IGNORE` (`NEGATIVE_OUTLOOK`) | `PARTIAL SELL` (default sell 50%) |
| R-10 | −15 ≤ S < 15 | `NO TRADE` (`NEUTRAL`) | `HOLD` |
| R-11 | 15 ≤ S < 40, C ≥ 50 | `WATCHLIST` (`SETUP_FORMING`) | `HOLD` (`WATCH_FOR_ADD`) |
| R-12 | 15 ≤ S < 40, C < 50 | `NO TRADE` (`LOW_CONFIDENCE`) | `HOLD` (`LOW_CONFIDENCE`) |
| R-13 | S ≤ −15, C below its band (S ≤ −40 with C < `C_sell`; −40 < S ≤ −15 with C < 50) | `NO TRADE` (`LOW_CONFIDENCE`, leans negative) | `HOLD` (`LOW_CONFIDENCE`) |

### 10.4 Positive score bands (S ≥ 40)
A. If **not held**: check BUY conditions in this order; first failure decides the fallback:
1. EVENT_WAIT → `WATCHLIST` (`EVENT_WAIT`)
2. Market regime cap (index below SMA200 and SMA200 falling, not a confirmed reversal setup; or crypto BTC bear regime) → `WATCHLIST` (`REGIME_CAP`)
3. No named setup, trigger not met, or price outside entry zone → `WATCHLIST` (`TRIGGER_NEEDED`) or `NO TRADE` (`ENTRY_ZONE_MISSED`)
4. Confidence below `C_buy` → `WATCHLIST` (`LOW_CONFIDENCE`)
5. Primary R:R < 1.5 or net R:R < 1.3 → `WATCHLIST` (`POOR_RR`)
6. Risk plan invalid (stop too wide, size below minimum tradable) → `WATCHLIST` (`STOP_TOO_WIDE_FOR_SAFE_SIZE` or `POSITION_TOO_SMALL`)
7. Portfolio limits block and no smaller valid size exists → `NO TRADE` (`LIMIT_BLOCKED`)
8. Calibrated probability exists and EV_R ≤ 0 → `NO TRADE` (`NEGATIVE_EXPECTED_VALUE`); stress EV ≤ 0 → `WATCHLIST` (`NEGATIVE_EV_UNDER_STRESS`)
9. All pass → `BUY`.

B. BUY conviction: `HIGH` when S ≥ 70, C ≥ `C_high`, primary R:R ≥ 2.0, net R:R ≥ 1.7, no red flags, stress EV > 0 (or probability unavailable), entry conditions met; otherwise `MEDIUM` (S ≥ 55) or `LOW` (40 ≤ S < 55). High conviction adds no extra action; it only labels strength.

C. If **held**: check BUY MORE conditions in this order; first failure decides the fallback:
1. Add rules fail (thesis broken, price below average cost, no fresh add trigger, add count = 2, no room under caps) → `HOLD` (reason: `ADD_BELOW_AVERAGE_COST`, `ADD_NO_TRIGGER`, `ADD_LIMIT_REACHED`, `ADD_CONDITIONS_NOT_MET`)
2. S < 55 or C < `C_more` → `HOLD` (`CONVICTION_NOT_ENOUGH_TO_ADD`)
3. EVENT_WAIT or regime cap or trigger needed → `HOLD` (reason recorded)
4. Add tranche R:R < 1.5 or risk plan invalid → `HOLD` (`POOR_RR` / `STOP_TOO_WIDE_FOR_SAFE_SIZE` / `POSITION_TOO_SMALL`)
5. Portfolio/total-risk limits block the add and no smaller valid size exists → `HOLD` (`ADD_BLOCKED_BY_LIMIT`)
6. Calibrated probability exists and EV_R ≤ 0 → `HOLD` (`NEGATIVE_EXPECTED_VALUE`); stress EV ≤ 0 → `HOLD` (`NEGATIVE_EV_UNDER_STRESS`)
7. All pass → `BUY MORE` (conviction `HIGH` if S ≥ 70 and C ≥ `C_high` and R:R ≥ 2.0, else `MEDIUM`).

### 10.5 Label precedence summary
1. System state. 2. Suitability. 3. Risk override. 4. Score band (negative/neutral/weak positive). 5. BUY or BUY MORE check with ordered fallbacks. 6. Otherwise HOLD (held) / NO TRADE or WATCHLIST (not held).

### 10.6 Risk override rules (can bypass score bands)
- Stop hit (bar low ≤ stop on a daily bar, or close ≤ stop if the user chose close-only stops): `SELL` urgency HIGH, reason `STOP_HIT`.
- Invalidation condition true: `SELL` urgency HIGH, reason `INVALIDATION_HIT`.
- CRITICAL event flag (fraud, insolvency, hack/exploit ≤ 30 days for crypto, delisting notice): `SELL` urgency HIGH (`CRITICAL_EVENT`); not held → `IGNORE` (`CRITICAL_EVENT`).
- Major red flag on held: `PARTIAL SELL` (`RISK_OVERRIDE`).
- T1 reached: not a label change; handled by risk/paper rules (partial profit and stop to breakeven).
- Drawdown control breach (risk spec): blocks new BUY/BUY MORE as `NO TRADE`/`HOLD` reason `DRAWDOWN_CONTROL`; existing positions are not auto-sold except by their stops/invalidations.

### 10.7 Reasons codes (complete list used by the table)
System: `DATA_UNAVAILABLE`, `INSUFFICIENT_DATA`, `DATA_STALE`. Gates: `NOT_ALLOWED_MARKET`, `INSTRUMENT_SUSPENDED`, `NO_RECENT_TRADES`, `LOW_LIQUIDITY`, `LISTING_TOO_NEW`, `PENNY_STOCK`, `STABLECOIN_BASE`, `QUOTE_NOT_ALLOWED`, `LEVERAGED_TOKEN`, `LOW_DATA_QUALITY`. Outlook/overrides: `NEGATIVE_OUTLOOK`, `CRITICAL_EVENT`, `MAJOR_RED_FLAG`, `STOP_HIT`, `INVALIDATION_HIT`, `SUITABILITY_EXIT`. Conditions: `NEUTRAL`, `SETUP_FORMING`, `WATCH_FOR_ADD`, `LOW_CONFIDENCE`, `EVENT_WAIT`, `REGIME_CAP`, `TRIGGER_NEEDED`, `ENTRY_ZONE_MISSED`, `POOR_RR`, `STOP_TOO_WIDE_FOR_SAFE_SIZE`, `POSITION_TOO_SMALL`, `LIMIT_BLOCKED`, `ADD_BLOCKED_BY_LIMIT`, `NEGATIVE_EXPECTED_VALUE`, `NEGATIVE_EV_UNDER_STRESS`, `ADD_BELOW_AVERAGE_COST`, `ADD_NO_TRIGGER`, `ADD_LIMIT_REACHED`, `ADD_CONDITIONS_NOT_MET`, `CONVICTION_NOT_ENOUGH_TO_ADD`, `DRAWDOWN_CONTROL`.

### 10.8 Acceptance criteria (boundary tests required)
- AC-D-01: System states win over every label; priority order is DATA_UNAVAILABLE > INSUFFICIENT_DATA > DATA_STALE.
- AC-D-02: Suitability gate produces IGNORE for not held and SELL urgency HIGH for held, even if S is strongly positive.
- AC-D-03: S = 39.99 and C = 55 → WATCHLIST; S = 40 and all BUY conditions pass → BUY.
- AC-D-04: S = 70, C = 65, R:R = 2.0 stock → BUY conviction HIGH; same with C = 64.99 → BUY conviction MEDIUM (LOW/MEDIUM per S band).
- AC-D-05: S = 55, C = 60 held, price above cost, add trigger met, limits pass → BUY MORE; S = 54.99 → HOLD.
- AC-D-06: Held with price below average cost and S = 65 → HOLD `ADD_BELOW_AVERAGE_COST` (never BUY MORE, never averaged down).
- AC-D-07: Held with stop crossed and S = 80 → SELL urgency HIGH `STOP_HIT`.
- AC-D-08: Not held, neutral S = 0 → NO TRADE `NEUTRAL`; held → HOLD.
- AC-D-09: S = 60 with probability present and EV_R = −0.05 → NO TRADE `NEGATIVE_EXPECTED_VALUE`; without probability and R:R = 2.0 → BUY (break-even rate shown).
- AC-D-10: S = 60 with RR = 1.4 → WATCHLIST `POOR_RR`.
- AC-D-11: Results due in 2 days with S = 75 → WATCHLIST `EVENT_WAIT` (not held) / HOLD (held); stop breach still SELL.
- AC-D-12: Drawdown control active → new entries NO TRADE `DRAWDOWN_CONTROL`; held positions remain HOLD unless their own stop/invalidation triggers.
- AC-D-13: Every record stores matched rule id (`R-xx`) and reason codes; a table-driven test covers every row and every ordered fallback.
- AC-D-14: Crypto thresholds use the +5 confidence bumps; a stock decision table input with crypto flag uses crypto values in the record.

---

## 11. Beginner-friendly reasoning (mandatory on every recommendation)

### 11.1 What every recommendation explanation must contain
Even system-status records have a short plain message; interactive labels have the full structure. Order matters.

1. **Verdict line:** the label in plain words and what to do now. Example: "WATCHLIST — wait for the trigger before buying."
2. **What this means:** one or two sentences defining the action for a beginner ("A stop-loss is an automatic sell order at a price you choose, to limit loss.").
3. **Why (supporting reasons):** the top 3–5 evidence items, each with a plain sentence and the number behind it. Never only bullish reasons; include the strongest one or two that disagree.
4. **The numbers in money terms:** entry zone, stop, what you could lose if the stop hits (currency and % of practice money), targets, reward vs risk in plain words, position size in units and currency, estimated costs, and break-even win rate when probability is unavailable.
5. **What could go wrong:** at least one risk point (volatility, gap risk, thin data, conflicting signals, event risk, model uncertainty).
6. **What would change this view:** at least one invalidation or trigger condition (for WATCHLIST: the trigger; for BUY: invalidation level; for HOLD: conditions that would turn it to PARTIAL SELL or BUY MORE; for NO TRADE/IGNORE: what would reverse the view or re-check date).
7. **Where the numbers come from:** data timestamps, sources, model names/versions, and a "Show the work" link. Plain line: "Based on closing prices up to 17 Dec 2026 and news up to 10:00 IST today."
8. **Honest note:** "This is a learning tool, not investment advice. Forecasts can be wrong." Always present, never hidden.

### 11.2 Plain-language rules (enforced by tests and review)
- Short sentences (target ≤ 20 words average; maximum 30). Active voice. One idea per sentence.
- Reading level: aim for grade 6–7 (verified by a readability check in tests for template output; examples checked by a human).
- No unexplained jargon: every technical term (R:R, ATR, stop-loss, position size, sentiment, RSI, confidence) is either replaced with plain words or wrapped in an inline glossary tooltip on first use.
- Numbers carry context: currency, timeframe, and comparison ("₹480, about 0.5% of your practice money"). Large INR amounts also show lakh/crore in words.
- Confidence vs probability wording: "Confidence is how strongly the checks agree. It is not a chance of profit." "Estimated chance (if shown) comes from past similar cases and calibration; it is not a promise."
- Tone: calm, factual, no hype, no fear, no shaming after losses, no urgency, no countdowns, no emojis in recommendation text.
- Every number in the text is filled from the stored record through typed slots. The explanation builder cannot type a number itself; a test generates text and compares each slot value with the record.
- Numbers are rounded for speech but not beyond the stored precision's safe rounding: money to the nearest rupee/cent, percentages to one decimal, R:R to one or two decimals (stated in the template).

### 11.3 Banned words and phrases (automatic scan of every generated text)
"guaranteed", "guarantee", "sure", "sure shot", "assured", "certain", "certainly", "will rise", "will fall", "will go up", "will make", "risk-free", "no risk", "cannot lose", "can't lose", "safe bet", "100%", "always wins", "double your money", "multibagger", "moonshot", "act now", "last chance", plus any sentence that states a future price as fact. A test runs generated explanations across scenarios and fails on any match. ("100%" is allowed only inside a factual definition such as "fully invested" — avoid the token entirely instead.)

### 11.4 Templates (structure by label)
Templates are data (versioned) filled from the record; plain text stored with the recommendation. Examples below are illustrative wording, not fixed copy.

- **BUY:** verdict → what it means → three reasons with numbers → "If you buy at about X and the stop at Y is hit, you would lose about Z (P% of your practice money)." → targets and reward-vs-risk → costs and break-even win rate (or calibrated chance if shown) → what could go wrong (including gap risk and event risk) → invalidation → data note → honest note.
- **BUY MORE:** explain what is already owned (units, average cost), why adding fits the plan (thesis intact, fresh trigger, add cap), exactly how much may be added and why, the new average cost and total risk if the stop hits, and the rule that the App never adds to a losing position.
- **HOLD:** why nothing needs to be done (score/confidence in neutral or add-conditions not met), the stop and target still in force, what would trigger PARTIAL SELL/SELL, and when to review.
- **PARTIAL SELL:** why risk rose (score band, red flag), the exact fraction to sell (default 50% = N units) and what remains, where the stop moves, and what would turn it into full SELL.
- **SELL:** the specific override (stop hit / invalidation / critical event / negative score) with the price and date, what the loss or gain is in money and R, that the decision is about protecting capital, and a no-shame review note ("A stop is doing its job").
- **WATCHLIST:** why it is interesting, the exact trigger condition and price zone, that it is NOT a buy now, what would cancel the idea, and when it expires.
- **IGNORE:** which rule it failed (plain: "too little daily trading to buy or sell safely" / "listed too recently" / "outlook clearly negative") and whether/when it is re-checked.
- **NO TRADE:** why the conditions are not good enough right now (neutral signals, low confidence, entry missed, poor reward vs risk, expected value negative, limit reached), and what would change it.
- **System states:** what data is missing or stale, how old it is, and the refresh action.

### 11.5 Evidence phrasing guide (for the explanation builder)
- Scores are never shown as naked numbers in the main text; they appear as words plus a small number: "Technical picture: positive (score +48 out of 100)."
- Each module is described in everyday words: price trends, company numbers, news mood, computer forecasts, overall market.
- Model mentions: "The computer forecasts lean slightly positive, but this model is only right about half the time recently; it is one input." (Text varies with actual scoreboard data; it never claims better accuracy than measured.)
- Uncertainty: "The App is not sure" is written when confidence is low or coverage is thin, with the reason.

### 11.6 Acceptance criteria
- AC-X-01: Every BUY/BUY MORE/PARTIAL SELL/SELL/HOLD/WATCHLIST/IGNORE/NO TRADE record contains all applicable sections and at least one reason, one risk point, one change-condition (except system states), and the honest note.
- AC-X-02: A generated-text scan fails on any banned word or future-as-fact phrasing across all template scenarios.
- AC-X-03: Slot-value test: every number in the explanation matches the stored record after documented rounding (within 1 rupee, 0.1 point, or 0.01 R as appropriate).
- AC-X-04: Every jargon term in template output is linked to a glossary entry; a test lists first-use terms per label and checks the mapping.
- AC-X-05: Readability check on template output meets the sentence-length limits; human review signs off each label template.
- AC-X-06: Evidence includes at least one opposing or risk factor for every actionable label; a test injects only-positive evidence and confirms the builder adds the risk section from record fields.
- AC-X-07: When probability is absent the text shows the break-even win rate and does not mention a percentage chance; when present it states the sample basis and "not a promise".
- AC-X-08: Explanations are stored verbatim with the version of the explanation builder and never regenerated from changed templates for old records.

---

## 12. Persistence, lifecycle, and evaluation hooks

### 12.1 What is stored (maps to `DATABASE_SCHEMA.md`)
- `predictions` row: kind `RECOMMENDATION`, context `LIVE|BACKTEST|REPLAY`, instrument, timeframe, horizon bars/label, as_of, valid window, eval due, band (stored), label, direction bias, composite score, confidence, source run id.
- `recommendations` row: position context and source, reason codes, matched rule id, score parts, module scores, weights used, snapshot id, entry/trigger, stop, targets, R:R, R, units, value, max loss, risk %, cost estimate, risk plan JSON, limits check, evidence JSON, invalidation JSON, explanation text + version, probability block (or null) with source/calibration/sample, EV block (or null), break-even rate.
- `prediction_snapshots`: full immutable JSON with canonical hash and chain to the previous snapshot for the instrument.
- `prediction_events`: CREATED, ACTIVATED, TRIGGERED, INVALIDATED, SUPERSEDED, EXPIRED, HORIZON_ENDED, SCORED, VOIDED; status pointer in `prediction_status` updated in the same transaction.
- `prediction_triggers`: entry/invalidation/stop/target conditions with thresholds; status updates on trigger checks.
- `forecast_details`: one per model forecast prediction.

### 12.2 Lifecycle and supersession
- One ACTIVE recommendation per (instrument, timeframe, horizon) for LIVE context; a new scan supersedes the older one (old record keeps its original fields; an event `SUPERSEDED` is appended).
- WATCHLIST → TRIGGERED on trigger hit → re-evaluated at the next scan or trigger check; may then become BUY (new record) or remain WATCHLIST with updated trigger.
- BUY/BUY MORE/HOLD stay ACTIVE until the horizon ends, validity expires, invalidation hits, or a new scan replaces them. Exits (SELL/PARTIAL SELL) close or reduce paper positions through the paper engine; the label record itself is immutable.
- Outcome evaluation uses the stored band, validity window, stop, targets, R unit, and entry price snapshot; it never recomputes them with new settings. Success definitions per label are in `MASTER_REQUIREMENTS.md` section 10, mapped to the new labels in 12.3.

### 12.3 Evaluation mapping for new labels
- BUY / BUY MORE: WIN if T1 or T2 hit before stop within the validity window (record which), LOSS if stop first, else return at horizon vs stored deadband → WIN/LOSS/NEUTRAL; MFE/MAE in R recorded.
- HOLD: WIN if no stop/invalidation and |return| ≤ band; LOSS if stop or invalidation breached; else NEUTRAL.
- PARTIAL SELL: evaluate the avoided loss on the sold fraction vs the kept fraction separately; overall outcome compares price after the call to the stored deadband/target; recorded for the label bucket.
- SELL: WIN if price is lower by at least the band or continues to the downside target after the exit; LOSS if price rises by at least the band after exit; urgency HIGH exits measured from the exit price.
- WATCHLIST: not counted in directional hit rate until triggered; trigger hit rate and post-trigger outcome tracked separately; expiry without trigger is informational.
- IGNORE: counterfactual record only; ignored movers (> +15% stocks in 20 sessions, > +25% crypto in 30 days) are listed for rule review; never counted as a hit/miss.
- NO TRADE: counterfactual record only; if the instrument would have hit a strong move or a large loss, it is listed for review; never counted in hit rate.
- EV and probability: stored values are never retroactively substituted; calibration compares stored probabilities with realized target-before-stop frequencies.

### 12.4 Requirements list (FR-PE)
- FR-PE-01 (P0) Implement all eight labels, sub-flags, system statuses, reason codes, and the decision table with boundary tests.
- FR-PE-02 (P0) Implement setup classification, entry zones, trigger rules, chase limit, validity, and invalidation for new entries.
- FR-PE-03 (P0) Implement BUY MORE add-on rules including no-averaging-down, add caps, and blended risk math.
- FR-PE-04 (P0) Implement probability rules: calibrated sources only, sample/calibration metadata, hidden when calibration fails, break-even rate always available.
- FR-PE-05 (P0) Implement EV (two-outcome and optional three-outcome), stress EV, and EV-based gating; never show EV without calibrated probability.
- FR-PE-06 (P0) Implement the explanation builder with required sections, banned-word enforcement, slot validation, and stored template versions.
- FR-PE-07 (P0) Persist recommendations, snapshots, events, triggers, probability/EV blocks, and evaluation hooks append-only.
- FR-PE-08 (P1) Implement trigger checks that emit TRIGGERED and re-evaluate WATCHLIST items.
- FR-PE-09 (P0) Ensure deterministic results for identical inputs/settings/versions and full snapshot reproducibility.

---

## 13. Worked label scenarios (hypothetical examples for tests and training)

All numbers are illustrative fixtures, not market data. Risk math details are in `RISK_MANAGEMENT_SPECIFICATION.md`.

- **BUY (stock, swing):** Price ₹500, S = 62, C = 64, setup PULLBACK_IN_UPTREND, trigger met (close above previous bar high in support zone), entry zone ₹496–₹505, stop ₹470 (structure minus 0.5 ATR), T1 ₹545, T2 ₹575, R = ₹30, R:R 2.5, size 16 units (₹8,000), max loss ₹480 + costs ≈ ₹38, break-even win rate 30.8%, probability absent → no EV shown. Reasons: trend positive (price above 200-day average), pullback near support with stabilising close, news mood neutral, company numbers positive; risks: results due in 9 days (outside EVENT_WAIT), broad market near 200-day average, gap risk. Label: **BUY**, conviction MEDIUM.
- **BUY MORE:** Held 8 units at an average cost of ₹500 (half of the original 16 were sold at T1 ₹545), working stop moved to breakeven ₹500, price now ₹552, S = 66, C = 66, new pullback trigger met. Open risk today = 8 × (552 − 500) = ₹416 plus estimated exit costs ≈ ₹9 → ≈ ₹425. Per-trade budget ₹500 → remaining ≈ ₹75. Add stop ₹520 (add risk per unit ₹32): allowed add = floor(75/32) = 2 units (within the 50% add cap); combined open risk after the add ≈ ₹425 + 2 × 32 + costs ≈ ₹499 ≤ ₹500. New total 10 units, new average cost ≈ ₹510.60. Label: **BUY MORE**, conviction MEDIUM; the explanation shows the allowed units and combined risk. (If the remaining budget allowed 0 units, the label would be HOLD `ADD_LIMIT_REACHED`.)
- **HOLD:** Held position, S = 22, C = 58 → R-11 held → **HOLD** (watch for add-on); text: stop and target remain, add needs score ≥ 55 and a new trigger; invalidation level restated.
- **HOLD (no averaging down):** Held, price ₹460 below average cost ₹500, S = 65, C = 68 → BUY MORE conditions fail (price below average cost) → **HOLD**, reason `ADD_BELOW_AVERAGE_COST`; text explains that adding to a losing position increases risk and the App does not do that.
- **PARTIAL SELL:** Held, S = −28, C = 57, no stop hit → R-09 → **PARTIAL SELL** default 50% (sell 8 of 16 units), move working stop to entry ₹500 for the remainder if not already at breakeven, reason: momentum and sentiment turned negative; text states remaining units, new stop, and what would trigger full SELL (S ≤ −40 held or stop hit).
- **SELL (stop hit):** Held, bar low ₹468 ≤ stop ₹470 → risk override → **SELL** urgency HIGH, reason `STOP_HIT`; outcome hint: loss about ₹480 + costs ≈ ₹518; text: stop did its job, review journal, no shame.
- **SELL (negative outlook):** Held, S = −52, C = 61 → R-08 → **SELL** urgency NORMAL with reasons.
- **WATCHLIST (setup forming):** Not held, S = 27, C = 54, breakout setup with trigger close above ₹1,200 not yet met → **WATCHLIST** `SETUP_FORMING` / `TRIGGER_NEEDED`; text: not a buy now; buy only on a daily close above ₹1,200 with volume; cancel if close below ₹1,120; expires in 10 trading days.
- **WATCHLIST (red flag cap):** Not held, S = 58, C = 62, R:R 2.0, but promoter pledge 30% → **WATCHLIST** `MAJOR_RED_FLAG`; reasons explain the red flag and that it is not a buy while the flag stands.
- **IGNORE (suitability):** Small stock with 20-day traded value ₹3 crore → **IGNORE** `LOW_LIQUIDITY`; text explains that it is hard to buy or sell without moving the price.
- **IGNORE (negative outlook):** Not held, S = −45, C = 58 → **IGNORE** `NEGATIVE_OUTLOOK`; text shows main negative evidence and what would change it (score back above −15 and confidence ≥ 50 at a later re-check).
- **NO TRADE (neutral):** Not held, S = 4, C = 57 → **NO TRADE** `NEUTRAL`; text: checks give no clear edge; do nothing; review after next results or when score moves above 15.
- **NO TRADE (EV negative):** Not held, S = 58, C = 62, calibrated probability 30%, R:R 2.0, c_R = 0.12 → p_be = 1.12/3.0 = 37.3%; EV_R = 0.30×(2.0 − 0.12) − 0.70×(1 + 0.12) = 0.564 − 0.784 = −0.22R → **NO TRADE** `NEGATIVE_EXPECTED_VALUE`, with the break-even rate 37.3% explained in plain words.

These scenarios must exist as automated decision-table tests with exact expected labels, rule ids, and reason codes.

---

## 14. Non-functional requirements and traceability

### 14.1 Non-functional
- Performance: decision table + risk + pattern stages ≤ 150 ms per instrument on the reference laptop excluding ML/Kronos; explanations generated in the same pass; full beginner-universe scan within the architecture targets.
- Determinism: pure decision/fusion/explanation functions; identical inputs and snapshots produce identical output; seeds recorded where stochastic.
- Versioning: decision table, thresholds, weights, templates, explanation builder, probability transforms, and EV formulas all carry version strings stored with every record and change-logged. Old records are never rewritten.
- Safety: banned-word scanner and slot validator run before any explanation is saved; a failure blocks persistence of the recommendation (job fails the instrument with a clear error), never saves unsafe text.
- Privacy: explanations and records stay local; no text sent to external services.

### 14.2 Traceability
| Area | Where |
|---|---|
| Labels and reconciliation | Section 2; change note CN-01 vs `MASTER_REQUIREMENTS.md` 6.1 |
| Entry conditions and triggers | Section 5 |
| Probability estimation | Section 6; `AI_MODELS_SPECIFICATION.md` sections 10, 12 |
| Fusion and confidence | Section 7; `MASTER_REQUIREMENTS.md` 6.3–6.4 |
| R:R and risk hand-off | Section 8; `RISK_MANAGEMENT_SPECIFICATION.md` |
| Expected value and break-even | Section 9 |
| Decision table and reasons | Section 10 |
| Beginner explanations | Section 11 |
| Persistence, lifecycle, evaluation | Section 12; `DATABASE_SCHEMA.md` 5.7, 5.9 |
| Worked scenarios | Section 13 |

Change note CN-01 (v2 labels): The eight-label set (BUY, BUY MORE, HOLD, PARTIAL SELL, SELL, WATCHLIST, IGNORE, NO TRADE) replaces the earlier eleven-label wording. Mapping is in section 2.2. All other documents should reference this mapping until `MASTER_REQUIREMENTS.md` is revised. No stored record is altered by this change; old records keep their labels and text.

**End of PREDICTION_ENGINE_SPECIFICATION.md**

