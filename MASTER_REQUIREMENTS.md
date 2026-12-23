# MASTER REQUIREMENTS — Local AI Market Analysis and Investment Recommendation App

Version: 1.0 (requirements baseline)
Date: 2026-12-17
Status: Draft for approval
Audience: Product owner, designers, developers, testers
Sources: Project vision (user), study of `heysanjeevv/market-lab` (MIT) and `shiyu-coder/Kronos` (MIT)

---

## 0. How to read this document

- Requirements use IDs: `FR-xx` (functional), `NFR-xx` (non-functional), `AC-xxx-nn` (acceptance criteria), `BR-xx` (business rule).
- Priority: **P0** = needed for first usable release (MVP); **P1** = next; **P2** = later. Every item is required; priority only sets build order.
- "Must" means mandatory. "Should" means expected unless a written reason blocks it.
- All numeric defaults are editable in Settings unless marked *fixed*.
- The app is called **the App** below.
- The App is for learning. It never gives regulated investment advice. See section 18.

---

## 1. Product vision and goals

### 1.1 Vision
A free, local-first desktop application that helps a complete beginner understand two markets — Indian stocks (through Groww) and crypto (through CoinDCX) — and make better-informed, risk-controlled decisions. The App analyses each instrument with four methods: technical (price charts), fundamental (company numbers), sentiment (news mood), and machine learning (ML) forecasts, including the Kronos model. It turns the results into one plain recommendation with a full reason trail. It then checks itself: every prediction is stored, scored against what really happened, and models change only through a controlled retrain. All user data stays on the user's computer and can be exported as a portable backup. Phase 1 uses only free tools and free data sources.

### 1.2 Problems it solves
1. Beginners cannot read charts, ratios, or news flow, and do not know what a "good" price is.
2. They do not know how much to buy, where to get out, or how much they could lose.
3. Most tools show signals with no proof of accuracy and no record of past calls.
4. Most tools send data and keys to a cloud account the user does not control.
5. AI hype (for example Kronos) is presented without honest measurement.

### 1.3 Goals (measurable)
- G1: A beginner with no market knowledge finishes onboarding and understands one recommendation within 15 minutes. (Measured in usability tests.)
- G2: The App runs with zero paid services, zero cloud accounts, and zero telemetry.
- G3: Every recommendation shows its label, confidence, entry, stop, target, risk-to-reward (R:R), position size, and at least three plain-language reasons.
- G4: Every recommendation and forecast is stored and scored after its horizon, with a public-to-the-user scoreboard.
- G5: All core calculations (indicators, risk, scoring, backtest, ledger, paper trading) are covered by automated tests with reference values.
- G6: A full backup can be restored on another machine with the same data, watchlists, paper trades, and ledger.

### 1.4 Non-goals (v1)
- No real order placement, no broker account linking for trading, no auto-trading.
- No short selling, derivatives (futures and options), margin, or leverage.
- No intraday scalping, no high-frequency trading.
- No multi-user accounts, no cloud sync, no social or community features.
- No paid data requirement in Phase 1.
- No mobile app (desktop only; local web UI is acceptable).
- No promise of profit. No "sure shot" language, no urgency, no gamification.

### 1.5 Design principles
1. **Beginner first.** Plain words, explanations beside every number, progressive disclosure of advanced detail.
2. **Local and private.** Data, keys, models, and history stay on the user's computer. Network calls go only to approved data hosts.
3. **Free first.** Every Phase 1 feature works with free data. Paid sources (for example Groww Trading API) are optional adapters the user turns on.
4. **Honest and auditable.** Every score shows its inputs, weights, and data timestamps. No hidden logic.
5. **Evidence over opinion.** Models must beat a naive baseline (random walk and buy-and-hold) before they get weight. This includes Kronos.
6. **Safety over excitement.** When signals conflict or data is weak, the App says "wait" or "no action".
7. **Point-in-time honesty.** Backtests, replays, and predictions use only data available at that moment.
8. **Portable.** One database file plus a data folder, with a versioned backup archive.

---

## 2. Users and personas

- **U1 — The absolute beginner (primary).** Knows what a stock is, has never read a balance sheet. Uses Groww (stocks) and CoinDCX (crypto) separately. Wants to learn and avoid big losses.
- **U2 — The learning investor.** Some experience. Wants to compare strategies, run backtests, and check the App's accuracy.
- **U3 — The technical user (developer/tester).** Inspects logs, runs tests, adds data adapters, tunes weights.

All three use the same local single-user App. There is no login. The App has two UI modes: **Beginner mode (default, on)** and **Advanced mode**. Advanced mode reveals weights, raw model outputs, and logs. Beginner mode never hides risk information; it hides only complexity.

---

## 3. Scope summary

### 3.1 In scope for v1
- Markets: NSE and BSE equities and indices (Groww markets), CoinDCX spot crypto pairs.
- Instruments: stocks, stock indices, crypto spot pairs. Watchlists and a default beginner universe.
- Data: historical OHLCV candles (open, high, low, close, volume), live/delayed quotes where free, company fundamentals from exchange filings, news headlines, corporate actions, market calendars.
- Analysis: technical, fundamental, sentiment, ML (classical + optional Kronos), fusion into one recommendation.
- Recommendations: STRONG_BUY, BUY, WATCHLIST, HOLD, REDUCE, SELL, STRONG_SELL, AVOID, IGNORE, plus system statuses DATA_STALE, INSUFFICIENT_DATA, DATA_UNAVAILABLE.
- Risk: stop-loss, targets, R:R, position sizing, portfolio limits, risk profile.
- Backtesting and historical replay.
- Prediction ledger and evaluation scoreboard.
- Controlled retraining and model registry.
- Paper trading.
- Local storage, portable backups, local encryption of secrets, Settings.
- Onboarding, glossary, in-app help, full plain-language explanations.
- Compliance guardrails (disclaimers, no real orders, tax notes).

### 3.2 Out of scope for v1 (future candidates)
Mutual funds, IPOs, F&O, commodities, US markets, short selling, real broker orders, mobile apps, cloud sync, multi-language UI, real-time streaming for all users, paid news feeds, social sentiment (X/Reddit) unless a free compliant source is approved, auto-promotion of ML models without user consent in Beginner mode.

---

## 4. Markets, instruments, and universes

### 4.1 Supported markets
| Market | Venue | Segment | Currency | Trading hours (IST) | Trading days |
|---|---|---|---|---|---|
| Indian stocks | NSE (primary), BSE (secondary) | Equity cash (delivery) | INR | 09:15–15:30 | Mon–Fri, minus exchange holidays |
| Indian indices | NSE | Index (read-only, for context and benchmarks; Nifty 50, Bank Nifty, sector indices) | INR | 09:15–15:30 | Mon–Fri, minus holidays |
| Crypto | CoinDCX | Spot only | USDT and INR quote pairs | 24x7 | Every day |

- Stocks are delivery only (buy today, sell anytime later). No intraday product, no MTF, no F&O in v1.
- Crypto is spot only. No futures, no margin, no leveraged tokens, no stablecoin-as-base pairs.
- Groww is the user's stock broker, not a free data source. The App supports Groww markets by using free exchange data first and an optional Groww Trading API adapter (paid subscription, user's own keys) for live data and history when the user enables it. The App never places real orders (v1).

### 4.2 Instrument identity (canonical model)
Every tradable or reference item has one internal record (`instrument_id`) with:
market (IN_STOCK, IN_INDEX, CRYPTO), exchange (NSE, BSE, COINDCX), symbol, display name, ISIN (stocks), base/quote asset (crypto), CoinDCX pair code (for example `B-BTC_USDT`), currency, timezone, tick size, quantity step/min/max, listing or first-candle date, status (ACTIVE, SUSPENDED, DELISTED), aliases (old names, common names, crypto tickers), sector/industry (stocks), category (Large/Mid/Small cap, index, crypto), benchmark mapping, and data-source mappings.

- Symbol changes (for example a company rename) must keep history linked through the same instrument record.
- Delisted or suspended instruments stay in the database, marked inactive, and cannot receive new BUY-type labels.

### 4.3 Universes
- **Beginner stock universe (default):** Nifty 100 constituents plus Nifty 50 and Bank Nifty indices for context. Size limit and rules are configurable.
- **Beginner crypto universe (default):** top CoinDCX spot pairs by 30-day traded value, filtered to approved quote currencies (USDT, INR), minimum history and liquidity. Default cap: 20 pairs.
- **Full scan universe:** all instruments that pass data and liquidity gates (stocks roughly 1,000–2,000 NSE names; crypto all qualifying CoinDCX spot pairs). Scan of the full universe is opt-in due to time and rate limits.
- **User watchlist:** any supported instrument the user adds.
- **Paper portfolio holdings:** instruments with open or closed paper positions.
- **Scan scope selector:** Beginner universe (default), Watchlist, Paper holdings, or Full. The scope used is recorded on every recommendation.

### 4.4 Market calendar and clocks
- All timestamps stored in UTC. Display in IST for Indian markets (default), user toggle to UTC/local for crypto.
- The App has an exchange holiday calendar per year. It must be updatable when the exchange publishes the next year's list.
- Market status per instrument: PRE_OPEN, OPEN, CLOSED, HOLIDAY, SUSPENDED, and for crypto always OPEN.
- Decisions on stock candles use final (closed) bars. Live/delayed quotes never overwrite a closed candle.
- For stocks, a "trading day" means a day on the exchange calendar with a valid session. For crypto, a UTC day.

### 4.5 Requirements
- FR-4.1 (P0) The App must store and show the instrument list for all supported markets with search by symbol, name, and alias.
- FR-4.2 (P0) The App must ship with the default universes defined above and allow the user to change the Beginner universe size and crypto pair count.
- FR-4.3 (P0) The App must block BUY-type recommendations for SUSPENDED or DELISTED instruments and explain why.
- FR-4.4 (P1) The App should support BSE-only listed stocks when a free reliable data path exists; otherwise show them as unavailable with a reason.
- FR-4.5 (P0) The App must show market status and next open/close time for every instrument.

### 4.6 Acceptance criteria
- AC-4-01: Given a fresh install, when the user opens Markets, then Nifty 100 stocks, Nifty 50 and Bank Nifty indices, and at least 10 CoinDCX USDT pairs are listed with names and current status.
- AC-4-02: Given a search for "reliance", "RELIANCE", or "RIL", when the user types any of them, then the NSE instrument appears in the results.
- AC-4-03: Given an NSE stock on a Saturday, when the user opens its page, then status shows CLOSED with the next open date and time in IST.
- AC-4-04: Given a suspended stock, when a scan runs, then it gets no BUY or STRONG_BUY label and the reason states INSTRUMENT_SUSPENDED.
- AC-4-05: Given a crypto pair on any day or hour, when the user opens it, then status shows OPEN and times are shown in the selected timezone.
- AC-4-06: Given a stock symbol rename, when the App refreshes instruments, then the old and new symbols resolve to one instrument and price history is continuous.
- AC-4-07: Given a user changes the scan scope, when the scan finishes, then each new recommendation records the scope used.

---

## 5. Data sources, adapters, and data quality

### 5.1 Source map (Phase 1, all free)
| Data | Primary source | Fallback / optional | Access notes |
|---|---|---|---|
| Stock daily candles (EOD) | NSE bhavcopy files (daily, official) | Yahoo Finance via `yfinance` (`.NS`) | Bhavcopy is the official end-of-day record. Yahoo is unofficial, rate-limited, and adjusts prices for corporate actions. |
| Stock intraday candles (for replay/entry timing) | Yahoo Finance (`yfinance`) | None free | Very short history (about 30 days for 1m, 60 days for 5m). Must be labelled limited. |
| Stock live/delayed quotes | Yahoo Finance delayed quote | Groww Trading API (paid, optional) | Delayed quotes must carry a DELAYED badge. Groww live data needs the user's paid subscription and keys. |
| Stock indices | NSE bhavcopy / niftyindices public files | Yahoo (`^NSEI`, `^NSEBANK`) | For benchmark and market context. |
| Fundamentals | NSE and BSE XBRL results filings, company filings pages | User CSV import (P2) | Parse locally. Every figure keeps source URL, filing date, period, and basis (standalone/consolidated). |
| Corporate actions (split, bonus, dividend) | NSE/BSE corporate action files | Yahoo events | Needed for correct charts, backtests, and paper holdings. |
| Crypto candles, ticker, markets, depth | CoinDCX public API (`public.coindcx.com`, `api.coindcx.com`) | None | No key for public data. Max 1,000 candles per call; 100 requests per minute. Personal, non-commercial use per CoinDCX API terms. |
| Crypto instrument rules | CoinDCX market details endpoint | None | Min quantity, max quantity, min price, tick/step size per pair. |
| News headlines | Google News RSS queries per instrument and per market | GDELT (free) | Free, no key. Store headline, source, URL, published time, query used. |
| Market calendar | Exchange-published holiday lists | Internal calendar file | Versioned and shown in Settings. |
| Model weights (Kronos) | Hugging Face Hub (explicit user download) | Offline cache | One-time download with size and license shown. Works offline after download. |

### 5.2 Source rules
- All network calls go through a data adapter layer. No module calls the network directly.
- Each adapter declares: supported data types, rate limits, retry policy, terms note, and a health check.
- Polite use: cache responses, send clear User-Agent, use exponential backoff with jitter on HTTP 429/5xx, and obey published limits (CoinDCX 100 requests/minute; Groww published per-type limits; conservative spacing for NSE and Yahoo).
- Never scrape a page that requires login or bypass a paywall.
- NSE website terms restrict automated collection; prefer official bhavcopy and filing files, keep request rates low, and show the source and terms note in Settings.
- No redistribution: data stays in the user's local database. Backup exports include data for personal portability only.
- Secrets (Groww keys, CoinDCX keys) are optional, stored in the OS secure store (or encrypted local vault), never written to logs, never included in backups by default.

### 5.3 Data freshness (staleness) rules
| Data | Fresh when | Stale when | Effect of stale |
|---|---|---|---|
| Stock daily candles | Last completed session is present (or within 1 trading day during holidays) | Older than 1 trading day | All recommendations become DATA_STALE until refreshed; risk numbers hidden |
| Stock quote | Within 5 minutes during market hours (delayed allowed with badge) | Older than 15 minutes during market hours | Quote shows STALE; no "live" entry price used |
| Stock intraday candles | Last bar within 2 × timeframe during market hours | Older | Intraday/replay timing disabled; daily analysis unaffected |
| Crypto candles | Last closed bar within 2 × timeframe | Older | Recommendation becomes DATA_STALE for that pair |
| Fundamentals | Latest filed period is stored and age ≤ 180 days since filing | Older than 180 days since filing or missing | Fundamental component marked low-coverage; confidence reduced; never silently zero |
| News | Headlines fetched within 24 hours | Older than 24 hours | Sentiment marked unavailable for new decisions; prior stored sentiment kept with timestamp |

- The staleness limit is measured against the last completed market session for stocks, not wall-clock time only.
- Every displayed price, score, and recommendation carries its data timestamp and source.

### 5.4 Data quality and validation
On every ingest the App must check and record: duplicate timestamps (reject or merge), missing bars, zero or negative prices (reject), high < low (reject), volume below zero (reject), NaN/empty fields (reject row), extreme jump beyond a sanity threshold (flag, keep, warn), timezone correctness, out-of-order bars (sort), and split/bonus continuity (verify against corporate actions; flag unexplained gaps).

- Invalid rows are quarantined in a data-quality log and never enter calculations silently.
- Each instrument has a data-quality score (0–100) and a visible badge when below 80.
- Missing trading days are detected against the exchange calendar and filled as no-trade days, not false candles.
- Corporate actions are applied consistently: adjusted series for charts/indicators/backtests, raw series for order and price display.
- An instrument with fewer than 200 daily candles (stocks) or 200 candles at the chosen timeframe (crypto) is INSUFFICIENT_DATA for technical scoring.

