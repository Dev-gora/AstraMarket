# HISTORICAL_BACKTESTING_SPECIFICATION — Point-in-Time Replay, Walk-Forward Validation, and Performance Evaluation

Version: 1.0
Date: 2026-12-17
Status: Draft for design review
Companions: `MASTER_REQUIREMENTS.md` (sections 9, 10), `TECHNICAL_ARCHITECTURE.md` (sections 15, 16), `PREDICTION_ENGINE_SPECIFICATION.md`, `RISK_MANAGEMENT_SPECIFICATION.md`, `AI_MODELS_SPECIFICATION.md`, `DATABASE_SCHEMA.md`

---

## 1. Purpose, scope, and non-negotiable rules

The backtesting system lets the App replay a past market period as if it were living through it: at each session it uses **only information available at that moment**, makes predictions and recommendations with the **same code as the live App**, saves them permanently, moves to the next session, and later checks each saved prediction against what really happened. It also simulates a portfolio trading those decisions so the App can measure costs, returns, drawdown, and risk-adjusted results honestly.

Example that drives all design choices: the user selects instrument XYZ (NSE stock) with a start date of **25 February 2022** (a Friday). The replay engine must behave as if today were 25 February 2022 after market close: prices up to and including 25 February 2022 close, fundamentals filed on or before that date, news published up to that moment, and models trained only on data before that date. It generates and saves XYZ predictions and recommendations with `context = BACKTEST`. It advances to the next trading session in the stored exchange calendar (28 February 2022; the engine uses the calendar, not `date + 1`, so holidays such as 1 March 2022 are skipped correctly). At the new session it first resolves pending orders and evaluates prior predictions with the new bar, then analyses the new close, and repeats. Nothing dated after the "virtual now" can be read by any engine.

Non-negotiable rules:

1. **No future information.** Every engine reads through `DataView(as_of = virtual_now)`. The backtest clock is the only source of "now". Any attempt to read beyond it raises an error and fails the test suite.
2. **Same brain, different clock.** The backtest calls the live recommendation pipeline, risk engine, decision table, explanation builder, and cost/execution model as the same functions. There is no separate simplified strategy code for the recommendation-engine mode.
3. **Append-only predictions.** Backtest predictions are saved to the same ledger tables with `context = BACKTEST` and `source_run_id = run_id`, before outcomes are known, and are never edited or deleted. Outcomes are separate rows linked by id. Live scoreboards exclude backtest rows; backtest scoreboards exclude live rows.
4. **No same-bar fills.** A signal known at bar t's close can fill no earlier than bar t+1's open, plus modeled slippage and costs.
5. **Conservative ambiguity.** When a bar touches both stop and target, the stop is treated as hit first. When data is missing, the engine does not invent it; it marks the gap, delays or voids the affected order/prediction, and says so in the report.
6. **No parameter peeking.** Parameters may be chosen only in the in-sample window. The out-of-sample window is evaluated with frozen parameters. Reusing an out-of-sample window after tuning sets `oos_used_flag` and shows a warning.
7. **Honest reporting.** Results are shown with sample sizes, costs, warnings (survivorship, missing news, short history), and a plain statement: "This is the past. It does not predict the future. Backtest results are usually better than real results." Every metric has a tooltip definition. Overfitting checks are automatic. The App never shows a backtest as proof of future profit and never guarantees returns.
8. **Deterministic and reproducible.** Given the same stored data snapshot, config, settings, and code/model versions, a run gives identical decisions, fills, and metrics. `config_hash` + data snapshot hash identify the run; a rerun from a saved run reproduces it.
9. **Long-only cash account** in INR for stocks and USDT for crypto; no leverage, no shorting, no margin. Crypto 1% TDS is informational in the tax summary unless the user enables `include_tds` in the cost preset.
10. **Plain language.** Reports explain each metric in one plain sentence for beginners and say what a result does **not** prove.

---

## 2. Architecture of the replay engine

### 2.1 Components (all pure or deterministic where possible)
| Component | Responsibility |
|---|---|
| **ReplayClock / MarketCalendar** | Holds `virtual_now`, advances to the next trading session per stored calendar (exchange holidays, special sessions, crypto 24/7 UTC days), and enforces that "now" never moves backward within a run. |
| **DataView(as_of)** | The only read path for engines. Returns bars, fundamentals, news, corporate actions, instrument metadata, benchmark series, and market context filtered by their known-at time ≤ as_of. |
| **EventScheduler** | Merges the timeline across instruments in scope: bar-close decision time, next-open execution, pending-order checks, trigger checks, corporate-action ex-dates, dividend credits, horizon/evaluation dates. |
| **SimulationKernel** (`core/backtest/kernel.py`) | The deterministic loop. For each session: (1) execute pending orders at the open with gap rules; (2) apply corporate actions effective today; (3) evaluate prior predictions/triggers with today's bar (stop, target, invalidation); (4) at close, build `DataView(as_of=t)`, run the live pipeline for the scope, persist decisions, and queue orders for the next session. |
| **Engine runner** | Calls the live scan pipeline (prediction spec section 4) per instrument with the backtest context, frozen settings snapshot, and model runtime restricted to models with `train_end < as_of` (documented cutoff rule below). Decisions are cached by inputs hash. |
| **PortfolioSimulator** | In-memory portfolio: cash by currency, positions, average cost, working stops, open risk, realized/unrealized P&L, marks at each close. Applies the same risk rules and limits as paper trading (risk spec). |
| **ExecutionModel** | Shared with paper trading (`core/paper/execution.py`): next-open fills, slippage, partial-fill volume cap, limit/stop/target/gap rules, DAY/GTC validity, exact cost breakdown. |
| **CostModel** | Shared presets (`core/formulas/costs.py`): India equity delivery and CoinDCX spot defaults, versioned snapshot per run. |
| **PredictionRecorder** | Writes each prediction/recommendation/forecast/decision to the ledger with `context=BACKTEST`, snapshot, events; never overwrites. |
| **OutcomeEvaluator** | Shared pure functions (`core/ledger/outcomes.py`) compute outcome, R multiple, MFE/MAE, first-touch order, and benchmark return from the stored snapshot. |
| **MetricsEngine** | Pure functions (`core/backtest/metrics.py`) on equity curve, trades, and predictions: accuracy, profitability, drawdown, risk-adjusted metrics, benchmark comparisons. |
| **WalkForwardController** (`core/backtest/splits.py`) | Builds windows (in-sample/out-of-sample, rolling walk-forward, purged CV), freezes parameters, runs each test window separately, aggregates out-of-sample results. |
| **ReportBuilder** | Static local HTML report + CSV trade/decision/prediction lists; warnings as first-class blocks; plain-language summaries. |
| **Job runner + checkpoints** | Background CPU jobs with progress per bar/month, pause/resume/cancel, periodic checkpoints so a restart does not lose progress; resource budgets checked. |

### 2.2 Relationship to interactive replay
The batch backtest engine is the same clock and `DataView` design at full speed. The interactive replay (technical architecture section 16) is the same kernel driven one revealed bar at a time for a user, with the same `ReplayService` server-side filtering: no payload may contain a timestamp after the revealed time. A stored backtest decision for (instrument, bar) must equal the interactive replay decision for the same bar and settings (snapshot comparison test).

### 2.3 Data layout and storage
- Immutable large series (candles, adjusted prices, corporate actions, news timeline, benchmark series) are Parquet files registered in `parquet_files` with content hashes; metadata and runs in SQLite (`backtest_runs`, `backtest_trades`, `backtest_metrics`, `backtest_events`; predictions in `predictions`/`recommendations` with `context=BACKTEST`).
- Per-run outputs: decisions Parquet (every instrument-bar decision with inputs hash), equity curve Parquet (one row per session per currency/account), trades Parquet, metrics rows, warnings JSON.
- `data_snapshot_hash` = Merkle-style hash over all dataset versions used (candles, fundamentals, news, actions, calendar, instruments). The same hash must be used if a run is rerun. If data was corrected later (new dataset version), the old run keeps its hash and a note says results come from an older snapshot.
- Backtest storage is excluded from the live ledger scoreboards by `context`; retention is user-controlled; deleting a run is allowed only as an explicit archive action that keeps metrics summary, and the UI says so (backtest predictions are not live predictions).

---

## 3. Time model and the replay loop

