# PAPER_TRADING_SPECIFICATION — Virtual Capital, Simulated Orders, Positions, Valuation, and Performance Reports

Version: 1.0
Date: 2026-12-17
Status: Draft for design review
Companions: `MASTER_REQUIREMENTS.md` (section 12), `TECHNICAL_ARCHITECTURE.md` (section 17), `RISK_MANAGEMENT_SPECIFICATION.md` (sections 13–16), `HISTORICAL_BACKTESTING_SPECIFICATION.md`, `PREDICTION_ENGINE_SPECIFICATION.md`, `DATABASE_SCHEMA.md` (5.10–5.12)

---

## 1. Purpose and hard rules

Paper trading is the App's virtual trading environment for practice. The user places orders with virtual money against real past and present market prices stored on the computer. The App records every order, fill, cost, holding, valuation, and result exactly as it would for real trading, but **no real-money order is ever placed**.

Hard rules:

1. **No real money, no real broker.** There is no connection to Groww, CoinDCX, a bank, or a broker. The `BrokerPort` interface exists only for a possible future and is not wired to any adapter in v1. No real API keys are requested or stored for trading. Every account, order ticket, fill, and report shows **"PRACTICE — no real money."**
2. **No real-order buttons.** No word or button such as "Buy now" or "Place order" may suggest a real trade. The UI uses "Practice buy", "Practice sell", and a preview step with practice-money numbers.
3. **Append-only money records.** Fills (`paper_fills`), cash movements (`paper_cash_ledger`), tax entries (`paper_tax_entries`), and daily valuations (`portfolio_valuations`) are append-only and enforced by database triggers. Positions, cash balances, and trade history are derived from these records and can be rebuilt. Corrections use reversing or adjusting entries with a reason; nothing is edited or deleted.
4. **Same engine everywhere.** Paper trading uses the shared risk engine, decision table, cost model (`core/formulas/costs.py`), execution model (`core/paper/execution.py`), outcome evaluator, and metrics module. A paper fill on stored bars equals a backtest fill for the same order, bars, settings, and cost preset (equivalence test).
5. **Deterministic.** The same stored bars, settings, and order produce the same fill, costs, and balances every time. Fills are idempotent per (order, bar).
6. **Long-only cash account.** No shorting, no margin, no leverage, no derivatives. A sell cannot exceed holdings. Cash cannot go below zero.
7. **Risk first.** Portfolio limits, position limits, drawdown controls, and pre-trade checks from the risk specification apply by default. An override is possible only in Advanced mode, with explicit confirmation and an audit entry, and never for negative cash or risk above 2% per trade.
8. **Honest reporting.** Practice results never promise real results. Reports show costs, slippage assumptions, sample sizes, warnings, benchmarks, and a fixed line: "Practice results use simulated fills. Real trading has spreads, delays, and emotions that this cannot copy."
9. **Plain language.** Every number on a ticket, position, or report has a plain sentence explaining it for a beginner.

---

## 2. Virtual capital, accounts, and currencies

### 2.1 Accounts
- A practice account holds virtual cash in one currency: **INR** for Indian stocks and **USDT** for crypto. Cash ledgers are separate; INR and USDT never mix. A virtual FX conversion is optional and off by default; if enabled, it uses a user-entered rate shown on the entry and is recorded as a `DEPOSIT`/`WITHDRAWAL` pair with a note, not as a trade.
- **Defaults at first use:** one `MAIN` account in INR with **₹100,000** and one `MAIN` account in USDT with **1,000 USDT**. Both amounts are editable at first use.
- **Multiple accounts:** the user can create more practice accounts (for example "Learning", "Swing test"), each with a name, currency, starting cash, and its own orders, positions, journal, and performance. Limits apply per account.
- **Account types:** `MAIN` (normal practice) and `REPLAY` (created only by the interactive replay; see section 16). A replay account can never be selected in the normal trading screens and never touches a `MAIN` account.
- **Opening balance:** recorded as an `OPENING` entry in the cash ledger. Balance = sum of ledger entries; a cached balance is updated in the same transaction and can be rebuilt.
- **Deposit and withdrawal:** allowed as virtual actions with no tax effect; each creates a `DEPOSIT` or `WITHDRAWAL` entry with a reason and time. A withdrawal is blocked if it would push open risk above limits or leave insufficient cash for pending buy orders and their costs; the message states the shortfall and a suggested maximum withdrawal.
- **Reset:** requires typing the account name and confirming with a plain explanation. The old account becomes `ARCHIVED` (ledger kept forever, visible in archive) and a new account with the chosen opening cash is created and linked by `reset_from_account_id`. An audit entry is written. Nothing is silently erased.
- **Cash reserve floor:** optional minimum cash to keep uninvested (default 0 in practice). Deployable cash = ledger balance − reserve floor − cash reserved by pending buy orders including their estimated costs.

### 2.2 Virtual cash rules
- A buy order reserves `quantity × limit (or estimated fill price) + estimated buy costs + slippage estimate` from deployable cash at acceptance. The reservation is released when the order fills, is cancelled, is rejected, or expires.
- On fill, the actual cost comes from the shared cost model; any difference between reserved and actual is credited or debited in the same transaction.
- Cash movements on a fill: `TRADE_BUY` (negative: quantity × price + total costs), `TRADE_SELL` (positive: quantity × price − total costs), plus a separate `TAX_TDS` entry when crypto TDS deduction is enabled. Fee lines are included in the fill breakdown and in the trade cash entry; they are not double-counted.
- **No negative cash:** if a fill (for example a gap-up open) would need more cash than available, the order is reduced to the affordable quantity at that price if that quantity is above the minimum tradable size and still above zero; otherwise it is rejected with a plain message showing the shortfall. The rule is deterministic and stored.
- `PROTECTED_SAVINGS` and emergency funds in the wider app are never part of practice cash and never shown as a source of practice money.