### 5.5 Requirements
- FR-5.1 (P0) The App must implement adapters for NSE bhavcopy, Yahoo Finance, CoinDCX public API, and Google News RSS.
- FR-5.2 (P0) The App must implement an optional Groww data adapter (user's own keys and paid plan) and an optional GDELT adapter, both off by default.
- FR-5.3 (P0) The App must work fully offline for analysis of already-downloaded data, except new data fetch, first-time model download, and news fetch.
- FR-5.4 (P0) The App must show a data-health screen listing every source, last success time, last error, row counts, and staleness.
- FR-5.5 (P0) The App must expose a rate-limit budget per source and pause or queue requests when the budget is near.
- FR-5.6 (P0) The App must log every failed fetch with a plain-language message and a retry action.
- FR-5.7 (P1) The App should let the user export and import a data snapshot for sharing test fixtures (not for redistribution of licensed data).

### 5.6 Acceptance criteria
- AC-5-01: Given no internet, when the user opens an already-downloaded instrument, then charts, indicators, and stored recommendations display with an OFFLINE badge and no error screen.
- AC-5-02: Given a CoinDCX 429 response, when fetching candles, then the App waits with backoff, retries up to the configured limit, and surfaces a plain-language error if it still fails; it never loops rapidly.
- AC-5-03: Given a bhavcopy row with high < low, when ingested, then the row is quarantined, the data-quality log records it, and the instrument shows a warning.
- AC-5-04: Given a stock with 150 daily candles, when a scan runs, then its label is INSUFFICIENT_DATA with the reason "not enough price history".
- AC-5-05: Given stock data whose last session is two trading days old, when a scan runs, then no BUY-type label is issued and the record shows DATA_STALE.
- AC-5-06: Given fundamentals last filed 200 days ago, when analysing the stock, then the fundamental part shows low coverage, the confidence drops accordingly, and the reason is visible.
- AC-5-07: Given a CoinDCX candle call, when the App requests history, then no single call asks for more than 1,000 candles and request spacing keeps under 100 per minute.
- AC-5-08: Given the user enters Groww keys but has no paid subscription, when the data test runs, then the App explains that Groww live/historical data needs a paid plan and keeps free data active.
- AC-5-09: Given a source fails for 3 consecutive scans, when the user opens Data Health, then the source is marked DOWN with last error time and a retry button.
- AC-5-10: Given a backup export, when keys exist, then the backup contains no API keys by default and states this in the manifest.

---

## 6. Recommendation system

> **Superseded label wording (CN-01, resolved in `PREDICTION_ENGINE_SPECIFICATION.md` section 2.2):** the label set and decision table below use the original working names (STRONG_BUY, REDUCE, STRONG_SELL, AVOID). The v2 labels are authoritative: BUY (HIGH conviction replaces STRONG_BUY), BUY MORE, HOLD, PARTIAL SELL (replaces REDUCE), SELL (HIGH urgency replaces STRONG_SELL), WATCHLIST, IGNORE (replaces AVOID and suitability gates), NO TRADE, plus system states DATA_STALE, INSUFFICIENT_DATA, DATA_UNAVAILABLE. Thresholds and logic below remain valid; only the names and groupings change. See `PREDICTION_ENGINE_SPECIFICATION.md` sections 2.1, 2.2, and 10 for the current decision table.

### 6.1 Labels (complete set)
Every instrument in a scan gets exactly one primary state. System states come first; if none apply, an action label is chosen by the decision table in 6.5.

| Label | Type | Plain meaning for a beginner | Typical user action |
|---|---|---|---|
| STRONG_BUY | Action | "Several independent checks agree this looks good, at a good price, with a clear stop." | Consider a small position within risk limits (or add to an existing one). |
| BUY | Action | "The checks lean positive and the risk is acceptable." | Consider a new position or an add-on within risk limits. |
| WATCHLIST | Watch | "Promising or unclear, but not ready. Wait for the trigger." | Add to watchlist; review when the trigger price/condition is met. |
| HOLD | Neutral | "No strong reason to buy or sell. If you own it, keep it as is. If you do not own it, do nothing." | No trade. |
| REDUCE | Action (held only) | "Some signs turned weak or risk is high. Sell part of the position." | Sell a stated fraction (default 50%) and tighten the stop. |
| SELL | Action (held only) | "The view is negative or the stop was hit. Exit the position." | Sell the full paper position. |
| STRONG_SELL | Action (held only) | "Several checks agree the downside risk is high." | Exit the full position now in paper trading; no new buys. |
| AVOID | Watch (not held) | "The view is negative. Do not start a position." | No trade; keep on a do-not-buy list with reasons. |
| IGNORE | Suitability gate | "Not suitable for a beginner or not tradable by our rules, whatever the score." | Hide from default lists unless the user opens "Show ignored". |
| DATA_STALE | System | "The data is too old to decide." | Refresh data. |
| INSUFFICIENT_DATA | System | "There is not enough history or data to analyse this." | Wait or choose another instrument. |
| DATA_UNAVAILABLE | System | "The source failed. No decision is possible now." | Retry later. |

Additional sub-labels and flags (attached to the primary label, not separate labels):
- **Event wait:** status `EVENT_WAIT` for stocks within 3 trading days before a known results date; the primary label is capped at WATCHLIST and the reason says "results are due soon".
- **Low confidence:** when confidence is below the label threshold, directional labels downgrade to WATCHLIST (not held) or HOLD (held), reason `LOW_CONFIDENCE`.
- **Risk override:** a hard risk event (stop hit on a paper position, thesis invalidation, major red flag) may emit an EXIT signal that overrides confidence. It is labelled SELL (held) or AVOID (not held) with reason `RISK_OVERRIDE`.
- **Triggered:** a WATCHLIST item whose trigger condition is met becomes TRIGGERED and is re-evaluated at the next scan or on trigger check.
- **Expired / Invalidated:** a recommendation past its validity window or whose invalidation condition occurred is closed and logged.

### 6.2 Position context
Labels depend on whether the user holds the instrument in the **paper portfolio** (v1 has no real holdings) or, optionally, a user-marked "I own this in real life" flag. The context used is recorded on the recommendation.
- Held: STRONG_BUY, BUY (add), HOLD, REDUCE, SELL, STRONG_SELL, or system states.
- Not held: STRONG_BUY, BUY, WATCHLIST, HOLD (neutral, do nothing), AVOID, IGNORE, or system states.
- WATCHLIST is used only for not-held instruments. For held instruments in the same score zone, HOLD is used with an "add later if…" note.

### 6.3 Scoring model
Each analysis module produces a normalized score `s` in [-100, +100] (negative = bearish, positive = bullish), a confidence/coverage value in [0, 100], and a list of evidence items (name, value, direction, plain explanation, weight).

Default module weights (editable in Advanced settings; each change is logged and applies only to future recommendations):
| Module | Stocks | Crypto |
|---|---|---|
| Technical | 35% | 45% |
| Fundamental | 30% | 0% (not applicable) |
| Sentiment | 15% | 20% |
| ML forecast (classical + Kronos) | 20% | 25% |
| Market context (index/BTC trend, regime, breadth) | 0% | 10% |

Rules:
- If a module is unavailable (for example no fundamentals for crypto), its weight is redistributed proportionally to the available modules, and this is recorded.
- If all modules have low coverage, emit INSUFFICIENT_DATA.
- Raw composite `S_raw = sum(w_i * s_i) / sum(w_i)`.
- Conflict penalty: if two or more modules with weight ≥ 15% have opposite signs and magnitude ≥ 30, multiply the value by 0.75 toward zero (record both values).
- Market-context override (stocks): in a strong market downtrend (index below its 200-day average and falling) BUY-type labels need a higher bar (see 6.5); in crypto, a BTC bear regime reduces crypto confidence by 10 points.

### 6.4 Confidence model
Confidence `C` (0–100) is computed from five recorded parts:
`C = 0.25*coverage + 0.25*agreement + 0.15*strength + 0.20*track_record + 0.15*calibration`
- **coverage (0–100):** share of required data categories present and fresh (candles, fundamentals where applicable, news, model outputs).
- **agreement (0–100):** `100 * (1 - spread/200)` where spread is the weighted range of available module scores (0–200). All modules agreeing = 100.
- **strength (0–100):** `min(abs(S)/70, 1) * 100`.
- **track_record (0–100):** rolling hit rate of the same label + horizon + market + model version bucket; neutral 50 until at least 30 outcomes exist.
- **calibration (0–100):** `clip(100 * (1 - 2*Brier), 0, 100)` using the latest calibration of the ML model; neutral 50 until at least 30 outcomes.

Every component is stored and shown in "Show the work". Confidence never exceeds coverage by more than 10 points (a high score on poor data is not high confidence).

### 6.5 Decision table
Evaluated in this order after system-state checks and suitability gates.

**Step 1 — System states** (first match wins): source failed → DATA_UNAVAILABLE; not enough history/data → INSUFFICIENT_DATA; data older than freshness limit → DATA_STALE.

**Step 2 — Suitability gates** → IGNORE (first match wins, reason code recorded):
1. Instrument not in an allowed market/segment, or SUSPENDED/DELISTED.
2. No trade in the last 5 sessions (stocks).
3. 20-day average daily traded value below the floor (default: ₹5 crore for stocks; USDT 100,000 equivalent for crypto).
4. Listing/first-candle age below 180 days (stocks) or 90 days (crypto).
5. Stock price below ₹10 (penny limit).
6. Crypto: base asset is a stablecoin; pair quote not in {USDT, INR}; leveraged token.
7. Data-quality score below 60.
8. Results event pending (EVENT_WAIT) is not a suitability gate; it caps new entries at WATCHLIST or NO TRADE while fresh exits stay allowed.

**Step 3 — Label selection.** Thresholds for stocks; crypto uses the same table with confidence thresholds +5 points because crypto is more volatile (shown in table as crypto C in brackets).
| Condition (S, C, primary R:R) | Not held | Held (paper or real-life flag) |
|---|---|---|
| S ≥ 70, C ≥ 65 (crypto 70), R:R ≥ 2.0, no major red flag, not EVENT_WAIT | STRONG_BUY | STRONG_BUY (add within limits) |
| 40 ≤ S < 70, C ≥ 55 (crypto 60), R:R ≥ 1.5, no major red flag, not EVENT_WAIT | BUY | BUY (add within limits) |
| -15 ≤ S < 15 | HOLD | HOLD |
| 15 ≤ S < 40, C ≥ 50 | WATCHLIST | HOLD (watch for add-on) |
| 40 ≤ S < 70 but C < 55, or R:R < 1.5, or major red flag, or EVENT_WAIT | WATCHLIST (reason recorded) | HOLD (reason recorded) |
| -40 < S ≤ -15, C ≥ 50 | AVOID | REDUCE (default sell 50%) |
| -40 < S ≤ -15, C < 50 | WATCHLIST (unclear, lean negative) | HOLD (low confidence) |
| S ≤ -40, C ≥ 55 (crypto 60) | AVOID | SELL |
| S ≤ -70, C ≥ 65 (crypto 70) | AVOID (strong) | STRONG_SELL |

**Major red flags** (default; cap label at WATCHLIST for not held and HOLD for held unless a risk override applies): promoter pledge > 25%; negative net worth; audit qualification or going-concern note in the latest filing; three consecutive years of negative operating cash flow; regulatory fraud/insolvency action flagged in news; for crypto, a documented exchange/asset hack or depeg event in the last 30 days affecting the asset.

**Risk override:** if the user holds a paper position and the stop is hit, or the invalidation condition is met, or a major red flag appears, the label becomes SELL (or AVOID if not held) regardless of confidence, with reason `RISK_OVERRIDE`.

### 6.6 Recommendation record (what every recommendation must contain)
- id, created_at UTC, instrument_id, market, scan_id, scan_scope, position_context (held/not held), label, sub_labels/flags.
- Composite S_raw, S_final, confidence C and its five components.
- Module scores (technical, fundamental, sentiment, ML, market context) with coverage and timestamp each.
- Horizon and validity window; entry zone (low–high); trigger condition; stop price and method used; target 1 and target 2; primary R:R; position size suggestion (units and currency); max loss in currency if stop hits.
- Evidence list (at least 3 items for actionable labels) with plain-language text; negative evidence included, never hidden.
- "What would change this view" list (invalidation conditions, at least one for actionable labels).
- Data timestamps and source names used; model versions used.
- No-trade rationale when label is HOLD, WATCHLIST, AVOID, IGNORE, or a system state.
- Beginner explanation text and advanced detail link.

### 6.7 Horizons and validity
- Stocks: **Swing** (range 5–15 trading days, default 10) and **Medium** (1–3 months, default 40 trading days). Long-term (6–12 months) view is shown as context only, with no entry trigger in v1.
- Crypto: **Short** (1–7 days, default 5), **Medium** (1–4 weeks, default 14 days), **Long** (1–3 months, default 45 days). These defaults are the single source for live scans, backtests, replay, and paper trading (settings key `horizons`).
- Each recommendation states its horizon. Position sizing and R:R use the primary stop and target for that horizon.
- Validity: keeps ACTIVE status until the horizon ends, the trigger window closes (WATCHLIST: 10 trading days stocks / 14 days crypto), invalidation occurs, or a new scan replaces it (the old one is closed as SUPERSEDED and still scored).
- A new scan may issue a new recommendation while an older one is active; only one is ACTIVE per instrument and horizon (the older is SUPERSEDED).

### 6.8 Recommendation lifecycle
`ACTIVE → TRIGGERED (watchlist only) → ACTIVE/EXPIRED`, `ACTIVE → INVALIDATED`, `ACTIVE → SUPERSEDED`, `ACTIVE → HORIZON_ENDED → SCORED`. Every state change is written to the ledger with a timestamp and reason. States are never deleted.

### 6.9 Requirements
- FR-6.1 (P0) The App must implement all labels, sub-labels, gates, and the decision table exactly as written, with thresholds configurable only in Advanced mode.
- FR-6.2 (P0) The App must generate a complete recommendation record (6.6) for every scanned instrument, including HOLD/IGNORE/system states.
- FR-6.3 (P0) The App must display the beginner one-line reason, the confidence as both a word (Low/Medium/High) and a number, and the evidence list for every recommendation.
- FR-6.4 (P0) The App must never show a BUY-type label without a stop, target, R:R, and position size (when account capital is set).
- FR-6.5 (P0) The App must explain every negative factor, not only supporting factors.
- FR-6.6 (P1) The App should send a local notification (in-app badge; OS notification optional) when a WATCHLIST trigger is hit during app use.
- FR-6.7 (P0) The App must prevent actionable labels during EVENT_WAIT except for exits.

### 6.10 Acceptance criteria
- AC-6-01: Given a stock with S=55, C=60, R:R=1.8, not held, no red flags, the label is BUY.
- AC-6-02: Given the same inputs but R:R=1.2, the label is WATCHLIST and the reason lists "reward is small compared with risk".
- AC-6-03: Given S=80 but C=50, the label is WATCHLIST, reason LOW_CONFIDENCE.
- AC-6-04: Given a held paper position with S=5 and C=70, the label is HOLD.
- AC-6-05: Given a held paper position whose stop price was crossed, the label is SELL with RISK_OVERRIDE even if the composite score is positive.
- AC-6-06: Given a stock with a 20-day average traded value of ₹3 crore, the label is IGNORE with reason LOW_LIQUIDITY.
- AC-6-07: Given a crypto stablecoin pair (for example a USDC/USDT pair), it is IGNORE with reason STABLECOIN_BASE.
- AC-6-08: Given three modules with scores +60, +50, -40, the agreement component falls, the conflict penalty is applied, and both S_raw and S_final are stored.
- AC-6-09: Given a stock with results due in 2 days and score 80, the label is at most WATCHLIST with EVENT_WAIT.
- AC-6-10: Given an instrument with no fundamentals (crypto), the fundamental weight is redistributed and the record shows the adjusted weights.
- AC-6-11: Given the user opens any BUY card, the card shows entry, stop, targets, R:R, size, max loss, at least three reasons, and at least one invalidation condition.
- AC-6-12: Given a scan is run twice with the same data, the same inputs produce the same scores, label, and confidence (deterministic seeds for stochastic parts recorded).

---

## 7. Analysis engines

Every engine returns: score [-100,100], coverage [0,100], confidence [0,100], evidence items, and metadata (inputs, timestamps, version). Engines are pure functions of stored data so tests can replay them. Engines never read future bars. Missing inputs reduce coverage; they never silently default to zero.

### 7.1 Technical analysis engine (FR-7.1, P0)
Timeframes: daily (primary for stocks), weekly (context), 60-minute and 5-minute (entry timing and replay, when data exists); crypto: 1h, 4h, 1d, 1w. Multi-timeframe rule: primary timeframe drives direction; lower timeframe only refines entry zone and trigger; higher timeframe can veto with a conflict penalty.

Required indicators and patterns (each needs a documented formula, a reference-value test, and a plain-language explanation shown on hover/expand):
1. **Trend:** SMA 20/50/200; EMA 9/20/50/200; price vs 200-day average; golden cross / death cross (50 vs 200); ADX(14) with +DI/-DI; higher-high/higher-low structure labels.
2. **Momentum:** RSI(14) with overbought (≥70) / oversold (≤30) zones and divergences; MACD(12,26,9) line, signal, histogram, crossovers, divergence; Stochastic(14,3,3); Rate of Change(12).
3. **Volatility and bands:** ATR(14) absolute and as % of price; Bollinger Bands(20, 2σ) with %B and bandwidth squeeze; historical volatility 20-day; realized range.
4. **Volume and flow:** volume moving average (20); volume z-score; OBV (On-Balance Volume); VWAP (intraday, and anchored to recent swing when available); money-flow proxy; for stocks, delivery percentage when bhavcopy provides it; unusual-volume flag.
5. **Support and resistance:** pivot highs/lows (configurable lookback); horizontal support/resistance clusters; 52-week high/low distance; round-number proximity; trendlines (optional P2).
6. **Candlestick patterns (last closed candle and recent 3):** bullish/bearish engulfing, hammer, inverted hammer, shooting star, doji, morning star, evening star, harami, marubozu, tweezer top/bottom. Each with direction and reliability note.
7. **Chart patterns (P1):** double top/bottom, head and shoulders, inverse head and shoulders, ascending/descending triangle, bull/bear flag, cup and handle. Each detected with a confidence and a measured target rule; never presented as certain.
8. **Smart-money structure (from market-lab approach, P1):** break of structure (BOS), change of character (CHoCH), order blocks, fair-value gaps, liquidity sweeps. Used as timing evidence, not as a standalone BUY signal.
9. **Fibonacci retracement levels** (swing high/low) as support/resistance context.
10. **Relative strength:** instrument return vs benchmark (Nifty 50 for stocks, BTC/USDT for crypto) over 1m, 3m, 6m.

Technical scoring rules:
- Sub-scores for trend, momentum, volatility setup, volume confirmation, structure/patterns, relative strength, each in [-100,100]; weighted average with default weights (trend 25, momentum 20, volume 15, structure 20, volatility setup 10, relative strength 10).
- Setup types: trend-following, pullback-in-uptrend, breakout, reversal (mean-reversion). Each needs its own evidence and stop logic.
- Indicator values are computed on adjusted prices (splits/bonuses) and reported on raw price where an order price is shown.
- No indicator is a signal alone. A single overbought RSI does not create a SELL.
- Divergence and pattern detection must state the bar range used and require closed candles only.

Acceptance criteria:
- AC-7.1-01: Given a fixture series, SMA, EMA, RSI(14), MACD, ATR(14), Bollinger, ADX, Stochastic, and OBV match reference values within a small tolerance (documented per indicator).
- AC-7.1-02: Given a rising series then flat, the trend score turns from positive to neutral with visible evidence.
- AC-7.1-03: Given an RSI ≥ 70 in a strong uptrend, the App does not label SELL; it explains "strong but stretched".
- AC-7.1-04: Given fewer than the required candles for an indicator, that indicator is marked unavailable and does not lower the score silently; coverage drops.
- AC-7.1-05: Given 60-minute data is missing, daily analysis still works and the entry zone notes "intraday timing unavailable".
- AC-7.1-06: Given any technical evidence item in the UI, the user can open a plain-language explanation and the numeric inputs behind it.
- AC-7.1-07: Given a split or bonus in the period, indicators use adjusted prices and the chart shows a corporate-action marker.
- AC-7.1-08: Given three timeframes, a lower-timeframe bearish signal never flips a primary-timeframe BUY to SELL; it can only tighten the entry or add a warning.

### 7.2 Fundamental analysis engine (stocks only) (FR-7.2, P0/P1)
Data source: exchange XBRL filings parsed locally (plus optional CSV import). Every metric stores value, unit, period, filing date, basis (consolidated preferred; standalone shown as fallback with a label), source URL, and currency.

Required metrics:
1. **Growth:** revenue (sales) YoY and QoQ, net profit YoY and QoQ, EPS growth, 3-year and 5-year revenue and profit CAGR where history exists.
2. **Profitability:** operating margin (OPM), net margin, ROE, ROCE, gross margin where disclosed, margin trend over 4 quarters.
3. **Valuation:** P/E (trailing) vs sector median and vs own 5-year history; P/B; EV/EBITDA; dividend yield; market cap; PEG only when growth is positive.
4. **Balance sheet strength:** debt-to-equity, interest coverage, current ratio, net worth, cash and equivalents, free cash flow, operating cash flow trend.
5. **Ownership (P1):** promoter holding, promoter pledge %, FII/DII holding trend over 4 quarters if filings provide it.
6. **Quality and red flags:** negative net worth, audit qualification, going-concern note, three years of negative operating cash flow, high pledge (>25%), frequent restatements if data allows, receivable/income mismatch if available (P2).
7. **Sector-aware rules:** banks, NBFCs, and insurers use sector-appropriate metrics (P/B, net interest margin if available, provision ratio) and must not be scored with debt-to-equity or EV/EBITDA rules meant for manufacturers. If sector-specific data is missing, mark fundamental coverage low.

Scoring rules:
- Sub-scores: growth (25%), profitability (25%), valuation (20%), balance-sheet strength (20%), ownership/quality (10%), each [-100,100], with sector-relative percentile ranking where a sector peer group of at least 5 companies exists, else absolute thresholds documented in the formula appendix.
- Valuation score is penalized when P/E is negative (loss-making) but not automatically zero; loss-making companies get a red flag and capped fundamental score.
- Coverage: 0 if no filing parsed; partial when some metrics missing; full when latest 4 quarters and 3 years available and fresh. Stocks with no parsed fundamentals get a visible "fundamentals not downloaded yet" state and a download action, not a silent neutral.
- Fundamental view has a "long-term" nature: it is a quality/valuation backdrop; it does not set the entry trigger. For short horizons its weight is reduced (50% of its normal weight is moved to technical) and the record notes this.

Acceptance criteria:
- AC-7.2-01: Given a parsed quarterly filing, revenue, profit, EPS, and margins display with period and filing date.
- AC-7.2-02: Given a bank, the App uses bank-appropriate metrics and never shows a debt-to-equity penalty meant for a manufacturer.
- AC-7.2-03: Given no parsed fundamentals for a stock, the fundamental engine reports coverage 0, the App shows INSUFFICIENT coverage for the fundamental module, and the download action is visible.
- AC-7.2-04: Given a company with promoter pledge 30%, the red flag appears and the label is capped at WATCHLIST/HOLD.
- AC-7.2-05: Given a loss-making company with negative EPS, the valuation sub-score is penalized and the reason explains why P/E is not meaningful.
- AC-7.2-06: Given fundamentals older than 180 days since filing, coverage drops and confidence drops, with the reason shown.
- AC-7.2-07: Given two companies in the same sector, the valuation sub-score compares each against the sector median and shows the peers used.
- AC-7.2-08: Given a filing restatement or corrected figure, the stored value keeps its period and filing date and the correction is recorded (no silent overwrite).
- AC-7.2-09: Given a crypto instrument, the fundamental engine is skipped and its weight is redistributed, shown in "Show the work".

### 7.3 Sentiment analysis engine (FR-7.3, P0)
Sources: Google News RSS queries per instrument (company name + aliases + symbol; crypto ticker + asset name) and per market (Nifty, Indian market, Bitcoin, crypto market); optional GDELT. No paid feeds in Phase 1. No social media in v1.

Pipeline:
1. **Fetch** headlines for the scan universe with rate limiting; store raw item: title, source, link, published time (UTC), query, instrument matches.
2. **Deduplicate** items with same/similar title (normalized similarity ≥ 0.85) across queries; track source count.
3. **Map to instruments** using name, symbol, aliases, and crypto ticker; avoid false matches (for example "Tata" alone must not match unrelated mentions); each match stores the matched rule.
4. **Score** each item with a local finance-tuned lexicon (positive/negative word lists, negation handling, intensity adverbs, uncertainty terms). Score in [-1, +1]. No external AI API is required. The lexicon version is stored.
5. **Classify events** where keywords indicate: results/earnings, dividend, bonus/split, management change, regulatory action, fraud/insolvency, upgrade/downgrade, order win, partnership, crypto hack/exploit, crypto regulation, exchange listing/delisting, token unlock. Event flags can trigger red flags (fraud, hack) but sentiment alone never triggers a red flag without the rule in 6.5.
6. **Aggregate** per instrument: recency-weighted average (half-life default 48 hours for stocks, 24 hours for crypto), buzz = article count vs 30-day average, source diversity, and count of positive/neutral/negative items.
7. **Score mapping:** sentiment score [-100,100]; coverage low when fewer than 3 relevant items in 14 days; no news → score 0 and coverage 0 (neutral, not bearish).

Rules and limits (must be shown to the user in plain words): headlines only, English-language sources in v1, keyword/lexicon-based scoring can misread sarcasm and complex sentences, news can already be priced in, and this module is a mood indicator, not a forecast. Every displayed sentiment score links to the headlines and individual scores that produced it. A headline older than the horizon window is not used for new decisions. No headline text is sent to any third party.

Acceptance criteria:
- AC-7.3-01: Given a fixture RSS file with 20 items, items deduplicate, map to the right instruments, and each shows its individual score and source.
- AC-7.3-02: Given "Reliance" in an unrelated article, the instrument matcher does not attach it to RELIANCE unless the alias rule matches.
- AC-7.3-03: Given no news for an instrument in 14 days, sentiment score is 0 with coverage 0 and the App says "no recent news found", not "negative".
- AC-7.3-04: Given recency half-life of 48 hours, a 4-day-old item has one quarter of the weight of a fresh item.
- AC-7.3-05: Given a "fraud investigation" headline mapped to a holding, the fraud event flag is stored and the major-red-flag rule is evaluated.
- AC-7.3-06: Given a score from the lexicon, the user can open "Show the work" and see each headline, its score, stock/crypto symbol, and published time.
- AC-7.3-07: Given fewer than 3 relevant items, coverage is low and the confidence component reflects it.
- AC-7.3-08: Given three news sources reporting the same headline, dedupe counts it once but source diversity is 3.
- AC-7.3-09: Given a crypto asset with a hack event in the last 30 days, the crypto red flag is evaluated with the event date shown.
- AC-7.3-10: Given network failure during news fetch, old stored headlines are used only if within their freshness window; otherwise sentiment is marked unavailable and does not block other engines.

### 7.4 Machine learning and forecasting engine (FR-7.4, P1 for classical, P2 for Kronos live use)
Two model families. Both produce forecasts with uncertainty and both are scored in the ledger. Kronos is one model among several, never the decision maker.

#### 7.4.1 Baselines (P0, always computed)
- Naive random walk: next price = last price.
- Drift baseline: last price plus average historical return.
- Buy-and-hold benchmark: Nifty 50 (stocks) or BTC/USDT (crypto).
Baselines are required for every evaluation. Any model claim of skill is measured against them.

#### 7.4.2 Classical ML models (P1)
- **Direction classifier:** logistic regression (default) and gradient-boosted trees (optional) predicting probability of UP / FLAT / DOWN over the horizon. Deadband labels come from the evaluation rules in section 9.
- **Return/price-range model:** gradient-boosted regression for expected return and quantiles (10th/50th/90th) over the horizon.
- **Features (point-in-time, no leakage):** lagged returns over 1/5/20 bars, volatility, ATR%, RSI, MACD histogram, distance from SMA20/50/200, volume z-score, Bollinger %B, relative strength vs benchmark, market regime flags (index above/below 200-day average, drawdown), sentiment score (lagged), fundamental score (lagged, stocks), calendar features (day of week, days to results where known), crypto market context (BTC trend). Every feature records the timestamp it was known at.
- **Training:** per market, per horizon, walk-forward on stored history; minimum 500 labeled samples for a horizon; class probabilities calibrated (isotonic or Platt) on a validation window.
- **Output mapping:** expected edge → score [-100,100]; calibrated probability → confidence contribution; uncertainty width reduces confidence. Deterministic seeds recorded.

#### 7.4.3 Kronos model (P1 inference, P2 tuning)
- **Integration:** an optional local model adapter using the MIT-licensed Kronos code and open weights from Hugging Face. Default model: `Kronos-mini` (4.1M parameters, context 2048) for fast scans; `Kronos-small` (24.7M, context 512) and `Kronos-base` (102M, context 512) selectable in Advanced. `Kronos-large` is not public and is not supported.
- **Download:** explicit user action. Show model size on disk, license (MIT), source link, and that it needs internet once. Fully offline afterwards. Uninstall action deletes weights and clears cache.
- **Input contract:** DataFrame-based OHLCV history with timestamps, maximum lookback equal to model context (default 400 for small/base, up to 2048 for mini); future timestamps computed by the App from the market calendar (no reliance on missing future rows). The App must build future timestamps itself and must pass them in the correct timezone/order, with an explicit test for the known upstream timestamp-handling issue.
- **Output:** predicted OHLCV paths for the horizon. From `sample_count` sampled paths (default 5, minimum 3 for probability use, up to 20 optional) the App derives: median forecast return, share of paths ending higher (up-probability), predicted interval (10th–90th percentile), and predicted path range. Single-path outputs are used only for the point estimate and never for probability.
- **Honest uncertainty calibration:** raw Kronos intervals are known to be too narrow in independent tests. The App must rescale intervals using a rolling calibration factor from the ledger's own past forecasts (or a conservative default from validation) before showing them; the UI labels them "spread of sampled paths (calibrated)", not "80% confidence".
- **Known limitations shown to the user:** independent tests find near coin-flip direction accuracy (about 50%) and point errors often worse than a random walk; daily forecasts tend to be pulled toward the recent average; upstream normalization/timestamp concerns exist. The App displays a short "About Kronos" note in the model panel. Kronos evidence is one item in the ML score and cannot alone enable STRONG_BUY.
- **Scoring:** Kronos gets its own forecast rows in the ledger and its own scoreboard, separate from classical ML. Its ML weight defaults to 30% of the ML module for crypto and 25% for stocks until it has 30 scored outcomes, then adjusts by measured skill (bounded 0–50%), and is set to 0 automatically if its rolling hit rate is not better than the random-walk baseline by a statistical margin (configured, default one-sided test p < 0.10 over ≥ 30 outcomes) — the user sees a banner explaining why it turned off.
- **Resource rules:** CPU inference is the default; GPU (CUDA/MPS) is optional and auto-detected with a toggle. Per-instrument inference time is shown. Batch mode for scans where supported. Disk check before download. Fine-tuning is not run during normal app use (see section 10).
- **Determinism:** for identical input, seed, temperature, top-p, and sample count, results are reproducible; records store these parameters.

#### 7.4.4 ML model management
- Model registry (section 10) stores version, type, market, horizon, features hash, training window, hyperparameters, seed, metrics vs baselines, calibration, status (candidate/champion/retired), and creation time.
- Every ML score shows its model version and a link to its latest scoreboard.
- If no trained model exists, the ML module uses the baselines and reports low skill/coverage; it never invents a score.

Acceptance criteria:
- AC-7.4-01: Given Kronos is not downloaded, the ML module still works with classical models or baselines, and the UI offers an optional download with size and license.
- AC-7.4-02: Given a Kronos run with sample_count=5, the record stores all five path statistics, seed, temperature, top-p, lookback, model name, and horizon.
- AC-7.4-03: Given future timestamps, the App generates them from the market calendar and a test confirms correct timezone, ordering, and gap handling (including weekends/holidays for stocks).
- AC-7.4-04: Given a model whose rolling hit rate is not better than random walk (p ≥ 0.10, ≥ 30 outcomes), its score weight is reduced or zeroed and the reason banner appears.
- AC-7.4-05: Given a feature built for time t, its source timestamps are all ≤ t (automated leakage test fails the build otherwise).
- AC-7.4-06: Given the same inputs and seed, two inference runs return identical outputs within floating tolerance.
- AC-7.4-07: Given an ML score in the UI, the user sees the model name/version, the horizon, the latest scoreboard link, and a plain note that forecasts are uncertain.
- AC-7.4-08: Given fewer than 500 training samples, no classical model is trained; the App explains it needs more history.
- AC-7.4-09: Given GPU is unavailable, Kronos runs on CPU with a time estimate shown before a full scan and no crash.
- AC-7.4-10: Given Kronos predicts a strong rise but technical and fundamental scores are negative and R:R is poor, the label is not BUY.

### 7.5 Fusion and explanation (FR-7.5, P0)
- Fusion follows section 6. It combines module scores, applies coverage/agreement/penalty rules, runs the decision table, and calls the risk engine (section 8) for stop/target/size.
- **Explanation builder:** for every recommendation, it generates plain-language text from structured evidence (short sentences, no jargon without an inline definition, reading level aimed at a beginner). Example structure: (1) one-line verdict; (2) "Why" with the top 3 supporting points; (3) "What is risky" with the top 2–3 negatives; (4) "What would change this view"; (5) "What to do next" with paper-trade or watchlist action.
- If modules conflict, the text says so plainly: "Some checks disagree, so the App suggests waiting."
- All numbers in the text are filled from the stored record so the text can never contradict the data.
- The explanation is stored with the recommendation for audit.

Acceptance criteria:
- AC-7.5-01: Given a BUY recommendation, the verdict line, at least 3 why points, at least 1 risk point, an invalidation condition, and a next step appear.
- AC-7.5-02: Given conflicting modules, the text explicitly mentions the disagreement and the label follows the conflict rules.
- AC-7.5-03: Given a change in thresholds, old explanations remain worded from their stored inputs (no retroactive rewrite).
- AC-7.5-04: Given any jargon term in an explanation (for example RSI, R:R, stop-loss), an inline tooltip or link to the glossary is present.

---

## 8. Risk management (FR-8, P0)

### 8.1 User risk profile
Set in onboarding and editable in Settings:
- Account capital for sizing (for paper: paper account value; optional real-life reference amount the user enters).
- Risk per trade %: default 0.5% for beginners, allowed range 0.1%–2.0% (hard cap 2.0% in Beginner mode).
- Experience level (new / some), horizon preference (swing / medium / long), maximum acceptable drawdown (used for warnings and portfolio limits), and whether crypto is allowed.
- Risk profile changes are logged and apply to new recommendations and sizing; existing records keep their original snapshots.

### 8.2 Stop-loss (calculation and methods)
For long positions only (v1 is long-only). Three candidate stops are computed for every actionable setup:
1. **Structure stop:** below the most recent meaningful swing low / support cluster, minus a buffer of 0.5 × ATR(14).
2. **ATR stop:** entry − (2.0 × ATR(14)) for stocks; entry − (2.5 × ATR(14)) for crypto (higher volatility).
3. **Maximum-percent cap:** entry × (1 − 8%) for stocks; entry × (1 − 10%) for crypto.

Selection rule:
- Minimum noise distance: stop distance must be at least 1.0 × ATR(14).
- Chosen stop = the wider (safer) of structure stop and ATR stop, but never wider than the maximum-percent cap.
- If the wider stop is wider than the cap, use the cap, but if even the minimum noise distance is wider than the cap, the setup is not actionable: label becomes WATCHLIST (not held) with reason `STOP_TOO_WIDE_FOR_SAFE_SIZE`.
- Entry price: use the latest valid price (EOD close for daily scans, or current quote if fresh and user is acting intraday) plus an entry zone (for example pullback zone for pullback setups, breakout trigger level for breakout setups). The record states which price was used.
- Stop is always shown in currency and as % below entry; distance in ATR multiples is shown in advanced view.

### 8.3 Targets, R:R, and trade management
- R (risk per unit) = entry − stop.
- **T1 (partial profit):** nearest resistance/structure ahead if it gives ≥ 1.5R, else entry + 1.5R. Default action at T1: sell 50% of the position, move stop to entry (breakeven).
- **T2 (primary target):** next resistance/structure beyond T1 if it gives ≥ 2.0R, else entry + 2.0R (default), with a maximum default of 3.0R unless a clear structure level justifies more; the reason for the chosen target is recorded.
- **Primary R:R** = (T2 − entry) / (entry − stop). Shown also as T1 R:R. Both must be displayed, with a plain explanation of what "reward vs risk" means.
- **Gates:** BUY/STRONG_BUY require primary R:R ≥ 1.5 (BUY) and ≥ 2.0 (STRONG_BUY). A R:R below 1.5 caps the label at WATCHLIST.
- **Trailing stop (optional, off by default):** after T1, trail at 2 × ATR(14) or below the latest higher low, whichever is wider; toggle per recommendation in paper trading.
- **Invalidation conditions:** at least one price/event condition stated per actionable recommendation (for example "close below stop", "break below support X on daily close", "results miss and price closes below Y"). They are checked on closed bars and can trigger the risk override.
- **Time stop:** if neither T1 nor stop is hit by the end of the horizon, the paper position review flag is raised (no automatic forced exit unless the user enables `auto exit at horizon end`, default off).

### 8.4 Position sizing
- Core formula: `units = floor( (capital × risk_per_trade%) / (entry − stop) )`, then adjust to allowed quantity step/lot. For crypto, floor to the pair's minimum quantity/step from CoinDCX market details and check minimum order value.
- `Max loss at stop = units × (entry − stop)` plus estimated round-trip costs; displayed in currency and as % of capital.
- `Position value = units × entry`; must not exceed the single-position cap. If the risk-based size exceeds the cap, the count is reduced to the cap and the record explains this.
- Size is shown as units, currency amount, % of capital, and max loss at stop. If no capital is set, show the formula and a prompt to set capital, not a fake number.
- For stocks, target lot default is 1 share. For crypto, respect minimum order value; if the risk-based size is below the minimum tradable amount, the App says the position is too small to take with the current capital and suggests watchlist only.

### 8.5 Portfolio risk limits (checked before any paper order and shown as warnings on recommendations)
- Maximum total risk if all stops hit: 6% of capital (sum of open position risk).
- Maximum open positions: 10.
- Maximum single stock position value: 20% of capital value.
- Maximum single crypto position value: 10% of capital value.
- Maximum total crypto exposure: 25% of capital value.
- Maximum single-sector exposure (stocks): 30% of capital value.
- Correlation rule (P1): warn when two open positions are in the same sector or the same crypto narrative and combined risk exceeds 4%.
- When a new paper order breaches a limit, the App must block it by default with a plain explanation of which limit and by how much, and offer a smaller suggested size. Override is possible only in Advanced mode after explicit confirmation (and is logged).
- Portfolio dashboard shows total open risk, largest position, sector and crypto exposure, and distance to each limit.

### 8.6 Requirements
- FR-8.1 (P0) The App must compute and display stop, T1, T2, R:R, units, position value, max loss, and risk % for every actionable recommendation.
- FR-8.2 (P0) The App must implement the three stop candidates and selection rules in 8.2 with tests for each branch, including the "stop too wide" case.
- FR-8.3 (P0) The App must enforce the portfolio risk limits in 8.5 in paper trading by default and show live limit usage.
- FR-8.4 (P0) The App must explain stop-loss, target, R:R, and position size in plain words on first use (tooltip + onboarding card) and in the glossary.
- FR-8.5 (P1) The App should support a per-recommendation trailing stop option in paper trading.
- FR-8.6 (P0) Risk numbers must use the recommendation's snapshot prices, not later prices; the UI shows the snapshot timestamp.
- FR-8.7 (P0) If data is stale or the instrument is in an excluded state, risk numbers are hidden and no actionable label is shown.

### 8.7 Acceptance criteria
- AC-8-01: Given capital ₹100,000, risk 0.5%, entry ₹500, stop ₹470, then units = floor(500/30) = 16, position value ₹8,000, max loss ₹480 plus costs, all displayed.
- AC-8-02: Given a structure stop 0.3 ATR away and an ATR stop 2.0 ATR away, the chosen stop uses the wider distance (ATR stop) and the record states the method.
- AC-8-03: Given an ATR stop 12% away for a stock (cap 8%), the chosen stop is the 8% cap; if the 1 ATR noise distance itself is > 8%, the label is WATCHLIST with STOP_TOO_WIDE_FOR_SAFE_SIZE.
- AC-8-04: Given entry ₹100 and stop ₹90, R = ₹10; target giving ₹15 is labeled 1.5R; T2 below 1.5R fails the BUY gate.
- AC-8-05: Given a computed position that is 30% of capital, the single-stock cap reduces it to 20% and the explanation says so.
- AC-8-06: Given crypto size below CoinDCX minimum quantity, the App shows "too small to trade with this capital" and suggests watchlist only.
- AC-8-07: Given an open risk of 5.8% and a new trade adding 0.5%, the paper order is blocked with a message naming the 6% total-risk limit and a suggested smaller size.
- AC-8-08: Given three positions in the same sector totaling 29% and a new one at 3%, the order is blocked by the 30% sector limit.
- AC-8-09: Given the user changes risk per trade from 0.5% to 1.0%, new recommendations use 1.0%, old records keep 0.5%, and the change is in the audit log.
- AC-8-10: Given no capital is set, the position size field shows the formula and a "Set capital" button instead of a number.
- AC-8-11: Given a stop is hit intraday (price crosses below stop), when the App evaluates closed bars, the position is flagged for exit and SELL is generated at the next evaluation.
- AC-8-12: Given any recommendation, a beginner can read a one-sentence explanation of what happens if the stop is hit ("You would lose about ₹X, which is Y% of your practice money").

---

## 9. Backtesting and historical replay

### 9.1 Backtesting engine (FR-9.1, P1)
The backtester replays history bar by bar and runs the same analysis, decision, and risk code used live, so results reflect real App behavior. No separate simplified strategy code.

Supported strategy types:
1. **Recommendation-engine backtest:** at each rebalance bar, run the decision table for the universe and act on BUY/STRONG_BUY (and exits on SELL/REDUCE/stop/target).
2. **Indicator rule strategies:** user-selectable rule sets built from the technical engine (for example moving-average cross, RSI pullback, breakout with ATR stop), with parameters shown.
3. **ML model strategies:** use a registered model's out-of-sample predictions; training must end before the test window (no leakage).
4. **Kronos strategies:** walk-forward forecasts only, with a clear warning that CPU time can be long; results scored separately.

Mandatory backtest rules:
- **Point-in-time data:** decisions at bar t use only data up to and including bar t's close.
- **Execution:** orders fill at the next bar's open (not at the signal bar's close), plus slippage and costs.
- **Costs (default presets, editable and shown):**
  - Stocks (delivery): brokerage default ₹0 (discount) or 0.05% capped ₹20 per side preset; STT 0.1% both sides; exchange transaction charge 0.00297% (NSE); SEBI charge 0.0001%; stamp duty 0.015% on buy; GST 18% on (brokerage + transaction + SEBI). Presets are labelled with a "verify current rates" note.
  - Crypto: exchange fee default 0.1% per side (editable; CoinDCX fee tiers vary), slippage default 0.05% stocks and 0.1% crypto per side, spread option. TDS 1% is tracked informationally in the tax summary, not charged to strategy cash in the main equity curve unless the user enables `include TDS`.