### 3.1 Time rules
- **Primary decision time:** daily bar close (stocks: 15:30 IST on the exchange calendar; crypto: 00:00 UTC daily close, or the configured primary timeframe). Weekly and optional intraday timeframes use the same rule on their bar boundaries.
- **All timestamps stored in UTC** with a displayed IST label for Indian markets; conversion uses the market's timezone and the stored calendar.
- **Known-at is distinct from event time:** a bar is known at its close; a fundamental is known at filing/announcement availability (`published_at`/filing date); a news item is known at `published_at`; a corporate action is known at its ex-date (for price adjustment) and announcement date where stored; the exchange calendar is known in advance; benchmark values are known at their close.
- **Minimum holding and decision order:** decisions at close t; orders can fill at open t+1; bar t+1 is used both for evaluating older predictions and as the new decision bar at its close.
- **Evaluation timing:** a prediction with horizon H trading sessions created at close t is evaluated using bars t+1 … t+H (with stop/target first-touch inside that window) and scored after bar t+H close. Validity windows follow the stored record exactly (prediction spec section 12).
- **No look-ahead in "today's" data:** the decision at t may use the bar t close and any data known at or before close t, including news published after open but before close (timestamp ≤ 15:30 IST). It may not use post-close announcements of day t (timestamp > decision time), which belong to the next session.

### 3.2 Session loop (deterministic order)
For each session time `t` in the merged timeline (in this exact order):

1. **Set clock** to session open (09:15 IST stocks; 00:00 UTC crypto), mark day type (trading day / holiday / special session). Holidays never appear as sessions; they are skipped with a calendar event in the run log.
2. **Apply corporate actions effective today:** split/bonus ratio adjusts position quantity and average cost (and the adjusted price series is already continuous); dividend credits cash when the action file exists; otherwise a warning is recorded once per run.
3. **Execute pending orders at the open:** using bar t's open (if trading occurred), gap/limit/stop rules and shared slippage. Orders that cannot fill (no trade, circuit, zero volume, missing bar, delisted) follow validity rules and are logged. No new order from today's close can exist yet.
4. **Intraday trigger evaluation** (for stops/targets, if the strategy enables intraday stops on the primary timeframe — default is daily-bar evaluation with stop-before-target on the bar): using bar t's high/low with conservative rules; fills through the same execution model with a bar-level fill assumption documented (stop-first when both touched, gap open when open ≤ stop).
5. **Evaluate active predictions** whose horizon/validity ends at t (or trigger hit at t): run the shared `OutcomeEvaluator`, insert outcome rows, update lifecycle status via events only.
6. **At close (decision time):** set `virtual_now` = close of t. Build `DataView(as_of=t)` for every instrument in scope and run the live pipeline with frozen settings/models. Persist each decision, forecast, snapshot, event, and explanation. Apply portfolio limits and drawdown controls from the current portfolio state (mark-to-close). Create order intents for the next session.
7. **Mark portfolio to close:** compute equity, open risk, exposures, cash; write the equity-curve row and daily valuation; check drawdown controls and alerts for the next session.
8. **Advance** `virtual_now` to the next session in the calendar and repeat. End-of-run: liquidate nothing artificially; mark open positions at last close with `END_OF_TEST`, and report both "open positions marked" and closed-trade metrics, stating which is which.

### 3.3 Example trace (XYZ, start 25 Feb 2022)
- 25 Feb 2022 close: `DataView(as_of=2022-02-25T15:30 IST)` → eligibility, engines, risk plan, decision, explanation saved with `context=BACKTEST`, `as_of=2022-02-25`, horizon = 20 sessions, band stored. Suppose label = BUY with buy stop-trigger above the close; the order intent waits for the next session.
- 28 Feb 2022 open: the pending trigger/entry order is checked against the bar; if the trigger condition is met (for example, price trades above the trigger), the order fills at the fill rule price plus slippage and costs; otherwise it stays pending per validity and the trigger is logged.
- 28 Feb close: prediction from 25 Feb is updated with bar 28 Feb for MFE/MAE and stop/target checks (not scored until horizon end or early stop/target); new decision at 28 Feb close uses data up to 28 Feb close only and may supersede (event `SUPERSEDED`; the old record keeps its fields and is still scored at its horizon).
- 1 Mar 2022: the stored calendar says holiday → skipped, no session, no bar, no decision.
- 2 Mar 2022: session continues; horizon day count counts trading sessions only.
- On the horizon close (session 20 after 25 Feb): outcome scored (WIN/LOSS/NEUTRAL/VOID) by the shared evaluator, with return in R, MFE/MAE, benchmark return over the same window; outcome row is linked by id.

### 3.4 Acceptance criteria
- AC-RP-01: The kernel reads only through `DataView(as_of ≤ virtual_now)`; a test injects a reader that tries to get a bar with time > virtual_now and confirms the exception fails the run with a clear error code.
- AC-RP-02: With start date 25 Feb 2022, the run log shows sessions 25 Feb, 28 Feb, skips 1 Mar (holiday), continues 2 Mar; no bar dated after a session's decision time appears in that session's inputs hash.
- AC-RP-03: A pending order created at t's close never fills earlier than t+1 open; fill price for a market order equals t+1 open + slippage.
- AC-RP-04: Corporate action on ex-date adjusts quantity/cost before that day's open execution; a split fixture shows correct quantities and prices and a trade-list split marker.
- AC-RP-05: Horizon counts trading sessions only; a holiday does not advance the horizon.
- AC-RP-06: A decision at 25 Feb close does not use a news item or filing timestamped after 25 Feb 15:30 IST; test with a post-close filing confirms exclusion.
- AC-RP-07: Rerunning the same run reproduces identical decisions, fills, equity rows, and metrics; `config_hash` matches.
- AC-RP-08: Interactive replay for an instrument/bar returns the same label and numbers as the stored backtest decision for the same bar and settings.

---

## 4. Point-in-time data and prevention of future data leakage

Leakage means any use of information the App could not have had at the decision time. It is the main way backtests look better than reality. Prevention is built into every layer.

### 4.1 Known-at rules per input
| Input | Known-at time used | Historical availability note |
|---|---|---|
| Daily OHLCV bars (adjusted) | Bar close timestamp | Adjusted history is continuous; adjustment factors applied by ex-date, never before |
| Unadjusted bars (for tick rounding and gap checks) | Bar close | Same filter |
| Weekly/intraday bars | Their own bar close | Only bars fully closed at or before decision time |
| Fundamentals (revenue, EPS, debt, ratios) | Filing/announcement availability time (`published_at`), not period-end date | Only snapshots stored in the local database; if missing for a period, coverage drops |
| News items + sentiment | `published_at` (feed time), sentiment computed from the text or stored at ingest | Only items downloaded/stored; see section 5 |
| Corporate actions (split, bonus, dividend) | Ex-date (price adjustment) and announcement date if stored | Applied on ex-date; unknown future actions are never applied early |
| Exchange calendar / holidays | Known in advance; stored version used | Future calendar entries are allowed because exchange calendars are published ahead |
| Instrument metadata (name, sector, status, tick size, listing date) | Valid-from versioning; status changes dated | Status/delisting changes applied on their effective date, not today's status |
| Universe membership | As defined for the run; survivorship rules in section 6 | Today's list alone is a survivorship risk; warning mandatory |
| Benchmark series | Benchmark close at or before decision time | Same filter |
| Model predictions (classical ML, Kronos) | Generated from data ending before decision time | Model training cutoff rule below |
| Calibration factors, scoreboard weights, rolling track record | Only versions fitted from outcomes whose evaluation time < decision time | Backtest predictions must not tune the model that produced them |
| Market regime / context | Computed from data ≤ decision time | Same DataView |
| User profile, limits, cost presets, settings | Frozen snapshot for the run | Recorded in run config |

### 4.2 Model cutoff and embargo rules
- **Training cutoff:** a model used at decision time `t` must satisfy `train_end < t` strictly, with an embargo gap of at least the label horizon H between the last training label date and the first test prediction date. The training service exports windows only within the in-sample range; the kernel checks `model.train_end` and refuses to use a model that fails the check (error code `MODEL_LEAKAGE_BLOCKED`).
- **Zero-shot pretrained models (Kronos, FinBERT, VADER):** no training on the user's data happens during a backtest. Model weights are tools, not market data, so they may be used at any past date. If the weights were released after the test period, the report flags `ANACHRONISTIC_MODEL_FLAG` so the user can judge the anachronism (for example, testing a 2025 model on 2022 data). No future market data is ever in these models' prompts or context; context windows contain only data ≤ t.
- **Calibration and thresholds:** probability calibration factors, score weights learned from history, and learned threshold tuning must be fitted only on data before `t` (walk-forward refit inside each training window). If there are fewer than 30 past outcomes at `t`, probability stays absent and EV is null, exactly as live.
- **Feature engineering:** every feature (moving averages, RSI, ATR, returns, volatility, gaps, volumes, news sentiment aggregates over a window) is computed from data ≤ t through `DataView`; no whole-series computation (for example, a full-period z-score or global min/max) is allowed. Scaler/normalizer parameters come from the training window only.
- **Survivorship and look-ahead lists:** sector maps, index constituents, and "top gainers" lists are point-in-time if the source supports it; otherwise the report states the limitation.