### 2.3 Acceptance criteria
- AC-AC-01: First launch creates an INR account with ₹100,000 and a USDT account with 1,000 USDT (or the user's edited amounts); opening entries exist in the cash ledger.
- AC-AC-02: A stock order cannot use USDT cash and a crypto order cannot use INR cash; the ticket says which account pays.
- AC-AC-03: A withdrawal that would breach open-risk limits or pending-order reservations is blocked with the shortfall and a suggested maximum.
- AC-AC-04: Reset archives the old account, keeps all ledger rows, creates a new account with the chosen cash, writes an audit record, and the archive remains viewable.
- AC-AC-05: Pending buy orders reserve cash so that two pending orders cannot spend the same cash.
- AC-AC-06: A REPLAY account cannot be selected in the normal order ticket or affected by normal trades; the reverse is also true.

---

## 3. Supported instruments: Groww-style stocks and CoinDCX crypto

### 3.1 What "Groww-style" and "CoinDCX" mean here
- **Groww-style instruments** means Indian equity delivery instruments of the kind held in a Groww demat account: NSE/BSE listed stocks (and listed ETFs if data is stored). The App simulates delivery trades with the same kind of charges (STT, exchange charge, SEBI charge, stamp duty, GST, optional DP charge, discount brokerage) using its own editable cost presets. It is **not connected to Groww**, does not read Groww holdings, and does not place Groww orders. "Groww-style" describes the instrument set and charge model only.
- **CoinDCX instruments** means crypto spot pairs of the kind traded on CoinDCX (for example BTC/USDT, ETH/USDT), simulated in USDT with maker/taker-style percentage fees as an editable preset. It is **not connected to the user's CoinDCX account**; public market data is used where available and stored locally.
- Instruments exist in the App only where the user's local database has the instrument record and market data. If data is missing, stale, or the instrument is unsupported, the ticket explains why and cannot place an order.

### 3.2 Instrument requirements for paper trading
| Field | Stocks | Crypto | Used for |
|---|---|---|---|
| Symbol/name, market, exchange | NSE/BSE code | CoinDCX pair | Display, matching |
| Currency | INR | USDT | Accounts |
| Status (active / suspended / delisted) | from instrument metadata | active / delisted (pair removed) | Pre-trade checks |
| Tick size (price step) | from metadata, else 0.05 default with note | from market details | Price rounding |
| Quantity step and minimum quantity | 1 share (whole shares) | `qty_step` (for example 1e-6) | Order quantity |
| Minimum order value | 1 share (no extra minimum; delivery) | pair minimum notional if available, else 1 USDT default | Small-order checks |
| Lot size | 1 for equities | not applicable | Quantity |
| Trading calendar and hours | NSE/BSE calendar; 09:15–15:30 IST | 24/7 UTC | Order validity, fills |
| Sector and asset tags | from fundamentals metadata | category (for example L1, DeFi) if stored | Exposure limits |
| Benchmark | NIFTY 50 (default) | BTC/USDT (default) | Performance reports |

- Unsupported in v1: intraday products (MIS), F&O, margin, shorting, mutual funds, SIPs, IPO subscriptions, CoinDCX futures/margin. If the user searches for them, the App says they are not supported and why in one plain sentence.
- **Data availability:** Groww's own market-data API is a paid service in current terms (around ₹499/month plus GST, with the free trial excluding live and historical market data), so the App does not depend on it. Stock data comes from the App's local data sources (official exchange end-of-day files first, unofficial sources only where allowed, with warnings). CoinDCX public market data needs no key and is limited (about 1,000 candles per request and 100 requests per minute; personal, non-commercial use). These limits mean paper fills are mostly bar-based (section 5), not tick-by-tick.
- **Market status** shown on every ticket: Open / Closed / Pre-open / Holiday / Data delayed / Stale data, with the timestamp of the last stored price.

### 3.3 Acceptance criteria
- AC-IN-01: A Groww-style stock order uses an INR account and an NSE/BSE calendar; a CoinDCX pair order uses a USDT account and 24/7 rules.
- AC-IN-02: An instrument without stored data or marked suspended/delisted cannot accept a new order; the message says the reason and the last data date.
- AC-IN-03: A crypto pair's quantity is rounded down to its stored `qty_step`; a stock quantity is a whole number of shares.
- AC-IN-04: A requested unsupported product (F&O, intraday, short) returns a plain "not supported in this version" message; no order row is created.
- AC-IN-05: The ticket and all reports show the data timestamp and the market status; stale data is never shown as a live price.

---

## 4. Orders

### 4.1 Order types and fields
| Order | Meaning | Required fields |
|---|---|---|
| **MARKET buy/sell** | Buy or sell at the next available price per section 5 | quantity |
| **LIMIT buy/sell** | Buy at or below / sell at or above a chosen price | quantity, limit price |
| **STOP exit (sell)** | Sell when the price falls to or below the trigger (stop-loss) | quantity, trigger price |
| **TAKE-PROFIT exit (sell)** | Sell when the price rises to or above the trigger (target) | quantity, trigger price |
| **BRACKET entry** | A LIMIT or MARKET buy with an attached stop and target (OCO) | quantity, entry limit (optional), stop, target(s), validity |
| **TRAILING STOP exit (P1)** | A stop whose trigger moves up by the trailing rules; default off | quantity, activation, trailing method (structure or ATR) |

Fields on every order: account, instrument, side (`BUY`/`SELL`), type, quantity, limit/trigger where needed, validity (`DAY` or `GTC`; exact timing in 4.2), optional `linked_prediction_id`, `bracket_group`, idempotency key, timestamps, full status history, rejection reason if any.

### 4.2 Lifecycle and transitions
`PENDING → PARTIALLY_FILLED → FILLED` for fills; `PENDING → CANCELLED` (user), `PENDING → REJECTED` (failed check at acceptance or at fill), `PENDING → EXPIRED` (validity ended or bracket sibling filled). Each transition is stored with time and reason. Filled orders are never modified or deleted; a mistake is corrected with an offsetting entry and an audit note.

- **Cancel/modify:** allowed only while `PENDING` or `PARTIALLY_FILLED` (remaining quantity). A modify (price or quantity) is a cancel-replace: the old order becomes `CANCELLED` with reason `MODIFIED` and a new order is created and linked; status history records both.
- **Brackets (OCO):** the entry order and its stop/target exits share a `bracket_group`. When the entry fills, the stop and target orders become active for the filled quantity. When the stop fills, the target is cancelled (`OCO`); when the target fills, the stop is cancelled. After a partial exit (T1), the remaining bracket orders' quantity is reduced to the open quantity. If the user edits the working stop (tightening only), the stop order is replaced and the old one cancelled.
- **Validity `DAY`:** for stocks, active for the current session if submitted before close, otherwise the next session; expires at that session's close if not filled. For crypto, active for 24 hours from acceptance. `GTC` remains active until filled, cancelled, or 90 days pass (then `EXPIRED`). The rule is shown on the ticket.
- **Idempotency:** each submission carries an idempotency key; a repeat submission returns the original order and never creates a duplicate.

### 4.3 Pre-trade checks (in order, blocking on first failure)
1. Account active and currency matches the instrument.
2. Instrument supported, tradable, not suspended/delisted; data available and fresh enough for the mode (stale data blocks market orders; limit/stop orders may be accepted if marked "waiting for fresh data" only if the user confirms).
3. Quantity valid: > 0, step respected, whole shares for stocks, above minimum order value.
4. Price fields valid: limit/trigger > 0 and tick-rounded; bracket stop < entry (or expected entry) < targets; stop not equal to entry.
5. For sells: sufficient holdings (open quantity not already committed to other pending sell orders); no shorting.
6. Cash: buy cost estimate including costs, slippage, and reservation ≤ deployable cash.
7. Risk limits: per-trade risk ≤ profile limit (unless documented override), single-name, sector, asset-class, position count, heat, correlation warnings (risk spec 2.3, 10).
8. Drawdown controls: no new buys when paused or hard paused (unless Advanced confirmation for hard-pause resume).
9. Market status: for stocks the order is accepted as pending for the next open if the market is closed (message says so); it is never filled while closed.
10. Recommendation linkage: if prefilled from a recommendation, check that the linked prediction is still active or that the user acknowledges it is older (warning, not a block, except for SELL urgency HIGH which shows a prominent alert).
Every failure returns a plain message with the failed rule, current value, limit or shortfall, and a suggested valid size when one exists. Each rejection is stored with its code. Rejected orders create no cash or position effect.

### 4.4 Order preview (required before placement)
The preview endpoint computes, with the same functions as placement: estimated fill price (including slippage), quantity, gross value, each cost component, total costs, reservation, max loss at stop (including costs), risk % of account, R:R, break-even win rate (and EV only if a calibrated probability exists in the linked recommendation), resulting cash, resulting exposures and limit checks, and gap warning. The confirm button shows practice wording: "Place practice order". The preview and the eventual fill use the same stored preset; differences from the actual fill are shown in the fill's "as filled" record.

### 4.5 Acceptance criteria
- AC-OR-01: Market buy after stock market close is accepted as pending and fills at the next session's open plus slippage; a crypto market order at any time follows 24/7 bar rules.
- AC-OR-02: LIMIT buy at ₹95 with next bar low ₹94 fills at ₹95 or better per rule 5.2, with costs recorded separately.
- AC-OR-03: A sell larger than holdings is rejected; no negative position can ever exist (database check plus service check).
- AC-OR-04: Insufficient practice cash is rejected before placement with the shortfall and a suggested affordable quantity; no order row exists.
- AC-OR-05: Bracket entry fill activates sibling stop and target for the filled quantity; one sibling filling cancels the other; a T1 partial reduces the remaining siblings' quantity.
- AC-OR-06: DAY order expires at the stated time; GTC expires after 90 days; both raise a clear notice.
- AC-OR-07: Repeat submission with the same idempotency key returns the original order and creates no duplicate.
- AC-OR-08: Modify creates a cancel-replace pair linked together; status history is complete.
- AC-OR-09: Preview numbers equal fill-side estimates for the same bar and preset; every rejection message contains the failed rule and a practical suggestion.
- AC-OR-10: No screen or API response contains a real-broker order endpoint or a real-order button label; static text test passes.

---

## 5. Simulated orders: entry and exit prices

### 5.1 Price source and modes
- **Default mode (bar-based, works with free end-of-day data):** an order is evaluated against the stored primary-timeframe bars after the bar closes. For stocks the primary bar is the daily session (09:15–15:30 IST) on the stored exchange calendar; for crypto it is the daily UTC bar (00:00–23:59 UTC) unless the user selects an intraday timeframe that is actually stored. A fill can happen no earlier than the **next bar after the order is accepted**. A stock order accepted after the close waits for the next trading session (holidays skipped by calendar).
- **Optional live-quote mode (P1, only where a fresh data feed is available):** while the market is open and a stored quote is fresh, the order may fill from the latest quote instead of waiting for the bar. "Fresh" means age ≤ 60 seconds for the quote timestamp; otherwise the order waits for the next bar. Quotes are marked delayed or live in the UI, and the mode is stored with the fill. The default is bar-based mode; the App never pretends a delayed quote is live.
- **Fill timestamp and bar:** every fill stores `fill_bar_time`, the bar used, the fill reason (`MARKET`, `LIMIT`, `STOP`, `TAKE_PROFIT`, `GAP`, `MANUAL` for manual mark adjustments only), slippage in currency, and the full cost breakdown.

### 5.2 Fill rules (deterministic, shared with the backtester)
Let `o`, `h`, `l` be the bar open, high, low; `s` the slippage rate per side (default 0.05% stocks, 0.10% crypto, tier-adjusted; risk spec 14.1); and round prices to the tick size in the conservative direction (buys round up, sells round down).

| Order | Eligible when | Fill price | Notes |
|---|---|---|---|
| **MARKET buy** | Bar exists and traded (volume > 0) | `o × (1 + s)`, rounded up to tick | Buys pay slightly more |
| **MARKET sell** | Bar exists and traded | `o × (1 − s)`, rounded down to tick | Sells receive slightly less |
| **LIMIT buy** | `l ≤ limit` | If `o ≤ limit`: `min(limit, o × (1 + s))`; else `limit` | Never fills above the limit; gapping below the limit gives a better price at the open plus slippage, capped at the limit |
| **LIMIT sell** | `h ≥ limit` | If `o ≥ limit`: `max(limit, o × (1 − s))`; else `limit` | Never fills below the limit |
| **STOP sell (stop-loss)** | `l ≤ trigger` (or `o ≤ trigger`) | If `o ≤ trigger`: `o × (1 − s)` (gap fill, reason `GAP`); else `trigger × (1 − s)` | Never better than the bar allows; a gap down fills below the trigger |
| **TAKE-PROFIT sell** | `h ≥ trigger` (or `o ≥ trigger`) | If `o ≥ trigger`: `o × (1 − s)` (favourable gap, reason `GAP`); else `trigger × (1 − s)` | Slippage is never negative; a gap-up gain versus the trigger is reported separately as gap benefit, not as negative slippage |
| **TRAILING STOP sell (P1)** | Same as STOP using the current working trigger on that bar | Same as STOP | Trigger updated only on closed bars per risk spec 4 |
| **BRACKET entry** | As LIMIT or MARKET buy | As LIMIT or MARKET buy | On fill, sibling stop and target orders activate for the filled quantity |

Additional rules:
1. **Stop before target:** if one bar is eligible for both the stop and the target of the same position, the **stop fills first** and the target is cancelled. The record stores `same_bar_stop_priority = true`.
2. **Partial fills:** fill quantity is capped at `10%` of the bar's traded volume (configurable; for crypto the pair's base volume from market data; if volume is missing, the cap is not applied and a note is stored). The remainder stays `PARTIALLY_FILLED` (pending) and follows validity. Volume cap is per order per bar.
3. **No-trade bars:** zero volume, missing bar, circuit/limit-lock bar, or exchange downtime (crypto) → no fill; the order stays pending; the check is logged as an event. A stop is still flagged conservatively (risk spec 6.2) and the alert explains that the market did not trade.
4. **Closed market (stocks):** no fill attempt outside session hours; the order waits.
5. **Already-triggered on acceptance:** if the user submits a stop with trigger ≥ current price, or a limit buy below the current price, the order is accepted as a normal pending order and fills at the next bar by the rules above (no retroactive fill). A warning is shown before acceptance.
6. **Crypto 24/7:** orders accepted at any time are evaluated on the next stored crypto bar; daily UTC bar opens at 00:00 UTC. If only daily bars are stored, a crypto market order placed at 10:00 UTC fills at the next 00:00 UTC bar open plus slippage — the ticket says so plainly ("Your order will fill using the next daily bar (00:00 UTC). Data is daily, not live.").
7. **Price fields and ticks:** limit and trigger prices are rounded toward the user's intent before saving: buy limits down to tick, sell limits up to tick, stop triggers down to tick, targets up to tick (documented on the ticket); the tick size is stored with the order.