- **Corporate actions:** adjusted for splits/bonuses; dividends credited to cash if the corporate action file is present, else noted as a limitation.
- **Survivorship warning:** if the universe is built from today's listed instruments, the report must state that delisted stocks are missing and results may be optimistic. A delisted instrument present in the downloaded data must be handled (no new entries after delisting; open position closed at last available price with a warning).
- **Circuit limits / no-trade bars:** if no trade occurred (zero volume, missing bar, circuit), orders do not fill that day; they remain pending or expire per order validity.
- **Position sizing:** follows section 8 risk rules and portfolio limits.
- **Cash and margin:** long-only cash account; no leverage.
- **Shorting:** not in v1.
- **No parameter peeking:** optimization uses an in-sample window only; the out-of-sample window is evaluated once with frozen parameters.

Metrics (all must appear in the report): total return, CAGR, max drawdown %, max drawdown duration, number of trades, win rate, average win, average loss, profit factor, expectancy in R, Sharpe ratio, Sortino ratio, Calmar ratio, exposure %, turnover, largest win/loss, average holding period, benchmark return and excess return, equity curve, drawdown curve, monthly returns table, R-multiple distribution, and a trade list (entry/exit date, price, size, costs, P&L, reason).

Validation features:
- Split selector: in-sample / out-of-sample dates, walk-forward (rolling train/test with embargo gap of at least the horizon), and combinatorial purged cross-validation optional (P2).
- Warning when trade count < 30 (not statistically reliable) or when drawdown exceeds the user's stated tolerance.
- Overfitting guard: flag when out-of-sample return is less than half the in-sample return or negative.
- Reproducibility: saved run includes config, universe, date range, cost preset, data snapshot hash, code/model version. Rerun from saved run reproduces results.
- Exports: HTML report and CSV trade list, saved locally.
- Resource guard: estimate time and run in a background job with progress, pause/stop; resumable after app restart where feasible.