### 4.3 Enforcement layers (defense in depth)
1. **API by construction:** engines receive only a `DataView`; repositories are not passed to engines. `DataView` filters every dataset by known-at time and throws `FutureDataError` if any query is requested with `as_of > virtual_now`.
2. **Kernel guard before each decision:** compute the maximum timestamp present in the assembled inputs bundle; if it exceeds the decision time, abort the bar with `FUTURE_INPUT_DETECTED` and record an error event. Run fails loudly; never silently continues.
3. **Model guard:** `train_end + embargo ≤ t` check for any model; `ANACHRONISTIC_MODEL_FLAG` for pretrained weights released after the period.
4. **Static checks (CI):** lint rule forbids backtest/engine modules from importing raw dataset loaders or using pandas operations on full series without a cutoff; code review checklist; a test that greps for `.shift(-` and full-period statistics in engine paths.
5. **Dynamic canary tests (mandatory):**
   - **Future-perturbation invariance:** run a backtest on a fixture; then modify a copy of the data after a date D (for example multiply all future closes by 3, add fake future news, change a future split) and rerun with the same config. Decisions, fills, and explanations on all sessions ≤ D must be identical; only dates > D may differ. This is the strongest leakage test and runs across engine test scenarios.
   - **Truncation equivalence:** a run over 2018–2021 and a run over 2018–2022 must produce identical decisions for every bar ≤ end 2021 (given no data corrections and same snapshot for the overlapping data).
   - **Shuffled-future test:** randomizing prices after D must not change anything before D.
   - **Canary feature:** a deliberately injected "cheating" feature (for example, using bar t+1 return) must make the test suite fail; this proves the tests can detect leakage.
6. **Data snapshot pinning:** the run uses one immutable dataset version list (hash); ingested data corrections after the run cannot change the run's inputs.

### 4.4 Reporting leakage risks the tests cannot remove
- Residual risks are disclosed in the report: unofficial data sources (Yahoo) can have revised or missing past values; index membership and delisted stocks may be absent (survivorship); news history is partial (section 5); fundamentals are only as complete as the stored filings; data vendor restatements after the period are not fully detectable. Each gets a plain warning line when applicable.

### 4.5 Acceptance criteria
- AC-LK-01: Future-perturbation invariance test passes for single-asset, market, multi-horizon, and walk-forward runs on fixtures (decisions ≤ D identical).
- AC-LK-02: Truncation equivalence passes on a fixture dataset.
- AC-LK-03: `FutureDataError` raised when `DataView(as_of=t)` is asked for a value after t for bars, news, filings, actions, benchmark.
- AC-LK-04: A model with `train_end + horizon > t` is refused with `MODEL_LEAKAGE_BLOCKED`; no prediction is created.
- AC-LK-05: A pretrained model released after the test period triggers `ANACHRONISTIC_MODEL_FLAG` in warnings while still running if the user allows; default UI shows the flag.
- AC-LK-06: Calibration uses only outcomes scored before the current decision date; a test verifies a prediction's probability does not change when future outcomes are added.
- AC-LK-07: Static CI check finds full-series statistics and negative shifts in engine paths (canary fixture fails CI as expected).
- AC-LK-08: The cheat-canary test fails the suite as designed, proving detection works.

---

## 5. Historical news availability

### 5.1 Honest statement of limits
- Free news sources store only recent items: Google News RSS and similar feeds return a rolling window of recent articles, not years of archive. The App cannot invent past news. **News coverage in a backtest is therefore only the news that was actually downloaded and stored with a true `published_at` timestamp before the test period, or that the user imported with timestamps.**
- Every backtest report states the news coverage for its date range and universe: number of matching items per instrument, share of sessions with at least one item, first and last item dates, and sources. A range with zero stored news is labelled `NEWS_WINDOW_UNAVAILABLE`.
- No artificial news, no back-filled headlines, no sentiment from future articles. If news for a past period is absent, the sentiment model contributes a neutral score with `coverage = 0` and the confidence coverage penalty applies, exactly as live. EV and probability remain absent unless calibrated (and calibration must exist from before the period).

### 5.2 Point-in-time news rules
- A news item is visible to a decision at `t` only if `published_at ≤ t` (and the item is matched to the instrument by matching rules with the version active at ingest). Feed timestamps are used as given; ingestion time is stored separately and never substitutes for `published_at`.
- Sentiment is computed from the headline/summary text only, with the model and lexicon version recorded; FinBERT is optional and off by default (its weights are non-commercial). If a sentiment model is switched on later, earlier items are not retro-scored for a ledger or backtest that already ran; a rerun uses the newly computed scores and is a new run with a new hash.
- Duplicate items (same URL or near-identical headline within 48 hours) are de-duplicated at ingest; the backtest reads the de-duplicated store.
- Event flags (results, dividend, split, regulatory action) derived from headlines are known at `published_at` only. Price-derived event proxies (abnormal volume/volatility days) are allowed because they use only past bars.
- Sentiment aggregates used by the engine (for example, 3-day and 7-day decayed scores) are computed from items visible at `t` only, with the same formulas as live.
- Replay and backtest read the same filtered news timeline; the interactive replay API filters by revealed time (technical architecture section 16.1).

### 5.3 Backfill and research use
- Optional P1: user can import historical news archives they have the right to use (CSV/JSON: published_at, source, title, url, matched instrument), with a dedicated import path that never mixes with live RSS ingest silently. Imported items are versioned by import batch and included in `data_snapshot_hash`. The report shows the import batch as a source.
- Because archive coverage is limited, the report shows results for the recommendation engine with the news module as used, and optionally a clearly labelled comparison run with the sentiment module weight set to zero, so the user sees the effect of missing news. The comparison run is a separate `backtest_runs` row with its own hash.
- Research datasets (for example academic news archives) are not bundled; licence and availability are the user's choice.

### 5.4 Acceptance criteria
- AC-NW-01: A backtest over a period with no stored news labels the range `NEWS_WINDOW_UNAVAILABLE`, shows coverage 0%, and the engine runs with neutral sentiment and the coverage penalty; no synthetic sentiment appears.
- AC-NW-02: A news item published at 16:00 IST on day t is excluded from the day-t close decision and included from the next session's decision.
- AC-NW-03: Sentiment aggregates at t are computed only from items with `published_at ≤ t`; adding a future item does not change them (part of the leakage tests).
- AC-NW-04: Report contains news coverage statistics (items per instrument, share of sessions with news, first/last dates, sources, import batches).
- AC-NW-05: Switching a sentiment model version creates a new run configuration and hash; an old run's stored sentiment is unchanged.
- AC-NW-06: The zero-news-weight comparison run is generated on user request and differs only by that setting.

---

## 6. Historical data preparation, quality, and universe

### 6.1 What must be downloaded before a backtest
Candles (daily primary; weekly derived; intraday optional), corporate actions (split/bonus/dividend), benchmark series, exchange calendar, instrument metadata with listing/delisting dates where available, fundamentals with filing times (stocks), news (section 5). A pre-run check (`BacktestReadinessCheck`) reports: date range covered vs requested, missing sessions per instrument, listed-before-start count, delisted-in-range count, corporate action coverage, news coverage, benchmark coverage, fundamental coverage. The run starts only if minimum requirements hold (at least the primary timeframe bars for the scope and benchmark, calendar); otherwise the UI lists what is missing and offers download options. Data sources and their limits are in `MASTER_REQUIREMENTS.md` section 5.

### 6.2 Price data quality rules
- **One canonical bar per instrument-session:** adjusted OHLCV is the engine input; unadjusted values kept for tick rounding where available. Split/bonus adjustment is by ex-date with factor stored in corporate actions. If a source contains an unexplained jump > 35% without a corporate action, the bar is flagged `SUSPECT_JUMP`; the engine treats the instrument's data as stale/uncertain for that session (no new entry; open positions use conservative mark) and the report lists it.
- **Missing sessions:** if the exchange calendar says trading day but no bar exists for an instrument, it is a gap. Gaps are never forward-filled or interpolated. Orders cannot fill on a gap; pending orders remain per validity; indicators use the available bars and coverage drops; evaluation uses the next valid bar within the allowed window (prediction spec 12), else VOID with reason. A whole-market gap (all instruments missing) raises `DATA_GAP_MARKET` and pauses new decisions for the session.
- **Zero-volume / circuit bars:** a bar with zero volume or unchanged price at a limit band is a no-trade bar; orders do not fill; stops are still evaluated conservatively (if low ≤ stop, treat stop as hit at the stop price or the band price — choose the worse of stop and band close, documented) and logged.
- **Crypto:** 24/7 UTC daily bars; CoinDCX candles are paginated by time range (max 1,000 candles per request, 100 requests/minute); missing days are gaps; exchange downtime is a gap and blocks fills; pairs with thin history (< minimum bars) are excluded by readiness check.
- **Timezones:** all bars stored UTC with exchange session labels; DST not applicable to India; align benchmark and instrument calendars strictly.