### 5.3 Entry pricing from a recommendation
- "Practice this trade" prefills: instrument, side, quantity from the stored position size (editable), entry limit at the top of the entry zone (or MARKET when the label's trigger is already met and the user accepts the fill rule), stop, T1, T2, validity, and the automatic-plan checkbox. The ticket shows the recommendation id, its date, and whether it is still active; if the recommendation is older than its validity window, a prominent warning appears.
- **No chasing:** if the price at the fill bar is above the entry zone high by more than 0.5% (chase limit from the prediction spec), the linked order does not fill; the user gets an alert that the entry was missed and the idea is re-evaluated at the next scan. The order is cancelled with reason `CHASE_LIMIT`.
- A BUY MORE ticket prefills the remaining risk budget, the add tranche stop, and the add quantity from the current position state; it cannot exceed the add caps (risk spec 8.3).
- A PARTIAL SELL ticket prefills the prescribed fraction (default 50%) and shows the remaining units; SELL prefills all units. The ticket shows whether the working stop will move to breakeven after the partial.

### 5.4 Worked examples (hypothetical, stocks)
- **Market buy after close:** order accepted at 16:00 IST on 25 Feb 2022 for 16 shares. Next session 28 Feb 2022 opens at ₹498.00. Slippage 0.05% → ₹498.00 × 1.0005 = ₹498.25 (tick ₹0.05 → ₹498.25). Fill = ₹498.25; costs computed on ₹7,972.00 value; cash reduced by value + costs.
- **Limit buy ₹500:** accepted before session; next bar open ₹498.00, low ₹494.00, high ₹505.00. Since `o ≤ limit`: fill = min(500, 498.00 × 1.0005) = ₹498.25. If the open had been ₹502 and the low ₹496: fill = ₹500.00 (limit), no slippage above the limit.
- **Stop sell trigger ₹470:** next bar opens at ₹468 (gap): fill = 468 × 0.9995 = ₹467.77, reason `GAP`, not ₹470. If the bar opens at ₹474 and falls to ₹469: fill = 470 × 0.9995 = ₹469.77.
- **Target ₹545:** next bar opens at ₹548 (gap up): fill = 548 × 0.9995 = ₹547.73, reason `GAP`, gap benefit ₹2.73 per share over the trigger; if the bar opens at ₹540 and reaches ₹546: fill = 545 × 0.9995 = ₹544.73.

### 5.5 Acceptance criteria
- AC-FL-01: Each row of the fill table has a fixture bar and matches the formula to the tick; rounding directions verified (buys up, sells down).
- AC-FL-02: Stop and target touched in the same bar → stop fills, target cancelled, flag stored.
- AC-FL-03: Partial fill caps at 10% of bar volume; remainder stays pending; missing volume skips the cap with a note.
- AC-FL-04: Zero-volume or missing bar → no fill, order pending, event logged.
- AC-FL-05: Gap below stop fills at open − slippage with reason `GAP`; gap above target fills at open − slippage with reason `GAP` and benefit recorded separately.
- AC-FL-06: Crypto order at 03:00 IST is accepted and fill follows 24/7 UTC bar rules; the ticket shows the fill bar rule; a stock order at 03:00 IST queues for the next session open.
- AC-FL-07: A linked entry order with bar price above zone high by > 0.5% is cancelled as `CHASE_LIMIT` and no fill occurs.
- AC-FL-08: Backtest fill equals paper fill for the same bar, order, settings, and preset (shared execution test).
- AC-FL-09: Live-quote mode (fixture) fills only from a quote ≤ 60 seconds old; older quotes defer to the next bar; delayed quotes are labelled.

---

## 6. Stop-loss execution

### 6.1 How a stop exists on a position
- A position opened from a recommendation carries `working_stop` (initially the recommendation's stop), `target_1`, `target_2`, `initial_risk` (R in currency), and `linked_prediction_id`. A manually opened position can have a stop added when the user creates a STOP order or bracket.
- The active protection is one of: (a) an attached bracket stop order, (b) a standalone STOP order, or (c) a position `working_stop` with no separate order (plan level only). The position card always shows which one is active, so the user knows if a stop would sell automatically.
- **Modifying a stop:** allowed only to tighten (raise the stop for a long position). Lowering a stop is blocked in Beginner mode; Advanced mode allows it only with explicit confirmation and an audit entry, and the recommendation record is never changed. Expanding a stop for a linked recommendation is never automatic.

### 6.2 Automatic plan handling
- The ticket has a checkbox **"Follow the plan automatically"**. Default: checked for trades opened from a recommendation via "Practice this trade"; unchecked for manual trades. The setting is stored on the position and can be changed by the user with a confirmation (changes are audited). The global default can be changed in Settings. (Change note CN-PT-01 records this wording difference with `MASTER_REQUIREMENTS.md` 12.4, which said "default off".)
- **When checked:** on the bar where the stop level is hit (evaluation mode TOUCH by default, or CLOSE_ONLY if the user chose that setting), the App fills the exit at the next possible price per section 5.2 (stop price minus slippage, or gap-open minus slippage). A SELL record with reason `STOP_HIT` is linked to the position and the prediction ledger; the explanation says "The stop did its job" and explains the loss calmly. For a bracket order, the attached STOP order fills directly.
- **When unchecked:** on a stop-hit bar the App creates a CRITICAL alert with a one-click "Practice sell now" (fills per the same rules at the next available bar) and leaves the position open until the user acts. The position is marked `STOP_BREACHED` with the stop level, date, and the missed fill price; this is shown in reports and performance (missed-stop analysis). The App never hides that the user chose not to act automatically.
- **Invalidation level:** the position card shows the recommendation's invalidation level; when it is hit, the same alert logic applies with reason `INVALIDATION_HIT` (auto-plan checked → SELL; unchecked → CRITICAL alert).
- **SELL / PARTIAL SELL labels:** when a new recommendation says SELL or PARTIAL SELL for a held linked position, the App creates a pending exit ticket/alert per the label's urgency; with auto-plan checked, SELL and PARTIAL SELL execute automatically at the next fill bar (PARTIAL SELL uses the prescribed fraction). With auto-plan unchecked, alerts only. The user can always act earlier.
- **Gap-through stops:** the stop cannot fill at the stop price when the bar opens below it; the fill is at the gap open minus slippage and the explanation shows both the planned loss and the gap loss (risk spec 15.4). The App never describes the stop as a hard limit on loss.
- **Breakeven and trailing:** after T1, the working stop moves to breakeven when the recommendation plan specifies it, per risk spec 4. Breakeven uses the position's average cost from fills (buy price plus buy costs, per section 10.1), before exit costs, and the exact value is shown. The attached stop order is replaced at the new level. Trailing (if enabled by the user, default off) follows risk spec 4.2 exactly: starts after +1R or T1, closed-bar updates only, minimum step 0.25 ATR, never moves down, and each update is an event.
- **Stop evaluation on stale data:** if the latest bar is stale beyond the freshness limit, the stop is still evaluated on the last valid bar and flagged `STALE_DATA`; no fill is created from a stale mark except an automatic stop fill, which is held until the next fresh bar arrives (and the user is alerted). This prevents filling from bad data.

### 6.3 Stop state machine and record
`ACTIVE → TRIGGERED → FILLED | AWAITING_USER (missed if price kept moving)`. Each transition stores bar time, level, fill id (if any), and the evaluation mode. The working stop history, initial risk, realized and open R, and missed-stop data stay with the position and trade records.

### 6.4 Acceptance criteria
- AC-SE-01: With auto-plan checked, a stop-hit bar creates a SELL fill at stop − slippage (or gap open − slippage) with reason `STOP_HIT`/`GAP`, linked to the position and prediction.
- AC-SE-02: With auto-plan unchecked, a stop breach creates a CRITICAL alert and no fill; the position shows `STOP_BREACHED` with the missed fill price.
- AC-SE-03: A gap-down open below the stop fills at open − slippage and the explanation shows planned loss versus gap loss.
- AC-SE-04: T1 hit moves the working stop to the stored average cost (breakeven) on the position and replaces the attached stop order; the change is audited.
- AC-SE-05: Lowering a stop is blocked in Beginner mode; Advanced override is confirmed, audited, and never changes the recommendation record.
- AC-SE-06: A stale last bar does not produce an automatic stop fill; the alert explains the data delay.
- AC-SE-07: Duplicate evaluation of the same bar never creates a second fill (idempotent per order/bar and per position/bar).
- AC-SE-08: TOUCH and CLOSE_ONLY produce the documented different outcomes on a wick fixture; the mode is stored with the position.

---

## 7. Target execution and partial exits

### 7.1 Default plan actions
- **T1 reached (bar high ≥ T1):** sell the planned fraction (default 50% of units held, rounded down to the quantity step; if the remainder is below the minimum tradable size, sell all) at T1 − slippage or gap-up open − slippage; move the working stop to breakeven for the rest. With auto-plan checked this happens automatically. Otherwise the App raises a "T1 reached" alert with a one-click "Do the planned partial" and a "Keep all" choice (logged).
- **T2 reached:** sell the remaining units at T2 − slippage or gap-up open − slippage; if the user enabled trailing and chose to keep a runner, the remaining units stay open with the trailing stop and appear in reports as an open runner. Default recommendation is "sell remaining at T2".
- **Partial exit quantities:** any user-chosen fraction (25%/50%/75%/custom) is allowed on manual tickets; auto-plan uses the stored recommendation fraction. The quantities of any remaining attached stop/target orders are reduced to the open quantity.
- **Fills capped by bar volume:** partial-fill caps apply to target exits too; if T1's 50% cannot fill fully on that bar, the remainder stays as a pending TAKE-PROFIT order and fills on a later bar when eligible; the breakeven move still occurs because the level was touched.
- **Same-bar stop and target:** stop first (section 5.2).
- **Targets never move down** for a linked recommendation; a user may tighten a target higher in Advanced mode (audited) but the original recommendation record is unchanged.

### 7.2 Accounting after a partial exit
After a T1 partial: realized P&L is booked on sold units by average cost; remaining units keep the same average cost; open risk is recalculated (units remaining × (current price − working stop) when the new stop is below price, or as open profit at risk when the stop is above average cost); the linked trade record shows both partial exits and the final exit. R multiples for the position continue to use the original `initial_risk` per unit for the units held, and the trade record reports realized R and remaining open R separately.

### 7.3 Acceptance criteria
- AC-TG-01: T1 hit with auto-plan checked sells 50% (rounded to step), moves the working stop to breakeven, reduces attached order quantities, and books realized P&L on sold units only.
- AC-TG-02: T1 hit with auto-plan unchecked raises an alert; "Keep all" logs the choice and leaves the stop unchanged; "Do the planned partial" executes the same fill as auto-plan.
- AC-TG-03: Gap-up open above T2 fills the full remaining quantity at open − slippage with reason `GAP` and stores the gap benefit.
- AC-TG-04: Partial-fill cap leaves an unfilled remainder as a pending target order; a later eligible bar fills it.
- AC-TG-05: 50% of an odd quantity rounds down to the quantity step; if the remainder is below minimum size, the sell is for all units with the reason stored.
- AC-TG-06: R multiple for a closed trade links to `initial_risk` and matches hand calculation; realized and open R are reported separately after partial exits.
- AC-TG-07: Lowering a target is impossible; tightening higher in Advanced mode is audited and does not change the prediction record.

---

## 8. Brokerage and transaction costs

### 8.1 Presets and storage
- The App uses the shared cost model and editable presets from `RISK_MANAGEMENT_SPECIFICATION.md` section 13. Each fill stores the preset name and version and every component separately: brokerage, STT, exchange charge, SEBI charge, stamp duty, GST, DP charge (stocks, sell delivery day), exchange fee (crypto), other fees, slippage, total costs. Presets carry a "verify current rates" note because rates and broker plans change.
- Default stock preset (India equity delivery, discount broker style): brokerage ₹0 (or editable 0.05% capped ₹20 per side); STT 0.1% on both buy and sell; exchange transaction charge 0.00297%; SEBI 0.0001%; stamp duty 0.015% on buy only; GST 18% on (brokerage + exchange + SEBI); DP charge ₹13.5 + GST per scrip per sell day (optional, default on); slippage separate (section 9).
- Default crypto preset (CoinDCX spot style): exchange fee 0.10% per side (editable; real fee tiers vary by pair and volume); optional spread cost; slippage separate; 1% TDS on sell proceeds handled as a tax entry (section 8.4).

### 8.2 Calculation and rounding
- Each component is computed on the fill's executed value (quantity × fill price, excluding slippage because slippage is already inside the fill price). GST is computed on its taxable base only. Each component is rounded to the nearest paisa (half up) per fill; totals are the sum of rounded components. `total_costs = sum(all components except slippage)` and slippage is stored separately; `all_in_cost = total_costs + slippage`.
- **Buy side:** buy costs are added to the acquisition cost, so the position's average cost includes them (section 10.1). **Sell side:** sell costs reduce the proceeds and therefore realized P&L. This is shown on every preview: "Buy costs ₹9.50; sell costs ₹24.23 (including DP charge ₹15.93); total about ₹33.73."
- **DP charge** applies once per scrip per sell day, even if the same scrip is sold in several fills that day; the charge is attached to the first eligible sell fill of that scrip and day.

### 8.3 Worked example (hypothetical stock buy and sell)
Buy 16 shares at ₹500 (value ₹8,000): brokerage ₹0; STT ₹8.00; exchange ₹0.24; SEBI ₹0.01; stamp duty ₹1.20; GST 18% × (0 + 0.24 + 0.01) = ₹0.05; total buy costs = **₹9.50**. Average cost = (₹8,000 + ₹9.50) ÷ 16 = **₹500.59** per share.
Sell 16 shares at ₹545 (value ₹8,720): brokerage ₹0; STT ₹8.72; exchange ₹0.26; SEBI ₹0.01; stamp duty ₹0; GST ₹0.05; DP charge ₹13.50 + GST ₹2.43 = ₹15.93; total sell costs = **₹24.97**.
Round trip statutory costs ≈ **₹34.47** (about 0.43% of the buy value); with 0.05% slippage per side on roughly ₹8,000–₹8,700 values the all-in estimate is about ₹42. The fill stores each number; the preview before placement uses the same formulas.
Crypto example: sell 0.5 ETH/USDT at 2,000 USDT (value 1,000 USDT): fee 0.10% = 1.00 USDT; slippage 0.10% already in price (≈2.00 USDT); TDS 1% = 10.00 USDT shown as a tax entry, and deducted from cash if the TDS setting is on. Trading P&L uses fee and slippage only; TDS is a tax, not a trading cost.

### 8.4 Crypto TDS and tax entries
- 1% TDS is recorded in `paper_tax_entries` on every crypto sell (type `TDS`) with the linked fill. If the user's setting `deduct_tds_from_cash` is on (default on for realism), a separate `TAX_TDS` cash-ledger entry reduces cash; if off, TDS appears only in the tax summary. TDS never reduces reported trading P&L.
- STT paid on stock fills is recorded in the fill breakdown and can also be summarized in the tax summary (type `STT`) without double counting in P&L (it is already a cost).
- The tax estimate report (section 14.4) is informational only and states it is not tax advice.

### 8.5 Acceptance criteria
- AC-CS-01: The worked example matches computed buy costs ₹9.50 and sell costs ₹24.97 (±₹0.01), and average cost ₹500.59; the total is stored on the fills and shown in preview.
- AC-CS-02: GST applies only on brokerage + exchange + SEBI; stamp duty only on buys; STT on both sides; each component rounded per fill and the sum reconciles.
- AC-CS-03: DP charge appears once per scrip per sell day even with multiple sell fills; disabling it changes totals and the stored preset version.
- AC-CS-04: Crypto sell with TDS on reduces cash by fee + TDS with separate entries; TDS off shows TDS only in the tax summary; trading P&L is the same in both settings.
- AC-CS-05: Each fill stores preset name and version; changing a rate creates a new preset version and old fills keep theirs.
- AC-CS-06: Preview costs equal fill costs for the same quantity, price, and preset.
- AC-CS-07: Small-position warning appears when costs exceed 0.5% of position value (for example a ₹2,000 stock buy with DP on sell); the ticket explains fixed charges matter more on small trades.

---

## 9. Slippage

- Slippage is the difference between the expected price and the modeled fill price. It uses the shared model (`RISK_MANAGEMENT_SPECIFICATION.md` section 14): default per side **0.05% stocks, 0.10% crypto**, adjusted by liquidity tier (tier 2 = 2×, tier 3 = 3×, capped at 0.50% per side) from 20-day average traded value; editable and versioned.
- Slippage is applied inside the fill price (buys pay more, sells receive less) and is also stored as a currency amount and rate on the fill for transparency. It is never negative; the gap-up target case is reported as gap benefit, not negative slippage.
- The ticket preview shows expected price, worst-case fill estimate with slippage, and total slippage in currency. The trade history and performance report show total slippage separately from brokerage and taxes.
- The report states: "Slippage is an estimate. Real fills can be worse, especially in small or fast-moving markets."
- AC-SL-01: Buy fills at open × 1.0005 rounded up to tick in the default preset; sell fills at level × 0.9995 rounded down; stored slippage in currency matches (price − level) × quantity.
- AC-SL-02: Liquidity tiers from fixture averages apply multipliers with the 0.50% cap; tier and rate stored on the fill.
- AC-SL-03: Total slippage in reports equals the sum of fill slippage amounts.
- AC-SL-04: A gap-up target fill records positive slippage ≈ (open × rate) and gap benefit separately; slippage stored is never negative.

---

## 10. Virtual holdings, positions, and corporate actions

### 10.1 Position and holdings model
- Holdings are derived from fills: `quantity = sum(buy fill quantities) + corporate-action quantity adjustments − sum(sell fill quantities)`; the cached `paper_positions` row is rebuildable and checked against fills.
- **Average cost method:** average cost per unit = total acquisition cost (buy value + buy costs) ÷ units held. Additions (BUY MORE) create a new weighted average: `(old_units × old_avg + add_units × add_price + add_costs) ÷ (old_units + add_units)`. Sells do not change average cost; they book realized P&L (section 12).
- **Position fields shown:** instrument, quantity, average cost, current price and timestamp, market value, unrealized P&L in currency and %, R multiple for recommendation-linked positions (based on initial risk), working stop and distance to stop, targets and distance, linked recommendation id and its label/date, opened date, age, open risk at stop, and plan-automation status.
- Holdings can be viewed per account and per instrument. The same instrument held in two accounts is shown separately; accounts are never merged. A single account can hold an instrument in one position only (no duplicate lots per account); separate lots are tracked inside the trade history by fill.
- **Sell limits:** a sell quantity cannot exceed holdings minus units already reserved by other pending sell orders. Short selling is impossible.

### 10.2 Corporate actions (stocks)
- **Split / bonus:** on the ex-date, before that session's order matching, quantity = quantity × ratio (for example 1:2 split → quantity doubles) and average cost = average cost ÷ ratio; a `CORPORATE_ACTION` ledger note and position event are stored. Working stop and targets are adjusted by the same ratio (prices ÷ ratio) and attached stop/target orders are replaced (old cancelled, new created with `CORPORATE_ACTION` reason). This keeps the plan consistent. (This refines the backtest rule in `HISTORICAL_BACKTESTING_SPECIFICATION.md` 6.3 for pending *entry* orders; entry orders crossing an ex-date are cancelled with a reason there, and the same applies here for pending entries.)
- **Dividend:** when the corporate action file includes the amount and ex-date, cash is credited with a `DIVIDEND` ledger entry on the ex-date (gross amount; taxes on dividends are not modeled in v1 and a note says so). If the action file lacks dividend data, no credit is made and a notice says dividend data is missing.
- **Delisting:** no new buys. Open position is flagged `DELISTED`; the exit ticket fills at the last available price with a warning that real recovery may be lower and that the user may need to write the position off (a `REVERSAL`-style adjustment with reason, audited).
- **Suspension / circuit:** no new buys; sells wait for a tradable bar with an alert; valuation uses the last valid price marked stale.
- **Demerger, merger, buyback, rights:** not modeled automatically in v1; the App shows a notice that the user should review the position manually and logs an alert. Crypto has no corporate actions; token swaps/forks are not modeled and trigger a notice.

### 10.3 Acceptance criteria
- AC-PH-01: Buy 16 at ₹500 with ₹9.50 buy costs → average cost ₹500.59; a second buy of 8 at ₹540 with costs updates the weighted average per the formula.
- AC-PH-02: Holdings rebuilt from fills equal the cached position row at every fixture checkpoint.
- AC-PH-03: A 1:2 split with 10 shares gives 20 shares, average cost halves, working stop/targets and attached orders adjust, and a ledger/position event records it.
- AC-PH-04: A dividend fixture credits cash with a `DIVIDEND` entry; missing dividend data creates a notice and no credit.
- AC-PH-05: A sell larger than unreserved holdings is rejected; no path produces negative quantity (service and database checks).
- AC-PH-06: Delisted/suspended instruments block new buys; delisted exit uses last available price with the warning; suspension sell waits with an alert.
- AC-PH-07: A split on an instrument with a pending entry order cancels the entry with reason `CORPORATE_ACTION`.

---

## 11. Portfolio valuation

### 11.1 Marking rules
- **Price used:** last valid stored close for stocks (session close) or crypto bar close; timestamp stored with every mark. If the latest bar is stale beyond the freshness limit, the mark is shown as stale with its timestamp and the App does not pretend it is current.
- **Position market value** = quantity × mark price. **Account equity** = cash balance + sum of position market values. **Invested value** = sum of position market values. **Open risk** = sum over positions of units × max(0, mark − working stop) + estimated exit costs, with the risk spec rule that stale marks never silently lower open risk (working stop used as margin of safety).
- **Total return of an account** = (equity + total withdrawals − total deposits − starting cash) ÷ (starting cash + total deposits) × 100; shown with the deposit/withdrawal note so the user understands added cash is not profit.
- Intraday screens show a live mark "last updated HH:MM IST" using the freshest stored price; this display value is labelled and is not saved as a valuation unless a snapshot is taken.

### 11.2 Daily snapshots
- A background job after each stock market close (and daily at 00:05 UTC for crypto, plus on app open when due) writes `portfolio_valuations` rows per scope: `PAPER_INR`, `PAPER_USDT`; `PAPER_TOTAL` only when an FX rate is configured (estimate, labelled). `PROTECTED_SAVINGS` and `NET_WORTH` are never touched by paper trading and never used in paper returns.
- Snapshot fields: snapshot_date, revision (1 for the job; a correction inserts revision 2 with reason, never updates), currency, cash_value, investments_value, total_value, invested_cost, unrealized_pl, realized_pl (cumulative), open_risk_value, source, notes. `portfolio_position_snapshots` store each holding's quantity, mark price, value, weight, and unrealized P&L for that valuation.
- **Idempotent:** the job checks for an existing revision for (scope, date, currency); rerunning on the same date returns the existing snapshot and creates no duplicate. A backfill after missed days creates `BACKFILL` rows marked as reconstructed from stored bars and says so.
- **Benchmarks at valuation:** the same snapshot stores or references the benchmark close (NIFTY 50 / BTC/USDT) used for later comparison, so performance reports align dates exactly.
- **Valuation history** supports the equity curve, drawdown series, and daily return series used in reports. Missing days are gaps in the curve, flagged, never smoothed.

### 11.3 Acceptance criteria
- AC-PV-01: Equity = cash + market values at every fixture session; the daily snapshot fields match hand calculation.
- AC-PV-02: Rerunning the EOD job on the same date creates no duplicate; a correction creates revision 2 with reason and revision 1 stays.
- AC-PV-03: Deposit of ₹10,000 with no trades leaves total return 0% and the deposit is shown separately; equity increases by ₹10,000.
- AC-PV-04: Stale mark is flagged in valuation display and position snapshots; open risk does not drop silently.
- AC-PV-05: PROTECTED_SAVINGS and NET_WORTH scopes are untouched by paper accounts and cannot be read by paper valuation code.
- AC-PV-06: A missing valuation day appears as a gap flagged `MISSING_VALUATION`; the curve is not interpolated silently.
- AC-PV-07: FX-configured `PAPER_TOTAL` is labelled as an estimate with the rate and date; without FX it is not created.

---

## 12. Realised and unrealised profit and loss

### 12.1 Formulas (per account and currency)
- **Unrealised P&L** (per open position) = `(mark price − average cost) × quantity`. **Unrealised %** = `unrealised P&L ÷ (average cost × quantity) × 100`. It does not include future sell costs; a separate "if sold now" line shows `unrealised P&L − estimated exit costs` and is labelled as an estimate.
- **Realised P&L on a sell** = `(fill price − average cost at that moment) × sold units − sell costs (brokerage, STT, exchange, SEBI, stamp, GST, DP, crypto fee)`. Slippage is already inside the fill price and is therefore included without a separate subtraction. Partial exits book realized P&L on the sold units only.
- **Cumulative realised P&L** for an account = sum of all realized P&L entries (rebuildable from sells and cost records). **Total P&L** = cumulative realized P&L + unrealised P&L + dividends received (dividends are a separate line and never counted twice). Costs are not subtracted again in total P&L because they are already inside average cost (buys) and realized P&L (sells).
- **R multiple** for a recommendation-linked trade: `initial_risk = units × (entry average cost − initial stop)`, stored at opening and never changed later; `R = net P&L of the closed units ÷ initial_risk`. After a partial exit, realized R and the remaining open R are shown separately. The method is stored with the position so the number can always be re-derived.
- **Account return** uses the valuation formula in 11.1 (deposits and withdrawals excluded from profit). **Benchmark comparison** uses the same deposit adjustment or starts from the first deposit date, stated on the chart.
- All currency math uses decimal arithmetic (no floating-point money), rounded to paise/cents only at display and ledger-entry boundaries; ledger entries store exact amounts.

### 12.2 Ledger invariants (checked after every fill and by a nightly self-check)
1. Cash balance = sum of `paper_cash_ledger` amounts for the account.
2. For each buy fill: cash delta = −(fill value + total costs) ± TDS (TDS only on sells); for each sell: cash delta = +(fill value − total costs) − TDS entry (if enabled). Fill value = quantity × price.
3. Position quantity = sum of buy units + corporate-action units − sum of sell units.
4. Equity = cash + sum(quantity × mark).
5. Realized P&L rebuilt from fills equals the stored cumulative realized P&L.
6. Average cost rebuilt from buys and corporate actions equals the stored position row.
A mismatch raises an integrity alert, marks the account `CHECK_FAILED`, and stops order acceptance until rebuilt from the ledger (the rebuild is a recorded maintenance action). No data is deleted.

### 12.3 Acceptance criteria
- AC-PL-01: Buy 16 at ₹500 with ₹9.50 costs (avg cost ₹500.59); mark ₹520 → unrealised = (520 − 500.59) × 16 = ₹310.56; check matches hand calculation.
- AC-PL-02: Sell 8 at ₹540 with sell costs ₹16.00 → realized = (540 − 500.59) × 8 − 16.00 = ₹299.28; remaining 8 keep average cost ₹500.59; cumulative realized matches.
- AC-PL-03: Total P&L = realized + unrealised + dividends; costs are not double-counted; a fixture with dividends and partial exits reconciles to the ledger.
- AC-PL-04: R multiple uses the stored initial risk and matches P&L ÷ initial_risk; realized and open R are shown separately after partial exits.
- AC-PL-05: Ledger invariants pass on fixtures; a deliberately corrupted cache is detected, the account is flagged, rebuilding restores correct values without deleting data.
- AC-PL-06: Deposit/withdrawal does not create realized or unrealized P&L and the return formula excludes them.
- AC-PL-07: Decimal arithmetic avoids floating-point drift in a 10,000-fill fixture.

---

## 13. Trade history

### 13.1 How trades are built
- A **round-trip trade** is one continuous holding cycle of an instrument in one account: from the fill that opens a position (quantity 0 → > 0) to the fill that makes quantity return to 0 (full exit). Partial exits are stored as legs inside the same trade. A new entry after the quantity reached 0 starts a new trade. An open position appears in "Open trades" with its legs so far and a mark-to-market line.
- Trade history is **derived** from fills, corporate actions, and linked predictions (no separate editable table is required for v1). Optional P1: a cached `paper_trades` table (new migration) may speed up reports; it must always reconcile with the derived history, and the derived view remains the source of truth.

### 13.2 Trade record fields
| Field | Notes |
|---|---|
| Trade id, account, instrument, currency | Derived deterministic id |
| Status | OPEN or CLOSED |
| Entry date/time, average entry price, entry quantity | VWAP across entry fills including any BUY MORE legs |
| Exit date/time, average exit price, exit quantity | Last full exit for CLOSED; mark price and date for OPEN |
| Legs | Each fill: side, quantity, price, costs, slippage, date, reason (`ENTRY`, `ADD`, `PARTIAL_SELL_T1`, `TAKE_PROFIT_T1`, `TAKE_PROFIT_T2`, `STOP`, `GAP_STOP`, `SIGNAL_SELL`, `SIGNAL_PARTIAL_SELL`, `DELISTED`, `MANUAL`) |
| Gross P&L, total costs, total slippage, net P&L | Net P&L after all costs; gross shown as secondary |
| Return % on the trade | Net P&L ÷ total invested cost of the trade |
| R multiple | Per 12.1; blank when no initial risk (manual trade without a stop) |
| MFE / MAE in R | From bar extremes between entry and exit, using initial R; "not available" when no R basis |
| Holding period | Sessions and calendar days |
| Exit reason (final) | `T1/FULL`, `T2`, `STOP`, `STOP_GAP`, `SIGNAL_SELL`, `DELISTED`, `MANUAL`, `OPEN` |
| Linked predictions and labels | Entry recommendation id; exit recommendation id(s); label timeline (HOLD/PARTIAL SELL/SELL etc. with dates) |
| Plan automation | Auto or manual at each exit; missed-stop flag and missed price if applicable |
| Journal link | Link to the entry journal note |

- **Filters:** account, currency, instrument, date range, status, win/loss, exit reason, linked label, confidence bucket, auto vs manual. Sorting and paging are stable.
- **Trade detail view:** leg table, the saved entry explanation (verbatim from the recommendation), the exit explanation, marks chart with fills, and the journal note.
- **Export:** CSV of trades and legs (all fields, including cost breakdown and reasons) and JSON; file names include account and date range.
- **No edits:** trade history cannot be edited or deleted. A wrong manual fill is corrected with an offsetting adjustment and audit note; both remain visible.

### 13.3 Acceptance criteria
- AC-TH-01: Entry 16, partial T1 exit 8, final exit 8 → one CLOSED trade with two exit legs; net P&L equals sum of legs and matches the cash ledger difference.
- AC-TH-02: Exit to zero then re-entry creates two separate trades in the same instrument.
- AC-TH-03: Open positions appear in Open trades with legs and mark-to-market; they are not shown as closed.
- AC-TH-04: Filters and exports return exactly the filtered set; CSV cost breakdown columns sum to total costs.
- AC-TH-05: Trade detail shows the stored recommendation explanation verbatim and the journal note.
- AC-TH-06: Optional cached `paper_trades` table reconciles to derived history in all fixtures.
- AC-TH-07: A manual correction creates an offsetting adjustment; original fills remain in history.

---

## 14. Performance reports

### 14.1 Scope and computation
Reports use the shared metrics module and definitions from `HISTORICAL_BACKTESTING_SPECIFICATION.md` section 11, applied to the practice account's equity snapshots, trades, fills, and linked prediction outcomes. Per-account reports and a combined practice view (only when an FX rate is configured; labelled estimate) are available. Reports are computed on demand and cached in `paper_performance_snapshots` with the ledger version; a daily snapshot is saved after the EOD valuation. Nothing is shown when there is nothing to compute: a new account shows "No practice trades yet — reports will appear after your first trade", never zeros presented as results.

### 14.2 Metric list (all with tooltips and plain sentences)
- **Headline:** account value, total return % (deposit-adjusted), net P&L, realized P&L, unrealised P&L, dividends; return versus benchmarks; max drawdown % and currency; number of closed trades; hit rate/win rate with confidence interval when sample ≥ 30.
- **Profitability:** win rate, average win, average loss, payoff ratio, profit factor, expectancy in R, largest win/loss, average holding period, number of trades, turnover, exposure %, time in cash, total costs and slippage (cost drag as % of starting capital and % of gross profit).
- **Drawdown:** max drawdown %, peak and trough dates, duration and recovery, current drawdown, drawdown curve, count of drawdowns ≥ 5%.
- **Risk-adjusted:** annualized volatility, Sharpe (needs ≥ 60 daily returns; risk-free default 0% and shown), Sortino (needs ≥ 5 downside observations), Calmar (needs ≥ 90 days and MDD > 0), information ratio vs primary benchmark (needs ≥ 60 sessions); "not enough data" with reason otherwise.
- **Distribution:** monthly returns table, R-multiple distribution, best and worst months, win/loss streaks (informational).
- **Benchmarks:** NIFTY 50 (stocks), BTC/USDT (crypto), cash 0%, and equal-weight "hold the same start list" where a stored universe exists; excess return and alignment on the same dates; benchmark cost treatment stated. Charts show equity vs benchmark and drawdown.
- **Breakdowns:** by label at entry (BUY, BUY MORE), by confidence bucket (Low < 55, Medium 55–70, High > 70), by recommendation source (recommendation-engine vs manual), by exit reason, by holding period bucket, by sector/asset, per account and per currency. Buckets with < 30 outcomes show the small-sample warning and confidence interval, never a bare percentage as a headline.
- **"Compare with the App":** a simulation that follows the App's actionable BUY and BUY MORE signals (for instruments not held) on the same account currency, with the stored position sizes, same costs, slippage, limits, and plan automation, from the account's start date. Shows the result as a separate curve versus the user's actual practice account and versus the benchmark, with the same sample warnings and a plain note that it is a simulation using past signals, not a promise that following signals would have been easy or repeatable. If the user's practice trades differ (different size, timing, exits), the report explains the main differences it can detect (size, skipped signals, manual exits).
- **Fixed lines:** "Practice results use simulated fills and prices from your stored data. Real results would differ." and "Past performance, including practice performance, does not guarantee future results."

### 14.3 Report formats
- Dashboard cards plus expandable charts (equity vs benchmark, drawdown, monthly heat table, R distribution).
- Export as local HTML report (same structure as backtest reports, no external assets) and CSV/JSON data (trades, legs, daily valuations, metrics). Saved in `cache/exports/` and downloadable.
- Sample-size warnings: fewer than 30 closed trades → "too few trades to judge skill; this could be luck"; fewer than 60 daily returns → Sharpe/Sortino hidden; period < 90 days → CAGR/Calmar labelled short-period or hidden.

### 14.4 Informational tax summary (not tax advice)
- **Stocks:** STT and other charges are already in costs; the summary restates STT paid and notes that short-term/long-term capital gains tax rules depend on the user's situation and are not calculated in v1 except as a labelled estimate if added later.
- **Crypto:** realized gains summary (sell proceeds − cost basis including fees), 30% flat tax estimate on net realized gains per current Indian rules (verify current rates; losses cannot be offset under current rules), and 1% TDS paid list from `paper_tax_entries`. Displayed with: "This is an estimate for learning only. It is not tax advice. Check current rules with a qualified professional."
- Tax lines never change trading P&L or performance metrics.

### 14.5 Acceptance criteria
- AC-RP-01: A new account with no trades shows the empty-state message and no fake percentages.
- AC-RP-02: Fixture account metrics (total return, realized/unrealized split, win rate, profit factor, expectancy, max drawdown, Sharpe with ≥ 60 returns) match hand calculations; deposit-adjusted return is correct after a deposit.
- AC-RP-03: Metrics with insufficient data show "not enough data" with the reason; low-sample warnings appear below 30 trades.
- AC-RP-04: Benchmark comparison uses aligned dates and stored benchmark values; excess return matches fixture.
- AC-RP-05: Breakdowns by label, confidence bucket, source, and exit reason tie to the trade list; bucket counts match.
- AC-RP-06: "Compare with the App" curve is reproducible from stored predictions, risk rules, and costs; differences note lists skipped signals and manual exits correctly in a fixture.
- AC-RP-07: HTML/CSV/JSON exports open locally, contain the fixed honesty lines, and match on-screen numbers.
- AC-RP-08: Tax summary shows crypto 30% estimate and TDS list and never alters trading P&L; the disclaimer is present.
- AC-RP-09: Snapshot cache keyed by ledger version; adding a fill marks reports stale and recomputes on next open.

---

## 15. Integration with recommendations and the prediction ledger

### 15.1 Linkage rules
- Every order created from a recommendation stores `linked_prediction_id` and `bracket_group`; positions store `linked_prediction_id`, `initial_risk`, `working_stop`, `target_1`, `target_2`. The recommendation itself is never modified by anything that happens in paper trading.
- "Practice this trade" is available on BUY (not held) and BUY MORE (held) cards. HOLD, WATCHLIST, IGNORE, NO TRADE, and system states never create entry tickets. WATCHLIST trigger hits create an alert only; if a later scan turns the idea into BUY, a normal BUY ticket appears.
- **Label actions for linked open positions (auto-plan on):** SELL → full exit at next fill bar; PARTIAL SELL → prescribed fraction exit and planned stop update; HOLD → nothing (stop/targets stay); BUY MORE → add per add rules if the user accepts the add ticket (adds are never fully automatic without user acceptance; default shows a pre-filled ticket with the allowed quantity). With auto-plan off, all of these are alerts/tickets only.
- **Supersession and expiry:** a new scan supersedes an old recommendation record, but an open paper position keeps its entry plan (working stop, targets, initial risk) and its linkage to the entry prediction. A position whose entry idea has expired or been superseded without an exit label stays open with its stop and targets; the position card says: "This idea is past its review window. Your stop and targets still apply. You can practice-sell any time." The App does not silently close it.
- **Unlinked (manual) trades:** allowed. They have no recommendation link, no pre-filled explanation, and no R multiple unless the user sets a stop and initial risk at entry; the ticket offers "Save as practice plan" (stop, target, risk preview) that behaves like a plan without a prediction.

### 15.2 Trigger evaluation
- The `TriggerEvaluator` runs after each stored bar refresh and on app open when due. For each active recommendation-linked position and each pending order it checks, idempotently per (position or order, bar): stop, invalidation, T1, T2, trailing updates, time-based expiry, and pending label actions. Each check stores an event with bar time and outcome; a second run on the same bar creates no new fill and no duplicate alert.
- Priority when several conditions hit in the same bar: stop → invalidation → SELL label → PARTIAL SELL → T1 partial → T2. Stop before target is applied inside the fill engine. The deciding condition is stored.
- Alerts (in-app, local): STOP_HIT, STOP_BREACHED (auto-plan off), INVALIDATION_HIT, T1_REACHED, T2_REACHED, PARTIAL_SELL_SUGGESTED, SELL_SUGGESTED, BUY_MORE_AVAILABLE, ORDER_EXPIRING, ORDER_FILLED, ORDER_REJECTED, MISSED_STOP, LIMIT_BREACH, DRAWDOWN_WARNING, DRAWDOWN_PAUSE, DATA_STALE, INTEGRITY_ALERT. Each alert states in plain words what happened, what the App did (if auto), and what the user can do.

### 15.3 Acceptance criteria
- AC-RL-01: "Practice this trade" prefills quantity, entry zone/limit, stop, T1, T2, validity, linked id, and the auto-plan checkbox; the preview equals the recommendation's stored numbers for the same inputs.
- AC-RL-02: BUY MORE ticket quantity never exceeds the allowed add size (50% cap, max 2 adds, remaining risk budget); if zero units are allowed, the card shows HOLD instead of a ticket.
- AC-RL-03: With auto-plan on, a SELL label and a PARTIAL SELL label execute at the next fill bar; with auto-plan off they create alerts and no fills.
- AC-RL-04: A superseded or expired entry recommendation leaves the open position intact with its stop/targets and the explanatory card; no automatic exit occurs.
- AC-RL-05: Trigger evaluator run twice on the same bar creates exactly one fill/event per condition and no duplicate alerts.
- AC-RL-06: Same-bar priority order (stop → invalidation → SELL → PARTIAL SELL → T1 → T2) is stored and tested with a multi-condition fixture.
- AC-RL-07: Manual trade without a stop has blank R multiple; saving a practice plan creates initial risk and R works afterwards.

---

## 16. Isolation, shared-engine guarantees, and failure handling

### 16.1 Strict isolation
- `MAIN` practice accounts, `REPLAY` accounts, and batch backtest runs are separate worlds: different account ids, separate cash ledgers, separate performance reports. Replay and backtest services cannot address a `MAIN` account (service-layer and database checks); the normal ticket cannot list a `REPLAY` account.
- **No real-money path:** there is no order adapter, no broker SDK, no API key field for trading, and no network call that places an order. Static tests scan the codebase for broker order endpoints and real-order labels; any match fails CI. A future real-broker feature would require a separate, explicit project change, not a setting in this App.
- Protected savings, emergency fund, real holdings, and net-worth screens are separate data scopes; paper trading never reads them for sizing, limits, or returns (risk spec 2.4).

### 16.2 Shared-engine guarantees (tested)
1. Cost functions: paper fill costs = backtest fill costs for the same order, bar, and preset.
2. Execution model: paper fills = backtest fills = replay fills for the same order, bar, settings (within rounding).
3. Outcome evaluator: a linked paper trade's exit and the prediction's outcome use the same first-touch logic and conservative same-bar rule.
4. Risk calculations: preview, fill, position card, and report all call the same risk functions; no UI-only formulas.

### 16.3 Failure handling
| Situation | Behaviour |
|---|---|
| Missing bar / data gap for an instrument | No fill; pending orders wait; alerts show data gap; evaluation uses next valid bar per rules |
| Stale data beyond freshness limit | New market orders blocked; stops held from automatic fill on stale marks; cards show stale timestamp |
| Missing or late corporate action | Position not adjusted until data arrives; alert "corporate action data missing — check quantity"; dividends not credited without data |
| Exchange downtime / crypto outage | No fills; orders remain pending per validity; event logged |
| App closed at bar close | Trigger evaluation and EOD valuation run on next app open, processing each missed bar in order with correct bar timestamps; fill prices use the bar rules, never the current price |
| App clock/timezone change | All times stored UTC; session calendar from stored exchange calendar; a clock jump triggers a self-check |
| Database write conflict | Single-writer transaction per fill and per trigger; idempotency keys and unique (order, bar) constraints prevent duplicates; retry is safe |
| Integrity check failure | Account flagged `CHECK_FAILED`; new orders blocked; rebuild from ledger is offered and logged; no rows deleted |

### 16.4 Acceptance criteria
- AC-IS-01: Replay/backtest code paths cannot address a MAIN account; MAIN ticket cannot list a REPLAY account (tests for both directions).
- AC-IS-02: Static scan finds no broker order endpoint, broker trading SDK import, or real-order button label; CI fails on a planted canary.
- AC-IS-03: Paper vs backtest fills, costs, and outcomes are identical for equivalence fixtures.
- AC-IS-04: Simulated app downtime across three sessions processes missed bars in chronological order with correct bar timestamps on reopen.
- AC-IS-05: Missing corporate action produces an alert and no false adjustment; late data applies on the correct ex-date with a logged correction note.
- AC-IS-06: A clock jump triggers the self-check and no incorrect session fill occurs.
- AC-IS-07: Rebuild from ledger restores positions, cash, and realized P&L exactly on a corrupted-cache fixture.

---

## 17. Beginner experience and messages

### 17.1 Screens and copy
- **Persistent badge:** "PRACTICE — no real money" on accounts, tickets, orders, positions, reports, and exports.
- **Order ticket:** instrument and market status with data timestamp; account and available cash; side and type in plain words ("Buy when price falls to ₹95" for limit, "Sell automatically if price falls to ₹470" for stop); quantity with step and estimated value; cost preview; what you could lose at the stop; R:R and break-even in plain words; gap warning; validity in plain words ("This order is valid for today's session only"); auto-plan checkbox with explanation; "Place practice order" button.
- **Preview step:** every number is explained in one sentence, for example: "You are practising a buy of 16 shares at about ₹498. This uses ₹7,972 of your ₹100,000 practice money. If the stop at ₹470 is reached, you would lose about ₹520 including costs. Costs for buying and selling would be about ₹42."
- **Plain terms:** average cost = "the average price you paid per share, including buying costs"; unrealised P&L = "profit or loss if you sold at today's price"; realised P&L = "profit or loss locked in after a sale"; drawdown = "the fall from the highest value to the lowest point after it"; slippage = "getting a slightly worse price than expected"; TDS = "tax taken out at sale".
- **Messages (examples, tested for wording):**
  - Insufficient cash: "This buy needs ₹8,098 including costs. You have ₹7,500 free practice cash. The largest buy that fits is 14 shares. Try 14 shares or add practice cash."
  - Sell too many: "You hold 16 shares, and 4 are already set to sell. You can sell up to 12."
  - Stop in a gap: "The price opened at ₹451, below your stop of ₹470. Your practice stop sold at ₹450.76, not ₹470. A gap can make a stop fill lower than planned."
  - After a stop-out: "Your practice stop did its job. It closed the trade near ₹470, so a larger loss did not grow. You lost about ₹520 including costs. Review your notes, then look for the next good setup."
  - T1 reached: "The price reached your first target of ₹545. The plan says sell half (8 shares) and move the stop to ₹500 to protect the rest."
- **Banned words:** the list in `PREDICTION_ENGINE_SPECIFICATION.md` 11.3 applies to all paper text; also forbidden: "real money", "real trade" outside the disclaimer "no real money", "guaranteed fill", "you will get", "safe", "can't lose".
- **Honest notes:** every report and ticket footer includes: "This is practice with virtual money. It does not promise real results. Real fills can be worse."

### 17.2 Acceptance criteria
- AC-UX-01: Every paper screen and export contains the practice badge; no real-order label exists anywhere (static test).
- AC-UX-02: Every ticket preview sentence contains the required plain explanations and numbers match the record.
- AC-UX-03: Examples of the listed messages render correctly for their fixtures; every rejection includes what failed and a suggestion.
- AC-UX-04: Banned-word scan passes for all paper templates and alerts.
- AC-UX-05: Stop-out wording is calm and contains no blame or hype.
- AC-UX-06: Every term in 17.1 has a glossary entry linked on first use.

---

## 18. APIs and background jobs (summary)

### 18.1 APIs
- **Accounts:** `GET/POST /api/paper/accounts`, `POST /api/paper/accounts/{id}/deposit|withdraw|reset|archive`, `GET /api/paper/accounts/{id}/ledger`.
- **Orders:** `POST /api/paper/orders/preview`, `POST /api/paper/orders` (idempotency key required), `GET /api/paper/orders?status=`, `POST /api/paper/orders/{id}/cancel`, `POST /api/paper/orders/{id}/modify`, `GET /api/paper/orders/{id}/prefills?prediction_id=`.
- **Positions and history:** `GET /api/paper/positions?account_id=`, `GET /api/paper/trades?account_id=&filters=`, `GET /api/paper/trades/{id}`, `GET /api/paper/fills?account_id=`, `POST/GET /api/paper/journal`, `POST /api/paper/positions/{id}/plan-automation` (audited change).
- **Valuation and performance:** `GET /api/paper/accounts/{id}/valuation`, `GET /api/paper/accounts/{id}/performance`, `GET /api/paper/accounts/{id}/report/export?format=html|csv|json`, `GET /api/paper/tax-summary`.
- **Alerts:** `GET /api/paper/alerts`, `POST /api/paper/alerts/{id}/read|dismiss`, and one-click actions map to the standard order endpoints with idempotency keys.
- Rules: every response includes the account currency, data timestamps, and practice flag; errors use the standard envelope with plain messages and machine codes (`INSUFFICIENT_CASH`, `INSUFFICIENT_HOLDINGS`, `LIMIT_BLOCKED`, `INSTRUMENT_NOT_TRADABLE`, `DATA_STALE`, `MARKET_CLOSED_QUEUED`, `VALIDATION_FAILED`, `IDEMPOTENT_REPLAY`). Mutating endpoints require an idempotency key and run in a single transaction; audit entries are written for overrides, resets, deposit/withdrawal, and plan-automation changes.

### 18.2 Background jobs (idempotent, resumable, single-writer per account)
1. **Order matcher and trigger evaluator:** after each stored bar refresh and on app open; processes bars in chronological order; fills, stop/target checks, expiry, alerts.
2. **Corporate action applier:** on ex-date before the session's matching; adjusts positions, orders, prices; dividend credits.
3. **EOD valuation job:** after stock close and once daily for crypto; writes `portfolio_valuations` revision 1 and position snapshots.
4. **Performance snapshot job:** after valuation; stores metrics JSON and benchmark JSON.
5. **Integrity self-check:** daily and after app open; verifies the invariants in 12.2 and rebuilds caches if needed.
6. **Alert expiry/cleanup:** marks stale informational alerts read, keeps history.
All jobs are safe to rerun; a job log shows processed bars, skipped items with reasons, and errors.

### 18.3 Acceptance criteria
- AC-API-01: Missing idempotency key on a mutating endpoint is rejected; replaying the same key returns the original result.
- AC-API-02: Preview endpoint is read-only and matches placement calculations.
- AC-API-03: Every job run twice on the same inputs produces no duplicates; job logs include skipped items with reasons.
- AC-API-04: One-click alert actions use the same endpoints, validations, and fills as manual tickets.
- AC-API-05: Error envelope contains a plain message, a machine code, and a suggested remedy when one exists.
- AC-API-06: Audit entries exist for overrides, resets, deposits/withdrawals, plan-automation changes, and manual adjustments.

---

## 19. Requirements, traceability, and change notes

### 19.1 Requirements (FR-PT)
- FR-PT-01 (P0) Implement paper accounts with INR/USDT separation, default capital, deposits/withdrawals with checks, reset-with-archive, and reserve floor.
- FR-PT-02 (P0) Support Groww-style Indian equity delivery instruments and CoinDCX spot pairs where stored data exists; block unsupported products with plain messages; show market status and data timestamps.
- FR-PT-03 (P0) Implement order types MARKET, LIMIT, STOP, TAKE_PROFIT, BRACKET (OCO), optional TRAILING STOP, validity DAY/GTC, cancel/modify via cancel-replace, idempotency, and complete status history.
- FR-PT-04 (P0) Implement the pre-trade check sequence, rejections with plain messages and suggestions, and cash reservation for pending buys.
- FR-PT-05 (P0) Implement the shared execution model: next-bar fills, gap fills, limit rules, stop-before-target same-bar rule, partial-fill volume cap, no-trade bars, closed-market queueing, crypto 24/7 rules, and optional live-quote mode (P1).
- FR-PT-06 (P0) Implement recommendation prefills (BUY, BUY MORE, PARTIAL SELL, SELL), chase limit, and plain-ticket previews.
- FR-PT-07 (P0) Implement stop execution with the plan-automation setting, alerts when off, missed-stop tracking, gap disclosure, breakeven/trailing, and never-widen rules with audited Advanced override.
- FR-PT-08 (P0) Implement T1/T2 execution, partial exit rounding, attached-order quantity reduction, runner option, and same-bar priority.
- FR-PT-09 (P0) Implement the shared cost model with per-fill breakdown, DP charge rule, GST base, TDS handling as separate tax entries, preset versioning, and reconciliation.
- FR-PT-10 (P0) Apply slippage from the shared model with tiers, storage on fills, and reporting separate from statutory costs.
- FR-PT-11 (P0) Maintain holdings and average cost from fills; implement splits/bonuses, dividends, delisting, suspension, and notices for unsupported actions.
- FR-PT-12 (P0) Implement valuation marks, stale marking, daily append-only valuations, idempotent EOD job, deposit-adjusted returns, and gap flags.
- FR-PT-13 (P0) Implement realized and unrealized P&L with decimal arithmetic, R multiples, ledger invariants, and self-check/rebuild.
- FR-PT-14 (P0) Derive trade history with legs, filters, detail view, and CSV/JSON export; no edits.
- FR-PT-15 (P0) Implement performance reports using the shared metrics module, benchmark comparisons, breakdowns, sample warnings, "Compare with the App", exports, and informational tax summary.
- FR-PT-16 (P0) Implement trigger evaluation, alert types, plan actions for new labels, supersession/expiry behaviour, and idempotency per bar.
- FR-PT-17 (P0) Guarantee isolation from backtest/replay accounts and the absence of any real-money path; static and runtime tests.
- FR-PT-18 (P0) Implement the beginner ticket, preview, messages, practice badges, banned-word scans, and fixed honesty lines.

### 19.2 Traceability
| Area | Section | Also |
|---|---|---|
| Rules, no real money | 1 | MASTER 12, TECH 17.2 |
| Accounts and virtual capital | 2 | MASTER 12.1; DATABASE 5.10 |
| Supported instruments | 3 | MASTER 4, 12.2; TECH 6 |
| Orders, checks, previews | 4 | MASTER 12.2; TECH 17.1 |
| Fills, entry and exit prices | 5 | MASTER 12.3; risk spec 14; backtest spec 5 |
| Stop execution | 6 | Risk spec 3, 4, 16 |
| Target execution | 7 | Risk spec 5; prediction spec 10 |
| Costs and brokerage | 8 | Risk spec 13 |
| Slippage | 9 | Risk spec 14 |
| Holdings and corporate actions | 10 | MASTER 12.4; TECH 17.1; DATABASE 5.10 |
| Valuation | 11 | MASTER 12.4; DATABASE 5.11 |
| P&L | 12 | MASTER 12.4 |
| Trade history | 13 | DATABASE 5.10 |
| Performance reports | 14 | Backtest spec 11; MASTER 12.4 |
| Recommendation integration | 15 | Prediction spec 12; risk spec 16 |
| Isolation and failures | 16 | TECH 17.2; backtest spec 13 |
| Beginner UX | 17 | MASTER 14; prediction spec 11 |
| APIs and jobs | 18 | TECH 17.1 |

### 19.3 Change notes
- **CN-PT-01 (plan automation default):** `MASTER_REQUIREMENTS.md` 12.4 says the optional auto-exit is "default off". This specification and `RISK_MANAGEMENT_SPECIFICATION.md` 16.1 use: checkbox **on** by default for positions opened from a recommendation via "Practice this trade", **off** for manual trades, and configurable in Settings. The checkbox is always visible on the ticket. Manual accounts and users who prefer alerts only are never auto-traded without the stored setting.
- **CN-PT-02 (ex-date pending entry orders):** pending entry orders spanning an ex-date are cancelled with a logged reason (same rule as `HISTORICAL_BACKTESTING_SPECIFICATION.md` 6.3) to avoid wrong price levels; open positions' stops and targets are adjusted by the corporate-action ratio and attached orders replaced.
- **CN-PT-03 (broker resemblance):** "Groww-style" and "CoinDCX" describe instrument sets and charge presets only. No account, credential, or order connection to either provider exists in v1; cost presets carry a "verify current rates" label.

**End of PAPER_TRADING_SPECIFICATION.md**