Acceptance criteria:
- AC-9.1-01: Given a signal at bar t close, the fill price equals bar t+1 open plus configured slippage; a test verifies no same-bar close fill.
- AC-9.1-02: Given zero-cost settings and a simple buy-and-hold rule, equity equals units × price plus cash within tolerance.
- AC-9.1-03: Given an R:R-gated strategy, no trade is entered when the rule would have R:R < 1.5.
- AC-9.1-04: Given costs turned on, round-trip stock costs match the hand-computed reference for a sample trade within ₹0.05.
- AC-9.1-05: Given a split in the data range, quantity and price adjust correctly and the trade list shows the split marker.
- AC-9.1-06: Given a zero-volume day after a signal, no fill occurs and the pending order follows its validity rule.
- AC-9.1-07: Given a run with 12 trades, the report shows the low-sample warning.
- AC-9.1-08: Given three different date ranges, results are deterministic and reproducible from the saved run.
- AC-9.1-09: Given an out-of-sample period, changing parameters after seeing it invalidates the run and the UI warns "out-of-sample reused".
- AC-9.1-10: Given a backtest report, every metric listed above appears, with definitions in tooltips; the benchmark comparison is visible.
- AC-9.1-11: Given a stop and target both touched within the same bar, the conservative rule applies (stop wins) and the report notes it.
- AC-9.1-12: Given a crypto strategy, 24/7 bars are used and USDT is the cash currency with separate INR reporting if requested.

### 9.2 Historical market replay (FR-9.2, P1)
Purpose: let a beginner watch a real past period unfold without seeing the future, to learn how recommendations and prices develop.
- Pick instrument, stored timeframe, and start date; choose end date or "step until now".
- Controls: play/pause, step one bar, speed 0.5×–16×, scrub slider that only moves through revealed bars, jump-to-date (resets reveal).
- As bars reveal, the display shows the candle forming (from the stored bar), indicators updating, the recommendation snapshot at the reveal bar (computed from data up to that bar only), and news items published up to that moment only. Future news and future candles are hidden server-side (not just visually), so the App cannot leak them.
- "Reveal next bar" shows what happened next; a summary compares the recommendation to the next bars.
- Optional training mode: user can place a paper trade inside replay in a separate replay practice account (does not affect the main paper account); results go to the replay summary, not the main ledger.
- Saved replay sessions remember instrument, start date, timeframe, and revealed position.
- Replay uses only stored candles; data gaps are shown as gaps with a message, never interpolated silently.
- Plain disclaimer in replay: "This is the past. It does not predict the future."

Acceptance criteria:
- AC-9.2-01: Given replay at bar t, no stored candle with time > t is sent to the UI, and no news item published after t is shown (API-level check).
- AC-9.2-02: Given play at 1× vs 8×, candles advance in correct order at the chosen rate within ±20%.
- AC-9.2-03: Given the scrub slider, it cannot move beyond the last revealed bar; trying to jump forward requires confirmation and re-computes the reveal state.
- AC-9.2-04: Given a recommendation snapshot at a past bar, it uses only data up to that bar and matches a stored backtest decision for the same bar.
- AC-9.2-05: Given a missing trading day in stored candles, replay shows a gap notice instead of a flat candle.
- AC-9.2-06: Given a replay practice trade, the main paper account balance is unchanged.
- AC-9.2-07: Given the session is closed and reopened, the replay resumes at the saved revealed bar.
- AC-9.2-08: Given replay end, a summary shows the label at start, price change, whether stop or T1 was touched, and the benchmark change over the same period.

---

## 10. Prediction ledger and outcome evaluation (FR-10, P0)

### 10.1 What gets recorded
Every recommendation and every model forecast is recorded at creation time, before the outcome is known.
- **Recommendation rows:** complete record from 6.6, plus snapshots: entry price, stop, T1, T2, R, position size suggestion, benchmark price at creation, market regime, model versions, thresholds/weights version, data timestamps, explanation text.
- **Forecast rows:** for each ML model run (classical and Kronos): instrument, horizon, predicted direction/probabilities, predicted return or price path statistics, interval bounds, sample count, seed, temperature, top-p, lookback, model version, baseline predictions (random walk, drift), created_at.
- **Immutable:** rows are append-only. Corrections happen only by inserting a superseding row that references the original and states the reason (for example a data correction). Nothing is deleted.
- Every scan records a scan_run row (scope, universe list, start/end time, data versions, counts by label, errors).

### 10.2 Outcome evaluation
- Evaluation job runs after each market close (stocks) and every hour plus daily for crypto, plus on app open when due. It is idempotent and resumable.
- For each recommendation/forecast whose horizon ended or whose validity closed, compute: outcome label (WIN / LOSS / NEUTRAL / VOID), return %, return in R, max favorable excursion (MFE) and max adverse excursion (MAE) in R, whether T1/T2/stop was touched and which came first (stop wins ties), benchmark return over the same window, and final status (HORIZON_ENDED / STOPPED / T1_HIT / T2_HIT / INVALIDATED / SUPERSEDED / EXPIRED / VOID_DATA).
- **Deadbands for direction:** default stock swing ±2%, stock medium ±5%, crypto 7-day ±3%, crypto 30-day ±8% (crypto Short ±1.5%). The band used is stored with the prediction so later setting changes never rewrite history. UP = return ≥ +band, DOWN = return ≤ −band, else FLAT.
- **Success rules by label** (evaluated over the validity window; if superseded early, evaluate to the closing date and mark SUPERSEDED):
  - BUY / STRONG_BUY: WIN if T2 or T1 hit before stop (record which), LOSS if stop hit first, else return at horizon end ≥ +band → WIN, ≤ −band → LOSS, otherwise NEUTRAL.
  - SELL / STRONG_SELL / AVOID: score on the downside using the mirror rule (a drop of at least the deadband or the downside target; for held SELL, success = avoided loss).
  - REDUCE: WIN if the price after the reduce call is lower than at the call by at least the deadband, or if T1/stop logic favored reducing; record return avoided.
  - HOLD: WIN if the return stays within ±band and no stop/invalidation occurs; LOSS if the stop or invalidation level is breached; else NEUTRAL.
  - WATCHLIST: not counted in directional hit rate until triggered. Track separately: trigger hit rate, and after trigger treat as BUY with the trigger entry. Expired without trigger = NEUTRAL (informational).
  - IGNORE: counterfactual record only (what would have happened). If an ignored instrument rises more than +15% within 20 sessions for stocks (or +25% crypto in 30 days), log an "ignored mover" for rule review. IGNORE is never counted as a correct call.
  - Risk override exits: WIN if the price after exit is lower within the horizon by at least the band or continues to the downside target; otherwise LOSS (exit was early).
- **VOID_DATA:** if data for evaluation is missing or corrupted, mark VOID with reason; never guess.
- A recommendation still ACTIVE past its horizon becomes HORIZON_ENDED and is scored; the position in paper trading is unaffected unless auto-exit is enabled.

### 10.3 Scoreboards
- **Overall:** counts of WIN/LOSS/NEUTRAL/VOID, hit rate (excluding NEUTRAL/VOID), average return, average R, average MFE/MAE, by label, market, horizon, and confidence bucket (Low <55 / Medium 55–70 / High >70).
- **Per model version:** direction accuracy, MAE/MAPE for price forecasts, calibration curve (predicted vs realized frequency), Brier score, skill vs random walk and buy-and-hold with a statistical test, and sample count. Separate tables for classical models, each Kronos variant, and baselines.
- **Calibration:** reliability bins for predicted probabilities; the calibration error is shown without hiding small samples (show sample counts and a confidence interval).
- **Drift and alerts:** rolling 30/60-outcome hit rate; alert when a label or model falls below baseline minus a margin (default 10 points) or feature drift PSI > 0.2; alert when news/sentiment coverage drops sharply.
- **History honesty:** the App states that the ledger starts on the first day the App ran; it cannot backfill predictions that were never made.
- Export ledger to CSV/JSON. Scoreboard visible to the user at all times, including when results are bad.