### 6.3 Corporate actions and delisting
- Splits and bonuses: adjusted series continuous; positions adjusted on ex-date (quantity × ratio, average cost ÷ ratio). Pending orders that span an ex-date are cancelled on the ex-date with a logged reason and are re-created only by new signals, because their price levels would be stale.
- Dividends: cash credit on ex-date if the corporate action file includes amount; otherwise a run-level warning `DIVIDEND_DATA_MISSING` and the limitation is shown with estimated impact on total return (small, stated as unknown magnitude).
- Delisting: no new entries once the effective delist date is known from metadata (if only known after the fact, the run uses the data as stored and the warning says delisting metadata may be incomplete); open positions closed at the last available price with `DELISTED` exit reason and a warning that the true recovery may be lower.
- **Survivorship bias:** if the universe is built from instruments listed today (the normal case with free sources), the report must state: "Stocks that delisted or were removed are missing. Results may look better than reality. Survivors tend to do better." A `SURVIVORSHIP_RISK` warning is always attached when this is true; it can never be silently omitted. If a stored universe snapshot with dated membership exists, it is used and the warning reflects its coverage.

### 6.4 Universe and scope definitions
- Universe = explicit list or filter (index, sector, market, liquidity screen) resolved **at each decision time using data available at t** (for example, 20-day average traded value computed from bars ≤ t, listing age at t). Today's list is not used for past dates. Filters are stored in `universe_json` and resolved members per rebalance are stored with each decision.
- Minimum history per instrument at decision time: 200 daily bars for stocks (long-term trend), 120 for crypto; fewer → `INSUFFICIENT_DATA` system state recorded (not a prediction; not counted in accuracy).

### 6.5 Acceptance criteria
- AC-DQ-01: Readiness check lists missing range, gaps, benchmark, news, and fundamental coverage before the run; a run with no benchmark data is blocked with a clear message.
- AC-DQ-02: Missing bars are shown as gaps; no forward-fill appears in inputs or indicators (fixture check).
- AC-DQ-03: A suspect 50% jump without corporate action flags `SUSPECT_JUMP`, blocks new entries that session, and appears in warnings.
- AC-DQ-04: Zero-volume bar produces no fill; pending order follows validity; stop/target evaluation is logged and conservative.
- AC-DQ-05: Pending orders crossing an ex-date are cancelled with a reason and the trade list shows no mispriced fill.
- AC-DQ-06: Survivorship warning is always present when the universe comes from a current listing; never suppressed by config.
- AC-DQ-07: Universe members are resolved per decision time from data ≤ t; a fixture shows a stock entering the universe only after it meets the liquidity screen using past data.
- AC-DQ-08: Crypto pagination downloads the requested range; tests mock the 1,000-candle limit and confirm no truncated series is used silently.

---

## 7. Test scopes, periods, horizons, and walk-forward validation

### 7.1 Test modes
| Mode | What runs | Portfolio | Main outputs |
|---|---|---|---|
| **Single-asset prediction test** | One instrument, chosen dates; pipeline at every session; predictions saved; evaluation at each horizon | None (no orders) | Accuracy, calibration, R-multiples, MFE/MAE for that instrument |
| **Single-asset backtest** | One instrument; pipeline + simulated trading (one long position at a time, risk rules apply) | One-instrument portfolio with full capital | Equity curve vs buy-and-hold and index, trades, metrics |
| **Market-wide prediction scan** | Many instruments (full stored universe, index members, or sector); predictions saved at each session; no orders | None | Accuracy and calibration per instrument, sector, confidence, regime |
| **Entire-market portfolio simulation** | Universe of many instruments in one cash account; selections, ranking, limits, full simulation | One portfolio per currency | Portfolio equity, drawdown, risk-adjusted metrics, trade list, exposure |
| **Walk-forward run** | Sequence of train/test windows; parameters fitted and frozen per window; out-of-sample predictions and/or portfolio stitched together | Optional per window or continuous across test windows | Out-of-sample metrics, per-window table, walk-forward efficiency |
| **Interactive replay** | User-driven single instrument at a time (technical architecture 16) | Isolated replay practice account | Learning summary; not counted in batch results |

All modes use the same kernel, `DataView`, pipeline, and ledger recording. A mode only changes scope (which instruments), what is simulated (predictions only vs portfolio), and how parameters are handled (frozen vs walk-forward).

### 7.2 Single-asset testing
- Inputs: instrument, start date, end date (or "until today"), primary timeframe, horizon(s), settings snapshot, cost preset.
- At each session: pipeline decisions saved; predictions scored at horizon; if trading is simulated, orders follow the plan (BUY fills next open per trigger rule, exits on stop/T1/T2/SELL/PARTIAL SELL/horizon rules). One open position per instrument; no averaging down; BUY MORE only per add rules.
- Report: decision table counts by label, per-label outcome hit rate, average R, MFE/MAE, equity vs buy-and-hold of the same instrument vs index benchmark, drawdown, trade list, and an annotated chart of decisions and fills (no future data in the decision markers; chart timeline is fine because the whole run is finished).
- Minimum for meaningful trading metrics: at least 30 closed trades; otherwise show the low-sample warning (MASTER_REQUIREMENTS 9.1) and confidence intervals.

### 7.3 Entire-market simulation
- **Universe resolution:** at each session (or rebalance date) the universe filter is applied using data at t (section 6.4). Universe sizes up to the full stored stock set (for example, all NSE instruments with downloaded history) or a selected index/sector list; crypto: top-N by 20-day traded value at t within the downloaded set.
- **Daily loop cost control:** the pipeline runs per instrument per session; results are cached by `(instrument, as_of, settings_hash, model_version, data_snapshot_hash)` so repeated/rerun work is fast. A preprocessing pass estimates bar count × instruments; the job checks time and disk budgets and stops with partial results marked `INCOMPLETE` if exceeded.
- **Portfolio:** one INR account for stocks or one USDT account for crypto per run. Starting cash is set by the user (for example ₹100,000 or 1,000 USDT). Limits, ranking, drawdown controls, and costs follow the risk specification exactly. Daily decisions can produce more BUY signals than cash allows: the deterministic ranking (risk spec 9.1) picks ideas; skipped ideas are stored in evidence (`CAPITAL_ALLOCATION_SKIPPED`) and counted in the report (signals skipped for lack of cash).
- **Position handling:** a position is linked to its entry prediction; the working stop, targets, partial exits, trailing, and exit labels act exactly as in paper trading. A new opposing label (SELL/PARTIAL SELL) is executed at next open per rules. A WATCHLIST that triggers becomes a BUY if the next scan confirms and limits allow. HOLD keeps the position.
- **One position per instrument**, no leverage; pending orders reserve cash (risk spec 2.4).
- **Concurrency note:** the simulation is single-threaded in logical time (deterministic); parallel workers may compute pipeline results ahead of time only for inputs fully within the window, but the kernel consumes them strictly in session order and the cache key includes `as_of`; no worker output may alter the decision order.
- **Delisted and changed instruments:** handled per section 6.3; position closed at last available price with `DELISTED`.
- **Reporting:** portfolio metrics plus per-instrument contribution, concentration, exposure by sector/asset, turnover, cash drag (time in cash), and signal-skip statistics.

### 7.4 Multiple historical periods
- The user can define one run with several named periods (for example: "2019 calm", "Feb–Apr 2020 crash", "2021 rally", "2022 rate shock", "2023–2024"). Each period is a separate `backtest_runs` row linked by a `period_group_id`; the report shows each period's full metrics side by side plus a combined stitched out-of-sample result where valid.
- Config, settings, costs, and universe rules must be identical across periods; only dates differ. Changing settings between periods to look better is visible in `config_hash` differences and flagged in the report.
- Minimum period length: 250 trading sessions for stocks, 365 days for crypto, or the run is flagged `PERIOD_TOO_SHORT` and metrics are marked unreliable. A period may be flagged as a known stress regime (regime label recorded from the market-context engine that uses only data at the time).
- The report warns that choosing periods after seeing results is a form of tuning; a period set chosen in advance (or all available history split by calendar years) is the default to reduce that bias. The default period set is calendar years of available history.

### 7.5 Multiple prediction horizons
- Default horizons come from the same settings as live scans (review RV-HZ-01): stocks SWING 10 and MEDIUM 40 trading sessions; crypto SHORT 5, MEDIUM 14, and LONG 45 days. Other values within the ranges in `MASTER_REQUIREMENTS.md` 6.7 are allowed if configured. Each prediction carries exactly one horizon and one stored deadband.
- A run can evaluate **all selected horizons for accuracy** (every prediction scored at its own horizon; hit rate, R, MFE/MAE, calibration reported per horizon).
- A **portfolio simulation executes one horizon per account** (`portfolio_horizon`), because two horizons would give conflicting exits and stops for the same position. Multi-horizon portfolio testing is supported as **shadow accounts**: the starting capital is split equally across the selected horizons (for example 50/50 for 5 and 20 sessions), each account runs independently with its own horizon, and results are reported per account plus combined. No cross-funding between shadow accounts.
- Overlapping predictions: with a daily scan and a 20-session horizon, 20 predictions for the same instrument overlap. Accuracy counts each prediction, but confidence intervals use a time-block bootstrap (block length = horizon) to account for overlap; the report states effective sample caveats. Trading metrics use trades (non-overlapping per instrument), not predictions.

