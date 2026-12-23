# RISK MANAGEMENT SPECIFICATION — Stops, Targets, Sizing, Exposure, Costs, and Gap Risk

Version: 1.0
Date: 2026-12-17
Status: Draft for design review
Companions: `PREDICTION_ENGINE_SPECIFICATION.md` (labels, decision table, probability, EV), `MASTER_REQUIREMENTS.md` (section 8), `TECHNICAL_ARCHITECTURE.md`, `DATABASE_SCHEMA.md`, `AI_MODELS_SPECIFICATION.md`

---

## 1. Purpose and binding rules

This document specifies every risk calculation in the App: how capital is defined, how stops and trailing stops work, how targets and R:R are computed, how position size and capital allocation are decided, how exposure and drawdown are limited, and how volatility, transaction costs, slippage, and gap risk are measured and shown.

Binding rules:

1. **Protect capital first.** Risk is defined before reward. Every actionable recommendation shows what could be lost before it shows what could be gained.
2. **No guarantees.** A stop-loss is an instruction, not a promise. Prices can gap through it. The App states this in plain words on every actionable recommendation and in the risk help pages. Banned words from the prediction spec section 11.3 apply to all risk text too.
3. **Size from risk, not from hope.** Position size comes from capital and stop distance only. Probability estimates never increase size. There is no Kelly sizing, no martingale, no averaging down, no leverage, no margin in v1.
4. **Long-only.** Every stop is below entry, every target above entry, quantity never negative.
5. **Tradable capital only.** Only `AVAILABLE_CASH` counts as spendable capital (and the practice account's cash). `PROTECTED_SAVINGS` and `EMERGENCY_FUND` are never used for sizing, risk limits, or "available for trading" numbers, and never shown as a source of trade money.
6. **Deterministic and versioned.** Every formula, threshold, cost preset, and multiplier carries a version. The risk plan snapshot is stored with the recommendation and paper order.
7. **Same math everywhere.** Recommendation cards, the Risk Calculator, paper trading, the backtester, and explanations call the same pure functions (`core/risk/`, `core/paper/execution.py`, `core/formulas/costs.py`). No separate spreadsheet-style logic in the UI.
8. **Plain language.** Every risk number is paired with a sentence a beginner understands ("If the stop at ₹470 is hit, you would lose about ₹480 plus costs, which is 0.5% of your practice money.").

---

## 2. Capital, risk profile, and risk budget hierarchy

### 2.1 Capital definitions
| Term | Definition | Used for |
|---|---|---|
| **Practice capital** | Cash in the active paper account, in its currency (INR or USDT), derived from the paper cash ledger. | Paper order sizing and risk limits |
| **Real-life reference capital** | Optional amount the user enters in settings (never connected to bank/broker; protected savings excluded by rule). | Sizing suggestions for real-life ideas; clearly labelled as a reference only |
| **Tradable cash** | Sum of `AVAILABLE_CASH` accounts flagged tradable for the currency, minus any user-set cash reserve floor for that currency. | Maximum money that can be allocated |
| **Cash reserve floor** | Optional minimum cash to keep uninvested (default 0 in practice accounts; the user can set e.g. 10%). | Reduces `deployable cash` |
| **R_unit** | Entry price − stop price per unit. One unit of risk per share/coin. | All R calculations |
| **Open risk** | Sum over open positions of `units × max(0, current price − working stop)` plus estimated exit costs, using the working stop. | Portfolio heat and limits |
| **Deployable capital** | `min(tradable cash, capital × remaining risk capacity / risk_per_trade ...)` in practice: available cash for a new position after reserve, capped by position limits. | New entries |

Currency separation: INR and USDT ledgers are never mixed. No FX conversion unless the user explicitly performs a virtual conversion at a displayed rate (off by default). A crypto trade sizes only from USDT cash; a stock trade only from INR cash. Crypto total exposure is measured per currency (USDT) and, if an INR-USDT rate is set, also as an estimated share of total net worth (labelled estimate).

### 2.2 Risk profile (set at onboarding; versioned)
| Field | Default | Allowed | Notes |
|---|---|---|---|
| `risk_per_trade_pct` | 0.5% of capital | 0.1%–2.0% | Beginner mode caps at 2.0%; shown as money on the card |
| `max_acceptable_drawdown_pct` | 10% | 5%–30% | Used for drawdown warnings and controls |
| `goal_horizon` | SWING / MEDIUM | SWING, MEDIUM, LONG | Horizon label used for scans |
| `drawdown_reaction` | HOLD | SELL_ALL, HOLD, BUY_MORE | If SELL_ALL, default risk per trade is held at ≤ 0.5% |
| `crypto_allowed` | Yes | Yes/No | If No, crypto recommendations are IGNORE (`CRYPTO_DISABLED`) |
| `experience_level` | new | new, some | Changes defaults only |
| Practice capital | INR 100,000 / USDT 1,000 | user-set | Editable in paper account |

Profile changes are logged; new recommendations use the new version; existing records keep their snapshot.

### 2.3 Risk budget hierarchy (defaults, versioned)
Each level must pass; a breach blocks the order in Beginner mode (Advanced override requires explicit confirmation and audit entry).

1. **Per trade:** risk at stop ≤ `risk_per_trade_pct` of capital (default 0.5%, hard cap 2.0%).
2. **Per position:** single stock value ≤ 20% of capital value; single crypto position ≤ 10%; combined add-ons keep total position value under the cap and combined risk at the working stop ≤ per-trade risk limit.
3. **Per sector (stocks):** ≤ 30% of capital value; sector map from instrument metadata; if sector unknown, treat as "Other" bucket capped at 30%.
4. **Per asset class:** total crypto exposure ≤ 25% of capital value (each currency, plus estimated share when FX set); total stocks ≤ 100% of INR cash by definition; cash reserve floor respected.
5. **Portfolio total risk (heat):** sum of open risk if all stops hit ≤ 6% of capital; warning at 5%; block new entries at 6% (unless a smaller allowed size fits).
6. **Count and concentration:** max 10 open positions; correlation warning when two positions in the same sector or with return correlation ≥ 0.70 (60-day daily returns) combined risk > 4%; optional HHI concentration warning > 0.25.
7. **Drawdown control:** see section 12 (reduces risk per trade or pauses new entries at configured drawdown thresholds).
8. **Liquidity:** new entries blocked if 20-day average traded value is below floors (risk spec and eligibility gates share the same numbers: stocks ₹5 crore, crypto USDT 100,000); position size must be ≤ 10% of the instrument's 20-day average daily traded value (participation cap; default, versioned) to avoid the App suggesting a size the market cannot absorb.

### 2.4 Acceptance criteria
- AC-RB-01: Position sizing uses only practice cash or the user's real-life reference amount; protected savings never appear in any capital, limit, or size calculation (test with a large protected account and zero available cash → size cannot be computed, message shown).
- AC-RB-02: Risk per trade is capped at 2.0% in Beginner mode; entering 5% is rejected with plain text.
- AC-RB-03: Each limit breach returns the limit name, current value, limit value, excess amount, and a smaller valid size suggestion when one exists.
- AC-RB-04: Overriding a limit is possible only in Advanced mode with explicit confirmation and an audit entry; the paper order shows which limit was overridden.
- AC-RB-05: INR and USDT accounts never mix in sizing; a stock order cannot use USDT cash and the reverse.
- AC-RB-06: If set to no crypto, crypto instruments get IGNORE `CRYPTO_DISABLED` (not BUY) and existing crypto paper positions remain manageable (HOLD/SELL still allowed).
- AC-RB-07: Deployable cash equals available tradable cash minus reserve floor minus amounts reserved by pending buy orders (no double-spending of cash across pending orders).

---

## 3. Stop-loss specification

### 3.1 What a stop is (definition)
A stop-loss is a chosen price at which the position should be sold to limit loss. In this App a stop is: (a) a price level stored with the recommendation, (b) a trigger evaluated on each new closed bar for alerts and paper exits, and (c) a simulated order in paper trading (STOP or stop-bracket order). It is **not** a guarantee: gaps and fast markets can fill well below it (section 15).

### 3.2 Three stop candidates (computed for every long setup)
1. **Structure stop:** below the most recent meaningful swing low / support cluster identified by the technical engine, minus a buffer of `0.5 × ATR(14)`. If no valid structure level exists (for example in a clean breakout with no recent higher low), this candidate is marked unavailable with a reason.
2. **ATR stop:** `entry − 2.0 × ATR(14)` for stocks; `entry − 2.5 × ATR(14)` for crypto. ATR is the Wilder average true range on the primary timeframe, computed on adjusted prices (ATR value itself unchanged by adjustment) and reported in currency.
3. **Maximum-percent cap:** `entry × (1 − 8%)` for stocks; `entry × (1 − 10%)` for crypto (configurable, versioned).

### 3.3 Selection rule (deterministic, tested)
1. Round all prices to the instrument tick size (down for stops to avoid placing above the intended level; documented rounding).
2. **Noise floor:** the stop distance must be at least `1.0 × ATR(14)`. If a structure stop is closer than 1 ATR, it is moved down to that noise floor (or ignored if it falls outside the max-percent band and the ATR stop is wider).
3. **Chosen stop** = the wider (further from entry) of the valid structure stop and the ATR stop, because a wider stop is less likely to be hit by normal noise. Structural and ATR candidates both must stay ≤ the maximum-percent cap.
4. If the wider candidate exceeds the cap, use the **cap** as the stop, provided the noise floor (1 ATR) is still ≤ the cap distance. If even 1 ATR is wider than the cap, the setup is **not actionable**: label WATCHLIST (not held) with reason `STOP_TOO_WIDE_FOR_SAFE_SIZE` (held: HOLD with the reason for adds).
5. Stop must be strictly below entry (long-only). If rounding produces stop ≥ entry, reject with `INVALID_STOP` (should not occur; test).
6. The chosen method (`STRUCTURE`, `ATR`, `PERCENT_CAP`) and all candidates are stored in the risk plan, with plain-language text explaining why.
7. **BUY MORE** uses a separate add-tranche stop computed by the same rules from the add entry; the position's **working stop** becomes the tighter of the add-tranche stop and the previous working stop only when the thesis justifies tightening; by default the working stop stays at the previous level or moves up to it, never down. All add-tranche and position-level stops are stored.

### 3.4 Stop evaluation (when is the stop hit)
- Default evaluation mode `TOUCH`: stop is hit when a closed bar's low ≤ stop for stocks or crypto (primary timeframe), or when a fresh quote trades at or below the stop during market hours for a manual/paper exit. The fill model in paper trading fills at the stop minus slippage, or at the bar's open if the bar opened below the stop (gap).
- Optional mode `CLOSE_ONLY` (Advanced setting, default off, must be the same for all positions in a backtest): stop is hit only when the bar closes ≤ stop. Stored in settings snapshot; evaluation reads the stored mode.
- On the same bar where both stop and target are touched, the conservative rule applies: the stop is treated as hit first. Documented on every backtest and paper record.
- Timeframe: stops are evaluated on the primary timeframe of the recommendation (daily by default). Intraday wicks below the stop on a lower timeframe do not trigger a daily stop unless the user chooses an intraday stop mode; the App does not switch modes silently.
- Stop is never widened after the fact to avoid a loss. Only tightening (moving toward profit) is allowed (trailing/breakeven rules).

### 3.5 Acceptance criteria
- AC-ST-01: Structure stop 0.3 ATR away and ATR stop 2.0 ATR away → chosen stop is the ATR stop (wider after noise floor); method `ATR` stored.
- AC-ST-02: ATR stop 12% away for a stock (cap 8%) → chosen stop at 8% cap; method `PERCENT_CAP`.
- AC-ST-03: 1 ATR itself wider than the 8% cap → WATCHLIST `STOP_TOO_WIDE_FOR_SAFE_SIZE` (not held), no BUY.
- AC-ST-04: Structure unavailable (breakout, no swing low) → ATR stop chosen, reason stored.
- AC-ST-05: Stop rounding respects tick size and remains strictly below entry; a synthetic test with a ₹0.05 tick verifies.
- AC-ST-06: Same-bar stop and target touch → paper fill treated as stop first; record notes the rule.
- AC-ST-07: TOUCH vs CLOSE_ONLY stored in settings snapshot; changing the setting does not alter old records' evaluation.
- AC-ST-08: BUY MORE never lowers the working stop; a test attempts to lower and is blocked.
- AC-ST-09: Every actionable card shows stop price, distance in %, distance in ATR multiples (Advanced), method, and max loss at stop including costs.

---

## 4. Trailing stop-loss and trade management

### 4.1 Defaults
- **Breakeven move at T1:** ON by default. When T1 is touched (high ≥ T1 on a closed bar), the recommendation prescribes selling 50% (default) of the position and moving the working stop for the rest to the entry price (breakeven, before costs). If the user's position was opened above/below the recorded entry, breakeven uses the actual average cost from paper fills.
- **Trailing stop:** OFF by default (per requirements 8.2); the user enables it per position or in settings. Two methods:
  1. **Structure trail:** latest confirmed higher low / support cluster minus `0.5 × ATR(14)`; moves only when a new higher low is confirmed on a closed bar.
  2. **ATR trail (chandelier style):** highest high (or highest close) since entry minus `k × ATR(14)`, with `k = 2.0` stocks, `2.5` crypto (same multipliers as the initial ATR stop). The plan states whether highest high or highest close is used.

### 4.2 Trailing rules (deterministic)
1. Trailing starts only after the position has reached at least **+1R** (price ≥ entry + R_unit) or T1, whichever comes first; before that, the original stop stands.
2. The trail is recalculated only on closed bars of the primary timeframe, never from intraday ticks (unless the position was opened explicitly as an intraday/timeframe-specific trade, which has its own primary timeframe).
3. The working stop **never moves down**. New candidate = max(current working stop, trail candidate − tick rounding). Round up to tick size for stops to keep the level not looser than computed (documented; conservative).
4. **Minimum step:** only update if the new candidate is at least `0.25 × ATR(14)` above the current working stop; this prevents noise-driven constant updates. Updates are recorded as events (old stop, new stop, reason, bar time).
5. Breakeven rule and trailing combine: working stop = max(entry (after T1), structure trail, ATR trail, previous working stop) when trailing is enabled; without trailing = max(entry after T1, previous working stop).
6. **Gap risk remains:** a trailing stop does not protect against gaps; if the market opens below the working stop, the fill is at the gap open minus slippage (section 15).
7. Partial exits don't change the stop logic for the remaining units; after T2, if the position is still held (user chose to keep a runner), the ATR trail continues with the same rules and the user may set a "runner stop" = T1 or entry; default recommendation is to exit remainder at T2 unless a trailing stop is enabled.
8. The working stop is stored on the paper position and in triggers; trailing does not rewrite the original recommendation; it writes position events and a new `prediction_events` only for the label if a new label is produced.
9. Backtests apply the identical trailing rules in the shared simulation kernel; results report whether trailing was on.

### 4.3 Worked example (hypothetical)
Entry ₹500, stop ₹470 (R = ₹30), ATR = ₹20 (so 2×ATR = ₹40), T1 ₹545 (1.5R), T2 ₹575 (2.5R), 16 units.
- Bar reaches T1 ₹545: sell 8 units (default 50%); move working stop to ₹500 (breakeven).
- With trailing ON: highest close since entry rises to ₹560; ATR trail = 560 − 40 = ₹520. Candidate ₹520 vs working ₹500 → difference ₹20 = 1.0 × ATR ≥ 0.25 ATR minimum → working stop moves to ₹520.
- Price rises to ₹575 (T2): sell remaining 8 units; if the user keeps a runner with trailing ON, working stop stays at max(520, new trail).
- If the market gaps down and opens at ₹505 after T1, the remaining units fill near ₹505 minus slippage, not at ₹520: the gap is shown as slippage/gap risk on the record.

### 4.4 Acceptance criteria
- AC-TR-01: Before +1R and before T1, trailing candidates are ignored; original stop remains.
- AC-TR-02: Working stop updates only after a closed bar, never decreases, respects the 0.25 ATR minimum step, and rounds conservatively.
- AC-TR-03: Reaching T1 triggers the breakeven move and the default 50% partial exit in paper trading; events stored.
- AC-TR-04: Trailing OFF in settings means only the breakeven rule applies; a test confirms no trail updates.
- AC-TR-05: Backtest and paper trading produce identical stop trajectories for the same bars, settings, and fills.
- AC-TR-06: Every stop update has an event row (old, new, reason, bar time); no silent changes.
- AC-TR-07: A gap below the working stop fills at the gap open minus slippage and is labelled a gap fill, not a stop-price fill.

---

## 5. Profit targets and partial exits

### 5.1 Target rules
- **T1 (first target / partial profit):** the nearest meaningful resistance or structure level ahead if it gives ≥ 1.5R; otherwise `entry + 1.5 × R_unit`. Default action at T1: sell 50% and move stop to breakeven (per 4.1).
- **T2 (primary target):** the next meaningful resistance/structure beyond T1 if it gives ≥ 2.0R; otherwise `entry + 2.0 × R_unit`; default maximum 3.0R unless a clearly identified structure level justifies more (≤ 4.0R), with the reason stored. T2 is the primary reward used in R:R gates and expected value.
- Targets are rounded to tick size (down for targets to stay conservative, documented), must be above entry, and are recomputed by the same rules for BUY MORE tranches (each tranche uses the position-level T1/T2 and shows its own R:R from the add entry with its own stop).
- **Resistance source:** technical engine pivot highs/clusters on the primary timeframe and weekly context; no arbitrary drawn lines. Each target records the source (`STRUCTURE` with level and bar range, or `R_MULTIPLE`).
- **Target touch evaluation:** default `TOUCH` (bar high ≥ target on a closed bar); if a bar opens above the target, the fill is at the open (favourable gap) minus slippage for sells; recorded as gap fill.
- **T1/T2 are not guaranteed.** Prices can turn before the target; the break-even win rate makes this concrete.
- **Position partner:** T2 is where default action is to exit remaining units (unless trailing ON keeps a runner). After T2, the recommendation lifecycle ends as `T2_HIT`; outcome evaluation marks WIN.

### 5.2 Partial exit sizing
- Default T1 sell fraction 50% of units held at that moment, rounded down to the quantity step; if the remaining quantity would be below the instrument minimum tradable value/lot, sell all at T1 instead and note it.
- Partial exits at T1 and at user-chosen fractions (25%/50%/75%) in manual paper trades are allowed; auto-partial applies only when the position is linked to a recommendation whose plan specified it.
- After a partial exit, realized P&L, remaining units, new average cost, remaining R basis (based on original entry and working stop), and remaining open risk are recalculated and stored.

### 5.3 Acceptance criteria
- AC-PT-01: With no resistance ahead, T1 = entry + 1.5R and T2 = entry + 2.0R (source `R_MULTIPLE`).
- AC-PT-02: A resistance at 1.3R does not become T1; T1 falls back to 1.5R; the skipped level is noted in evidence.
- AC-PT-03: Without structure, T2 = 2.0R. Structure may push T2 up to 3.0R; beyond 3.0R up to 4.0R requires a stored justification. A test covers each branch.
- AC-PT-04: Targets round to tick size conservatively and remain above entry.
- AC-PT-05: A 50% partial exit rounds down to the quantity step; if the remainder is below minimum size, the fill sells all and records the reason.
- AC-PT-06: Target touched and stop touched on the same bar → stop priority in evaluation/fills.
- AC-PT-07: Target hit fills at the open when the bar gaps above the target, and the record labels it a gap fill.

---

## 6. Risk-to-reward calculations

### 6.1 Definitions (all long positions)
- `R_unit = entry − stop` (currency per unit; must be > 0).
- `rr_t1 = (T1 − entry) / R_unit`; `rr_primary = (T2 − entry) / R_unit`.
- `max_loss_at_stop = units × R_unit + estimated_round_trip_costs_at_stop` (costs including slippage, computed by the cost model for the exact units and prices).
- `max_loss_pct = max_loss_at_stop / capital × 100`.
- **Net R:R** (cost-aware):
  - `net_reward = units × (T2 − entry) − round_trip_costs_at_target`
  - `net_risk = units × R_unit + round_trip_costs_at_stop`
  - `net_rr_primary = net_reward / net_risk`.
- **Reward in R:** every target and stop is expressed in R on the record; R is the common unit for outcomes and scoreboards.
- Gate values (versioned): BUY requires `rr_primary ≥ 1.5` and `net_rr_primary ≥ 1.3`; HIGH conviction requires `rr_primary ≥ 2.0` and `net_rr_primary ≥ 1.7`; BUY MORE tranche requires `rr_primary ≥ 1.5` from the add entry with its own stop.
- R:R is not adjusted for probability. Probability is handled separately (section 7); R:R describes the trade geometry.
- For PARTIAL SELL the remaining position's R basis is the original R_unit until the stop moves to breakeven; after that the remaining risk is costs plus giving back open profit from the new stop, which is shown separately as "open profit at risk" rather than negative R.

### 6.2 Display rules
Always show both sides in money: "Reward about ₹1,200 (to ₹575) vs risk about ₹480 (to ₹470), before costs: 2.5 to 1. After estimated costs: 2.3 to 1." If R:R < 1.5 for WATCHLIST items, the text says the reward is small compared with the risk.

### 6.3 Acceptance criteria
- AC-RR-01: Entry ₹500, stop ₹470, T2 ₹575 → R_unit ₹30, rr_primary 2.5; T1 ₹545 → rr_t1 1.5 (tolerance 0.001).
- AC-RR-02: Net R:R subtracts round-trip costs from reward and adds them to risk at the stop; a fixture with known costs matches hand calculation.
- AC-RR-03: Gates: rr_primary 1.49 → WATCHLIST `POOR_RR`; net_rr_primary 1.29 with gross 1.6 → WATCHLIST `POOR_RR`.
- AC-RR-04: R:R never uses an assumed exit price above the rule-based target.

---

## 7. Expected value and probability in risk decisions

- Probability estimation, calibration requirements, EV formulas, stress EV, break-even win rate, and the ban on fabricated probabilities are specified in `PREDICTION_ENGINE_SPECIFICATION.md` sections 6 and 9. This section states how risk uses them.
- **EV is required for actionable labels only when a calibrated probability exists.** Without one, risk shows R:R, break-even win rate, costs, and max loss; EV is absent (`ev: null`).
- **EV gates (same as decision table):** EV_R ≤ 0 with calibrated probability → no BUY/BUY MORE (`NEGATIVE_EXPECTED_VALUE`); stress EV (2× costs/slippage) ≤ 0 → capped at WATCHLIST (`NEGATIVE_EV_UNDER_STRESS`); an EV interval crossing zero shows "not clearly positive" and blocks HIGH conviction.
- **Sizing never uses probability or EV.** Units are derived from capital × risk% and stop distance only. Higher EV does not mean a bigger position. No Kelly criterion, no optimal-fraction sizing, no increasing size after wins (no martingale).
- **Break-even win rate** (`p_be = (1 + c_R) / (1 + Rr)`) is displayed with every actionable trade, using the trade's own R:R and cost-in-R, regardless of whether a probability exists.
- Stored EV and probability in the recommendation are never recomputed with later data; calibration compares stored probability with realized outcomes.
- Acceptance:
  - AC-RV-01: With identical capital and stop distance, changing the probability input (e.g., 35% to 60%) does not change units; EV and break-even text update consistently.
  - AC-RV-02: With probability null, EV is null in the risk plan and UI shows break-even rate only.
  - AC-RV-03: EV gate failures produce the correct fallback label and reason per decision table R-10/10.4.

---

## 8. Position sizing

### 8.1 Core formula (fixed-fractional risk)
1. `risk_budget = capital × risk_per_trade_pct / 100` (currency).
2. `risk_per_unit = entry − stop` (gross planned risk per unit). By default, costs are reported separately and are **not** added to the risk budget (`include_costs_in_budget` default OFF): the budget sets the planned loss at the stop price, and the card shows the total loss at stop including costs. When the user turns `include_costs_in_budget` ON, `risk_per_unit = (entry − stop) + estimated round-trip cost per unit`, and the setting is stored with the record.
3. `raw_units = floor(risk_budget / risk_per_unit)` then adjust down to quantity step (stock: 1 share; crypto: `qty_step` from CoinDCX market details).
4. Cap checks applied in order, each reducing units if needed:
   - Single-position value cap (stock 20% / crypto 10% of capital) using position value at entry + estimated buy costs.
   - Liquidity participation cap: units × entry ≤ 10% of 20-day average daily traded value.
   - Available cash: position value + buy costs ≤ deployable cash (tradable cash minus reserve floor minus cash reserved by pending orders).
   - Portfolio heat: adding the trade's risk must keep total open risk ≤ 6% of capital (after the drawdown control in section 12).
   - Sector/asset-class caps (section 10).
   - Reduce units to the largest allowed step; if reduced units become 0 or fall below the minimum tradable (1 share for stocks; min order value/min qty for crypto), the trade is not actionable: `POSITION_TOO_SMALL` (WATCHLIST) or `LIMIT_BLOCKED` (NO TRADE) with the blocking limit and a suggestion.
5. Snapshots stored: capital, risk %, risk budget, entry, stop, R_unit, cost estimate, raw units, cap adjustments (each with reason), final units, position value, % of capital, max loss, max loss %, open risk after trade.

### 8.2 Rounding and precision
- Units are integers for stocks; crypto units floor to `qty_step` with precision from market details (for example 1e-6); currency amounts round to 2 decimals (INR paise) for display while internal ledger math keeps decimal precision.
- Rounding always toward **less risk**, never more: units round down; stop distances round conservatively as defined in section 3.3.

### 8.3 BUY MORE sizing
- Add risk budget = remaining per-trade risk budget (original `risk_budget` minus the position's current open risk at the working stop minus estimated exit costs), also capped by available cash, single-position cap, and total heat.
- Add units = floor(remaining budget / (add entry − add tranche stop + add costs per unit)); each add ≤ 50% of the original position units; maximum 2 adds; if the allowed units are below the minimum tradable size, the label is HOLD (`ADD_LIMIT_REACHED` or `POSITION_TOO_SMALL`), never BUY MORE.
- Blended update (stored as a new position event, original record untouched): `new_units = old_units + add_units`; `new_avg_cost = (old_units × old_avg + add_units × add_entry + add_fees) / new_units`; working stop updated per section 4. New open risk for heat = total units × max(0, current price − working stop) + estimated exit costs. Separately, the position card shows the "loss from average cost to the working stop" for transparency; the two numbers are labelled distinctly.
- Never add if current price is below the position's average cost (no averaging down).

### 8.4 PARTIAL SELL sizing and SELL
- PARTIAL SELL default fraction 50% of current units, rounded down to step; remaining units recalculated; stop moved to breakeven if not already above; realized P&L and remaining unbooked P&L shown.
- SELL closes all remaining units; if the market is closed for stocks, the order queues for the next session (paper) with the alert; if the instrument is suspended/untradable, the App explains that the exit may not execute and flags it.
- No new entry when the instrument's market is closed: the recommendation still stands (price snapshot from last close) and the order ticket explains queuing at next open; crypto is 24/7.

### 8.5 Missing capital / zero values
- If no capital is set for the relevant currency, the App cannot compute a size. It shows the sizing formula and a "Set capital" action; it does not print a fake size. The label falls back to WATCHLIST with reason `CAPITAL_NOT_SET` for instruments not held, and HOLD with the same reason for held instruments. This is stored clearly on the record.

### 8.6 Worked examples (hypothetical)
**Stock (INR):** capital ₹100,000, risk 0.5% → budget ₹500. Entry ₹500, stop ₹470 → risk per unit ₹30. raw units = floor(500/30) = 16 units; value ₹8,000 (8% of capital, under the 20% cap). Max loss at stop = 16 × 30 = ₹480 (0.48%) plus estimated round-trip costs ≈ ₹38 → total ≈ ₹518 (0.52%). The card states both: planned 0.5% (about ₹480) and including costs about ₹518 (0.5%). If `include_costs_in_budget` is ON: risk per unit = 30 + ~2.375 = ₹32.375 → units = 15; max loss = ₹450 + ~₹36 ≈ ₹486 (0.49%); the flag is stored.
**Crypto (USDT):** capital 1,000 USDT, risk 0.5% → 5 USDT. Entry 100, stop 94 (6% stop) → risk per unit 6 USDT; units = floor to step (0.0001) of 5/6 = 0.8333; position 83.33 USDT (8.3% of capital, under the 10% cap); planned loss 5.00 USDT plus costs ≈ 0.25 USDT → about 5.25 USDT (0.52%). With `include_costs_in_budget` ON: risk per unit 6.25 → units 0.8000, planned loss 4.80 + costs 0.24 ≈ 5.04 USDT.
**BUY MORE:** original 16 units, working stop ₹470, budget ₹500; open risk at the working stop = 16 × 30 = ₹480 plus estimated exit costs ≈ ₹15 → about ₹495; remaining budget ≈ ₹5 → add units = 0 → label HOLD `ADD_LIMIT_REACHED`. If the stop has trailed up to ₹495 and the current price is ₹520, open risk = 16 × 25 = ₹400 plus exit costs ≈ ₹15 → ₹415; remaining budget ≈ ₹85; an add needs its own stop (for example ₹505, risk per unit ₹15 + costs): 85/16 ≈ 5 units → within the 50% add cap, and the combined risk after the add ≤ ₹500; allowed.

### 8.7 Acceptance criteria
- AC-SZ-01: Stock example, default (costs not in budget): 16 units, value ₹8,000, planned loss ₹480, total at stop incl. costs ≈ ₹518; with `include_costs_in_budget` ON: 15 units, total ≈ ₹486; both match hand calculation and the flag is stored. Crypto: 0.8333 units default and 0.8000 with costs in budget, matching the step and hand calculation.
- AC-SZ-02: Crypto rounding respects qty_step; units below minimum order value → not actionable with `POSITION_TOO_SMALL`.
- AC-SZ-03: Each cap reduction is recorded with limit name, raw units, final units; the largest allowed size is found (test binary search / step-down logic).
- AC-SZ-04: If capital is not set, no size is shown, label is not actionable for new entry, and `CAPITAL_NOT_SET` is recorded.
- AC-SZ-05: BUY MORE add ≤ 50% original units, max 2 adds, combined risk ≤ per-trade budget, price below average cost blocked.
- AC-SZ-06: PARTIAL SELL 50% rounds to step and recalcs remaining units, realized P&L, and remaining risk.
- AC-SZ-07: Pending buy orders reserve cash so two pending orders cannot overspend the same cash.
- AC-SZ-08: Sizing never reads probability/EV inputs (test patches them to extreme values and confirms identical units).

---

## 9. Capital allocation

### 9.1 Allocation rules
- **Deployable cash** = tradable cash (practice account cash or reference amount for the currency) − cash reserve floor − cash reserved for pending buy orders. Protected savings and emergency funds are excluded by query and by test.
- New positions are funded only from deployable cash in the same currency. No margin, no borrowing, no leverage, no shorting.
- When multiple BUY signals compete for limited capital, rank them deterministically: sort by `rr_primary × confidence` descending, then composite score descending, then instrument id. Only trades that pass all gates are ranked. The scan records the ranking and which ideas were skipped for lack of capital as `CAPITAL_ALLOCATION_SKIPPED` evidence; the label itself is unchanged.
- The App does not auto-allocate or auto-trade; ranking is shown to help the user choose, and the paper ticket enforces cash.
- **Reserve floor** default 0 in practice accounts, configurable per currency; recommendations show deployable cash after reserve.
- **Drawdown de-risking** (section 12): when active, risk per trade is reduced by 50% or new entries paused; deployable cash is not otherwise hoarded.
- **Concentration preference:** no more than 30% of capital in one sector (stocks) and 25% in crypto; new ideas from already-heavy sectors/crypto are lower ranked and blocked at the limit.
- **Practice capital changes:** deposits/withdrawals allowed in paper accounts; a withdrawal that would push open risk above limits is blocked or suggested smaller; reset archives the account (new opening cash).

### 9.2 Acceptance criteria
- AC-CA-01: Deployable cash excludes protected savings, reserve floor, and cash reserved by pending orders.
- AC-CA-02: With ₹10,000 deployable and five BUY signals each needing ₹4,000, ranking order is deterministic by `rr_primary × confidence`; the user can still view all signals and clear skip evidence is stored.
- AC-CA-03: A withdrawal that would leave open risk > 6% of remaining capital is blocked or trimmed suggestion shown.
- AC-CA-04: No code path allows negative cash balances; paper order placement re-checks the ledger balance inside the transaction.

---

## 10. Portfolio exposure

### 10.1 Definitions (long-only)
| Measure | Formula | Default limit / use |
|---|---|---|
| Position value | units × current price (mark at latest valid price, timestamp shown) | — |
| Gross exposure | sum of position values (long-only = total invested) | Stocks + crypto; no leverage so gross ≤ capital value |
| Asset-class exposure | sum of position values by market/currency; crypto share of total capital value | Crypto ≤ 25% of capital value per currency (and estimated share when FX set) |
| Single-name exposure | position value / capital value | Stock ≤ 20%; crypto ≤ 10% |
| Sector exposure (stocks) | sum of position values in sector / capital value | ≤ 30% per sector; unknown sector in "Other" bucket |
| Open risk (heat) | sum over positions of units × max(0, current price − working stop) + exit costs | ≤ 6% of capital; warning at 5% |
| Position count | number of open positions | ≤ 10 |
| Cash buffer | cash / capital value | User reserve floor (default 0 in practice) |
| Concentration (optional) | HHI = sum of (position weight)^2 | Warning > 0.25 |
| Correlation warning | 60-day daily return correlation between two open positions ≥ 0.70, or same sector crypto narrative | Warn if combined risk > 4% |

### 10.2 Checking and enforcement
- **Before any paper order:** validate against live portfolio state inside the same transaction as the fill/accept (no race). Block in Beginner mode by default with a plain message naming the limit, current use, and excess, plus a suggested smaller size when possible (binary search on integer/step units).
- **On recommendations:** show "portfolio check: pass" or the blocking reason; the record stores `limits_check_json` (each limit, value, pass/fail, suggested units). If a limit blocks but a smaller valid size exists, BUY is displayed with the reduced size (≥ minimum tradable) and the limit note; if no valid size exists, fallback label per decision table.
- **Exposure dashboard:** current gross, per-class, per-sector, top positions, total open risk, distance to each limit, mark timestamps; a "what if" preview for a proposed trade.
- **Override:** Advanced mode only, explicit confirmation, audit entry; override is never available for risk-per-trade > 2%, protected savings, or negative cash.
- **Stale prices:** exposure uses the latest valid price with timestamp; stale positions are marked, and risk checks use the working stop (not a stale mark) for heat, so a data outage cannot silently lower open risk.
- **Real holdings:** optional; if the user enters real holdings, exposure can be shown for the combined real + practice view, clearly separated from practice limits. Practice limits apply to practice accounts by default; a user toggle can apply the same caps to the real-reference view.

### 10.3 Acceptance criteria
- AC-EX-01: With gross ₹60,000 and capital ₹100,000, adding a ₹25,000 stock buy that would breach the 20% single-stock cap is reduced to a valid size (≤ ₹20,000) with the adjustment stored; if no valid size, blocked.
- AC-EX-02: Three positions in one sector totaling 29%: a new one at 3% is blocked naming the 30% sector limit and suggesting a smaller size if it fits.
- AC-EX-03: Total heat at 5.8% plus a new trade adding 0.5% is blocked naming the 6% limit; existing positions unaffected.
- AC-EX-04: Crypto exposure at 24% with a new crypto buy pushing above 25% is blocked; the same buy in INR cash does not affect the USDT ledger.
- AC-EX-05: Two highly correlated positions (r ≥ 0.70) combined risk 4.5% raises a correlation warning, recorded in the record.
- AC-EX-06: Exposure math uses stale marks flagged; heat uses working stops only.
- AC-EX-07: Override path requires Advanced mode and confirmation, writes audit, and shows the overridden limit on the paper order and position.

---

## 11. Volatility management

### 11.1 How volatility enters risk
- **Volatility scales risk through the stop.** A wider ATR → wider stop → smaller units for the same risk budget. Position size therefore falls automatically in volatile instruments. No separate "volatility target" sizing is used in v1.
- **ATR(14) is the base volatility measure** for stops (2.0× stocks, 2.5× crypto) and for the noise floor (≥ 1.0× ATR). ATR is computed from adjusted bars on the primary timeframe.
- **Volatility regime:** realized volatility percentile (20-day vol vs its 1-year distribution) and the AI volatility forecasts (V-HAR/V-GARCH/V-EWMA, see AI spec section 8) are shown as context. High-vol regime (≥ 90th percentile) adds a warning, reduces confidence via the ML/risk notes, and tightens the single-position cap by 25% (e.g., stock 15% instead of 20%) for new entries during that regime; recorded in the risk plan.
- **Volatility forecast use:** predicted move over the holding period (currency and %) with an interval, shown on the card as expected swing context ("This stock usually moves about ±3.2% a day; the stop is 6% away"). Forecasts never overwrite the ATR stop or increase size.
- **Event volatility:** results due within 3 trading days → EVENT_WAIT cap (no new entries). Known events (crypto upgrades/unlocks flagged by news events) add warnings; stops are not widened for events (risk is reduced by not opening rather than by hiding wider risk).
- **Crypto:** wider ATR multiplier (2.5), wider max-percent cap (10%), higher confidence thresholds in the decision table, crypto total exposure cap 25%, and the BTC bear-regime rule (confidence −10, no HIGH conviction).

### 11.2 Display
- "Typical daily swing (ATR): ₹14 (2.8% of price). Stop distance: 2.0 × ATR = ₹28–₹30 (6%)." Plain sentence plus numbers.
- Vol forecast shown only when a model passed its gate; otherwise only historical/ATR context, labelled "past movement, not a forecast".
- High-vol warning appears on the card and in the position size explanation.

### 11.3 Acceptance criteria
- AC-VL-01: Doubling ATR with the same capital and risk% roughly halves units (within rounding) and the record explains "bigger daily swings mean a smaller position for the same risk".
- AC-VL-02: High-vol regime (≥ 90th percentile) tightens single-name cap by 25% and records it; lowering it back restores the normal cap for new recommendations.
- AC-VL-03: Volatility forecasts never change the stop formula or increase units (test patches forecast down 50% and checks units unchanged).
- AC-VL-04: EVENTS: results-window EVENT_WAIT caps new entries, and existing positions keep stops unchanged.
- AC-VL-05: Expected-swing text uses the calibrated interval when available and is labelled as an estimate, not a guarantee.

---

## 12. Maximum drawdown and portfolio risk controls

### 12.1 Definitions
- **Equity curve:** daily mark-to-market value of the relevant capital (practice account in its currency; combined practice view when FX set; real-reference view separately) from `portfolio_valuations` plus intraday marks for open positions if the user opens the exposure page.
- **Drawdown:** `(peak equity − current equity) / peak equity × 100`; **max drawdown** is the largest peak-to-trough fall in the period; **drawdown duration** is the number of days from peak to recovery. Computed from stored valuations and in backtests from the equity curve.
- **Reference peak:** highest equity since the account/strategy start or a reset; stored explicitly so calculations are reproducible.

### 12.2 Drawdown controls (risk budget, not forced selling)
| Level | Trigger (defaults, configurable) | Effect on new BUY/BUY MORE | Effect on existing positions |
|---|---|---|---|
| Soft | Drawdown ≥ 50% of user's `max_acceptable_drawdown_pct` (e.g., 5% when limit is 10%) | Warning on dashboard and cards; risk per trade unchanged | None (stops/targets unchanged) |
| De-risk | Drawdown ≥ min(5% of capital, 75% of the user's limit) | Risk per trade halved for new entries (e.g., 0.5% → 0.25%); BUY MORE blocked | None |
| Pause | Drawdown ≥ the user's `max_acceptable_drawdown_pct` (default 10%) | New BUY/BUY MORE blocked: NO TRADE/HOLD reason `DRAWDOWN_CONTROL` | None automatic; user may review positions; alerts shown |
| Hard pause | Drawdown ≥ 1.5 × the user's limit (default 15%) | New entries blocked; the account needs explicit confirmation to resume (or a reset that archives history) | None automatic |

Rules: controls never auto-sell positions (only stops, invalidation, red flags, or user action do). Recovery: when drawdown from the last peak recovers above half of the trigger level (hysteresis) and the user sees the alert, controls lift automatically; a resume after hard pause requires explicit confirmation. Every control activation and lifting is an event + audit row; the recommendation stores the active control state. Backtests applying drawdown controls report whether they were enabled.

### 12.3 Other portfolio controls
- Daily loss alert (informational, default on): if the paper account falls more than 2% in one day, show a calm alert suggesting a pause and review; no forced action.
- Losing-streak notice: three stopped-out trades in a row → suggest lower risk per trade or review journal; no automatic change without user confirmation.
- Max positions and sector limits in section 10 remain active during drawdown controls.
- Per-position drawdown from entry is shown as unrealized R and %, not treated as a separate control (stop handles it).

### 12.4 Reporting
- Paper dashboard and backtest reports: max drawdown, max drawdown duration, recovery, current drawdown, drawdown chart; benchmark drawdown for comparison.
- Warnings for sample size and short history (a drawdown observed in 10 trades is not a reliable expectation).
- Plain-language note: "Drawdown is the fall from the highest value to the lowest point after it. A 10% fall on ₹100,000 is ₹10,000."

### 12.5 Acceptance criteria
- AC-DD-01: Drawdown computed from fixture equity series matches hand calculation (for example peak 110,000 → trough 99,000 = 10.0%).
- AC-DD-02: With user limit 10% and drawdown 5%, soft warning shows and de-risk halves risk per trade for new entries; existing records keep their original snapshots.
- AC-DD-03: At 10% drawdown, new BUY/BUY MORE are NO TRADE/HOLD with `DRAWDOWN_CONTROL`; existing positions are not auto-sold by the control.
- AC-DD-04: Controls lift with hysteresis when drawdown recovers above half the trigger level; hard pause requires explicit confirmation.
- AC-DD-05: All control transitions create events and audit rows.
- AC-DD-06: Backtest drawdown metrics use the same definitions as paper and reports state whether controls were applied.

---

## 13. Transaction costs

### 13.1 Presets (editable; each preset stored by name + version with its components; marked "verify current rates")
**India equity delivery (NSE) default preset:**
| Component | Default | Basis |
|---|---|---|
| Brokerage | ₹0 (discount) or 0.05% capped ₹20 per side (editable preset) | Per executed order |
| STT | 0.1% both buy and sell | Trade value |
| Exchange transaction charge | 0.00297% (NSE) | Trade value |
| SEBI charge | 0.0001% | Trade value |
| Stamp duty | 0.015% on buy only | Trade value |
| GST | 18% on (brokerage + transaction charge + SEBI charge) | — |
| DP charge (sell delivery) | ₹13.5 + GST per scrip per sell day (optional in preset, default included when the broker charges it) | Per sell scrip/day |
| Slippage | separate model (section 14) | Not a statutory cost |
**Crypto (CoinDCX spot) default preset:** exchange fee default 0.10% per side (editable; actual fee tiers vary by pair and volume), optional spread cost, slippage separate; 1% TDS (sell proceeds) tracked in the tax summary and optionally deducted from paper cash (setting; default ON for realism).

### 13.2 Round-trip cost model (pure function, shared everywhere)
`round_trip_cost(units, entry_price, exit_price, side_preset, slippage_bps, is_gap)` returns a breakdown: brokerage, STT, exchange, SEBI, stamp, GST, DP, crypto fee, TDS (if included), slippage cost, total, and total as % of position value. Used by: risk plan estimate (`c_R`), EV, R:R net, position sizing (cost included in risk budget), paper order preview and fills, backtest fills, and explanations. The model is symmetric in being explicit: every number has a label.

### 13.3 Costs in risk numbers
- `c_R = round_trip_cost_estimate / (units × R_unit)` (in R units). For the ₹8,000 stock example: STT ₹16, exchange ≈₹0.48, SEBI ₹0.02, stamp ₹1.20, GST ≈₹0.09 → ≈₹17.8 without DP; with DP (₹13.5 + GST) ≈₹33.7; adding modeled slippage (0.05% per side = ₹8 round trip on ₹16,000 turnover) gives ≈₹25.8 without DP and ≈₹41.7 with DP. Worked fixtures in this document and the prediction spec use a rounded estimate of about ₹38–₹42; the shared cost function gives the exact value and is the only source the App uses. `c_R ≈ 0.04–0.09R`; shown to two decimals in text ("costs eat about 0.1R").
- Break-even win rate and net R:R use `c_R`; EV uses `c_R` and stress EV uses 2× cost.
- Cost as % of position is warned when > 0.5% for stocks (small position with fixed DP/brokerage charges) — message: "Costs are a large share of this small trade." Minimum position value guidance: for stocks, if estimated round-trip costs exceed 1% of position value, suggest a larger valid size if risk allows, otherwise flag.
- Costs are never hidden from R:R or EV; the gross and net figures are both displayed.

### 13.4 Acceptance criteria
- AC-TC-01: For a ₹8,000 round trip with default discount preset, the computed statutory costs match the hand calculation within ₹0.10; breakdown lines sum to total.
- AC-TC-02: DP charge appears only on sell side when enabled; disabling it changes totals and the stored preset version.
- AC-TC-03: GST applies only to brokerage + transaction + SEBI components; a test checks each component's taxable base.
- AC-TC-04: Crypto fee, optional spread, TDS (when enabled) each appear correctly; TDS is in tax summary and, if enabled, a separate cash ledger line, never merged with fee cost.
- AC-TC-05: Changing cost preset creates a new preset version in metadata; old recommendations and backtests keep theirs.
- AC-TC-06: Small-position warning appears when costs > 0.5% of position value; test with a ₹2,000 buy and DP enabled.
- AC-TC-07: Cost estimate for a recommendation equals the estimate used by paper order preview for the same units and prices (±₹1 rounding).

---

## 14. Slippage

### 14.1 Definition and defaults
- **Slippage** is the difference between the expected price and the price actually received. Default per-side assumptions: **stocks 0.05%** and **crypto 0.10%** (editable; versioned). These are modeling assumptions, not measured fills.
- A **liquidity tier** may adjust the default (optional P1): tier 1 (very liquid large caps / major crypto pairs) base bps; tier 2 (mid liquidity) 2× base; tier 3 (low liquidity but above eligibility floor) 3× base, capped at 0.50% per side. Tier is computed from 20-day average daily traded value and stored with the estimate.
- Slippage applies to both sides (buy pays up, sell receives less). It is part of `round_trip_cost` and of `c_R`.

### 14.2 Fill assumptions (shared by paper trading and backtests)
- **Market order:** fills at the next bar's open (or fresh quote during market hours if the user enabled live-quote fills), plus slippage in the adverse direction.
- **Limit order:** buy fills if bar low ≤ limit; fill price = min(limit, open + slippage) when the bar opens below the limit; otherwise at the limit. Sell mirrors (max(limit, open − slippage) on a gap up).
- **Stop order:** triggered when bar low ≤ stop (stocks/crypto); fills at stop − slippage, or at the bar open − slippage if the bar opened below the stop (gap fill, see section 15). Never better than the gap allows.
- **Take-profit exit:** triggered when bar high ≥ target; fills at target − slippage, or at the bar open − slippage if the bar opened above the target (favourable gap; positive slippage noted, never larger than the gap).
- **Partial fills (P1):** max fill = 10% of the bar's volume (configurable) for each order; remainder stays pending or cancels per validity; the cap is recorded.
- **No-trade bars** (zero volume, suspended, circuit): no fill; order stays pending per DAY/GTC; recorded.
- **Same-bar rule:** if a bar touches both the stop and a target, the stop is processed first (conservative), and the record states the assumption.
- **Market closed (stocks):** orders queue for the next session (paper); crypto 24/7; timezone and calendar tested.
- Slippage is never negative (it never improves the modeled price) except the documented favourable-gap case for target exits when the bar opens above the target, where the fill is at the open and the gain versus target is shown separately as gap benefit, not as negative slippage.

### 14.3 Stress and disclosure
- Cost estimate shows base and stress values (2× slippage and 2× costs) in the risk details; a compact stress line appears in the explanation when stress changes EV sign or cost share > 1%.
- Every recommendation shows estimated round-trip cost as a currency amount and % of position; every paper fill stores the modeled slippage and all costs; backtests use the same model and report total costs paid.
- The App states in help and on cards that simulated fills are estimates and real fills can be worse.

### 14.4 Acceptance criteria
- AC-SL-01: Market buy after close on a stock queues and fills at next open + 0.05% (default) with the fill record stored.
- AC-SL-02: Limit buy at 95 with next low 94 fills at 95 (or better open + slippage path), costs separate, slippage recorded.
- AC-SL-03: Stop at 95 with next open at 90 fills at 90 − slippage, labelled GAP fill and worse than stop price.
- AC-SL-04: Target at 110 with next open at 112 fills at 112 − slippage, labelled favourable gap; slip is not negative.
- AC-SL-05: Tiered liquidity multipliers applied from fixture averages; cap 0.50% respected.
- AC-SL-06: Same order with same stored bars and settings produces identical fills within ₹0.01 across two runs.
- AC-SL-07: Volume participation cap leaves remainder pending per validity; recorded.
- AC-SL-08: Stop and target touched in same bar → stop fills first; test covers both orderings.

---

## 15. Gap risk

### 15.1 What it is and why it matters
A **gap** is when a price opens far from the previous close, often after overnight news, results, global events, or thin crypto liquidity. A stop order cannot fill inside the gap; it fills at the first available price, which can be much worse than the stop. **Every overnight stock position and every crypto position carries gap risk.** The App never describes a stop as a limit on loss in absolute terms; it is a plan, not a guarantee.

### 15.2 Measuring gap risk (no invented numbers)
- From the stored history, compute overnight gap distribution per instrument: `gap_pct = (open_t − close_{t−1}) / close_{t−1}` for the last 1 year of primary-timeframe bars (or all available, minimum 120 bars). Store p50, p90, p95 and worst gap (down-gaps separately) in the risk plan metadata, with the sample window.
- **Gap stress loss** = units × max(0, stop − (stop × (1 + p5_down))) where p5_down is the 5th percentile (adverse) gap; simpler and more honest: `gap_stress_loss = units × stop × |p05_down_gap| + costs`. Display: "In a bad overnight gap like the worst 5% of the past year (about −4%), the stop could fill near ₹X, a loss of about ₹Y instead of ₹Z." If history is insufficient (< 120 bars), show the max-percent cap stress (+50% of stop distance) as a generic warning and say history is thin.
- **Expected-gap warning for events:** results within 5 trading days, known corporate actions, and CRITICAL news add: "Prices can jump across the stop around results." EVENT_WAIT already blocks new entries within 3 days; this warning also covers existing positions (no forced exit).
- **Crypto gaps:** 24/7 trading reduces overnight gaps but not flash moves; use 1-hour or 4-hour bar gap distribution and a conservative stress (at least −1× ATR move through stop) plus a liquidity warning for smaller pairs. Gaps around hacks/regulation flagged by events are noted.
- **Gap risk in EV:** base EV uses modeled stop/slippage fills only; the report shows a separate stress EV or stress loss with gap fills. If the gap-stress loss would exceed 2× the planned risk, the card warns strongly ("A gap could make this loss about twice the planned amount") but does not change the stop or label unless the drawdown control is triggered.

### 15.3 Disclosure rules
- Every BUY, BUY MORE, HOLD, PARTIAL SELL card shows a one-line gap risk sentence with the instrument's estimated gap (or the generic warning if history is thin).
- Stop-loss definition in help and onboarding: "A stop-loss tells the App to sell when a price is reached. It usually limits the loss. It cannot promise the exact selling price. If the market jumps over your stop overnight, you may get less."
- No text may say "maximum loss is ₹X" without adding "if the stop fills at the stop price; a gap can make the loss bigger" and showing the gap-stress estimate.

### 15.4 Worked example (hypothetical)
16 units, entry ₹500, stop ₹470 (R ₹30), planned loss ₹480 + costs ≈ ₹518. Historical 5th-percentile overnight gap = −4%: gap open around ₹451 (470 × 0.96); fill at ₹451 − 0.05% slippage ≈ ₹450.76; loss per unit ₹49.24 vs planned ₹30 → total loss ≈ ₹788 + costs ≈ ₹823, about 1.7R. The card states: "If the price jumps over the stop overnight to about ₹451, you could lose about ₹820 instead of ₹520. Gaps are uncommon but possible, especially around results."

### 15.5 Acceptance criteria
- AC-GR-01: Gap distribution computed from stored history (min 120 bars) stores p50/p90/p95/worst separately for gaps down, with window dates; insufficient history shows generic warning and says history is thin.
- AC-GR-02: Gap-stress loss uses the 5th-percentile adverse gap (or worst if sample < 120 with generic stress) and matches hand calculation (±₹1).
- AC-GR-03: Every actionable and hold/partial-sell card contains a gap sentence; BUY cards without the sentence fail the template test.
- AC-GR-04: No recommendation text claims a "maximum loss" without the gap qualifier and stress amount.
- AC-GR-05: A gap fill in paper trading/backtest fills at open − slippage, not at the stop price; the P&L reflects the worse price.
- AC-GR-06: Results within 5 days adds an event-gap warning to existing positions; within 3 days blocks new entries with EVENT_WAIT.
- AC-GR-07: Crypto gap stress uses intraday bars and at least a 1× ATR stress; smaller pairs show the liquidity warning.

---

## 16. Exits, triggers, enforcement, and alerts

### 16.1 Stop/target checks (`TriggerEvaluator`)
Runs after each candle refresh and before intraday alerts while the App is open. For every open paper position and active recommendation it evaluates, on closed bars of the primary timeframe, using stored mode (TOUCH or CLOSE_ONLY):
- Stop hit → creates a SELL alert. In paper trading, the exit is automatic only when "follow plan automatically" was enabled at entry (the user chooses this on the ticket; the default is ON for positions opened from a recommendation in the practice account, configurable in settings). Otherwise an alert is raised and the user acts. The setting is stored with the position.
- Invalidation level hit → SELL alert (priority above normal alerts).
- T1 hit → partial-exit event: 50% sell + stop to breakeven per plan if auto-plan is on; otherwise a prompt with one-click "do the planned partial" and "keep all".
- T2 hit → exit remaining units or flag timer runner; record outcome.
- Trailing stop updates → working stop events only when rules in section 4 are met.
- Gap check: if bar open ≤ stop, mark GAP fill when executing.
- All checks idempotent per (position, bar); duplicate runs cannot double-exit or double-update.

### 16.2 Exits by label
- **SELL** (held): full exit; urgency HIGH for stop-hit/invalidation/critical event; ticket prefilled with all units and a market order for next open/quote; paper fills via ExecutionModel.
- **PARTIAL SELL** (held): default 50% exit, stop to breakeven; user may adjust fraction in ticket; the recommendation records the prescribed fraction and the actual fill is stored separately.
- **SELL on unsuitable held instrument** (suspended/delisted): order is blocked or queued with a clear message; the card says trading may be restricted; no silent cancellation.
- **Risk override precedence:** stop hit > invalidation > critical event > red flag > score-based exit. One record stores the deciding override.
- **No widening of stops or moving targets** to avoid exits; any manual override is a user action recorded in the journal and audit (paper order edited), never changes the recommendation.

### 16.3 Order enforcement summary
- Before accepting any paper order: validate instrument tradability, market hours/queueing, quantity step/min value, sell ≤ holdings, cash sufficiency incl. costs and reserved cash, portfolio limits (unless documented Advanced override), drawdown controls (block new buys), bracket consistency (stop < entry < targets for long; quantity > 0), idempotency key.
- Preview endpoint returns the exact same computation as placement: estimated fill price, all costs, R:R, max loss, gap warning, limit checks, and resulting exposure. The user confirms against these numbers.
- All rejections use plain messages: what failed, the current value, the limit or shortfall, and a suggested valid size when one exists.

### 16.4 Alerts
Types: STOP_HIT, INVALIDATION, T1_REACHED, T2_REACHED, TRAILING_UPDATED, LIMIT_BREACH, DRAWDOWN_WARNING, DRAWDOWN_PAUSE, GAP_WARNING, EVENT_WAIT, PRICE_TRIGGER (watchlist), DATA_STALE, CORRELATION_WARNING, BACKUP_OLD. Severity INFO/WARNING/CRITICAL. Alerts are in-app, local, never push-notifications that provoke trades; they explain the suggested next step calmly. Read/dismiss states are stored; triggering data stays immutable.

### 16.5 Acceptance criteria
- AC-EN-01: Stop hit creates a SELL label with RISK_OVERRIDE and (auto-plan ON) a filled exit at stop/slippage/gap; duplicate evaluation does not create a second exit.
- AC-EN-02: T1 hit with auto-plan OFF creates a prompt; accepting performs the 50% exit and moves stop to breakeven; declining logs the choice and keeps original stop.
- AC-EN-03: A suspended held stock exit is queued/blocked with an explicit message; no fill is invented.
- AC-EN-04: Preview and placement produce identical costs, size, limits, and R:R for the same inputs.
- AC-EN-05: Every rejection message includes the failed rule and a plain remedy.
- AC-EN-06: Alerts created once per event; statuses read/dismissed update without touching ledger rows.

---

## 17. Risk explanations for beginners

### 17.1 Required risk sentences on cards
Every actionable card (and HOLD/PARTIAL SELL for risk context) contains these plain-language blocks filled from the record:
1. **Stop meaning:** "If the price falls to ₹470, the plan is to sell. You would lose about ₹520 including costs. That is about 0.5% of your practice money."
2. **Targets and reward:** "The first target is ₹545 (+1.5 times the risk); the main target is ₹575 (+2.5 times the risk). The reward is 2.5 times the risk, before costs."
3. **Break-even:** "With these costs, you need to be right more than about 31 times out of 100 just to break even." (If probability is shown, add its calibrated basis sentence; if not, add "The App cannot estimate your chance of success here yet.")
4. **Gap risk:** section 15.3 sentence with the estimated gap-stress amount.
5. **Size meaning:** "16 units at ₹500 is ₹8,000, about 8% of your practice money. The App chose this size so a stop-out costs about 0.5%."
6. **Volatility context:** "This stock normally moves about ₹14 a day (2.8%). The stop is about two days' normal movement away."
7. **Trailing/breakeven:** "If the first target is reached, the plan is to sell half and move the stop to your buy price." (State if trailing is on/off.)
8. **Costs:** "Buying and selling would cost about ₹38 in total (about 0.5% of the trade), including estimated slippage."
9. **Limits:** when a limit reduces size or blocks an add: "The App reduced the size from 30 to 20 units to keep this stock under 20% of your money."
10. **Honest note:** "Stops can slip. Prices can gap. This is not a guarantee and not investment advice."

### 17.2 Language rules
- Short sentences, active voice, numbers with units and everyday comparisons ("about one tenth of your practice money").
- Explain each term once on first use: stop-loss, target, R:R ("reward compared with risk"), R ("one unit of risk"), position size, position value, exposure, drawdown ("the fall from the highest value"), volatility ("how much the price normally swings"), gap ("when the price jumps overnight"), costs, slippage ("getting a slightly worse price than expected"), TDS (crypto tax withheld on sale).
- Banned words from prediction spec 11.3 apply; also banned: "maximum loss" without the stop-fill + gap qualifier; "safe", "protected" (except the legal account name "Protected savings" with its definition), "sure", "will not fall".
- Loss and risk are never hidden in collapsed sections; gap risk is visible on the card face.
- No blame; after a stop-out: "The stop did its job: it kept a bigger loss from growing."

### 17.3 Worked plain-language example (BUY, hypothetical)
"BUY — the checks lean positive and the risk fits your plan. If you buy around ₹500, the plan says sell if the price falls to ₹470. At that stop you would lose about ₹520 including costs, which is about 0.5% of your ₹100,000 practice money. The first target is ₹545 and the main target is ₹575. Reward is about 2.5 times risk before costs. Buying and selling would cost about ₹38. With these costs you need to be right more than about 31% of the time just to break even; the App cannot estimate your chance of success here yet. If the price jumps over the stop overnight to about ₹451, you could lose about ₹820 instead — gaps happen, especially near results. This stock usually moves about ₹14 a day, and the stop is about two days' normal movement away. If ₹545 is reached, the plan is to sell half and move the stop to your buy price. Reward and risk are estimates, not guarantees. This is a learning tool, not investment advice."

### 17.4 Acceptance criteria
- AC-RE-01: Every actionable card contains blocks 1–8 and 10; a template test checks each slot is present and filled from the record.
- AC-RE-02: Banned-word and "maximum loss" scan passes across all scenarios (stop hit, gap, targets, partial, hold, partial sell, sell).
- AC-RE-03: Every term in section 17.2 has a glossary entry and the explanation links it on first use.
- AC-RE-04: Numbers in text match the record within documented rounding; gap-stress number matches AC-GR-02.
- AC-RE-05: No guarantee wording anywhere; test scans generated text and static template resources.
- AC-RE-06: After a stop-out the explanation uses the calm review wording, not blame or hype.

---

## 18. Stress testing and scenario analysis

Runs on every actionable recommendation (cheap, pure), on the paper portfolio daily, and in backtest reports:
1. **Cost stress:** 2× costs and 2× slippage → stress EV, stress net R:R, stress cost %. EV sign change caps label at WATCHLIST (`NEGATIVE_EV_UNDER_STRESS`).
2. **Gap stress:** gap-stress loss (section 15.2) and "2× planned loss" warning.
3. **Volatility spike:** stop distance vs 1.5× ATR; warn if stop is less than 1.0× current ATR (should be impossible by noise floor) or if a high-vol regime is active.
4. **Portfolio heat stress — "all stops hit":** sum of max losses at stops incl. gaps (planned vs gap stress). Display both: "If every stop worked normally: about ₹X (P% of money). If gaps happen on all: about ₹Y." Warn if gap-stress heat > 10% of capital even when planned heat ≤ 6%.
5. **Liquidity stress:** position size vs 10% participation cap; if exit needs > 20% of average daily volume, flag exit-liquidity risk; low-liquidity instruments already excluded by gates.
6. **Drawdown scenario for paper account:** simulate all positions stopping out at planned stops and at gap stress from the last peak → show resulting drawdown and which control level would trigger.
7. **Event stress:** results within 5 days adds gap warning; CRITICAL events are handled by overrides.
8. Stress results are stored in the recommendation's `risk_plan_json.stress` and shown in the expanded risk panel; they never replace base numbers but are visible with one click and gap stress is on the card face.

Acceptance:
- AC-SS-01: Stress block computed for every BUY/BUY MORE with the listed scenarios; values reproducible from fixtures.
- AC-SS-02: Planned heat vs gap heat both shown in the portfolio dashboard; warning at gap heat > 10%.
- AC-SS-03: Stress EV sign flip changes label per decision table and stores the reason.
- AC-SS-04: Backtest report includes cost/slippage stress results when requested.
- AC-SS-05: Stress numbers never change base stop, target, or size.

---

## 19. Data model, versioning, and APIs

### 19.1 Stored fields (maps to `DATABASE_SCHEMA.md`)
- In `recommendations`: entry_price, entry_zone_low/high, trigger_price/rule, stop_price, stop_method, stop_distance_pct, target_1, target_2, rr_t1, rr_primary, r_unit, suggested_units, position_value, max_loss, risk_pct, costs_estimate, risk_plan_json (candidates for all stops, selection reason, trailing settings, T1 fraction, gap stats, stress block, net R:R, c_R, break-even rate, probability block or null, EV block or null), limits_check_json, invalidation_json.
- In `paper_positions`: working_stop, target_1, target_2, initial_risk, linked_prediction_id; updates via position events (old/new stop, reason, bar time).
- In `paper_fills`: price, slippage, every cost component, total_costs, cost_preset, fill_bar_time, fill_reason (MARKET/LIMIT/STOP/TAKE_PROFIT/GAP/EOD_MARK/MANUAL).
- In `paper_cash_ledger`: trade cash movements, fees, tax/TDS lines, dividends, corporate action adjustments, reversals. Append-only.
- In `portfolio_valuations`: open_risk_value, total values, revision, notes (FX rate if any).
- Settings: risk profile versions, cost presets, slippage settings, stop mode, trailing defaults, drawdown thresholds, reserve floors — all versioned and snapshotted.

### 19.2 APIs
- `POST /api/risk/plan` — calculator with the same engine; returns `RiskPlan` + checks, no persistence.
- `GET /api/risk/limits`, `GET /api/risk/portfolio` — current usage, drawdown state, stress view.
- Paper preview/placement endpoints return the same numbers; errors use the standard envelope with plain messages and machine codes.
- Every risk response includes `formula_version`, preset version, settings snapshot hash, timestamps.

### 19.3 Versioning rules
Formula version bump is required for any change to stop candidates/selection, target rules, sizing formula/order, cost preset defaults, slippage model, gap percentile method, drawdown thresholds, correlation threshold, or EV/probability transforms. Bumped versions are changelogged; old records keep old versions; backtests store the versions they used.

---

## 20. Requirements and traceability

### 20.1 Requirements (FR-RM)
- FR-RM-01 (P0) Implement capital definitions with protected savings excluded everywhere; reserve floor and pending-order cash reservation.
- FR-RM-02 (P0) Implement stop candidates, noise floor, selection, cap, tick rounding, and STOP_TOO_WIDE handling.
- FR-RM-03 (P0) Implement breakeven at T1 and optional trailing stops with ratchet, minimum step, closed-bar updates, and events.
- FR-RM-04 (P0) Implement T1/T2 targets, partial exit sizing, rounding, gap fills, and same-bar stop priority.
- FR-RM-05 (P0) Implement R:R (gross and net), cost-in-R, break-even win rate, EV integration, and gating.
- FR-RM-06 (P0) Implement fixed-fractional sizing with cap reductions recorded, BUY MORE add sizing, PARTIAL SELL sizing, zero/min-size handling.
- FR-RM-07 (P0) Implement portfolio limits, correlation warning, capital allocation ranking, and enforcement in paper orders.
- FR-RM-08 (P0) Implement volatility context: ATR stop scaling, high-vol cap tightening, volatility forecast display, event rules.
- FR-RM-09 (P0) Implement drawdown calculation, controls (soft, de-risk, pause, hard pause), hysteresis, reporting, and events.
- FR-RM-10 (P0) Implement the shared cost model presets, round-trip breakdown, TDS handling, small-position warning, and preset versioning.
- FR-RM-11 (P0) Implement the shared execution/slippage model and gap-aware fills identical across paper trading and backtests.
- FR-RM-12 (P0) Implement gap distribution, gap-stress loss, disclosures, and event-gap warnings.
- FR-RM-13 (P0) Implement beginner risk explanations, banned-word scans, and gap-qualified max-loss text.
- FR-RM-14 (P0) Implement stress block, all-stops-hit planned and gap heat, exit-liquidity flag, and report integration.
- FR-RM-15 (P0) Store every risk snapshot, version, and event immutably; expose calculator, limits, and portfolio APIs.

### 20.2 Traceability
| Requirement/area | Sections |
|---|---|
| Capital, profile, limits hierarchy | 2 |
| Stop-loss methods, evaluation, overrides | 3, 16 |
| Trailing stop and breakeven | 4 |
| Profit targets and partial exits | 5 |
| R:R calculations | 6 |
| EV, probability, break-even use | 7; prediction spec 6, 9 |
| Position sizing, BUY MORE, PARTIAL SELL | 8 |
| Capital allocation | 9 |
| Portfolio exposure | 10 |
| Volatility | 11 |
| Maximum drawdown and controls | 12 |
| Transaction costs | 13 |
| Slippage and fill assumptions | 14 |
| Gap risk | 15 |
| Exits, enforcement, alerts | 16 |
| Beginner explanations | 17 |
| Stress testing | 18 |
| Data model, versioning, APIs | 19 |
| Requirements | 20 |
| Decision-table integration | `PREDICTION_ENGINE_SPECIFICATION.md` sections 8, 10 |
| Database mapping | `DATABASE_SCHEMA.md` 5.7, 5.10, 5.11 |

**End of RISK_MANAGEMENT_SPECIFICATION.md**