### 10.4 Requirements
- FR-10.1 (P0) The App must record every recommendation and forecast before outcomes exist, in an append-only store.
- FR-10.2 (P0) The App must evaluate outcomes automatically, idempotently, using stored bands and validity windows.
- FR-10.3 (P0) The App must show scoreboards per label, horizon, market, confidence bucket, and model version, including baselines.
- FR-10.4 (P0) The App must not allow edits or deletes of ledger rows; a correction requires a superseding row and reason.
- FR-10.5 (P1) The App should alert the user in-app when calibration or hit rate degrades beyond the configured thresholds.
- FR-10.6 (P0) A prediction with missing evaluation data must be marked VOID with a reason; it must not be silently dropped.

### 10.5 Acceptance criteria
- AC-10-01: Given a BUY at 100 with stop 95 and T2 112, price hits 112 before 95, outcome is WIN with T2_HIT and R = +2.4 recorded.
- AC-10-02: Given the same call where price touches both stop and target within the same daily bar, stop wins and outcome is LOSS.
- AC-10-03: Given a BUY and price ends at +0.5% after 5 sessions with a ±2% band, outcome is NEUTRAL and it is excluded from hit rate but shown in counts.
- AC-10-04: Given a WATCHLIST that never triggers in 10 sessions, it is EXPIRED and not counted in directional hit rate; trigger rate shows 0/1.
- AC-10-05: Given an IGNORE that rises 20% in 20 sessions, an ignored-mover row appears in the review list and it is not counted as a miss or hit.
- AC-10-06: Given a scoreboard with 10 outcomes, the UI shows the small-sample warning and confidence interval.
- AC-10-07: Given an attempt to edit a ledger row through the app or API, the action is rejected and an audit entry is written.
- AC-10-08: Given the outcome job runs twice on the same day, no duplicate outcome rows are created and results are unchanged.
- AC-10-09: Given a model version change, old predictions remain scored under their original version and appear in that version's scoreboard.
- AC-10-10: Given the user changes the deadband setting, old predictions keep the band stored at creation.
- AC-10-11: Given a price series with a missing evaluation day, the outcome uses the next available valid bar and states the delay, or VOID if beyond the allowed window.
- AC-10-12: Given a fresh install on day 1, the scoreboard shows "no outcomes yet" with zero counts and an explanation, not a blank or fake percentage.

---

## 11. Controlled retraining and model validation (FR-11, P1/P2)

### 11.1 Principles
Retraining is controlled, reproducible, and auditable. A new model replaces the current one only if it beats it on unseen data and beats the naive baselines. Beginner mode asks the user before any switch. No model trains on the test window it is judged on.

### 11.2 Retraining triggers
1. **Scheduled:** monthly by default for classical models; Kronos fine-tuning only on explicit user request.
2. **Sample threshold:** at least 200 new labeled outcomes since the last training run (classical), or 500 total samples with both up and down classes for a horizon.
3. **Performance degradation:** rolling 60-outcome hit rate below baseline−margin, or calibration drift alert.
4. **Feature drift:** PSI > 0.2 on a key feature (optional P2).
5. **Manual:** "Retrain now" in Advanced mode with a confirmation that explains cost, duration, and that a retrain is not a guaranteed improvement.

### 11.3 Data preparation rules
- Dataset built only from stored point-in-time data, with a feature timestamp ≤ label timestamp for every row (automated assertion).
- Chronological splits only (no random shuffle across time): training window, validation window (for calibration/hyperparameters), and a frozen test window (most recent 20% or last 12 months, whichever is larger). An embargo gap of at least the label horizon between splits.
- Targets: forward return direction classes using the stored deadband; forward return for regression.
- Minimum data: at least 500 usable samples for a horizon per market, including at least 50 in the test window. Otherwise no model is trained and the reason is logged.
- Instruments whose listing is too recent are excluded from training rows until they have enough history.
- Data quality failures and suspended periods are excluded from training rows.
- Reproducibility record: dataset hash, row counts, date ranges, seed, library versions, code version, hyperparameters.

### 11.4 Training and candidate creation
- Candidate models are stored separately (registry status = candidate) and never used for live decisions until promoted.
- Hyperparameter search is bounded (small grid) and uses validation data only.
- Evaluation on the frozen test window reports: accuracy, balanced accuracy, log loss, Brier score, calibration error, MAE for regression, skill vs random walk/drift, and comparison with the current champion model on the same window.
- Overfitting guards: reject a candidate if test accuracy is below the majority-class baseline, or if test performance is negative/worse than baseline.
- Compute limits: classical training must run on CPU within a configured time and memory budget; cancel is always available. Kronos fine-tuning is a separate documented offline workflow (see 11.6).

### 11.5 Promotion and rollback
- Buy rule: candidate is promoted only if it beats the current champion on the frozen test window by at least the configured margin (default: hit-rate +2 points or Brier −0.02) AND beats the naive baseline by a statistically significant margin (default one-sided p < 0.10).
- Beginner mode: the user gets a plain summary ("New model is 3 points better on unseen data; switch?") and chooses. Default recommendation is "keep current" unless the improvement is clear.
- Advanced mode may enable auto-promotion with the same strict rule.
- Promotion creates a new champion version and keeps the previous version as fallback. One-click rollback to the previous champion; both versions remain scored.
- Every training run, promotion, rejection, and rollback is written to the audit log with reasons and metrics.
- A newly promoted model affects only future recommendations and forecasts; historical ledger rows keep their versions.