### 7.6 Walk-forward validation
- **Purpose:** test the whole process (chosen settings, calibration, model training) on data it did not see, in the same order reality would.
- **Window generator:** inputs `train_years` (initial train length, default 2 years stocks / 1 year crypto, minimum as configured), `test_months` (test length, default 6 months stocks / 90 days crypto), `step` (advance per window: full test length = rolling non-overlapping tests; or 1 month = sliding), `mode` (rolling fixed-length train or expanding train), `embargo` = at least `max(horizons) + 1` sessions (20 sessions stock / 30 days crypto by default).
- **Per window:** (1) fit/select/calibrate anything learned — model weights, scaler parameters, calibration factors, learned weights — using train labels only, with the embargo gap before the test start; (2) freeze; (3) run the test window; (4) score and store the window's metrics, tuning log, model versions, and hashes. No information from the test window may enter the fit or settings.
- **Aggregation:** stitch the out-of-sample test windows into one out-of-sample prediction set and (when windows are contiguous) one out-of-sample equity curve; report per-window metrics table and combined OOS metrics. **Walk-forward efficiency** = OOS annualized return ÷ mean in-sample annualized return (blank when IS return ≤ 0; shown with a warning for small windows).
- **Failures:** windows lacking minimum training samples are skipped with a logged reason; if fewer than half the planned windows run, the run is `INCOMPLETE` and flagged. Missing model coverage for a window (for example, no calibrated probability) is reported, not hidden.
- **Tuning discipline:** parameter selection happens only inside train windows (grid stored); the same procedure is applied to every window. If the user changes parameters after viewing OOS results and reruns the same window, the new run records `oos_used_flag = 1` and `OOS_REUSED` warning; the old run is kept.
- **Combinatorial purged cross-validation (P2, optional):** purged K-fold with embargo on training sets, combinatorial test path reconstruction; labelled as research-only in the UI.
- **Cost and data note:** every window uses the same cost preset snapshot and dataset hash; if data were downloaded at different times, only the stored dataset is used.

### 7.7 Parameter sweeps and overfitting guard
- A sweep varies declared parameters only inside the in-sample range; all combinations and their in-sample metrics are stored (heat map in report). The chosen set is applied once to the out-of-sample range.
- Guard rules: flag when OOS return < 50% of IS return or OOS return ≤ 0 (overfitting warning); flag when the best in-sample result is an isolated peak (neighbors much worse); flag when OOS trades < 30; show multiple-testing note (many combinations found some good-looking IS result by chance; the report states the number of combinations tried).
- Out-of-sample data is never used to choose the reported parameters without `oos_used_flag` and the warning.

### 7.8 Acceptance criteria
- AC-WF-01: Window generator produces non-overlapping test windows, embargo ≥ max horizon + 1, rolling and expanding modes tested on fixture dates; holiday calendars respected.
- AC-WF-02: A model or calibration fit inside a window records `train_end` before test start − embargo; a window where fit data overlap test fails with `MODEL_LEAKAGE_BLOCKED`.
- AC-WF-03: Stitched OOS equity equals the concatenation of window equity with no overlapping dates; per-window table matches metrics recomputed from its trades.
- AC-WF-04: Changing a parameter after OOS view and rerunning flags `OOS_REUSED` and sets `oos_used_flag`; old run unchanged.
- AC-WF-05: Sweep stores all combinations; OOS evaluation count is one per chosen set; report states combination count.
- AC-WF-06: Multi-period runs refuse mismatched configs across periods or flag them; default period set = calendar years when "all history" chosen.
- AC-WF-07: Multi-horizon run produces accuracy per horizon; portfolio shadow accounts split capital equally and never cross-fund; combined metrics reconcile to the sum of accounts.
- AC-WF-08: Market simulation with 50+ instruments and 250 sessions completes with cached recomputation; deterministic and checkpoint-resumable; skipped-for-cash signals counted.
- AC-WF-09: Confidence interval on overlapping predictions uses time-block bootstrap (fixture with horizon 20 yields wider interval than iid bootstrap).

---

## 8. Simulated portfolio allocation

### 8.1 Rules (same as paper trading and risk spec)
- Single cash account per currency (INR or USDT); starting capital set by the user; no deposits/withdrawals during a run by default (optional scheduled withdrawal test is out of scope for v1).
- Position sizing, stops, targets, partial exits, trailing and breakeven follow `RISK_MANAGEMENT_SPECIFICATION.md` sections 3–9 exactly, using the same functions.
- **Allocation when signals exceed cash or limits:** pass all gates first (risk plan valid, R:R and EV gates, portfolio limits with the candidate set ordered by the risk spec ranking `rr_primary × confidence`, then composite score, then instrument id). Iterate candidates in that order, accept each that passes limits and fits deployable cash, skip the rest with `CAPITAL_ALLOCATION_SKIPPED` evidence. The accepted set is the day's plan; orders are created for the next open.
- **No same-session reshuffling:** a fill happens at next open; the portfolio is marked at each close; new signals are considered at each close.
- **Forced exits:** stop/invalidation/SELL/PARTIAL SELL/target rules. The trade plan does not force an exit at the prediction horizon: a position remains open while the working stop, targets, and invalidation hold, and until a SELL/PARTIAL SELL label or a stop/target hit. The prediction is scored at its horizon regardless. This keeps accuracy evaluation and trading simulation separate, and the report states it.
- **Drawdown controls:** applied to new entries exactly as in risk spec section 12 (de-risk halves risk per trade; pause blocks new entries; hard pause blocks and requires user confirmation which, in a batch run, is simulated as "no new entries until recovery" unless `ignore_drawdown_controls` is set, in which case a warning is attached).
- **Pending orders:** validity rules; cash reserved; cancel on ex-date (section 6.3).
- **End of run:** open positions are marked to the last close (`END_OF_TEST`); the report shows closed-trade metrics and "open positions marked at last close" separately, plus total return including mark-to-market.

### 8.2 Buying, adding, reducing, exiting in simulation
- **BUY** label at close t with trigger met at t+1 open or during t+1 → market order next open (or trigger order) with size computed at t; if the trigger is not met within validity, order expires and the label outcome is evaluated as originally recorded (not as a fill).
- **BUY MORE** adds per add rules if the position is open and limits allow.
- **PARTIAL SELL / SELL** execute at next open, at most the reported units.
- **Stops/targets** evaluated on bars per the plan (intraday bar-level with stop-before-target conservative rule; gap-open fills).
- If a fill cannot happen (no-trade bar, gap, circuit), the order stays pending per validity and the event is logged; a missed exit does not create future information.

### 8.3 Reconciliation and invariants (checked after every run)
- `ending cash = starting cash + dividends + sale proceeds − purchases − all costs − taxes(if enabled) ± corporate action adjustments`; the sum is recomputed from the cash ledger and must equal the final cash within cent tolerance.
- Every fill is linked to a cash-ledger entry and an order; every order has a reason or a linked decision; every trade links to its entry prediction when one exists.
- Open risk and exposure limits were never breached except documented Advanced overrides; no negative cash; quantity never negative; sum of position values + cash = equity at every session.
- Invariant check results are stored with the run (`reconciliation_check = PASS/FAIL`); a FAIL marks the run unusable and shows an error.

### 8.4 Acceptance criteria
- AC-PF-01: Zero-cost buy-and-hold fixture equity equals units × close + cash every session (±₹0.01); zero-cost round trip reconciles cash exactly with the ledger formula.
- AC-PF-02: With 5 BUY signals and cash for 2, the two highest-ranked are filled; skipped ones have `CAPITAL_ALLOCATION_SKIPPED` and the report counts them.
- AC-PF-03: A BUY trigger not met within validity creates no fill; the prediction is still scored as recorded.
- AC-PF-04: Heat, single-name, sector, crypto, and position-count limits hold in the full market simulation; any violation fails the run.
- AC-PF-05: A gap-down open fills the stop at open − slippage; P&L matches hand calculation and exit reason = STOP with gap flag.
- AC-PF-06: Drawdown controls trigger exactly as risk spec fixtures; `ignore_drawdown_controls` run attaches a warning.
- AC-PF-07: Reconciliation always passes on fixture runs; a deliberately corrupt fixture fails with a clear message.
- AC-PF-08: Open positions at end are marked at last close and reported separately from closed trades.

---

## 9. Transaction costs and slippage in backtests

- Costs and slippage are not re-implemented here: the shared `CostModel` and `ExecutionModel` from `RISK_MANAGEMENT_SPECIFICATION.md` sections 13 and 14 are used for every fill and every estimate. Backtest results therefore match paper trading for identical bars and settings.
- **Preset snapshot:** each run stores the cost preset name, version, all components, slippage base bps, liquidity tiers, partial-fill volume cap, and `include_tds` (crypto) flag; `config_hash` covers them. Default presets: India equity delivery (brokerage ₹0 or 0.05% capped ₹20 per side, STT 0.1% both sides, exchange 0.00297%, SEBI 0.0001%, stamp 0.015% buy, GST 18% on brokerage + exchange + SEBI, DP charge option, slippage 0.05% per side) and CoinDCX spot (fee 0.10% per side, slippage 0.10% per side, spread option, TDS 1% on sell proceeds informational unless `include_tds`). All rates are editable presets marked "verify current rates".
- **When costs apply:** on every buy and sell fill of the simulated portfolio (entry, add, partial exit, full exit, stop/target exit, delisting close, end-of-test mark is not a sale so no exit cost is charged, stated in report). Dividend credits have no cost. TDS, when enabled, is a separate `tax` cash-ledger line on crypto sells.
- **Cost stress mode:** optional `cost_stress = ON` runs a second pass (or a shadow account in the same run) with 2× costs and 2× slippage, and the report shows base vs stress results side by side (net return, expectancy, profit factor, drawdown). EV stress follows the prediction spec (EV ≤ 0 under stress caps label at WATCHLIST).
- **Cost reporting in the report:** total costs paid in currency, costs as % of starting capital, costs as % of gross profit, average round-trip cost per trade and per unit, breakdown by component, modeled slippage total, and net vs gross return. The report never shows gross returns as the headline; gross is secondary and labelled.
- **Slippage in results:** fills at next open + slippage (buys), open/stop/target − slippage (sells), gap rules as in risk spec 14.2. The total modeled slippage is reported separately from statutory costs so users see both "fees" and "worse prices".
- **Turnover cost drag:** high-turnover strategies show turnover and cost drag prominently; a warning appears if cost drag exceeds 25% of gross profit or 2% of starting capital per year.
- **No cost-free headline:** a run configured with zero costs is allowed only as an explicit "illustrative, costs off" setting with a red banner in the report; the default is costs on.

Acceptance:
- AC-BC-01: Round-trip stock fixtures match the hand-computed reference within ₹0.05; total costs equal the sum of fill cost breakdowns.
- AC-BC-02: `include_tds` ON creates a separate tax ledger line on crypto sells; OFF shows TDS in the tax summary only; totals reconcile both ways.
- AC-BC-03: Cost stress shadow run doubles costs and slippage and reports base vs stress; base results unchanged.
- AC-BC-04: Zero-cost mode requires the explicit flag and shows the warning banner; a config without the flag defaults to the preset.
- AC-BC-05: Changing a preset rate creates a new version; old runs keep their stored preset snapshot and hash.
- AC-BC-06: Backtest fills for a fixture bar sequence equal paper-trading fills for the same bars, settings, and orders (shared ExecutionModel test).

---

## 10. Benchmarks

### 10.1 Benchmark set (per run)
| Benchmark | Definition | Use |
|---|---|---|
| **Cash** | 0% (or user-set cash yield; default 0) | Shows whether risk was worth taking |
| **Market index** | Stocks: NIFTY 50 price series from stored data (user can select another stored index, e.g., NIFTY 500, sector index). Crypto: BTC/USDT daily closes, or a configured proxy if absent (clearly labelled). Index returns use closes; no trading costs; dividends included only if the data source provides a total-return series (stated). | Primary opportunity-cost comparison |
| **Equal-weight universe** | Buy every instrument in the run's universe at the first session's next open in equal weights, rebalanced monthly at next open, same `ExecutionModel` costs and slippage; delisted instruments handled per 6.3 | Fair "did selection beat just owning the list?" comparison |
| **Buy-and-hold instrument** (single-asset only) | Buy at first session next open, hold to end, same costs | Did timing/decisions add value over just holding it? |
| **Exposure-matched index** | Index return scaled by the portfolio's average exposure (share of sessions invested); labelled as a rough approximation | Shows how much of the result is simply from being invested |

- Benchmarks use the same date range, currency, and session marks as the run. If benchmark data is missing for part of the range, the comparison is limited to the common range and the gap is stated; a run cannot use a benchmark with < 90% session coverage without a warning.
- **Excess return** = portfolio total return − benchmark total return over the same window; annualized excess uses the same conventions (252/365). The headline comparison is against the market index and the equal-weight universe, after costs, with the benchmark's own cost treatment stated.
- **Information ratio** = annualized mean daily (portfolio return − benchmark return) ÷ annualized tracking-error (standard deviation of daily differences); shown for the primary benchmark when ≥ 60 sessions, else "not enough data".
- Optional P2: beta and alpha (OLS of daily excess returns vs benchmark, intercept annualized) with clear "estimate, unstable in short samples" labels; up-capture/down-capture ratios.
- **Honest note in report:** "A benchmark is what you could have earned by simply holding that index or list. Beating it in the past does not mean the App will beat it in the future."

Acceptance:
- AC-BM-01: Index benchmark series is date-aligned to the portfolio sessions; missing benchmark days are gaps, not carried forward silently.
- AC-BM-02: Equal-weight benchmark uses the same cost model and next-open rule; a fixture reconciles its return by hand.
- AC-BM-03: Exposure-matched index equals index return × average exposure for a fixture; label visible.
- AC-BM-04: Excess return and information ratio match fixture calculations; IR hidden below 60 sessions.
- AC-BM-05: Benchmark coverage below 90% triggers a warning and limits comparison to common range.
- AC-BM-06: Report states whether each benchmark includes costs and dividends.

---

## 11. Metrics and reporting definitions

All metrics are computed by pure functions from stored fills, equity marks, and prediction outcomes, and are stored in `backtest_metrics` with subset `ALL`, `IN_SAMPLE`, `OUT_OF_SAMPLE`, or `BENCHMARK`. Annualization: 252 sessions for stocks, 365 days for crypto. Risk-free rate: default 0%, configurable and shown; when 0%, Sharpe is labelled "return per unit of total movement (risk-free rate set to 0)". A metric that cannot be computed is shown as "not enough data" with the reason, never as 0.

### 11.1 Prediction accuracy (from saved predictions and outcomes)
| Metric | Definition | Notes |
|---|---|---|
| Counts | Predictions by label, WIN/LOSS/NEUTRAL/VOID and status | Always shown; VOID with reasons |
| Hit rate (per label) | WIN ÷ (WIN + LOSS), NEUTRAL and VOID excluded | Wilson 95% interval; low-sample warning if denominator < 30; time-block bootstrap for overlapping horizons |
| Neutral rate | NEUTRAL ÷ (WIN + LOSS + NEUTRAL) | Shows how often nothing decisive happened |
| Direction accuracy (forecasts) | Correct UP/DOWN/FLAT calls vs stored deadband | Baselines side by side (random walk, drift, buy-and-hold up-rate) |
| Calibration | Predicted probability vs realized target-before-stop frequency: reliability bins, Brier score, ECE | Only where probability was present; sample counts per bin |
| Average R and expectancy | Mean return in R of actionable predictions after their outcome; expectancy = mean R of closed trades (section 11.2) | MFE/MAE in R also reported |
| Improvement over base rate | Hit rate minus the base rate of the same move occurring without any signal (for example, share of all 20-session windows that hit +band) | Plain sentence: "Signals hit 58% vs 41% for any random day" |
| Trigger rate (WATCHLIST) | Share of WATCHLIST items whose trigger hit; post-trigger outcomes tracked separately | WATCHLIST never counted in directional hit rate before trigger |
| Ignored movers | Count list of IGNORE/NO TRADE instruments that later moved beyond the mover threshold (+15% stocks in 20 sessions, +25% crypto in 30 days) | Review list only, not hit/miss |
| Confusion matrix | Predicted label/direction vs realized bucket | Displayed with counts; percentages only when ≥ 30 per cell else counts |

### 11.2 Profitability (from simulated trades and equity)
| Metric | Definition |
|---|---|
| Total return (net) | (ending equity − starting capital) ÷ starting capital × 100; ending equity includes open positions marked at last close; the report also shows the return from closed trades only and the unrealized part separately |
| Gross return | Same with zero costs and zero slippage, marked illustrative only |
| CAGR | (ending ÷ starting)^(periods per year ÷ number of periods) − 1; shown when the window ≥ 90 days, else labelled "conditional on a short period" |
| Net P&L | Ending equity − starting capital; also gross P&L, total costs, total slippage |
| Number of trades | Closed trades (entry to full exit); partial exits tracked within the trade |
| Win rate | Winning closed trades ÷ closed trades (net of costs, break-even trades counted as neither; ties stated) |
| Average win / average loss | Mean net P&L (and in R) of winners and losers |
| Payoff ratio | Average win ÷ average loss (absolute) |
| Profit factor | Gross profit ÷ gross loss (net of costs); "no losing trades" shown instead of infinity |
| Expectancy in R | Mean R multiple of closed trades net of costs; also in currency per trade |
| Largest win / loss | In currency and R |
| Average holding period | Sessions (and calendar days) from fill entry to full exit |
| Exposure % | Share of sessions with at least one open position |
| Time in cash | 1 − exposure |
| Turnover | Total traded value (buys + sells) ÷ average equity |
| Costs drag | Total costs and slippage ÷ starting capital; and ÷ gross profit |