### 11.6 Kronos fine-tuning (P2, explicit only)
- Runs only when the user has a supported NVIDIA GPU (or explicitly accepts a long CPU run with a time warning), at least 2 years of stored history, and has read a plain-language note on cost and risk.
- Pipeline: tokenizer and predictor fine-tuning adapted from Kronos's MIT scripts, on the user's local data only (no Qlib requirement for the App's own pipeline; Qlib is optional and not bundled). Prefer fine-tuning the predictor first; tokenizer fine-tuning is optional and separate.
- Validation: same chronological splits and embargo as classical models; evaluation must include the direction accuracy, MAE vs random walk, and interval coverage of the fine-tuned model; known failure modes (mean-reversion pull, narrow intervals, fine-tuning collapse) are checked explicitly.
- The fine-tuned model is a separate registry entry; it does not replace the zero-shot Kronos unless it passes the same promotion rule against both the zero-shot model and the baselines.
- If no GPU is present, the option is disabled with an explanation and a link to the requirements.

### 11.7 Requirements
- FR-11.1 (P1) The App must implement the retraining trigger, split, training, evaluation, candidate, promotion, and rollback workflow with an audit log.
- FR-11.2 (P1) The App must run an automated leakage assertion on every dataset build and abort training on failure.
- FR-11.3 (P1) The App must show model comparison tables including baselines and sample sizes.
- FR-11.4 (P1) The App must never auto-promote in Beginner mode.
- FR-11.5 (P2) The App must support optional Kronos fine-tuning following 11.6 with clear hardware checks.
- FR-11.6 (P1) The App must keep the previous champion usable for instant rollback.

### 11.8 Acceptance criteria
- AC-11-01: Given fewer than 500 samples, clicking Retrain explains why no model was trained and creates no registry entry.
- AC-11-02: Given any dataset row, the leakage test fails the run if any feature timestamp is later than its label timestamp.
- AC-11-03: Given shuffled split settings are impossible in the UI, only chronological split options exist.
- AC-11-04: Given a candidate better on test by 1 point (below the +2 margin), it is not promoted and the rejection reason is logged.
- AC-11-05: Given a candidate passes the rule in Beginner mode, a plain-language approval prompt appears; if the user declines, the champion is unchanged.
- AC-11-06: Given a rollback, the previous champion is active again and the scoreboard continues under both versions.
- AC-11-07: Given a training crash or cancel, partial artifacts are ignored and the champion is untouched.
- AC-11-08: Given three training runs with the same data and seed, the metrics match within tolerance.
- AC-11-09: Given a machine without a supported GPU, Kronos fine-tuning is disabled with a clear reason and the zero-shot model still works.
- AC-11-10: Given a promotion, an audit record contains old version, new version, dataset hash, test metrics, decision, and timestamp.

---

## 12. Paper trading (FR-12, P0)

### 12.1 Accounts
- Default practice account with virtual cash: **INR 100,000** (stocks) and **USDT 1,000** (crypto), configurable at first use. Separate cash ledgers per currency. No mixing; no conversion unless the user performs a virtual FX conversion at a shown rate (optional, off by default).
- Multiple practice accounts are allowed (for example "Learning", "Strategy test"), each with its own balance, orders, positions, and journal.
- Deposit/withdraw virtual cash (no tax effect), with history. Reset account requires typing the account name and confirmation; the reset is archived and logged, not silently erased.
- A separate **replay practice account** exists for replay mode (section 9.2) and never touches the main account.
- Clearly labelled everywhere: **"PRACTICE — no real money."** No button may suggest real execution in v1.

### 12.2 Orders
- Order types: MARKET (buy/sell), LIMIT (buy/sell), STOP-LOSS exit (sell when price ≤ trigger), TAKE-PROFIT exit (sell when price ≥ target), and bracket entry (entry + stop + T1/T2 attached). Quantity, validity DAY or GTC.
- Long-only. Selling requires sufficient holdings (no shorting, no margin).
- Pre-trade checks: sufficient cash (including estimated costs), sufficient holdings, instrument tradable (not suspended/delisted), quantity step and minimum value respected, market rules (no fill attempt when closed for stocks; order queues as pending for next open if GTC/next session, or is rejected with a clear message), portfolio risk limits from 8.5.
- Prefilled from a recommendation: "Practice this trade" opens an order ticket with instrument, side, quantity (from position sizing), entry zone, stop, T1, T2 prefilled and editable. Any edit that raises risk above limits shows a warning before submit.
- Order preview: shows estimated value, all costs, max loss at stop, R:R, and % of account risked before confirmation.
- Cancel/modify allowed while pending (not after fill).

### 12.3 Fill simulation (deterministic and documented)
- **MARKET:** fills at the next available bar's open (or current fresh quote if the market is open and a quote is available within the freshness rule), plus slippage: default 0.05% stocks, 0.1% crypto per side, configurable.
- **LIMIT buy:** fills if the bar's low ≤ limit price (or a fresh quote ≤ limit); fill price = min(limit, open + slippage) when gapping below, else limit. **LIMIT sell:** fills if the bar's high ≥ limit; price = limit or better at the open with slippage.
- **STOP exit:** triggers when the bar's low ≤ stop (stocks/crypto). Fill at the stop price minus slippage, or at the open if the bar opens below the stop (gap), never at a better price than the gap allows. If stop and target are both touched in the same bar, the stop is filled first (conservative rule).
- **TAKE-PROFIT exit:** fills when the bar's high ≥ target; fill at target minus slippage for sells, or at the open if it gaps above.
- **Partial fills (P1):** cap fill quantity at a configurable share of the bar's volume (default 10%) to avoid unrealistic size; remainder stays pending or cancels per validity.
- **No-trade bars:** zero volume or missing bar → no fill; the order remains pending.
- **Costs:** same presets as the backtester (brokerage, STT, exchange, SEBI, stamp duty, GST for stocks; fees and slippage for crypto). Each fill stores the full cost breakdown.
- **Corporate actions:** splits/bonuses adjust quantity and average cost correctly with a ledger entry; dividends add cash (when the action file is present) else a notice. Crypto: no corporate actions.
- **Clock:** stock orders only act on market hours and the exchange calendar; crypto acts 24/7. Timezone handling is tested.
- **TDS (crypto):** 1% TDS on sell proceeds shown in the tax summary and optionally deducted into a separate TDS ledger line (setting, default on for realism). It does not reduce reported trading P&L, but affects available cash if enabled.

### 12.4 Positions, P&L, and journal
- Position view: instrument, quantity, average cost, current price and timestamp, market value, unrealized P&L (currency and %), R multiple (for recommendation-linked trades), stop, target(s), linked recommendation id, age, distance to stop/target.
- Realized P&L on sells using average cost; trade history with full details.
- Every position can store a journal entry: why I entered (prefilled from the recommendation), what I expect, my plan if it falls, free notes, optional confidence rating. Tags are optional.
- Automatic actions per recommendation: when a stop, T1, or invalidation level is reached, the App creates a pending exit alert (and optional auto-exit setting, default off). T1 hit moves stop to breakeven in the position record if the recommendation specified it.
- Performance dashboard: total return, realized vs unrealized, win rate, average win/loss, profit factor, max drawdown of the practice account, benchmark comparison (Nifty 50 / BTC), results by label and by recommendation source, per-currency breakdown.
- "Compare with the App": show whether following BUY signals would have made or lost practice money, with the same cost and slippage rules.
- Tax estimate (informational): for stocks, STT and other charges are already in costs; for crypto, show 30% flat tax on net gains and 1% TDS summary with the standard disclaimer that this is not tax advice and losses cannot be offset under current rules.
- Paper performance never promises real results. A note states that real fills, spreads, and emotions differ.

### 12.5 Requirements
- FR-12.1 (P0) The App must implement paper accounts, orders, fills, costs, positions, and cash ledger with deterministic outcomes for identical stored bars.
- FR-12.2 (P0) The App must enforce pre-trade checks and risk limits by default with plain explanations.
- FR-12.3 (P0) The App must link each paper trade to its source recommendation when one exists and prefill the ticket from it.
- FR-12.4 (P0) The App must apply corporate actions, splits/bonuses, and the exchange calendar correctly.
- FR-12.5 (P1) The App should support partial fills by volume participation and a trailing stop option.
- FR-12.6 (P0) The App must label all paper activity as practice and never show real-order buttons.
- FR-12.7 (P0) The App must keep an immutable trade ledger; corrections use reversing entries only.
- FR-12.8 (P1) The App should support multiple practice accounts and virtual FX conversion (off by default).

### 12.6 Acceptance criteria
- AC-12-01: Given a market buy submitted after close on a stock, the order is pending and fills at the next session's open plus slippage.
- AC-12-02: Given a limit buy at 95 and the next bar's low is 94, the fill price is 95 (or better at the open) with costs recorded separately.
- AC-12-03: Given a bracket long with stop 95 and target 110 on the same bar hitting both, the stop fills first and the position closes at the stop price minus slippage.
- AC-12-04: Given insufficient practice cash, the order is rejected before submission with the shortfall shown.
- AC-12-05: Given a sell of more units than held, the order is rejected; no negative position is possible.
- AC-12-06: Given a stock split 1:2 while holding 10 shares, quantity becomes 20, average cost halves, and a ledger entry records the split.
- AC-12-07: Given a crypto sell with TDS enabled, cash is reduced by fees and TDS is shown separately in the tax summary.
- AC-12-08: Given the same stored bars and the same order, two runs produce identical fills within ₹0.01.
- AC-12-09: Given a recommendation-linked trade, the position shows the linked id, and its R multiple equals P&L divided by initial risk.
- AC-12-10: Given a stop breach detected after close, an exit alert is created and, with auto-exit off, the position stays open until the user acts (alert explains the choice).
- AC-12-11: Given account reset, the old account data is archived, the new balance is visible, and the audit entry exists.
- AC-12-12: Given a crypto order at 03:00 IST, the order is accepted and fills on 24/7 bars; the same stock order at 03:00 IST queues for market open.
- AC-12-13: Given a practice portfolio, the performance dashboard reports all listed metrics with definitions and the benchmark comparison.
- AC-12-14: Given the practice-trade button on a recommendation, the ticket is prefilled with quantity, entry zone, stop, T1, T2 and the risk preview matches the recommendation record.

---

## 13. Local storage, privacy, backups, and portability

### 13.1 Storage model (FR-13, P0)
- One local SQLite database (default `data/finance.db`) plus a `data/` directory for model weights, cached exports, and logs. No external database server. No cloud storage. No user account.
- Core tables (names indicative; exact schema in design doc): instruments, instrument_aliases, candles, quotes, corporate_actions, fundamentals, filings, news_items, news_matches, market_calendar, scan_runs, recommendations, forecast_runs, predictions, outcomes, scoreboards_cache, backtest_runs, replay_sessions, paper_accounts, paper_orders, paper_fills, paper_positions, cash_ledger, paper_journal, model_registry, training_runs, settings, audit_log, data_quality_log, schema_migrations.
- Write safety: SQLite WAL mode; one writer; transactions for multi-row changes; online backup API for snapshots. On startup, integrity check; on failure, offer restore from latest backup and keep the corrupted file aside.
- Schema migrations are versioned and forward-only with a backup taken before each migration. Downgrade is not supported; the backup is the path back.
- Storage limits: warn when the data folder exceeds a configurable size (default 5 GB) and offer pruning of old news and old intraday candles while keeping ledger, trades, and daily history.
- All timestamps stored in UTC ISO-8601 with timezone-aware conversion at the edges. Money stored as decimal or integer minor units, never binary float for cash and ledger amounts; prices and indicators use decimal with defined rounding.
- Single-user local app: data is protected by the OS user account. Optional app lock (PIN) may be added later (P2).

### 13.2 Privacy and security
- No telemetry, no analytics, no crash reporting to any server, no ads, no third-party tracking. The only outbound connections are to the approved data hosts listed in section 5 and Hugging Face (only when the user downloads a model).
- API keys for optional data sources (for example Upstox, or free-key extras such as CoinGecko or Finnhub) are optional. CoinDCX public data needs no key and CoinDCX private keys are rejected; Groww is not integrated in v1. Stored in the OS credential store (Windows Credential Manager, macOS Keychain, Linux Secret Service) when available; otherwise in an encrypted local vault using a key derived from a user passphrase. Never stored as plain text by default. Never logged. Shown only masked on screen. A "Delete my keys" action exists.
- If no secure store is available, the user is told before saving keys and must opt in explicitly.
- Logs: local only, rotating, default 30 days; never contain keys, tokens, full account numbers, or raw personal data. A "Copy diagnostics" button builds a redacted report for bug reports.
- Exports contain only what the user asks to export; path traversal and spreadsheet formula injection are prevented in CSV exports.

### 13.3 Portable backup (FR-13.2, P0)
- **Export:** creates a single `.zip` (or `.tar.gz`) archive with: `manifest.json` (format version, app version, created_at, schema version, table row counts, SHA-256 of every member, key_excluded=true, list of included sections), a consistent SQLite snapshot (`finance.db`), `settings.json` (non-secret settings and preferences), optional section toggles (ledger, paper trading, backtests, news, model metadata, model weights), and a human-readable `README.txt` explaining what is inside. Model weights are excluded by default (large) with an option to include.
- Keys are never included. A note in the manifest and README says keys must be re-entered on restore.
- **Import:** validates archive format, manifest, every checksum, schema version, and app compatibility before touching current data. Shows a preview (counts, date range, app version, what will be replaced) and asks for confirmation. Before replacing, the App automatically creates a safety backup of current data. Import modes: Replace (default) and Merge (P1; adds missing rows with the same ids, reports conflicts and skips duplicates; ledger rows are unioned by id and conflicting ids are reported, never overwritten).
- Restore works across Windows, macOS, and Linux and across machines. No absolute paths are stored in the archive.
- Forward migration runs after restore if the backup is from an older schema; the pre-migration state is preserved.
- Encryption option (P1): user may set a passphrase for the archive (standard encrypted zip), with a clear warning that a lost passphrase cannot be recovered.
- A scheduled local backup can be enabled (default: daily after scan, keep last 7, stored in a user-chosen folder). Never automatic upload.

### 13.4 Acceptance criteria
- AC-13-01: Given a clean machine, when a backup is imported, then instruments, candles, watchlist, settings (non-secret), recommendations, ledger, paper accounts/trades/journal, and model registry metadata are restored and counts match the manifest.
- AC-13-02: Given a backup made with optional-source keys configured (for example Upstox or a free-key news source), the archive contains no key values (checked by scanning members), and the manifest states this.
- AC-13-03: Given a corrupted archive member, import stops before modifying data and names the failed member.
- AC-13-04: Given a current database, import auto-creates a safety backup before replacing and the safety backup restores successfully.
- AC-13-05: Given a backup from an older schema version, import runs migrations and the app opens with the new schema and all rows intact.
- AC-13-06: Given a merge import with duplicate ledger ids, no ledger row is overwritten and the conflict report lists them.
- AC-13-07: Given an export with model weights included, the archive size and contents are shown and the weights are restorable offline.
- AC-13-08: Given no internet, export and import both work.
- AC-13-09: Given a settings export, no plaintext key appears anywhere and the README explains re-entering keys.
- AC-13-10: Given a backup archive, opening it on another OS restores the same data with correct dates and timezones.
- AC-13-11: Given an app lockup or crash during a write, the database integrity check passes or prompts restore from backup; no partial ledger row appears.
- AC-13-12: Given a CSV export containing a value starting with `=`, the cell is escaped and cannot execute as a formula in a spreadsheet.

---

## 14. User experience, screens, and beginner interactions (FR-14, P0)

### 14.1 Onboarding (first run)
A short wizard, skippable to demo mode, with plain-language cards:
1. **Welcome and honest promise:** what the App does, what it cannot do (no guaranteed profits, not SEBI-registered advice, data can be delayed). Checkbox: "I understand this is a learning tool, not investment advice."
2. **What is a stock and what is crypto:** two short cards with everyday examples. A 3-question check (not graded, just optional).
3. **Risk profile:** goal horizon (swing/medium/long), reaction to a 20% fall (sell all / hold / buy more), experience level, whether crypto is included, practice capital per currency, risk per trade (default 0.5%, plain explanation of what 0.5% means).
4. **Data setup:** explain free data sources and delays; choose Beginner universe size; a "Download starter data" button with progress (estimated ~500 stocks × 5 years daily + default crypto pairs).
5. **Practice money:** explain paper trading; show default INR 100,000 and USDT 1,000; confirm or edit.
6. **Optional models and keys:** Kronos download (optional, size shown); optional data-source keys are explained as not needed for the free default set (for example Upstox or free-key extras). CoinDCX keys are never requested; Groww is not integrated in v1. Explain safe local storage.
7. **Tour:** a guided tour of the Dashboard, one recommendation card, the explanation panel, and the practice-trade flow using real (delayed) or demo data.
8. **Disclaimer acceptance:** stored with timestamp and version; shown again in About and on every recommendation footer.

Acceptance:
- AC-14.1-01: Given a fresh install, the wizard completes in under 15 minutes including starter data download on a normal broadband connection, with progress shown.
- AC-14.1-02: Given the user skips data download, the App opens in DEMO MODE with bundled sample data clearly labelled "Sample data — not live."
- AC-14.1-03: Given the user selects "sell everything after a 20% fall", the App keeps risk per trade at or below 0.5% and shows a note about volatility.
- AC-14.1-04: Given onboarding finishes, the risk profile, capital, and disclaimer acceptance are stored and visible in Settings.

### 14.2 Screens / surfaces
1. **Dashboard (Home):** plain summary card (market status for stocks and crypto, data freshness), "Top practice ideas" (max 5 actionable recommendations with one-line reasons), watchlist triggers hit today, paper portfolio value and open risk, any alerts (staleness, model degradation, limit breaches), and a big honest button: **"Scan markets"**. No red/green numbers only; labels and arrows with text.
2. **Markets:** searchable, sortable instrument list with filters (market, cap category, sector, label, watchlist). Shows price, day change, label chip, freshness badge.
3. **Instrument page:** price chart with candles and overlays (moving averages, volume, support/resistance, recommendation markers, corporate-action markers), timeframe selector, current recommendation card, risk box, evidence list, "Show the work", "Explain like I'm new", news headlines with sentiment, fundamentals tab (stocks), forecast tab (ML/Kronos with uncertainty), your paper position, price history table, data quality and sources.
4. **Recommendations list:** filter by label, market, horizon, confidence, date; each card opens the record; show count per label; "Why no BUY today" explanation when there are none.
5. **Risk calculator / Position sizer:** user enters capital, risk %, entry, stop, optional target; App computes units, value, max loss, R:R, limits check; prefill from a recommendation; plain explanations; "what if" examples.
6. **Watchlist:** add/remove, alerts when trigger or invalidation reached, notes per item, group by market.
7. **Backtest Lab:** choose strategy, universe, dates, costs, split, position rules; run as background job with progress and cancel; report view with metrics, equity/drawdown charts, trade list, warnings, export; saved runs list; compare two runs side by side.
8. **Replay:** instrument, date, speed controls, reveal-only history, indicators, recommendation snapshot at the reveal bar, replay practice trading, session save/resume, end summary.
9. **Prediction scoreboard:** overall scoreboard, by label/horizon/market/confidence, model scoreboards (classical, Kronos each variant, baselines), calibration chart, outcome list with reasons, small-sample warnings, export.
10. **Models:** installed models, version, disk size, hardware use, status (champion/candidate), scoreboard links, "Download Kronos" / "Remove", "Retrain" entry (Advanced), training history, rollback.
11. **Practice (paper trading):** accounts, order ticket, preview, positions, orders, history, cash ledger, journal, performance dashboard, tax summary, reset, export.
12. **Data Health:** per source status, last success, last error, row counts, rate budget, stale instruments, quarantined rows, retry actions, holiday calendar, coverage progress.
13. **Backup & Restore:** export with section toggles, import with preview, scheduled backups, safety backup restore, encryption option.
14. **Settings:** profile, risk profile, beginner/advanced mode, weights and thresholds (Advanced; reset to defaults with confirmation), data sources and keys, universe sizes, storage and pruning, timezone display, backups, about/disclaimer/log export.
15. **Help & Glossary:** searchable glossary (section 21), short lessons ("What is a stop-loss?", "What is R:R?", "Why does the app say IGNORE?", "Kronos: what it can and cannot do", "Why backtests lie if done badly"), FAQ, "How the App decides" diagram.

### 14.3 Interaction rules for absolute beginners
- Every number has context: currency, timeframe, and "what this means" tooltip. Every technical term has an inline definition on first appearance per screen.
- Recommendation cards lead with the label and a one-sentence reason in plain words; scores are secondary. Confidence is shown as a word plus number with an explanation ("Medium (62/100): the checks mostly agree, but news data is thin").
- Never use colour alone to show direction or risk: text + icon + colour; colour-blind safe palette (WCAG AA contrast).
- No dark patterns: no countdowns, no "act now", no celebratory animations for wins, no streak pressure, no phone notifications that provoke trades. Losses are shown plainly without shaming.
- Confirmation for destructive or risky actions (reset account, import replace, override limit, change weights): plain summary of what will happen.
- Empty and error states always explain what is missing and offer the next step (for example "No data yet — Download starter data").
- Performance feedback: any action taking > 1 second shows a spinner with text; scans and backtests show progress and can be cancelled.
- Keyboard navigation, visible focus, screen-reader labels for charts (a summary table alternative), font scaling to 150% without layout breakage.
- Simple English in all UI text (short sentences, active voice, no unexplained jargon). Currency formatted per locale (₹ with Indian digit grouping; USDT with 2–6 decimals depending on price). Numbers show units (crore/lakh for large INR values with a plain-language equivalent).

### 14.4 Requirements
- FR-14.1 (P0) The App must include every screen in 14.2 with all listed data and actions.
- FR-14.2 (P0) The App must default to Beginner mode; Advanced mode toggles never hide risk data.
- FR-14.3 (P0) Every recommendation, number, chart, and label must be reachable with a keyboard and usable with a screen reader (summary tables, labels, contrast).
- FR-14.4 (P0) The App must show data freshness and source on every instrument and recommendation.
- FR-14.5 (P0) The App must include the Disclaimer acceptance, About page, and persistent "Not investment advice" footer.
- FR-14.6 (P1) The App should provide a local data export of any table the user views (CSV).
- FR-14.7 (P0) Onboarding must work without any API key and complete fully with free data.

### 14.5 Acceptance criteria
- AC-14-01: Given a beginner opens any recommendation, within one click they can read a plain explanation of the label, the confidence, the stop, the target, and the size in money terms.
- AC-14-02: Given a label chip, it includes text and an icon, and the meaning is readable without seeing the colour.
- AC-14-03: Given a scan with zero actionable ideas, the Dashboard explains what the App is waiting for instead of showing an empty list.
- AC-14-04: Given a screen reader on the chart, a summary table of the last 10 candles and the recommendation is announced.
- AC-14-05: Given 150% font scaling, no text is clipped and all controls remain reachable.
- AC-14-06: Given an action that changes settings affecting recommendations, a plain confirmation explains the impact, and cancel leaves data unchanged.
- AC-14-07: Given a first-time user opens the glossary from a tooltip, the exact term is highlighted and explained in two sentences.
- AC-14-08: Given three different beginners in usability testing, all three can state what the App suggests and what they could lose if the stop is hit, without help (G1 check).
- AC-14-09: Given the demo mode, every screen works with bundled sample data and the SAMPLE banner is visible.
- AC-14-10: Given a destructive action (account reset, import replace), the user must confirm with an explicit action and a summary of what will be lost.

---

## 15. Non-functional requirements

### 15.1 Platforms and install (NFR-1, P0)
- Windows 10/11 (x64) first, then macOS (Intel/Apple Silicon) and Linux. One-command install script per OS, like market-lab's `install.bat` / `install.sh`, creating an isolated Python environment. Python 3.11+ (3.10 is end-of-life as of October 2026; the install script rejects older versions with a plain message).
- Runs as a local web app on `127.0.0.1` with a free port (default 8810, or the next free), opened in the default browser; no admin rights required; no system-wide installs.
- Uninstall is deleting the app folder; user data lives in a documented folder. An in-app "open data folder" and "change data folder" action exists.
- No dependency on any paid service, cloud account, or API key for the P0 feature set.

### 15.2 Performance (NFR-2, P0)
- Cold start to usable Dashboard: ≤ 5 s with cached data on a typical laptop (4 cores, 8 GB RAM, SSD).
- Screen navigation and filters: ≤ 200 ms for lists up to 2,000 instruments; charts render ≤ 1 s with cached data.
- Daily scan of Beginner stock universe (≈100 names) with all modules except Kronos: ≤ 60 s cached; with `Kronos-mini` on CPU: ≤ 5 minutes; `Kronos-small` CPU scan is opt-in with a time estimate.
- `Kronos-small` single forecast (lookback 400, horizon 120 bars, sample_count 5) on a 4-core CPU should complete within about 2–3 minutes; a single-sample 1-instrument forecast within 60 s; progress and cancel always available. (Time depends on hardware; show measured estimate before batch runs.)
- Replay stepping: ≤ 150 ms per step on daily data.
- Backtest of 5 years × 100 daily instruments with rule-based strategies: ≤ 5 minutes on CPU, in background, cancellable.
- Memory: idle ≤ 1.5 GB; peak during scans ≤ 4 GB (warn and shed work above).
- Disk: base install + starter data ≤ 3 GB; Kronos-mini ≈ tens of MB, Kronos-small ≈ 110 MB; model sizes shown before download.
- All long-running work (downloads, scans, backtests, training, evaluation) runs as background jobs with progress, cancel, and resume/restart safety.

### 15.3 Reliability and failure behaviour (NFR-3, P0)
- No data corruption on crash or forced close: transactions for multi-step writes; incomplete jobs re-run safely (idempotent).
- Data source down: the App degrades to cached analysis with a visible badge; it never shows an actionable label on stale data; it never crashes.
- Partial failure of a scan: failed instruments are listed with reasons; successful ones are saved; the scan is marked PARTIAL.
- Clock/timezone errors are contained: all times UTC internally; UI shows selected zone; tests cover IST midnight and crypto day boundaries.
- Rate-limit handling: exponential backoff with jitter, per-source queue and budget; no retry storms; user-visible error after configured retries.
- Unhandled error handling: a friendly error panel with what happened, what to do, and a redacted diagnostics copy; no stack traces in Beginner mode (available in logs/Advanced).
- Model failure: if the ML engine errors or a model file is missing, the module reports coverage 0 and the App continues with other modules; a clear message names the problem.
- Automatic daily jobs: post-close data refresh, evaluation, scheduled backup, optional scheduled retrain check; if the App was closed at the scheduled time, jobs run on next launch and catch up deterministically.

### 15.4 Maintainability, observability, and transparency (NFR-4, P0)
- Clean module boundaries: data adapters, normalizer, engines, decision, risk, backtest, replay, ledger, paper broker, registry, storage, UI. Engines are pure and unit-testable.
- Formula appendix and code versions: every score and metric links to the formula version; changing a formula creates a new version and old records keep theirs.
- Local logs with levels; structured job log for scans/backtests/training; audit log for settings, weights, promotions, backups, imports, overrides.
- No dead features in UI: every visible control works or is clearly marked "coming soon" only in pre-release builds.
- Configuration files are human-readable and versioned; defaults documented.
- Code license: project can be MIT or similar; third-party notices included (market-lab MIT concepts, Kronos MIT + citation, libraries). Kronos citation shown in About/Models.

### 15.5 NFR acceptance criteria
- AC-15-01: Given a cached dataset on the reference laptop, the Dashboard is usable within 5 s and navigation is within 200 ms.
- AC-15-02: Given a scan is running and the user cancels, the job stops within 2 s and no partial recommendation is committed (or committed rows are marked partial with reasons).
- AC-15-03: Given the process is killed during a database write, on restart the DB passes integrity check and no half-written ledger row exists.
- AC-15-04: Given the internet drops mid-scan, the scan finishes with cached data where fresh, marks affected instruments DATA_STALE/UNAVAILABLE, and lists reasons.
- AC-15-05: Given a model file is deleted manually, opening the Models page shows it missing and scans continue without the ML module.
- AC-15-06: Given the app starts after a missed daily job, the job runs once, idempotently, and the log shows the catch-up time.
- AC-15-07: Given memory use during a full-universe scan on the reference machine, peak stays under 4 GB or the App reduces batch size and logs it.
- AC-15-08: Given three different scan runs with identical data and settings, results are identical (deterministic).
- AC-15-09: Given any error dialog in Beginner mode, it contains no stack trace; the redacted diagnostics include version, OS, and recent job ids.

---

## 16. Compliance, safety, and disclaimers

### 16.1 Rules (BR-16, P0)
1. The App is educational software. It is not a SEBI-registered research analyst or investment adviser and gives no regulated advice. This is stated at onboarding, in About, and in the footer of every recommendation card and export.
2. The App never places real orders and holds no ability to trade in v1. No broker trading SDK is used for orders. Groww/CoinDCX keys, if entered, are used only for data read operations allowed by the user's subscription.
3. No profit claims, no "sure shot", no guaranteed returns, no performance projection marketing. Backtest and paper results are labelled as past/simulated.
4. Data terms: personal, non-commercial use. NSE data is not redistributed; CoinDCX API terms note personal non-commercial use; Yahoo data is unofficial and marked as such; news headlines link to the source and show the publisher.
5. Tax notes are informational only (stocks: STT and charges; crypto: 30% flat + 1% TDS, no loss set-off under current rules) with a "not tax advice" note and an "ask a qualified professional" prompt.
6. AI transparency: the App states which decisions use ML, which model versions, and their measured accuracy; it never presents model output as fact. SEBI's position that the entity using AI is responsible for its outputs is respected by keeping explanations and audit logs.
7. If the user later wants to distribute the App or charge money, the document flags that SEBI research analyst registration and other rules may apply. A warning in Advanced/About explains this.

### 16.2 Acceptance criteria
- AC-16-01: Given any recommendation card, the "Educational only — not investment advice" text is visible without opening a menu.
- AC-16-02: Given the whole App, a search of all controls finds no order-placement call to any real broker.
- AC-16-03: Given a backtest or paper report, the output states "Simulated past results. Future results can differ."
- AC-16-04: Given the About page, versions, licenses, citations (market-lab, Kronos), and disclaimer are present.
- AC-16-05: Given the tax summary, the not-tax-advice note and the current-rule summary are shown.
- AC-16-06: Given a news item in the UI, the source name and link to the original are shown.
- AC-16-07: Given any model output, the model version and latest scoreboard link are reachable.

---

## 17. Testing requirements

### 17.1 Test strategy
- Automated suite (recommended: pytest for the Python core) runs on every change and must pass before merge. Default test run uses **no live network**: recorded HTTP fixtures and checked-in datasets only. Tests that need live data are tagged `live` and are excluded by default.
- Coverage targets: ≥ 85% line/branch coverage on core calculation modules (indicators, scoring, decision table, risk, backtest, ledger, paper broker, backup); ≥ 70% overall code coverage. Coverage is a floor, not a substitute for scenario tests.
- Every bug fix adds a regression test. Every acceptance criterion in this document maps to at least one automated test or a manual QA script (traceability matrix, section 20).
- Determinism: stochastic modules (Kronos sampling, any randomized model) accept an explicit seed in tests; identical inputs + seed give identical outputs within tolerance.
- Test data is small and versioned: CSV/JSON fixtures in the repo; large datasets generated synthetically or downloaded on demand by opt-in scripts.

### 17.2 Test levels and required cases

**A. Unit tests — indicators and analytics (P0)**
- Reference values for every indicator in 7.1 on a fixed 300-bar fixture (SMA, EMA, RSI, MACD, ATR, Bollinger, ADX/DI, Stochastic, OBV, ROC, VWAP, volume z-score, 52-week range, pivots).
- Candlestick pattern detection true/false cases; chart pattern smoke tests; SMC structure cases (BOS, CHoCH, order block, FVG, liquidity sweep) on synthetic series.
- Edge cases: flat series, all-time high series, single spike, zero volume, missing bars, NaNs, gaps, weekend/holiday boundaries, very short series, negative/zero prices rejected.
- Multi-timeframe conflict behavior; adjusted vs raw series handling.

**B. Unit tests — fundamentals and sentiment (P0/P1)**
- Filing parser fixtures for at least 5 companies including a bank, an NBFC, a manufacturer, a loss-making company, and a company with a missing field; values, periods, units, and source links extracted correctly.
- Sector-aware rule switching; red flag thresholds (pledge > 25%, negative net worth, negative OCF × 3).
- News dedupe, entity/alias matching (including false-positive cases), negation handling, recency decay math, event classification, coverage rules.

**C. Decision and risk tests (P0)**
- Table-driven tests for every row of the decision table (6.5) including boundary values (S = 14.99/15, 39.99/40, 69.99/70; C = 54.99/55; crypto thresholds; R:R gates; red-flag caps; EVENT_WAIT; low confidence; risk override).
- Suitability gates: each IGNORE reason code once, plus priority order when two gates fire.
- System-state priority: DATA_UNAVAILABLE > INSUFFICIENT_DATA > DATA_STALE > IGNORE > label.
- Confidence formula with hand-computed examples; conflict penalty; weight redistribution for crypto/missing modules; track_record neutral-50 rule.
- Stop candidates and selection (each branch, noise floor, cap, STOP_TOO_WIDE_FOR_SAFE_SIZE), targets (T1/T2 rules), R:R math, position sizing rounding and step size, minimum order value, missing capital behavior.
- Portfolio limits: each cap, cumulative risk, override logging.

**D. Data adapter contract tests (P0)**
- For each adapter (NSE bhavcopy, Yahoo, CoinDCX candles/ticker/markets/details, Google News RSS, Groww optional, GDELT optional): request construction (limits, pagination, symbol format, timestamps), response parsing from fixtures, error mapping (429/500/timeout/malformed JSON/empty), retry and backoff behavior, cache and staleness flags, timezone normalization.
- CoinDCX: never requests > 1,000 candles; respects 100 req/min budget in tests with a fake clock; pair mapping from instrument model to pair code.
- NSE bhavcopy: file date parsing, holiday/weekend missing file handling, duplicate/invalid row quarantine.
- Network is mocked; a separate opt-in `live` smoke test checks one real call per source and is never part of CI.

**E. Storage, migration, and backup tests (P0)**
- Schema creation from empty, migrations from each prior version, backup before migration.
- Insert/read round-trips for every table with decimal precision checks for money.
- Append-only enforcement: updates/deletes on ledger, fills, and audit tables are rejected (application level and by constraints/triggers where supported).
- Backup export → wipe → import round-trip equality check on row counts and key values; corrupted archive rejected; checksum mismatch rejected; cross-version import migrates; merge conflicts reported; keys absent from archive.
- Crash simulation (kill during write) leaves a valid database or recoverable backup.

**F. Backtest and replay tests (P1)**
- No-look-ahead property test: for a random sample of bars, the decision at t uses a dataset truncated at t and equals the full-run decision at t.
- Execution at next bar open, gap handling, cost reference calculations, stop-before-target same-bar rule, circuit/no-trade handling, split/bonus adjustment, delisted instrument handling.
- Deterministic rerun from a saved run config.
- Replay server-side leakage test: the payload for reveal bar t contains no record with timestamp > t.
- Walk-forward split has an embargo of at least the horizon; parameter optimization never touches test rows.

**G. Ledger and evaluation tests (P0/P1)**
- Each success rule for each label (WIN/LOSS/NEUTRAL/VOID) with crafted price paths; T1-first vs stop-first; deadband boundaries; MFE/MAE in R; benchmark return; missing data → VOID; idempotent re-run.
- Immutability and superseding-row correction flow; stored-band rule (changing settings does not alter old rows).
- Scoreboard aggregation, small-sample warnings, calibration bins, Brier score hand-checked, model-vs-baseline statistical test with known samples.
- "No backfill" statement appears on a fresh ledger.

**H. ML and retraining tests (P1/P2)**
- Leakage guards: automated test fails if any feature timestamp > label timestamp; shuffled-time training must perform at chance or worse and be flagged.
- Chronological split and embargo validation; insufficient-sample refusal; calibration monotonicity check.
- Promotion rule boundaries (margin, p-value, majority-class baseline); no auto-promote in Beginner mode; rollback restores champion.
- Reproducibility with fixed seed; failure/cancel leaves champion untouched.
- Kronos adapter: mocked model output parsing (paths → median return, up-probability, calibrated interval), parameters recorded, future timestamp generation from the market calendar (weekends, holidays, timezone), no-network offline load test, missing-model graceful degradation, interval calibration applied, deterministic seed test. Live model run is an opt-in test, not CI.
- Resource guard test: GPU unavailable → CPU path; disk-space check before model download.

**I. Paper trading tests (P0/P1)**
- Order validation (cash, holdings, min quantity, market closed, suspended, limit caps), fill model for market/limit/stop/target/bracket with gaps and same-bar tie, slippage, partial fill cap, costs breakdown, corporate actions, TDS option, average-cost P&L, R multiple, ledger immutability and reversing entries, multiple accounts isolation, replay account isolation, reset archival, deterministic replay of fills, 24/7 crypto vs market-hours stocks, timezone day boundary.

**J. UI, accessibility, and end-to-end tests (P0)**
- E2E critical flows on the local web UI: onboarding → starter download (fixture server) → scan → open recommendation → "Explain like I'm new" → risk calculator → practice trade → ledger outcome (via time travel fixture) → backup export/import. Tests run against a fixture-backed build, not live internet.
- Accessibility automated checks on every screen (labels, contrast, keyboard focus order, no colour-only meaning); manual screen-reader pass for Dashboard, Instrument page, Recommendation card, Practice ticket, Backup.
- Demoing and error states: empty states, stale data banner, offline mode, partial scan, source-down, model-missing, corrupted archive.
- Beginner comprehension check script for usability tests (G1): five tasks, success criteria, and note-taking template.

**K. Performance and soak tests (P0/P1)**
- Scripted benchmarks for the NFR targets in 15.2 on a reference machine profile, recorded in a results file each release.
- 8-hour soak with crypto scans, evaluation job, and UI polling: no memory leak beyond a set threshold, no orphaned jobs, no DB lock errors.

**L. Security and privacy tests (P0)**
- Keys never appear in logs, error dialogs, backups, CSV exports, or diagnostics (automated scan of outputs).
- No outbound network call to any host outside the allow-list during a full test run (network interception check).
- CSV injection escaping; archive path traversal rejected; malformed archive fuzzing smoke test.
- Local web server binds to 127.0.0.1 only and rejects non-local origins (CORS/host checks).

**M. Installation and upgrade tests (P0)**
- Fresh install on Windows 11 and one of macOS/Linux from clean machine: install script creates the environment, downloads dependencies, starts the app, opens the browser.
- Upgrade over an existing data folder: schema migrates, data intact, old backups still importable.
- Two installs side by side do not interfere (separate ports/data folders).

### 17.3 Test data requirements
Checked-in fixtures: 300-bar synthetic OHLCV with known indicator values; synthetic series with split, bonus, dividend, gap, flat, spike, missing day, zero volume, duplicate timestamps, invalid rows; 5 sample XBRL/filing documents; 20-item RSS fixture with duplicates and false-positive names; CoinDCX candle/ticker/markets/details JSON fixtures; NSE bhavcopy sample; small recorded Kronos output paths (or a tiny deterministic stub) for wrapper tests; a golden backtest scenario with hand-verified trade list and metrics.

### 17.4 Release quality gates (all P0)
1. All automated tests pass; no skipped P0 tests without a logged reason.
2. Coverage targets met on core modules.
3. No open critical or high severity bug affecting risk math, ledger integrity, backup/restore, or data leakage.
4. Manual acceptance scripts for changed areas executed and recorded.
5. Backup/restore verified on a second machine or clean data folder.
6. Performance benchmarks within targets or a documented deviation.
7. Compliance checks (16.2) pass.
8. Fresh install tested on Windows and one other OS.
9. Formula appendix and help text updated for any changed rule; version bumped.

---

## 18. Assumptions, constraints, risks, and mitigations

### 18.1 Assumptions
1. The user has a Windows/macOS/Linux computer with a modern browser, Python 3.11+, and personal internet access.
2. Phase 1 data is free and may be delayed. NSE bhavcopy, Yahoo Finance, CoinDCX public API, and Google News RSS remain accessible for personal use. Any of them can change or break; adapters are therefore replaceable.
3. Groww markets mean NSE/BSE equity markets that the user accesses through Groww. Free sources cover the data; Groww's own live/historical API is paid and optional.
4. CoinDCX public data covers candles and instruments without keys; no free reliable on-chain metrics are assumed.
5. Snapshots and historical data available at first run are sufficient to start analysis; deep intraday history is limited.
6. Users understand English; UI text is simple English in v1.
7. One person uses one local instance at a time.

### 18.2 Constraints
- No paid data or services in Phase 1; no cloud backend; no telemetry.
- CPU-only must work for all P0 tasks; GPU is optional acceleration for Kronos and fine-tuning.
- CoinDCX free limits: 1,000 candles per call, 100 requests/minute; NSE/Yahoo must be used politely with caching.
- SEBI and exchange rules on research analysis, algo trading, and crypto tax are binding on how features are presented and how far the App can go (no real orders in v1).
- Kronos open model capacity is limited (`Kronos-mini/small/base`); `Kronos-large` is unavailable; independent tests show weak directional skill, so it must remain one qualified input.

### 18.3 Risks and mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| Free data source breaks or blocks | No fresh analysis | Multiple adapters, caching, stale flags, polite rate limits, Data Health diagnostics, easy adapter replacement, optional Groww paid adapter |
| Data quality errors (bad rows, wrong adjustment, wrong timezone) | Wrong signals/backtests | Validation and quarantine, corporate-action checks, data-quality score, unit tests on fixtures, source timestamps, timezone tests |
| Model overconfidence (esp. Kronos) | User makes poor decisions | Honest limits shown, calibration, scoreboards vs baselines, automatic de-weighting, gate rules, no single-module BUY |
| Look-ahead or survivorship bias | Fake backtest profits | Next-bar fills, point-in-time features, frozen test sets, leakage tests, explicit bias warnings |
| Overfitting / retraining churn | Degraded signals | Promotion margin, statistical tests, frozen test window, rollback, audit log, Beginner-mode approval |
| SEBI/regulatory exposure if App is shared or sold | Legal risk | Personal-use positioning, disclaimers, no real orders, warning in About, clear scope document |
| Key leakage | Account security | OS secure store, never logged/backed up, masked display, delete action, output scans in tests |
| User over-trading or misreading labels | Financial loss | Beginner defaults, low risk per trade, plain explanations, no dark patterns, forced risk preview, portfolio limits |
| Long CPU runs frustrate users | Abandonment | Progress, cancel, cached estimates, smaller default models, opt-in heavy scans |
| Scope too large for one release | Delays | Strict P0/P1/P2 phases, acceptance criteria per feature, thin vertical slice first (see 19.1) |
| Backup/restore failure | Data loss | Automatic safety backup, checksums, round-trip tests, cross-OS test, key exclusion documented |
| Crypto 24/7 and tax rules mishandled | Wrong paper results / tax confusion | UTC day handling, 24/7 bars, explicit tax summary with disclaimer, separate INR/USDT ledgers |

### 18.4 Open decisions (resolved in the component specifications and documentation review)
1. Usage scope — **resolved:** strictly personal, local, non-commercial use (API spec section 1; security spec section 16). Sharing a data folder or hosting it is not supported.
2. Groww data plan — **resolved:** free sources only. The Groww adapter is **not integrated in v1** because Groww's terms prohibit entering platform content into a database; a paid Groww plan is not part of any flow (documentation review RV-API-01).
3. Target hardware — **resolved:** CPU-only is the baseline for all P0 tasks; a GPU is optional acceleration for Kronos and never required (AI models spec; tech architecture ADR-08).
4. Initial universe size — **resolved:** default Beginner universe of Nifty 100 constituents (plus Nifty 50 and Bank Nifty indices for context) and 20 USDT-quoted CoinDCX pairs; the user can choose a smaller starter set at onboarding (UI spec step 10).
5. UI stack — **resolved:** static HTML, CSS, and JavaScript ES modules served by FastAPI, no build step (tech architecture ADR-02).

---

## 19. Delivery phases and traceability

### 19.1 Build order (priorities, not optional features)
- **P0 — Core learning loop (MVP):** onboarding, instrument model, free data adapters (NSE bhavcopy, Yahoo, CoinDCX, Google News RSS), data quality and staleness, technical engine, fundamental parser and engine (initial), sentiment engine, baselines, fusion and decision table, risk engine, recommendation records and explanations, prediction ledger and evaluation, paper trading, local storage, backup/restore, Beginner UI screens, compliance disclaimers, unit/integration tests for all P0 areas.
- **P1 — Proof and learning tools:** backtest engine and reports, historical replay, classical ML models, model registry and retraining workflow, prediction scoreboard depth (calibration, drift), portfolio correlation warnings, partial fills and trailing stops, watchlist trigger notifications, merge import, archive encryption, GDELT adapter, BSE-only support where free data exists, CSV fundamental import (if easy), chart patterns and smart-money structure.
- **P2 — Advanced and optional:** Kronos fine-tuning on GPU, advanced cross-validation, app PIN lock, local-language UI, additional data adapters, confidence-weight tuning UI, additional chart patterns/trendlines, receivable/income mismatch checks.

### 19.2 Requirement traceability (summary)
| Area | Requirement IDs | Acceptance IDs | Priority |
|---|---|---|---|
| Markets and universes | FR-4.1–4.5 | AC-4-01–07 | P0/P1 |
| Data sources and quality | FR-5.1–5.7 | AC-5-01–10 | P0/P1 |
| Recommendation system | FR-6.1–6.7 | AC-6-01–12 | P0/P1 |
| Technical analysis | FR-7.1 | AC-7.1-01–08 | P0 (chart patterns/SMC P1) |
| Fundamental analysis | FR-7.2 | AC-7.2-01–09 | P0/P1 |
| Sentiment analysis | FR-7.3 | AC-7.3-01–10 | P0 |
| ML and Kronos | FR-7.4 | AC-7.4-01–10 | Baselines P0, classical P1, Kronos live P2 (infra P1) |
| Fusion and explanations | FR-7.5 | AC-7.5-01–04 | P0 |
| Risk management | FR-8.1–8.7 | AC-8-01–12 | P0/P1 |
| Backtesting | FR-9.1 | AC-9.1-01–12 | P1 |
| Replay | FR-9.2 | AC-9.2-01–08 | P1 |
| Prediction ledger | FR-10.1–10.6 | AC-10-01–12 | P0/P1 |
| Retraining and validation | FR-11.1–11.6 | AC-11-01–10 | P1/P2 |
| Paper trading | FR-12.1–12.8 | AC-12-01–14 | P0/P1 |
| Storage, privacy, backup | FR-13 | AC-13-01–12 | P0/P1 |
| UX and beginner interactions | FR-14.1–14.7 | AC-14-01–10 | P0/P1 |
| Non-functional | NFR-1–4 | AC-15-01–09 | P0 |
| Compliance | BR-16 | AC-16-01–07 | P0 |
| Testing | Section 17 | Gates in 17.4 | All |

Mapping rule: each FR/AC ID must appear in the test plan or a manual QA script before its feature is marked done. The test plan is updated in the same change as the feature.

---

## 20. End-to-end manual acceptance scenarios

These scenarios are run by a tester before release. Each must pass on a clean install with fixture or free live data as stated.

- **S1 — First run with no keys (P0).** Install on a clean Windows 11 machine, complete onboarding with zero API keys, download starter data, finish under 15 minutes. Dashboard shows market status, sample/real data, and a working "Scan markets" button.
- **S2 — The beginner test (P0).** A person with no market knowledge opens the top recommendation and, without help, answers: what does the App suggest, why (one reason), what could I lose if the stop is hit, and what should I do next. All four answered correctly from the screen text.
- **S3 — Scan and recommendation integrity (P0).** Run a daily scan. For every actionable recommendation, entry, stop, targets, R:R, size, max loss, at least three reasons, and an invalidation condition are present. Inspect one record in the database: all required fields exist and match the UI.
- **S4 — Stale data safety (P0).** Simulate a network outage or skip a refresh so stock data is two sessions old. Scan. No BUY-type label appears; DATA_STALE is shown with the data timestamp.
- **S5 — Risk limits (P0).** With ₹100,000 practice capital, try to open a trade that would exceed the 6% total open-risk limit. The order is blocked with a plain message and a smaller suggested size. Accept the suggestion; it succeeds.
- **S6 — Paper trading lifecycle (P0).** From a recommendation, open the practice ticket, submit a bracket order. Simulate next-bar fill, T1 hit (sell half, stop to breakeven), then stop hit. Verify cash, position, realized P&L, R multiple, ledger rows, and journal link. Then reset the account and confirm the archive and audit record.
- **S7 — Ledger evaluation (P0).** With fixture data, let a 5-day recommendation reach its horizon. Verify outcome, WIN/LOSS/NEUTRAL, MFE/MAE in R, benchmark return, and scoreboard counts. Verify a second evaluation run creates no duplicates.
- **S8 — Backup and restore portability (P0).** Export backup on Windows. Copy the archive to a different OS or clean folder. Import, preview counts, confirm. All instruments, candles, watchlist, non-secret settings, recommendations, ledger, paper accounts/trades/journal, and registry restore exactly. No keys in the archive.
- **S9 — Backtest honesty (P1).** Run a simple 5-year backtest with default costs. Verify fills occur at next-bar open, costs match hand calculations on one trade, splits are adjusted, and the survivorship warning is visible. Re-run from a saved run and get identical metrics.
- **S10 — Replay hides the future (P1).** Start replay at a past date. Confirm no future candle or news appears in the UI payload, step bar by bar, save and resume the session, and open the end summary with the correct stop/T1 touch flags.
- **S11 — Model honesty (P1/P2).** Download Kronos-mini. Run one forecast and one scan with it. Verify model name, size, license, parameters, path statistics, calibrated interval wording, and a separate scoreboard entry. Simulate 30 outcomes where Kronos does not beat random walk; verify its weight drops to zero and the explanation banner appears.
- **S12 — Controlled retrain (P1).** With enough fixture samples, trigger a retrain. Verify no auto-promotion in Beginner mode, the comparison table with baselines, approval prompt, promotion, and rollback to the previous champion.
- **S13 — Offline learning (P0).** Disconnect the internet, restart the App. Dashboard, charts, indicators, stored recommendations, scoreboard, practice trading on cached/fresh-enough data, backup export, and glossary all work with the OFFLINE badge.
- **S14 — Upgrade safety (P0).** Install over an older version with existing data. Schema migrates after an automatic backup; ledger, paper trades, and backups stay usable.

---

## 21. Glossary (user-facing definitions, plain language)

These definitions are shown in-app and must stay consistent with this document.

**Market basics**
- **Stock (share):** a small piece of ownership in a company. You can buy and sell it on an exchange.
- **Exchange:** the official marketplace where stocks or crypto are bought and sold (NSE and BSE for Indian stocks; CoinDCX for crypto).
- **NSE / BSE:** India's National Stock Exchange and Bombay Stock Exchange.
- **Index:** a basket of stocks that shows how a part of the market is doing. Nifty 50 tracks 50 large Indian companies.
- **Nifty 50 / Bank Nifty:** the main Indian market index and the index of major bank stocks. The App uses them as benchmarks (comparison points).
- **Benchmark:** a standard to compare against. If a stock returns 8% and Nifty 50 returns 10%, the stock did worse than the market.
- **Sector:** a group of companies in the same business (for example banks, IT, pharma).
- **Market cap:** the total value of a company's shares (price × number of shares). Large cap, mid cap, and small cap describe its size.
- **Crypto (cryptocurrency):** a digital asset traded on crypto exchanges. Prices are highly volatile.
- **Spot trading:** buying and selling the actual asset for immediate settlement (no borrowing, no leverage).
- **Pair (for example BTC/USDT):** the asset you buy (BTC) and the money you pay with (USDT).
- **USDT (Tether):** a stablecoin designed to stay close to 1 US dollar. It is used as cash in crypto markets.
- **Stablecoin:** a crypto token whose value is designed to stay fixed (usually to a currency). Not allowed as the asset-to-buy in this App.
- **INR:** Indian rupee.
- **Bhavcopy:** the official end-of-day file from the exchange with prices and volumes for the day.

**Prices and charts**
- **OHLCV / candle:** Open, High, Low, Close, Volume for one time period. A candle shows these five numbers.
- **Timeframe:** the length of one candle (for example 5 minutes, 1 hour, 1 day).
- **Tick size / quantity step:** the smallest allowed price change and the smallest allowed quantity change for an order.
- **Spread:** the gap between the best buy price and the best sell price.
- **Slippage:** the difference between the price you expected and the price you actually got.
- **Liquidity:** how easily an asset can be bought or sold without moving its price much. Low liquidity means it is harder to trade.
- **Volume:** how much was traded in a period.
- **Support:** a price area where buying has previously stopped price from falling further.
- **Resistance:** a price area where selling has previously stopped price from rising further.
- **Trend:** the general direction of price over time (up, down, or sideways).
- **Volatility:** how much a price moves up and down. High volatility means bigger swings and more risk.
- **Gap:** when a price opens far from the previous close, often after news or overnight moves.
- **Circuit limit:** an exchange rule that pauses trading when a stock moves too much in one day.
- **Corporate action (split, bonus, dividend):** company events that change share count or pay cash. Prices and quantities must be adjusted so history stays comparable.
- **Split / bonus:** more shares at a lower price; total value stays roughly the same.
- **Dividend:** cash paid to shareholders by a company.
- **Adjusted price:** a past price changed to account for splits, bonuses, or dividends so charts are comparable over time.
- **Raw price:** the price as it actually traded.

**Technical words**
- **Technical analysis:** studying price and volume charts to judge trend and momentum.
- **Indicator:** a number calculated from price or volume to describe the market (for example RSI or moving average).
- **Moving average (SMA/EMA):** the average price over a period, updated over time. It smooths out noise and shows trend.
- **RSI:** Relative Strength Index, a 0–100 momentum meter. Above 70 is often called "stretched high", below 30 "stretched low". It is not a buy or sell order.
- **MACD:** a momentum indicator using two moving averages. Its histogram shows momentum rising or falling.
- **Bollinger Bands:** bands around a moving average that show how wide recent price swings are.
- **ATR:** Average True Range, a measure of how much a price normally moves per bar. The App uses it to set stops and compare risk.
- **ADX:** a measure of trend strength (not direction).
- **Stochastic oscillator:** a momentum indicator comparing the close to the recent high–low range.
- **OBV:** On-Balance Volume, a running total of volume on up days minus down days; used to check whether volume supports price moves.
- **VWAP:** Volume-Weighted Average Price, the average price paid weighted by volume.
- **Divergence:** when price makes a new high but momentum does not, or the reverse; a warning sign, not a command.
- **Fibonacci retracement:** horizontal levels between a high and a low often watched for pullbacks.
- **Candlestick pattern:** a named shape formed by one or more candles (for example hammer, engulfing) with a typical meaning.
- **Chart pattern:** a larger shape over many candles (for example double top, head and shoulders) with a typical meaning and a measured target.
- **Break of structure / CHoCH / order block / fair-value gap / liquidity sweep:** "smart money" concepts from price-structure analysis that mark possible turning points. In this App they are timing evidence only.
- **Relative strength:** how an asset performs compared with its benchmark over the same period.

**Fundamental words**
- **Fundamental analysis:** judging a company from its business numbers: sales, profit, debt, and value.
- **Revenue (sales):** money a company gets from selling its products or services.
- **Net profit:** what is left after all costs and taxes.
- **EPS:** Earnings Per Share, profit divided by the number of shares.
- **Margins (OPM, net margin):** profit as a share of sales. Higher margin means more profit from each rupee of sales.
- **P/E:** Price-to-Earnings ratio; share price divided by yearly EPS. A high P/E can mean growth hopes or an expensive price.
- **P/B:** Price-to-Book ratio; share price compared with the company's accounting net worth per share.
- **ROE / ROCE:** how much profit a company makes on shareholders' money / on total capital used. Higher is generally better.
- **Debt-to-equity:** how much the company borrows compared with owners' money. High debt raises risk. Not used for banks in the same way.
- **Interest coverage:** how easily profit covers interest payments.
- **Free cash flow (FCF):** cash left after running and maintaining the business.
- **Promoter holding / pledge:** how much the founders own / how much of their stake is pledged as loan security. High pledge is a warning.
- **XBRL filing:** a machine-readable official company results filing with the exchange.
- **Sector median:** the middle value of a ratio among companies in the same sector, used for fair comparison.
- **Red flag:** a serious warning from the numbers or events that caps a recommendation.

**News and sentiment words**
- **Sentiment:** the overall mood of recent news about an asset (positive, neutral, negative).
- **Headline sentiment score:** a number from -1 to +1 for one news headline.
- **Buzz:** how much more or less an asset is in the news compared with its normal level.
- **Event:** a classified news item type (results, dividend, management change, fraud, hack, and so on).
- **Half-life (recency decay):** how fast older news loses weight; after one half-life its weight is halved.
- **Offsetting / already priced in:** news can already be reflected in the price, so sentiment is never a guarantee.

**ML and App words**
- **Machine learning (ML):** computer models that learn patterns from past data to make forecasts.
- **Kronos:** an open-source (MIT) foundation model for candlestick data. This App uses it as one optional forecast input.
- **Baseline (random walk / buy-and-hold):** simple reference forecasts ("price stays the same" or "just hold the market"). Models must beat them to earn weight.
- **Horizon:** how far ahead a recommendation or forecast looks (for example 5 trading days or 1 month).
- **Calibration:** how closely predicted probabilities match real outcomes (80% confidence should mean about 80% correct).
- **Brier score:** a score for probability accuracy; lower is better.
- **Uncertainty interval:** a range the outcome is expected to fall inside, with a stated (calibrated) probability.
- **Overfitting:** when a model memorizes the past and fails on new data.
- **Look-ahead bias:** using information in a test that was not available at that time. It makes results fake-good.
- **Survivorship bias:** testing only on companies that still exist today, which ignores failed or delisted ones.
- **Walk-forward validation:** repeatedly training on older data and testing on the next unseen period.
- **Leakage:** information from the future or the answer accidentally entering features or training.
- **Point-in-time:** using only data that was known at that moment.
- **Feature:** an input number a model uses (for example RSI or volume change).
- **Model version / champion / candidate:** a saved model build; the champion is in use; a candidate is under test.
- **Retraining:** training a model again on newer data through the controlled workflow.
- **Drift:** when market data or model accuracy slowly stops resembling the training period.
- **Ensemble / fusion:** combining several methods into one view.
- **Confidence:** a 0–100 number showing how much the App trusts its own label, built from data coverage, agreement, signal strength, past accuracy, and calibration.
- **Scoreboard:** the honest record of the App's past calls and how they turned out.
- **Prediction ledger:** the permanent, append-only record of every prediction and its outcome.
- **Demo mode:** sample data bundled for learning without downloading; clearly labelled.

**Risk and trading words**
- **Stop-loss (stop):** a price where you sell to limit a loss. It is your exit line.
- **Target (T1 / T2):** price levels where you plan to take profit. T1 often means selling part; T2 is the main target.
- **Risk-to-reward (R:R):** how much you could gain compared with how much you could lose. 2R:R means you aim to win twice what you risk.
- **R:** one unit of risk per share (entry minus stop). Results are often shown in R multiples.
- **Position size:** how many units to buy so that a stop-loss costs only the chosen % of your money.
- **Max loss at stop:** the money you would lose if the stop is hit (units × distance to stop, plus costs).
- **Risk per trade:** the share of your capital you accept losing on one trade (default 0.5%).
- **Capital:** the money in the practice account (or the real-life amount you entered for sizing).
- **Portfolio:** all your positions together.
- **Diversification:** not putting all your money in one asset or sector.
- **Exposure:** how much money is at risk in a position, sector, or asset type.
- **Drawdown:** the fall from the highest portfolio value to the lowest point after that.
- **Trailing stop:** a stop that moves up as price rises, locking in gains.
- **Breakeven stop:** moving the stop to the entry price so the trade cannot lose (before costs).
- **Invalidation:** the condition that proves a recommendation wrong; it closes the idea.
- **Market order:** buy or sell now at the current best price.
- **Limit order:** buy or sell only at a chosen price or better.
- **Stop order:** an instruction that becomes a market order when a trigger price is reached.
- **Bracket order:** an entry with a stop-loss and a target attached.
- **DAY / GTC:** order valid for the day, or good till cancelled.
- **Long:** owning an asset hoping it rises. This App is long-only.
- **Short:** betting on a fall by borrowing and selling. Not supported in v1.
- **Brokerage:** the fee a broker charges per order.
- **STT:** Securities Transaction Tax on Indian stock trades, charged by the government.
- **GST:** Goods and Services Tax, charged on brokerage and some charges.
- **Stamp duty / exchange charge / SEBI charge:** small statutory costs on Indian stock trades.
- **TDS (crypto):** 1% tax deducted at source on crypto sales under current Indian rules.
- **Paper trading:** practice trading with virtual money using real or delayed prices. No real money moves.
- **Slippage assumption:** the small price adjustment the App adds to simulated fills to mimic real trading.
- **Partial fill:** when only part of an order is filled at the available volume.
- **Backtest:** testing a rule on past data to see how it would have done.
- **Replay:** watching past market data unfold bar by bar without seeing the future.
- **Benchmark comparison:** checking results against a simple standard like Nifty 50 or BTC.
- **CAGR:** compound annual growth rate, the average yearly growth of an investment.
- **Sharpe / Sortino / Calmar:** return compared with risk; higher is generally better.
- **Max drawdown duration:** how long it took to recover from the worst fall.
- **Win rate:** share of closed trades that made money.
- **Profit factor:** total profits divided by total losses.
- **Expectancy:** average result per trade in R.
- **API:** a way for programs to request data from a service over the internet.
- **API key:** a secret password-like code that lets you use a service's API. Stored securely, never shared.
- **Adapter:** the App's connector to one data source; can be replaced if the source changes.
- **Local-first / offline:** data and processing stay on your computer and work without internet where possible.
- **Backup manifest:** the index file inside a backup archive that lists what is inside and its checksums.

---

## 22. Approval and sign-off

This document is the requirements baseline for version 1.0. A feature is "done" only when its requirements and acceptance criteria pass, its tests exist, its help text and glossary entries are updated, and the release gates in 17.4 pass.

| Role | Name | Decision | Date | Notes |
|---|---|---|---|---|
| Product owner | | Pending | | Confirm open decisions in 18.4 |
| Design lead | | Pending | | |
| Engineering lead | | Pending | | |
| QA lead | | Pending | | |

Open decisions to resolve before design starts: section 18.4 (usage scope, Groww paid plan, GPU hardware, universe size, UI stack).

Changes after approval: use a change note (date, section, old, new, reason). Do not edit requirements silently. Formula or threshold changes create a new formula version and never rewrite stored prediction records.

*End of MASTER_REQUIREMENTS.md*