### 11.3 Drawdown
- **Equity series:** marked at every session close using last valid close per holding; crypto includes weekends.
- **Drawdown % at t** = (peak equity up to t − equity at t) ÷ peak equity up to t × 100.
- **Max drawdown (MDD %)** = largest peak-to-trough fall; **MDD in currency** also shown; **peak date, trough date, drawdown duration** (peak to recovery, or "ongoing" to end of run), **longest drawdown length**, **current drawdown** at end, **number of distinct drawdowns ≥ 5%**, and **average recovery sessions**.
- **Drawdown curve** stored in the equity Parquet and shown in the report with benchmark drawdown alongside; drawdown is reported gross-of-nothing / net-of-costs (equity is after costs), stated.
- Drawdown controls were either active or not; the report states which and shows the control state timeline (soft/de-risk/pause/hard pause periods).

### 11.4 Risk-adjusted returns
| Metric | Formula (daily returns r_t from equity marks; N = 252 stocks, 365 crypto) | Requirements / notes |
|---|---|---|
| Annualized volatility | stdev(r_t) × √N | Sample standard deviation; needs ≥ 20 returns |
| Sharpe ratio | (mean(r_t) − rf_daily) ÷ stdev(r_t) × √N | ≥ 60 returns for display, else "not enough data"; rf default 0 and shown |
| Sortino ratio | (mean(r_t) − MAR_daily) ÷ downside deviation × √N, where downside deviation uses only returns below MAR (default MAR = rf, i.e., 0) | Needs ≥ 5 negative-excess observations; else "not enough data" |
| Calmar ratio | CAGR ÷ |MDD%| (annualized return over 3 years when available, else full-period CAGR with short-window label) | Blank when MDD = 0 or window < 90 days |
| Information ratio | Annualized (portfolio − benchmark daily return) mean ÷ tracking error | Primary benchmark; ≥ 60 sessions |
| Walk-forward efficiency | OOS annualized return ÷ mean IS annualized return (per window) | Only for walk-forward runs; blank when IS ≤ 0 |
| Ulcer index (P2) | RMS of drawdown series | Optional |

### 11.5 Statistical honesty rules
- Every rate and average shows its sample count; buckets with < 30 observations show the warning icon and confidence interval, never a bare percentage as a headline.
- Confidence intervals: Wilson for proportions, time-block bootstrap for overlapping-horizon metrics, bootstrap for mean R when sample ≥ 30 (simple seeded bootstrap).
- Comparisons between strategies or periods include a note that differences within noise are not proof; no significance claim without a stated test (for example bootstrap or binomial sign test on daily differences).
- Metrics computed on different date ranges are never compared in the same table without showing both ranges.
- **Headline block:** total return (net), max drawdown, hit rate with interval, number of trades, benchmark excess return, cost drag, plus warning badges. The report shows the summary in plain words: for example, "₹100,000 became ₹107,400 after costs over 2 years. The worst fall from a peak was 8.2%. The index returned 9.1% over the same time. 42 trades, which is a small sample."
- **Never:** annualized return from < 90 days shown without the short-period label; Sharpe without ≥ 60 returns; hit rate without counts; backtest shown without cost assumptions, warnings, and the "past is not a promise" statement.

### 11.6 Acceptance criteria
- AC-MT-01: Hand-computed fixtures verify total return, CAGR, MDD (peak/trough/duration), Sharpe, Sortino, Calmar, profit factor, expectancy, exposure, turnover, and cost drag within tolerance 0.01 or ₹0.01 as appropriate.
- AC-MT-02: Metrics needing more data show "not enough data" with reasons (Sharpe < 60 returns, Calmar with MDD 0, IR < 60 sessions, profit factor with no losses).
- AC-MT-03: Hit rate with 20 outcomes shows low-sample warning and Wilson interval; displayed percentages match fixture.
- AC-MT-04: Risk-free rate setting changes Sharpe and is shown in the report; default 0 labels the ratio correctly.
- AC-MT-05: Cost drag and gross vs net return tie to the sum of fills and the cost ledger.
- AC-MT-06: Report headline includes net return, MDD, hit rate with interval, trades, benchmark excess, cost drag, and warning badges; plain summary matches computed values.
- AC-MT-07: Overlapping 20-session predictions produce block-bootstrap intervals; changing future outcomes does not alter earlier stored intervals for already-scored windows (recomputed intervals use only available outcomes).
- AC-MT-08: Monthly returns table sums to total return; R-multiple distribution counts tie to the trade list.

---

## 12. Jobs, storage, APIs, and the beginner report

### 12.1 Job lifecycle and resource guards
- States: `QUEUED → RUNNING → DONE | FAILED | CANCELLED | INCOMPLETE`; `PAUSED` (user) and `INCOMPLETE` (budget exceeded).
- Before queuing, an estimator uses instruments × sessions × pipeline cost (measured per-instrument timings from recent scans and model runtimes) to show an expected time range and disk use; a run above the configured budget needs confirmation (for example, > 2 hours or > 2 GB).
- Progress is reported per processed session/month and per stage (decisions, scoring, metrics); the user can pause, resume, or cancel from the Jobs panel; checkpoints (every N sessions plus at session boundaries for long runs) allow resume after app restart. Cancel keeps partial results marked `CANCELLED` with no metrics presented as final.
- Only one heavy backtest job runs at a time on the reference laptop (configurable); other jobs queue. Kronos-based runs show the CPU-time warning from `AI_MODELS_SPECIFICATION.md`.
- Idempotency: a run is identified by `config_hash` (config, settings, data snapshot hash, code/formula/model versions, preset versions); submitting the same hash returns the existing completed run or reuses its cached decisions unless the user explicitly asks for a fresh rerun.

### 12.2 What is saved (maps to `DATABASE_SCHEMA.md` 5.12)
- `backtest_runs`: name, strategy type, frozen strategy JSON, universe JSON, market, timeframe, dates, initial capital, currency, cost preset, split JSON, status, progress, warnings JSON, `config_hash`, `data_snapshot_hash`, code/formula/model versions, settings snapshot hash, summary metrics JSON, Parquet paths, `oos_used_flag`, period group id if applicable.
- `backtest_trades`: one row per closed trade (and per partial exit as a fill record in the trades Parquet; the SQLite table stores the round-trip summary) with costs, cost breakdown, gross/net P&L, return %, R multiple, MFE/MAE, exit reason, linked prediction id, entry/exit bar times.
- `backtest_metrics`: metric code, value, unit, subset (ALL / IN_SAMPLE / OUT_OF_SAMPLE / BENCHMARK).
- `backtest_events`: warnings, resume, cancel, parameter overrides, OOS reused, reconciliation results.
- Parquet outputs per run: decisions (instrument, session, label, rule id, reason codes, scores, inputs hash, snapshot hash), equity curve per account (cash, invested, equity, exposure, open risk, benchmark values), per-fill ledger, per-prediction outcomes.
- Predictions, recommendations, snapshots, events, and forecast rows in the shared ledger tables with `context = BACKTEST` and `source_run_id = run_id`; outcomes in `outcomes` linked by prediction id. They are append-only and never edited; deleting/archiving a run keeps the ledger rows and only hides the run from the active list, with a note.

### 12.3 APIs (summary)
- `POST /api/backtests` — create/queue run (config validated; readiness check returned if data is missing).
- `GET /api/backtests`, `GET /api/backtests/{id}` — list/status/progress/warnings.
- `POST /api/backtests/{id}/pause|resume|cancel` — job controls.
- `GET /api/backtests/{id}/report` — report JSON/HTML sections; `GET /api/backtests/{id}/export?format=csv|html` — trade list, decision list, prediction list, full report.
- `GET /api/backtests/{id}/decisions?instrument=&from=&to=` — paginated decision list for inspection; `GET /api/backtests/{id}/comparison/{other_id}` — side-by-side comparison (allowed only with visible differences in hashes/ranges).
- `POST /api/backtests/estimate` — time/disk estimate before running.
- All responses include run status, hashes, and warning list. Errors use the standard envelope with plain messages and machine codes (`MODEL_LEAKAGE_BLOCKED`, `FUTURE_INPUT_DETECTED`, `READINESS_FAILED`, `BUDGET_EXCEEDED`, `RECONCILIATION_FAILED`).

### 12.4 Report and beginner presentation
- **Report sections:** (1) plain summary block (what was tested, dates, capital, horizon(s), net return, max drawdown, hit rate with interval, trades, benchmark comparison, cost drag, warning badges); (2) warnings as first-class cards (survivorship, missing news, low sample, OOS reused, anachronistic model, dividend data missing, data gaps); (3) headline metrics grid with tooltips; (4) equity curve with benchmark and drawdown curve; (5) prediction accuracy by label/horizon/confidence; (6) trade list with reasons and links to the saved prediction records; (7) decision timeline with explanations for a sample of dates (including 25 Feb 2022 for the XYZ example); (8) walk-forward per-window table when applicable; (9) cost breakdown and stress comparison; (10) assumptions and data notes (snapshot hash, preset versions, ranges, calendars); (11) "what this does not tell you" block.
- **Fixed honesty lines** in every report: "This tests the past with rules fixed in advance. It does not predict the future. Backtest results are usually better than live results, even with these checks." and "All results include estimated costs and slippage. Real fills can be worse."
- **Plain terms:** "hit rate" = how often a BUY call reached a target before its stop; "drawdown" = the fall from the highest value to the lowest point after it; "benchmark" = what you could have had by simply holding the index; "Sharpe" = return compared with how much the value jumped around; "expectancy in R" = average gain or loss per trade measured in units of the risk taken.
- **Chart with decisions:** markers show label and date; clicking opens the saved explanation exactly as recorded. Future data ends at the run end; the chart is a finished record, not a live signal.
- **Local only:** all runs, reports, and exports stay on the user's computer; no external upload.
- **Beginner wizard:** choose "Test one stock/coin" or "Test the whole market", pick from stored date presets (last 1 year, last 3 years, a chosen period, or walk-forward with defaults), pick horizon (default), leave costs on by default, see the estimate, run. Advanced options (settings, presets, sweeps, splits, horizons, shadow accounts) are under Advanced.

Acceptance:
- AC-RT-01: Report contains all 11 sections, fixed honesty lines, and warning cards; a run with survivorship risk shows the warning card.
- AC-RT-02: Every headline number in the plain summary equals the stored metric within rounding; the decision timeline shows the stored explanation verbatim.
- AC-RT-03: Cancel keeps partial results marked `CANCELLED`; resume after a simulated restart continues from the last checkpoint and produces identical results as an uninterrupted run.
- AC-RT-04: Submitting the same config hash reuses or reports the existing run; a fresh rerun with identical inputs yields identical hashes and metrics.
- AC-RT-05: Export CSV/HTML works locally, contains the trade list with costs and reasons, and includes the report footer with hashes.
- AC-RT-06: A budget-exceeded run stops with `INCOMPLETE` and says which budget was hit.

---

## 13. Testing strategy

1. **Unit fixtures:** small hand-checkable OHLCV datasets for costs, fills, stops, targets, partial exits, trailing, corporate actions, calendar holidays, gap fills, no-trade bars, reconciliation.
2. **Golden end-to-end fixture:** a small 3-instrument, 120-session dataset with a known scripted sequence (including the 25 Feb 2022 style holiday trace) stored with expected decisions, fills, equity rows, and metrics; any change in outputs requires an explicit version bump and review.
3. **Leakage suite (mandatory in CI):** future-perturbation invariance, truncation equivalence, shuffled-future, `FutureDataError` checks, model cutoff refusal, calibration-time check, static checks, cheat-canary.
4. **Equivalence tests:** backtest decision at (instrument, bar) = live pipeline decision on the same stored snapshot; backtest fill = paper fill for same orders/bars/settings; interactive replay = backtest decision.
5. **Determinism tests:** two runs with same config produce byte-identical decisions/equity/metrics CSVs (or decimals identical within rounding) and the same hashes.
6. **Reconciliation tests:** cash/equity/positions invariants after every fixture run; deliberate corruption fails.
7. **Performance smoke tests:** 50 instruments × 500 sessions with cached pipeline stubs completes within the reference budget; full-market estimate logic tested.
8. **Property tests (P1):** for random valid trades, equity change equals sum of P&L minus costs; limits never breached; stop distance never below noise floor; R multiples consistent with fills.
9. **Model integration tests:** walk-forward with a stub model verifies train_end/embargo; a model that predicts future returns (cheat stub) is blocked or fails the invariance test.
10. **Report tests:** every required metric appears; "not enough data" paths; banned words; honesty lines; small-sample warnings.

- AC-TS-01: all suites pass in CI on fixture data.
- AC-TS-02: the cheat-canary fails as designed.
- AC-TS-03: the golden fixture matches stored expectations.
- AC-TS-04: equivalence and determinism tests pass.
- AC-TS-05: no test depends on live network access.

---

## 14. Requirements and traceability

### 14.1 Requirements (FR-BT)
- FR-BT-01 (P0) Implement `DataView(as_of)` with known-at filtering for every input type and `FutureDataError` guards; kernel guard before each decision.
- FR-BT-02 (P0) Implement the replay kernel with session order: corporate actions, open fills, trigger evaluation, prediction scoring, close decisions, mark-to-close; calendar-driven sessions; 25 Feb 2022 example trace as a test.
- FR-BT-03 (P0) Persist all backtest predictions, recommendations, snapshots, events, and outcomes in the shared append-only ledger with `context=BACKTEST` and isolation from live scoreboards.
- FR-BT-04 (P0) Reuse the live pipeline, risk engine, decision table, explanation builder, cost model, and execution model; no separate strategy logic for recommendation mode.
- FR-BT-05 (P0) Implement single-asset testing, market-wide prediction scan, and entire-market portfolio simulation with allocation ranking and limits.
- FR-BT-06 (P0) Implement multi-period runs (default calendar years), per-period reports, and config consistency flags.
- FR-BT-07 (P0) Implement multi-horizon prediction scoring per horizon with overlapping-prediction block bootstrap; single-horizon portfolio or equal-split shadow accounts.
- FR-BT-08 (P0) Implement walk-forward validation: window generator with embargo, per-window fit/freeze/test, stitched OOS results, walk-forward efficiency, OOS reuse flags, sweep guards.
- FR-BT-09 (P0) Implement leakage tests (future-perturbation invariance, truncation, model cutoff, calibration cutoff, static checks, cheat-canary) in CI.
- FR-BT-10 (P0) Implement historical news coverage reporting, point-in-time filtering, `NEWS_WINDOW_UNAVAILABLE` labelling, zero-news-weight comparison run, and optional imports with batch versioning.
- FR-BT-11 (P0) Implement data readiness checks, gap and no-trade handling, corporate actions, delisting, suspect jump flags, and mandatory survivorship warning.
- FR-BT-12 (P0) Implement cost and slippage application with preset snapshots, cost stress mode, TDS option, and cost drag reporting.
- FR-BT-13 (P0) Implement benchmark set (cash, index, equal-weight universe, buy-and-hold instrument, exposure-matched index), excess return, and information ratio.
- FR-BT-14 (P0) Implement all metrics: prediction accuracy (hit rate with Wilson interval, calibration, base rate lift, confusion matrix, MFE/MAE), profitability, drawdown, risk-adjusted returns with sample requirements, and plain-language headline.
- FR-BT-15 (P0) Implement jobs with estimates, progress, pause/resume/cancel, checkpoints, budgets, config hash dedupe, reconciliation invariants, and local report/CSV export.
- FR-BT-16 (P1) Implement parameter sweeps (in-sample only, stored grids), zero-news comparison, and optional import batches.
- FR-BT-17 (P2) Implement combinatorial purged cross-validation, beta/alpha/capture ratios, and Ulcer index.
- FR-BT-18 (P0) Implement the mandatory honesty lines, warnings as first-class report cards, and "what this does not tell you" block.

### 14.2 Traceability
| Area | Section | Also in |
|---|---|---|
| Replay loop and clock | 3 | MASTER 9.1–9.2; TECH 15, 16 |
| Point-in-time rules, leakage prevention, tests | 4 | MASTER 9.1; AI spec 13 |
| Historical news availability | 5 | MASTER 5, 9.2; TECH 16.1 |
| Data preparation, quality, universe, survivorship | 6 | MASTER 5, 9.1; DATABASE 6 |
| Single-asset, market-wide, multi-period, multi-horizon, walk-forward | 7 | MASTER 9.1; TECH 15.2 |
| Simulated portfolio allocation | 8 | Risk spec 8–10, 12 |
| Costs and slippage | 9 | Risk spec 13–14; MASTER 9.1 |
| Benchmarks | 10 | MASTER 9.1 |
| Metric definitions | 11 | MASTER 9.1, 10.3 |
| Jobs, storage, APIs, report | 12 | TECH 15.3; DATABASE 5.12 |
| Testing | 13 | MASTER 17 |
| Requirement list | 14 | — |
| Decision labels and outcomes | prediction spec 10, 12; risk spec 16 | change note CN-01 |

**End of HISTORICAL_BACKTESTING_SPECIFICATION.md**

