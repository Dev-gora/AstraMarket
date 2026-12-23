# TESTING_AND_VALIDATION_SPECIFICATION — Component Tests, Model Validation Gates, Leakage Detection, and Release Quality

Version: 1.0
Date: 2026-12-17
Status: Draft for design review
Companions: `MASTER_REQUIREMENTS.md` (sections 17, 19, 20), `PREDICTION_ENGINE_SPECIFICATION.md`, `RISK_MANAGEMENT_SPECIFICATION.md`, `HISTORICAL_BACKTESTING_SPECIFICATION.md`, `PAPER_TRADING_SPECIFICATION.md`, `API_INTEGRATION_SPECIFICATION.md`, `UI_UX_SPECIFICATION.md`, `SECURITY_AND_LOCAL_STORAGE_SPECIFICATION.md`, `AI_MODELS_SPECIFICATION.md`, `DATABASE_SCHEMA.md`

---

## 1. Purpose, principles, and the "no unvalidated predictions" rule

This document specifies how every part of the App is tested and how predictions and models are validated before the App presents them as reliable. It turns the acceptance criteria spread across all specification documents into one test plan with measurable gates.

### 1.1 Principles
1. **Evidence before claims.** A test must show the behaviour. A feature is not done because code exists; it is done when its acceptance tests pass and its traceability row is complete.
2. **No live network in the default test run.** Tests use checked-in fixtures, a fixture HTTP server, a fake clock, and deterministic seeds. Tests that call real providers are tagged `live`, need an explicit flag, and never run in CI or as a quality gate.
3. **Test the real code paths.** Backtests, replay, paper trading, the risk calculator, and the live pipeline share functions, so tests compare their outputs for equality instead of testing look-alikes.
4. **Tests must be able to fail.** Every critical rule (risk math, leakage, ledger, credentials, validation gates) has a "canary" test that plants a deliberate violation and confirms the suite catches it.
5. **Deterministic and reproducible.** Identical fixtures, seeds, settings, and versions produce identical decisions, fills, metrics, and explanations. Flaky tests are defects, not noise; a quarantined test needs an owner and a deadline.
6. **Measurable gates.** Each section lists acceptance criteria (ACs) with numbers, tolerances, and pass conditions. Release requires the gates in section 18.
7. **Honest failure reporting.** A failing test blocks the release. Expectations are never weakened or tests skipped to make a build pass; the cause is fixed or the requirement is formally changed with a new version.

### 1.2 Rule: the App must never present unvalidated predictions as reliable investment recommendations

A **validated prediction** is one that meets all of these:
- It comes from a registered, versioned source: a deterministic rule component (technical, fundamental, sentiment, fusion, decision table, risk, baselines) with passing tests, or a learned model (classical ML, Kronos variant) that has completed its validation lifecycle (section 8).
- Its inputs passed data gates (freshness, minimum history, quality) at decision time.
- Its probability is shown only with a stored calibration version and at least 30 scored outcomes for that calibration scope; its EV is shown only next to such a probability.
- Its model (if learned) passed the skill and calibration gates on unseen data or live outcomes, is not in `UNVALIDATED`, `PROBATION`, `DEGRADED`, or `SUSPENDED` status for the weight it claims, and is not the sole basis of an actionable label.
- Its explanation, risk numbers, costs, gap warning, data timestamp, and disclaimer are present and pass the banned-word and slot checks.

Presentation rules enforced by code, UI, and tests:

| State of a prediction or model | What the App may show | What it must never do |
|---|---|---|
| Learned model installed but not yet validated (no gate passed) | Model card with \"Experimental — not validated\" tag; any forecast shown only in an \"Experimental\" panel with its limits; weight = 0 in fusion | Contribute to BUY / BUY MORE / SELL; show a calibrated probability; appear as a reason on an actionable card |
| Model in `PROBATION` (gate passed on limited evidence) | Contributes only at its capped weight; \"Probation — limited evidence\" tag; scoreboard link | Exceed the cap (for example Kronos 25–30% of the ML weight); receive HIGH conviction alone; become the deciding reason for BUY |
| Model `VALIDATED` | Normal contribution within weights and caps; status and version shown | Hide its measured error rates or claim future accuracy |
| Model `DEGRADED` / skill gate failed | Weight auto-zeroed; banner explains why; last scoreboard shown | Still influence labels or probability |
| Model `SUSPENDED` / missing / corrupt | Module coverage = 0; reasons shown | Crash a scan or silently substitute another model |
| Deterministic rule components (technical, fundamental, sentiment, fusion, risk, baselines) | Full use as specified, with version and formula version stored | Bypass data gates, tests, or version bumps |
| Rule component with low data coverage (no news, old fundamentals) | Reduced coverage and confidence penalty; plain reason | Fill in missing data or keep confidence high |
| Any prediction with stale or insufficient data | `DATA_STALE`, `INSUFFICIENT_DATA`, `DATA_UNAVAILABLE` system state | Show BUY / BUY MORE; show risk numbers as current |
| Any probability without calibration version or < 30 outcomes | Nothing; break-even win rate and \"The App cannot estimate your chance of success here yet\" | Show a probability, percentage chance, or EV |
| Backtest-only evidence | Backtest report, clearly separated from the live ledger; flags such as survivorship, no-news, anachronistic model | Promote a model to live champion on backtest results alone, or mix backtest outcomes into live scoreboards |
| Paper or replay results | Practice reports labelled simulated | Describe them as real or repeatable |

- **Enforcement:** the fusion and prediction stages refuse non-zero weights for models in blocking states (code-level gate); the explanation builder and UI render only states permitted above; the API never returns probability/EV without calibration metadata; the tests in section 8.6 and ACs AC-TV-GATE-01–12 prove each row. A release cannot ship if any gate test fails or if the validation enforcement is disabled by default.
- **Language:** no wording may imply reliability that is not measured. \"Validated\" itself is an internal lifecycle word; user-facing text says what was measured (\"this model was right about 52% of the time on 40 recent cases; the sample is small and results vary\").

---

## 2. Test strategy, levels, environments, and tooling

### 2.1 Test levels
| Level | Scope | Speed target | Runs in CI | Examples |
|---|---|---|---|---|
| **Unit** | Pure functions and small modules in isolation | Full unit suite ≤ 3 min | Every change | Indicators, costs, R:R, decision table rows, parsers, formatting, templates |
| **Contract** | Adapter interfaces, API schemas, data DTOs, schema migrations | ≤ 2 min | Every change | Adapter fixtures, OpenAPI contract diff, DTO validation, schema round-trip |
| **Integration** | Several modules and real SQLite/Parquet on fixtures: ingest → scan → decision → ledger → evaluate → scoreboard; order → execution → cash → positions; backup → restore | ≤ 8 min | Every change (fast subset) and nightly (full) | Pipeline fixtures, paper lifecycle, backup round trip |
| **Property / adversarial** | Randomized and hostile inputs | ≤ 5 min | Every change (seeded fast set); nightly (wide fuzzing) | Invariants in risk math, archive attacks, malformed provider payloads |
| **End-to-end (UI)** | Fixture-backed local web build driven by a browser test runner through critical flows | ≤ 10 min | Every change (critical flows); nightly (full) | Onboarding → scan → recommendation → explanation → practice trade → backup; replay; assistant |
| **Performance / load / soak** | Reference laptop profile benchmarks and long runs | Hours | Nightly (short) and release (full) | Scan time, replay step, backtest runtime, 8-hour soak, memory growth |
| **Manual acceptance** | Scripted human scenarios (MASTER section 20 S1–S14) and usability/comprehension sessions | Release cycle | Release gate | Beginner comprehension (G1), screen-reader pass, cross-machine restore |

### 2.2 Test environments and fixtures
- **Reference environment:** 4-core CPU laptop, 8 GB RAM, SSD, Windows 11 primary; CI nightly also runs on Linux. Performance numbers are recorded with hardware and OS details and compared against the recorded baseline on the same class of machine.
- **Fixture HTTP server:** replays recorded provider fixtures by URL and scenario (success, 429 with `Retry-After`, 500, timeout, malformed JSON/CSV/XML, empty body, schema change, slow response) so adapters and jobs run against a real socket locally without internet.
- **Fake clock:** injectable `ClockPort` and market calendar controlling \"now\", session boundaries, holidays, and timezone edges; crypto day boundaries at 00:00 UTC; IST 15:30 close; no test depends on wall-clock date.
- **Fixture data sets:** (a) `base300` — 300-bar synthetic OHLCV with hand-computed indicator values; (b) `events` — split, bonus, dividend, gap, flat series, spike, missing days, zero volume, duplicate timestamps, invalid rows; (c) `filings` — 5 sample XBRL/filings (bank, NBFC, manufacturer, loss-making company, missing-field company); (d) `news20` — RSS fixture with duplicates, name false positives, and timestamps at boundaries; (e) provider fixtures for NSE bhavcopy (UDiFF and legacy), NIFTY index CSV, BSE, Yahoo, CoinDCX candles/tickers/markets/details, CoinGecko, GDELT, RSS feeds; (f) `golden_backtest` — small multi-instrument, multi-year dataset with hand-verified trade list, equity curve, and metrics; (g) `crash400` — 400-session randomized seeded dataset for soak/property tests; (h) stub model outputs for ML/Kronos wrapper tests; (i) synthetic replay sessions including the 25 Feb 2022 holiday trace. All fixtures are synthetic or clearly licence-safe; no licensed data or real credentials are stored in the repository; fake credential constants use obvious placeholder prefixes.
- **Determinism controls:** fixed seeds for every stochastic component (Kronos sampling, bootstrap, synthetic data generators), frozen settings snapshots, pinned dataset hashes, and pinned code/formula/model versions per fixture.
- **Data isolation:** each test gets a fresh temporary data folder; no test touches the user's real data folder; tests assert cleanup.

### 2.3 Tooling
- Python: `pytest` (core test runner), `pytest-cov` (coverage), `hypothesis` (property tests), `freezegun`/custom clock (time), `monkeypatch`/`pytest-httpserver` or `respx` (network mocks), Playwright for UI E2E against the fixture-backed local server (test-only dependency), `axe-core` accessibility checks in E2E, `mutmut` or `cosmic-ray` for mutation testing of critical modules, `gitleaks`/`detect-secrets` for credential scanning, `pip-audit` for dependency checks.
- No production dependency is added for testing; test-only dependencies live in the `dev` dependency group and are not needed by users.

### 2.4 Traceability and test IDs
- Every acceptance criterion in every specification has an ID (for example `AC-RM-*`, `AC-TV-*`). A traceability matrix maps each FR and AC to one or more automated tests or a named manual script. A CI check fails if a P0 requirement or AC has no mapped test or script.
- Test names include the spec AC id, for example `test_ac_tv_rk_01_stop_selection_wider_candidate`. Test reports list unmapped ACs.

### 2.5 Acceptance criteria
- AC-TV-ST-01: The default test run (unit, contract, fast integration, seeded property, critical E2E) completes in ≤ 15 minutes on the reference machine with no live network access (network-blocking fixture confirms zero outbound calls).
- AC-TV-ST-02: Every P0 FR and AC in P0 specifications maps to at least one automated test or manual script; the CI traceability check fails if a mapping is missing.
- AC-TV-ST-03: Tests use temporary data folders and leave no files outside them; running the suite does not read or modify a real user data directory.
- AC-TV-ST-04: A deterministic-seed test runs the same fixture suite twice and gets identical decisions, metrics, and archives (hash comparison).
- AC-TV-ST-05: Flaky tests are detected by a rerun policy (failed tests rerun once on PR); a test that passes only on rerun is reported and quarantined with an owner and a 14-day fix deadline; release fails if any quarantined P0 test remains.
- AC-TV-ST-06: Contract tests compare the OpenAPI schema and REST/SSE payload shapes against fixtures; a breaking change without a version note fails CI.

---

## 3. Unit testing by component

### 3.1 Coverage and quality targets (measurable)
- **Line and branch coverage ≥ 85%** on calculation-critical modules: `core/formulas/` (indicators, costs, risk math), decision table, probability/calibration/EV, outcome evaluator, backtest metrics and execution model, paper ledger, backup manifest/checksum logic.
- **Overall coverage ≥ 70%** for the application code (UI formatters and templates included); adapters, storage, and services counted.
- **Mutation score ≥ 80%** on the calculation-critical modules (monthly run): planted logical changes (for example flipping `<` to `<=` in a stop rule, removing a cost component, changing a rounding direction, bypassing a gate) must be caught by tests.
- Every bug fix adds a regression test that fails before the fix.
- No P0 test is skipped without a logged reason and a linked ticket.

### 3.2 Component test matrix
| Component | Required unit tests | Key boundary and edge cases |
|---|---|---|
| **Indicators and formulas** | SMA, EMA, RSI, MACD, ATR (Wilder), Bollinger, ADX/DI, Stochastic, OBV, ROC, VWAP, volume z-score, 52-week range, pivots; candlestick pattern seeds; support/resistance clusters; gap statistics | Reference values on `base300`; flat series, all-time-high, single spike, zero volume, missing bars, NaNs, gaps, short series, negative/zero prices rejected |
| **Technical engine** | Score components, setup classification (pullback, breakout, trend, base), multi-timeframe conflict, chart-pattern smoke, SMC structure (BOS, CHoCH, order block, FVG, liquidity sweep) on synthetic series | Insufficient bars (< 200), adjusted vs raw handling, ties in scores |
| **Fundamental parser and engine** | 5 filing fixtures (bank, NBFC, manufacturer, loss-making, missing field): values, units, periods, standalone/consolidated, filing time, source link; sector-aware rules; red flags (pledge > 25%, negative net worth, negative OCF three periods); coverage and staleness | Missing tags, currency units (lakh/crore/million), restated periods, old filing (confidence penalty, never zero-filled) |
| **Sentiment** | Lexicon scoring, negation, VADER adapter, optional FinBERT adapter (mocked output), recency decay, event classification, coverage rules, aggregates (3-day, 7-day); dedupe and entity/alias matching with false positives | Empty feed, duplicates within 48 h, publish time at 15:30 boundary, future item excluded |
| **Baselines and forecasts** | B-NAIVE, B-DRIFT, B-MAJORITY, B-BUYHOLD, volatility baselines; forecast DTO parsing; interval and median return conversions from stub paths | Deadband boundaries, missing last bar, deterministic seed |
| **Kronos wrapper** | Mocked model output parsing (paths → median return, up-probability, quantiles, calibrated width × k), params recorded, horizon timestamp generation from calendar (weekends, holidays, timezone), missing/corrupt model graceful failure, offline load | CPU-only path, timeout handling, width factor application, no-network offline load (`ANACHRONISTIC_MODEL_FLAG` in backtests) |
| **ML bridge** | Feature builder timestamps (`known_at_max ≤ label timestamp`), scaler fitted on train only, feature-set versioning, seed reproducibility, insufficient-sample refusal | Feature from future bar fails test; shuffled-time training at chance or worse flagged |
| **Fusion and confidence** | Hand-computed composite score cases; weight redistribution for crypto and missing modules; conflict penalty; track-record neutral-50 rule; confidence bucket boundaries (Low < 55, Medium 55–70, High > 70) | Weight sums, module coverage zero, all modules absent |
| **Probability, calibration, EV** | Calibration transforms, reliability bins, ECE/Brier hand checks, Wilson interval, sample-count gate (< 30 → absent), `p_be = (1 + c_R)/(1 + Rr)`, `EV_R`, stress EV at 2× costs, interval-crossing-zero handling | Boundary p values, zero R:R rejected, missing calibration version blocks probability |
| **Decision table** | Every row R-01…R-13 and sub-flag; each reason code at least once; priority order when multiple fire; system-state priority (`DATA_UNAVAILABLE > INSUFFICIENT_DATA > DATA_STALE > IGNORE > label`); boundary scores and confidences (14.99/15, 39.99/40, 69.99/70; C 54.99/55); crypto thresholds; R:R gates; red-flag caps; EVENT_WAIT; low confidence; drawdown controls | Exact boundary values, negative scores, held vs not-held context, WATCHLIST trigger state, ADD rules (below average cost, 2 adds, 50% cap) |
| **Risk math** | Stop candidates/selection (structure, ATR, percent cap, noise floor 1 ATR, text STOP_TOO_WIDE), targets T1/T2, R:R gross/net, sizing (rounding, step, caps order, min size), BUY MORE remaining-budget add, PARTIAL SELL rounding, cost-in-budget flag, gap-stress loss, open risk, limits, drawdown controls | Exact currency tolerances in section 7; no-probability-input property |
| **Costs and execution model** | India equity buy/sell breakdown, DP once per scrip per day, GST base, crypto fee, TDS separate, preset versioning; MARKET/LIMIT/STOP/TAKE_PROFIT/Bracket rules; gap fills; stop-before-target same bar; partial-fill 10% volume cap; no-trade bar; closed-market queueing; crypto 24/7; tick rounding | Hand-computed ₹9.50 buy / ₹24.97 sell example; tick rounding directions; zero-cost mode flag |
| **Ledger and outcome evaluator** | Per-label WIN/LOSS/NEUTRAL/VOID rules; first-touch stop vs T1/T2; deadband boundaries; MFE/MAE in R; benchmark return; missing data → VOID; supersede flow; append-only triggers; snapshot hash chain | Same-bar stop priority; validity expiry; delayed data window |
| **Scoreboards** | Aggregation per label/horizon/market/confidence; hit rate excluding NEUTRAL/VOID; Wilson interval; small-sample warnings; calibration bins; Brier score; base-rate lift; time-block bootstrap for overlapping horizons | 0 outcomes, 1 outcome, 29 vs 30 outcomes, all WIN, all LOSS |
| **Backtest kernel, splits, metrics** | Kernel stage order; next-bar fill; corporate actions; delisting; dividends/notice; reconciliation invariants; window generator with embargo; IS/OOS reuse flag; metric definitions (returns, CAGR, MDD, Sharpe, Sortino, Calmar, profit factor, expectancy, exposure, turnover) | Same-bar stop priority; zero-trade runs; MDD = 0; short windows; holiday trace 25 Feb 2022 |
| **Replay service** | Step/reveal/reset logic; revealed index bounds; discussion state; end summary; session resume; payload timestamp filter | Scrub beyond revealed rejected; reset re-runs deterministically |
| **Paper service** | Pre-trade checks in order, cash reservation, fill accounting, average cost, realized P&L, R multiple, ledger invariants, auto-plan on/off, T1 partial, bracket OCO, corporate actions, TDS option, reset/archive, isolation MAIN/REPLAY | Odd-quantity partial sell; gap stop; locked/read-only; idempotency per (order, bar) |
| **Data adapters and normalizers** | Each adapter's request construction, pagination, parsing, error mapping, retry/backoff, cache, staleness, timezone conversion; NSE UDiFF vs legacy bhavcopy; CoinDCX descending candles; symbol-change aliases; quality quarantine rules | 429/500/timeout/malformed/empty/schema change; >1,000 candles never requested; 100 req/min enforced with fake clock; browser UA required |
| **Storage and backups** | Migration from each prior schema; decimal round-trips; trigger enforcement; Parquet write/read/verify; archive validation (traversal, bomb, symlink, checksum); replace/merge logic; restore rollback marker; credential scanner | Crash fixtures; newer-schema rejection; missing members; key in archive rejected |
| **Secrets and redaction** | Keyring/vault round-trip, tamper, wrong passphrase; redaction of headers, query params, JSON bodies, exceptions, URL keys; masked display; delete all | No secure store opt-in flow; CoinDCX private key rejection |
| **Assistant** | Intent routing for each catalogue intent; retrieval tool outputs; template answers; citation chips; groundedness validator; banned-word scan; refusal-as-view answers; replay context cutoff; local-LLM fallback path (stubbed) | Unknown question, missing data, absent probability, "Should I buy?" wording, future data injection in replay blocked |
| **UI formatters and components** | INR grouping and lakh/crore text; USDT decimals; arrow + word changes; R:R and R formatting; label chip text+icon; glossary tip keyboard behaviour; number-context slots; confirmation defaults | 150% and 200% scaling snapshots; colour-removed chips; empty states |

### 3.3 Acceptance criteria
- AC-TV-UN-01: Coverage meets 85% line/branch on calculation-critical modules and 70% overall; a CI check fails below target.
- AC-TV-UN-02: Mutation score ≥ 80% on calculation-critical modules; the monthly report lists survivors and each is fixed or justified with a reviewed reason.
- AC-TV-UN-03: Every row in 3.2 has tests; a traceability report lists counts per component and fails if a component has zero tests.
- AC-TV-UN-04: Every boundary value named in 3.2 has an explicit test case, including exact boundary ±0.01 cases for scores, confidence, and prices.
- AC-TV-UN-05: Every bug-fix commit includes a regression test that fails on the parent commit (verified by CI on a sample and by reviewer checklist).
- AC-TV-UN-06: No P0 test is skipped; a CI check rejects new `skip`/`xfail` markers on P0 tests without an approved issue reference.
- AC-TV-UN-07: Indicator reference values match the fixture within 1e-6 relative tolerance; cost and money values within ₹0.01; metric values within 0.01 absolute or 0.01 percentage point as specified.

---

## 4. Integration testing

### 4.1 End-to-end fixture pipelines
1. **Ingest → analysis → decision → ledger → evaluation → scoreboard:** seed fixture provider responses and a fixture clock; run data refresh, quality checks, scan, persist recommendations/snapshots, advance the fake clock to the horizon, run the evaluation job, refresh scoreboards; assert counts, labels at fixed scenario points, snapshot hashes, outcome rows, and that a second evaluation run creates no duplicates.
2. **Recommendation → practice trade → fill → corporate action → exit → performance:** "Practice this trade" prefill matches the stored record; preview equals fill estimates; next-open fill plus costs; T1 partial and breakeven; stop-hit exit; realized/unrealized P&L; trade history legs; reconciliation invariants; performance metrics tie to trade list.
3. **Backup → wipe → restore → verify:** export on fixture data with keys configured; scan archive for credentials (none); restore to a fresh data folder; row counts and key values match the manifest; ledger verifier and Parquet verifier pass.
4. **Replay:** create a session at a past bar, step, reveal, save/resume; compare each revealed recommendation to the stored backtest decision for the same bar and settings; verify payload timestamp filter at the API boundary.
5. **Assistant:** seed records; ask each catalogue intent; verify citations resolve to records, numbers match, no state changes; in replay context, inject future data and confirm it stays hidden.
6. **Onboarding and settings:** complete the wizard in fixture mode, confirm profile versions saved, change a risk setting and verify the confirmation behavior and that old recommendations keep old snapshots.
7. **Jobs and concurrency:** run scan, backtest, evaluation, backup, and archive jobs together; verify single writer, SSE progress, cancel behavior, and no duplicate rows.

### 4.2 Contract and boundary integration
- **Database contract:** every repository method runs against real SQLite (in-memory or temp file with WAL) and checks decimal exactness, trigger behavior, foreign keys, and expected query plans on key filters (index usage checked for main queries).
- **API contract:** every route validated against its schema; error envelope shape (`code`, `message`, `details`, `trace_id`); idempotency-key replay returns the original result; pagination cursors stable; SSE event names and payloads match fixtures.
- **Cross-service equality:** live pipeline decision at (instrument, bar) = backtest decision = replay decision for the same snapshot and settings; paper fill = backtest fill for the same order and bars; preview = placement calculation; report metrics = recomputation from stored fills and valuations.
- **UI–API contract:** E2E tests assert card numbers equal API response values for the same record (no UI-side recomputation); glossary coverage and banned-word scans run on rendered DOM text.

### 4.3 Acceptance criteria
- AC-TV-IN-01: All seven integration pipelines pass on fixtures with deterministic outputs and no live network.
- AC-TV-IN-02: Cross-service equality tests pass with zero differences outside documented rounding (₹0.01, 0.01R, 0.01 percentage point).
- AC-TV-IN-03: A second run of the evaluation job, trigger evaluator, and job runner on the same inputs creates no duplicates; idempotent endpoints return the original result.
- AC-TV-IN-04: UI numbers equal API values in E2E flows (spot checks automated for 20 fields per critical screen).
- AC-TV-IN-05: Error envelope, pagination, SSE, and OpenAPI contract tests pass; a breaking change without a version note fails CI.
- AC-TV-IN-06: Concurrent job fixture (scan + backtest + evaluation + backup) completes with no lock errors, no duplicate rows, and correct progress reporting.

---

## 5. Historical backtesting validation

### 5.1 Known-answer golden backtest
- `golden_backtest` (3 instruments, 120+ sessions, including a split, a dividend, a gap, a no-trade bar, and the 25 Feb 2022 holiday trace) has hand-verified expected decisions, fills, cash ledger, trade list, equity series, and metrics stored in the repository. Tests compare the kernel output to these expectations within rounding tolerances: money ₹0.01, prices to tick, R multiples 0.001, ratios and percentages 0.01. Any change in expected output requires a version bump and a reviewed diff.

### 5.2 Rule verification tests
- Next-bar fills only (signal at bar t close never fills at bar t close or earlier); gap fills; limit/stop/target formulas; stop-before-target for the same bar; partial-fill volume cap; no-trade/zero-volume bars; closed-market queueing; crypto 24/7 UTC bars.
- Corporate actions: split/bonus quantity and cost adjustment, ex-date timing, pending entry orders cancelled on ex-date, dividend credit or missing-dividend notice; delisting close at last price with warning.
- Cost modelling: hand-computed round-trip cost fixtures; `include_tds` on/off reconciliation; cost stress shadow run doubles costs and slippage; zero-cost mode requires explicit flag and shows the warning banner.
- Portfolio limits and drawdown controls inside the simulation: each limit blocks or reduces size per the risk spec; control timelines recorded; reconciliation invariants (cash, positions, equity, open risk) pass after every session.
- Benchmarks: index alignment, equal-weight universe with same cost model and rebalancing, buy-and-hold, exposure-matched index; excess return and information-ratio calculations against fixtures.
- Metrics: total return, CAGR, max drawdown (value, peak, trough, duration), Sharpe (≥ 60 returns), Sortino, Calmar, profit factor, expectancy, exposure, turnover, cost drag, hit-rate intervals — all match hand calculations within 0.01.
- Walk-forward: window generation (rolling/expanding, embargo ≥ max horizon + 1), per-window fit cutoff, OOS reuse flag, stitched equity continuity, walk-forward efficiency.

### 5.3 Multi-period, multi-horizon, and full-market tests
- Multi-period run fixtures confirm per-period rows, identical config hashes across periods, default calendar-year segmentation, and `PERIOD_TOO_SHORT` flags below 250 sessions (stocks) or 365 days (crypto).
- Multi-horizon accuracy runs report per horizon; shadow accounts split capital equally and reconcile to the sum; overlapping-horizon intervals use time-block bootstrap (wider than iid on the fixture).
- Full-market simulation fixture (≥ 50 instruments × 250 sessions, cached pipeline) completes within the time budget, is deterministic, checkpoint-resumable, and counts `CAPITAL_ALLOCATION_SKIPPED` signals.
- Readiness check blocks runs missing the benchmark or minimum data, and lists gaps/news/fundamental coverage in the report.

### 5.4 Acceptance criteria
- AC-TV-BT-01: Golden backtest output matches stored expectations within tolerances on every run; a deliberate change to a fill rule fails the test until expectations are version-bumped and reviewed.
- AC-TV-BT-02: Every execution rule fixture passes (next-open, gap, limit, stop, target, same-bar stop priority, partial fill, no-trade, closed market, crypto 24/7).
- AC-TV-BT-03: Round-trip stock fixtures match the hand-computed reference within ₹0.05; total costs equal the sum of fill cost breakdowns; reconciliation invariants pass on 100% of fixture runs.
- AC-TV-BT-04: A hand-computed metrics fixture matches total return, CAGR, MDD (with dates and duration), Sharpe, Sortino, Calmar, profit factor, expectancy, exposure, turnover, and cost drag within 0.01; "not enough data" paths are tested.
- AC-TV-BT-05: Determinism: two runs with the same config produce identical hashes and byte-identical decisions/equity CSV exports.
- AC-TV-BT-06: Walk-forward fixtures prove embargo, frozen parameters, OOS reuse flagging, and stitched OOS metrics; a parameter tuned on test fails with `MODEL_LEAKAGE_BLOCKED` or `OOS_REUSED`.
- AC-TV-BT-07: Re-running from a saved run reproduces identical decisions, fills, equity rows, and metrics; checkpoint resume after a killed job matches an uninterrupted run.
- AC-TV-BT-08: Survivorship, missing-news, anachronistic-model, limited-intraday, and dividend-missing warnings appear in the report whenever their conditions hold, and a run with a missing benchmark is blocked.

---

## 6. Future data leakage detection

Leakage is the most damaging backtest error: it makes results look better than reality and can push the App to present unreliable predictions with false confidence. Leakage tests are mandatory in CI and cover every data path (backtest, replay, live pipeline, features, calibration, model selection, UI payloads).

### 6.1 Test layers
| Layer | Test | Pass condition |
|---|---|---|
| **API by construction** | `DataView(as_of=t)` fixture asks for every data type after `t`: bars, unadjusted bars, fundamentals, news, corporate actions, benchmark, instrument metadata, calendar exceptions, model predictions | `FutureDataError` raised for every type; no value returned |
| **Kernel guard** | Inject a future-dated record into the assembled inputs bundle for bar t | Run aborts with `FUTURE_INPUT_DETECTED`; error event recorded; no decision persisted for that bar |
| **Future-perturbation invariance** | Run single-asset, market, multi-horizon, walk-forward, replay, and paper fixtures; then create a modified copy that multiplies all closes after date D by 3, adds fake future news and filings, adds a future split, and changes future benchmark values. Rerun with the same config | Decisions, explanations, snapshots, fills, and explanations on every session ≤ D are identical (hash equal); only sessions > D may differ. Tested for at least 10 random cut dates D per fixture and across all five horizons |
| **Truncation equivalence** | Run on dataset 2018–2021 and on 2018–2022 (same snapshot for overlapping data) | All decisions and outputs for bars ≤ end-2021 are identical; a mismatch names the first differing bar and field |
| **Shuffled-future** | Randomize prices, volume, news, and filings after D with a fixed seed | No change to anything ≤ D |
| **Cheat canary** | A deliberately leaky feature (for example next-bar return) is injected in a test-only build | The suite fails, proving detection works; canary never ships |
| **Model cutoff** | Call the pipeline with a model whose `train_end + horizon > t` | Refused with `MODEL_LEAKAGE_BLOCKED`; no prediction row created |
| **Calibration cutoff** | Build a prediction at t; then add future scored outcomes and recompute | Stored probability, calibration version, and explanation at t do not change; calibration used only outcomes scored before t |
| **Walk-forward fit isolation** | Inspect window fit metadata | Training/fit end < test start − embargo; scaler/feature parameters derived only from train rows; parameter tuning never reads test rows; violations raise `MODEL_LEAKAGE_BLOCKED` |
| **Feature timestamp** | For every feature row, `known_at_max ≤ label timestamp` and `as_of_bar` equals the intended bar; no future bar in any indicator window | Zero violations in the feature-builder test and in the full generated feature sample |
| **Replay payload** | For each step/reveal, recursively scan API response JSON (candles, news, recommendations, forecast, assistant answers, indicators, summary) for any timestamp later than the revealed bar time | Zero future timestamps or ids in payloads; hidden future injected server-side is absent |
| **Live pipeline as-of guard** | Scan times are always within `now`; no future-dated bar or filing accepted by the live path | Data-quality quarantine rejects future-dated inputs |
| **Static checks** | CI lint bans full-series operations in engine/backtest paths (negative shifts, whole-period min/max/z-score/rank, forward fill that crosses `as_of`, whole-series scalers), raw dataset loaders in engine modules, and direct SQL without an as-of filter | Zero findings; a planted violation fails CI |
| **Code review checklist** | PR checklist requires a leakage note for any engine/feature/backtest change | Checklist completion checked by reviewers; random audit each release |
| **Model training time** | Train/test dates, seeds, and dataset hash recorded in model metadata; tests rebuild a model from metadata and confirm cutoffs | 100% of trained models have valid cutoffs and reproducible training on fixtures |

### 6.2 How the guarantee is maintained
- The default for tests is a **strict future-blocking data view**. Any test that needs future data must request it through an explicit test-only interface that is not importable by production modules (import-graph test enforces this).
- Leakage tests run on every PR for the fast subset (DataView, kernel guard, cheat canary, cutoff, static checks) and nightly for the full perturbation and truncation matrix across all fixtures. A nightly leakage failure blocks release and opens a critical issue.
- Manual reviewer spot-checks: for one random actionable recommendation per release candidate, a reviewer verifies that its inputs exist in the stored snapshot and that nothing after `created_at` appears in the snapshot payload.

### 6.3 Acceptance criteria
- AC-TV-LK-01: `FutureDataError` is raised for all data types when querying past `as_of`; a test enumerates every data port.
- AC-TV-LK-02: `FUTURE_INPUT_DETECTED` aborts the bar and the run fails; no decision row is persisted for that bar.
- AC-TV-LK-03: Future-perturbation invariance passes on all fixtures for at least 10 cut dates each, with hash-identical outputs ≤ D.
- AC-TV-LK-04: Truncation equivalence passes on the long fixture; a planted leaky feature fails with a diff showing the first differing bar.
- AC-TV-LK-05: A model with `train_end + horizon > t` is refused; calibration at t ignores outcomes scored after t (stored probability unchanged).
- AC-TV-LK-06: Feature timestamp scan reports zero rows with `known_at_max > label timestamp`; the shuffled-time training test performs at chance or worse and is flagged.
- AC-TV-LK-07: Replay API payload scan finds zero items after the revealed time across step, reveal, reset, summary, and assistant-in-replay responses; a server-side injection of future records is not returned.
- AC-TV-LK-08: The static check fails on a planted full-series statistic or negative shift and passes on the clean tree.
- AC-TV-LK-09: The cheat canary makes the suite fail in the test build; the canary is excluded from production code (import-graph test).
- AC-TV-LK-10: One manual snapshot spot-check per release candidate is recorded and shows no post-`created_at` data in the snapshot payload.

---

## 7. Prediction accuracy validation

### 7.1 Outcome evaluator verification
The evaluator is tested against hand-built price paths for every label and outcome:
- BUY / BUY MORE: T1 first, T2 first, stop first, stop and target in the same bar (stop wins), horizon end with return within/above/below deadband, invalidation before horizon, supersede before horizon, missing data → VOID, delayed evaluation using the next valid bar within the allowed window.
- HOLD: return inside deadband without stop/invalidation → WIN; stop or invalidation breached → LOSS; outside deadband without breach → NEUTRAL.
- WATCHLIST: never triggered → EXPIRED (not in hit rate); triggered → re-evaluated as BUY at trigger entry; post-trigger outcome separate.
- PARTIAL SELL: sold fraction and kept fraction evaluated separately; overall outcome per the stored rule.
- SELL: price falls at least the band or to downside target → WIN; rises at least the band → LOSS; HIGH urgency measured from exit price.
- IGNORE / NO TRADE: counterfactual records only; ignored-mover list threshold fixtures (+15% stocks in 20 sessions, +25% crypto in 30 days); never counted as hit or miss.
- MFE/MAE in R computed from bar extremes between creation and exit; benchmark return over the identical window; stored band always used even if settings later change.

### 7.2 Accuracy, calibration, and honesty checks
- Scoreboard aggregation recomputed from raw outcomes equals stored scoreboards on a sample (and fully in nightly jobs); hit rate excludes NEUTRAL and VOID; counts of WIN/LOSS/NEUTRAL/VOID match the outcome list; Wilson intervals match the formula; blocks with fewer than 30 scored outcomes show counts, warning, and interval, never a bare percentage as a headline.
- Calibration: reliability bins, Brier score, and ECE match hand-computed fixtures; per-bin sample counts shown; calibration bins with zero or tiny counts are shown honestly; a model claiming probabilities without a stored calibration version is rejected by the API/UI test.
- Base-rate and baseline tests: hit rate is compared with the base rate of the same move and with baselines on the same dates; the comparison is computed from fixtures and matches hand calculation; overlapping-horizon intervals use time-block bootstrap.
- "No backfill" test: a fresh ledger shows zero outcomes and the explanatory empty state, never a synthetic or benchmark-filled percentage.
- Live-mode vs backtest separation: backtest-context predictions never appear in live scoreboards; a fixture mixing both confirms the filter.

### 7.3 Prediction-accuracy trends and drift alerts
- Drift checks: rolling 30/60-outcome hit rate; calibration drift; feature drift (PSI > 0.2 alert); news coverage drop alert. Threshold tests with fixture outcome streams confirm alerts fire at the documented thresholds and not before.
- A model or label whose rolling hit rate falls below baseline by the configured margin triggers a degradation alert and (for learned models) skill-gate re-evaluation; a fixture stream proves the weight goes to zero when the test fails.

### 7.4 Acceptance criteria
- AC-TV-PA-01: Every evaluator scenario in 7.1 matches its hand-computed outcome (status, WIN/LOSS/NEUTRAL/VOID, return in R, MFE/MAE, benchmark return) within 0.001R and 0.01 percentage point.
- AC-TV-PA-02: Same-bar stop and target always resolves to stop first; a fixture with both touched in either order passes.
- AC-TV-PA-03: Changing deadband or settings after creation does not change any stored outcome; old records use their stored band and horizon.
- AC-TV-PA-04: Evaluation is idempotent: rerunning on the same day produces no duplicate outcome rows and identical results; missing data marks VOID with a plain reason, never dropped.
- AC-TV-PA-05: Scoreboard recomputation from raw outcomes equals stored scoreboards exactly (counts) and within 0.01 (rates); buckets below 30 outcomes render warning + interval (UI and API tests).
- AC-TV-PA-06: Calibration, Brier, and ECE fixtures match hand calculations within 0.001; a probability without calibration metadata is blocked by API validation and never appears in the UI.
- AC-TV-PA-07: Drift and degradation alerts fire exactly at documented thresholds on fixture streams; a failing learned model's weight is zeroed automatically.
- AC-TV-PA-08: Backtest predictions never appear in live scoreboards; a fresh ledger shows the no-outcomes state and the no-backfill statement.

---

## 8. Model comparison and validation gates

### 8.1 Independent comparison harness
- Every model or learned component (baselines B-NAIVE, B-DRIFT, B-MAJORITY, B-BUYHOLD; technical, fundamental, sentiment; classical ML models; each Kronos variant including fine-tuned) is scored on the same test windows, same instruments, same horizons, same deadbands, and same data snapshot. No model is trusted by default, including Kronos.
- **Metrics per model and horizon:** direction accuracy and balanced accuracy with deadband classes; MAE/MAPE of predicted return/price versus B-NAIVE and B-DRIFT; RankIC (Spearman) across instruments per date; Brier score and calibration (ECE, reliability bins); interval coverage at nominal 80% before and after calibration; QLIKE/RMSE of volatility forecasts where applicable; runtime per forecast; failure rate; sample count.
- **Statistical evidence:** one-sided binomial sign test or seeded bootstrap comparing the model with its baseline; p-value and effect size stored with the comparison; minimum sample sizes enforced (30 scored outcomes for gates; larger samples required for public claims); multiple-comparison note recorded when many models/variants are compared (for example Bonferroni-corrected threshold shown as an additional stricter check).
- **Stored artifacts:** comparison results stored immutably with model ids/versions, data snapshot hash, split windows, metric table, and the statistical test details; scoreboards show model, version, sample size, interval, date, and latest status.

### 8.2 Model validation lifecycle
| State | Entry rule | Effect |
|---|---|---|
| `UNVALIDATED` | Model registered/installed but no gate passed (for example zero-shot Kronos with no live scoreboard) | Weight = 0; shown only as experimental with limits; never used in labels |
| `PROBATION` | Passed an initial unseen-data evaluation (beats baseline at p < 0.10 or meets the documented skill rule and calibration quality) but has fewer than the full live sample target | Capped weight (for example Kronos 25–30% of the ML weight; classical ML within its configured cap); "limited evidence" tag; no HIGH conviction from it alone |
| `VALIDATED` | Full sample target met (for example ≥ 30 scored live outcomes for the calibration scope and ≥ the documented minimum for the metric) with skill gate passing and acceptable calibration | Normal configured weight; version and scoreboard link shown |
| `DEGRADED` | Rolling scoreboard falls below baseline minus margin, calibration fails, or failure rate exceeds threshold | Weight automatically zeroed; banner with reason; re-check schedule |
| `SUSPENDED` | Manual hold, missing/corrupt artifact, licensing change, or repeated failures | Excluded from fusion; coverage 0 with reason; no crash |
| `RETIRED` | Replaced by a promoted candidate | Kept for scoreboards and old records; no new predictions |

### 8.3 Validation gates (measured, tested with fixtures)
1. **Skill gate:** weight stays zero unless rolling hit rate beats the baseline by the significance rule (one-sided p < 0.10) over at least 30 scored outcomes and calibration error is acceptable; otherwise auto-zero with visible reason and re-check.
2. **Calibration gate:** probabilities shown only after a stored calibration version fitted on prior outcomes and at least 30 outcomes in scope; calibration must not worsen out-of-sample and must be monotonic where the method requires; a failed calibration hides probability and EV and shows the break-even rate instead.
3. **Kronos-specific gates:** starts behind the skill gate; bounded weight 25–30% of ML weight; never creates BUY/BUY MORE alone; interval width factor default 2.0 applied and labelled "calibrated spread", never "80% confident"; raw coverage shortfall (for example ~41% empirical coverage of nominal 80% intervals) must be corrected by calibration before display; CPU-only timeout/failure path degrades to coverage 0; anachronistic model flag in backtests is mandatory.
4. **FinBERT-specific gates:** optional, off by default; non-commercial weights note shown; must beat S-LEX or add measurable value on its own scoreboard to receive weight; never blended without calibration.
5. **Promotion rule (candidate vs champion):** promote only if the candidate beats the champion and baselines on the frozen out-of-sample window by the margin (hit rate +2 points or Brier −0.02), with statistical significance p < 0.10 and above the majority-class floor; otherwise reject with reasons. No auto-promotion in Beginner mode; rollback restores the previous champion instantly; both stay scored.
6. **Retraining validation:** chronological split with embargo; insufficient-sample refusal; reproducibility with fixed seeds; shuffled-time training at chance or worse flagged; failed/cancelled training leaves the champion untouched; fine-tuned Kronos must beat its zero-shot parent on the same window as well as baselines, and never auto-promotes.
7. **No single-model reliance:** any actionable label requires at least two agreeing modules or an overriding rule; a learned model can never be the sole supporting reason; the fusion gate refuses a BUY whose only positive evidence is one model.

### 8.4 Acceptance criteria
- AC-TV-MC-01: The comparison harness produces identical metric tables for a fixture dataset across repeated runs with the same seed; baseline metrics match hand calculations within tolerance.
- AC-TV-MC-02: Statistical tests on known fixture score streams match reference p-values; samples below the minimum are marked "not enough evidence" instead of reporting a pass.
- AC-TV-MC-03: Lifecycle fixtures verify every state transition and presentation rule in 1.2 and 8.2 (UNVALIDATED/PROBATION/VALIDATED/DEGRADED/SUSPENDED/RETIRED).
- AC-TV-MC-04: A Kronos-like fixture model that fails the skill gate over 30 outcomes receives weight zero, shows the automatic banner, and does not affect labels; when it passes, its weight stays within the 25–30% cap and it never creates a BUY alone.
- AC-TV-MC-05: Interval display equals raw width × calibration factor; the wording "80% confident" never appears (string scan); calibration factor defaults to 2.0 before 30 outcomes.
- AC-TV-MC-06: Promotion boundary fixtures: exactly at margin/significance → promote; below margin or p ≥ 0.10 → reject with reason; majority-class failure → reject; Beginner mode never auto-promotes; rollback restores the champion in one transaction with audit.
- AC-TV-MC-07: Retraining fixtures prove train_end + embargo ≤ test start, seed reproducibility, insufficient-sample refusal, and that failed/cancelled training leaves the champion and active models unchanged.
- AC-TV-MC-08: A single-model-only BUY attempt is blocked by fusion; a two-module fixture succeeds; tests cover classical ML and Kronos as the lone positive.
- AC-TV-MC-09: No model receives weight from backtest-only evidence without live or walk-forward out-of-sample validation; the promotion path rejects backtest-score-only evidence.
- AC-TV-MC-10: All model comparison outputs are stored immutably with versions, data hash, windows, and test details, and scoreboards show sample size and interval for each model.

---

## 9. Risk calculation validation

Risk math errors directly hurt users, so this module has the strictest test density and mutation target. Every formula has a hand-computed fixture from the risk specification; every branch has a test; every invariant is also a property test.

### 9.1 Golden calculation fixtures
| Calculation | Reference fixture (from `RISK_MANAGEMENT_SPECIFICATION.md`) | Pass condition |
|---|---|---|
| Stop candidates and selection | Structure 0.3 ATR vs ATR 2.0 ATR (wider wins); ATR 12% vs 8% cap (cap wins); 1 ATR wider than cap → WATCHLIST `STOP_TOO_WIDE_FOR_SAFE_SIZE`; structure unavailable | Exact stop value to tick; method stored; fallback label correct |
| Targets | No resistance → T1 1.5R, T2 2.0R; resistance 1.3R skipped; structure up to 3.0R; 3.0–4.0R requires stored justification | Exact values to tick; source recorded |
| R:R | Entry ₹500, stop ₹470, T2 ₹575 → R ₹30, rr_primary 2.5; net R:R with known costs; R:R 1.49 → WATCHLIST `POOR_RR`; net 1.29 with gross 1.6 → `POOR_RR` | Tolerance 0.001 on ratios; gates exact |
| Costs | Buy 16 × ₹500: ₹9.50 buy costs, average cost ₹500.59; sell 16 × ₹545: ₹24.97; round trip ≈ ₹34.47; DP once per scrip per day; crypto fee and TDS separate | ₹0.01 tolerance; breakdown sums |
| Sizing | Capital ₹1,00,000, 0.5% → ₹500 budget; entry ₹500 stop ₹470 → 16 units; with costs-in-budget flag → 15 units; crypto 0.8333 step, 0.8000 with flag; caps reduce units with recorded reasons; zero/min size → fallback | Exact units; recorded cap reductions; no units above any cap |
| BUY MORE | Open risk + exit costs → remaining budget; add stop risk; 50% cap, max 2 adds, combined risk ≤ budget; below average cost blocked | Exact allowed units; `ADD_LIMIT_REACHED`, `ADD_BELOW_AVERAGE_COST` fixtures |
| PARTIAL SELL | 50% of odd quantity rounds down; remainder below minimum → sell all; realized P&L on sold units only | Exact units and realized P&L |
| Break-even / EV | p_be = (1 + c_R)/(1 + Rr); EV_R = p_win × (Rr − c_R) − (1 − p_win) × (1 + c_R); stress EV with 2× costs; probability absent → EV null | 0.001R tolerance; absent cases null |
| Portfolio limits | 20% stock, 10% crypto single, 25% crypto total, 30% sector, 6% heat, 10 positions; each breach message with excess and valid size | Exact boundary pass/fail at ±₹0.01; smaller valid size correct |
| Drawdown controls | Peak 110,000 → trough 99,000 = 10.0%; soft/de-risk/pause/hard-pause triggers; hysteresis recovery; no auto-selling | Exact trigger points and event rows |
| Gap and slippage | 16 units, entry ₹500, stop ₹470, 5th-percentile gap −4% → open ≈ ₹451, fill ≈ ₹450.76, loss ≈ ₹787.84 + costs ≈ ₹823 (about 1.7R); < 120 bars → generic +50% stress warning; crypto ≥ 1× ATR stress; no negative slippage | ₹1 currency tolerance on displayed gap amounts; 0.001R |

### 9.2 Property-based and invariant tests (Hypothesis, seeded)
- For random valid inputs: `0 < stop < entry < T1 ≤ T2` (or T1 < T2 rules), `R_unit > 0`, `units ≥ 0` and at quote step, `max loss at stop + costs ≤ risk budget + ₹0.01` when costs are excluded/included per flag, position value ≤ single-name cap, sum of open risk ≤ heat cap after accepted trades, cursor never exceeds deployable cash, realized P&L reconciles with cash delta, stop never below noise floor (unless capped-and-blocked), and `check_limits` is idempotent.
- **No-probability-input property:** with all other inputs identical, varying probability or EV inputs produces byte-identical units, stop, targets, and limits results (test patches probability to extremes).
- **Monotonicity properties:** raising the stop (tighter) never increases units; raising ATR with same risk budget never increases units (after rounding); raising risk % never decreases the raw risk budget; higher costs never increase net R:R.
- **Independent reference check:** a separate, slow, straightforward reference implementation (in test code only) recomputes sizing, costs, R:R, break-even, and drawdown for random scenarios; production results must match within tolerance. A divergence identifies the first differing field.
- **Rounding properties:** units always round down; buy prices round up to tick; sell prices round down; stop prices round conservatively; money stored as exact decimal strings.

### 9.3 Cross-module consistency
- The risk calculator endpoint, recommendation cards, practice preview/fill, backtest fills, and performance reports call the same functions; tests assert equality for identical inputs. No UI-side or report-side reimplementation exists (static check for duplicate formulas in JavaScript/Python).
- Limits use current profile version; historical records keep their stored snapshot (test changes profile and confirms old records unchanged).

### 9.4 Acceptance criteria
- AC-TV-RK-01: Every golden fixture in 9.1 passes within its stated tolerance; a deliberate ±1 tick error fails the suite.
- AC-TV-RK-02: All property tests pass for at least 500 generated cases per property with fixed CI seeds and 5,000 cases nightly; shrink failures produce a minimal counterexample in the report.
- AC-TV-RK-03: Probability/EV inputs never alter sizing (extreme-value test yields identical units); static check finds no probability import in the sizing module.
- AC-TV-RK-04: Independent reference implementation matches production on 1,000 random scenarios within tolerance; a planted 0.1% cost error is caught.
- AC-TV-RK-05: Every limit breach test checks current value, limit value, excess, and suggested valid size; accepted size passes and rejected size fails.
- AC-TV-RK-06: Calculator, card, practice preview/fill, backtest fill, and report outputs are identical for the same inputs (cross-module equality).
- AC-TV-RK-07: Mutation score on risk modules ≥ 80%, with all surviving mutants in stop selection, sizing caps, and cost allocation reviewed and killed or justified.
- AC-TV-RK-08: Drawdown control fixtures verify trigger points, hysteresis, no auto-selling, and event/audit rows; changing thresholds does not alter old records.

---

## 10. Paper trading tests

### 10.1 Order and fill tests
- Pre-trade checks in order (account/currency, instrument/tradability, quantity/step, prices/bracket consistency, holdings, cash+reservation, risk limits, drawdown controls, market status, recommendation linkage): one fixture per failure with a plain message and suggested remedy; rejection creates no cash or position change.
- Fill model fixtures: MARKET next-open + slippage; LIMIT buy/sell gap and non-gap rules; STOP and TAKE_PROFIT gap and non-gap; bracket entry activation and OCO cancellation; T1 partial quantity reduction of siblings; partial-fill 10% volume cap with remainder pending; no-trade/zero-volume bar; closed-market queueing; crypto 24/7 UTC bars; same-bar stop priority; tick rounding.
- Stop execution with auto-plan on (fill with STOP/GAP reasons, linked record) and off (CRITICAL alert, `STOP_BREACHED` state, no fill); T1 auto vs prompt; invalidation; gap disclosure numbers; stale-data hold; duplicate evaluation idempotent.
- Costs and taxes: per-fill breakdown, DP rule, GST base, crypto fee, TDS on/off separate tax entry, cash reserved and released.
- Holdings and corporate actions: average cost including buy costs, weighted add, split/bonus adjustment and attached-order replacement, dividend credit or notice, delisting/suspension, pending entry cancelled on ex-date.

### 10.2 Accounting and invariants
- After every fixture operation, invariants hold: cash = sum of ledger; cash delta per fill = ±(value/costs ± TDS); quantity = buys + corporate actions − sells; equity = cash + market value; realized P&L rebuilt = stored; average cost rebuilt = stored; no negative quantity or cash; open risk never silently lowered by stale marks.
- Rebuild from ledger recovers exact positions, balances, and realized P&L after a corrupted cache; the self-check detects the corruption and blocks new orders until rebuild.
- Average-cost math and R multiple fixtures: buy 16 at ₹500 (₹9.50 costs) → avg cost ₹500.59; sell 8 at ₹540 (₹16.00 costs) → realized ₹299.28; initial risk stored; realized and open R after partial.
- Reset archives the old account with ledger kept and creates a new linked account with audit; deposit/withdrawal affect return correctly; multiple accounts isolated; replay account isolated from MAIN both ways.
- Trade history derived from fills equals independent recomputation; legs, exit reasons, MFE/MAE where defined, and exports match.

### 10.3 Equivalence, determinism, and concurrency
- Paper fill = backtest fill = replay fill for the same order, bars, settings, and preset (within ₹0.01); costs and outcomes equal.
- Same stored bars and order produce identical fills across two runs; fills are unique per (order, bar); idempotency keys replay the original result; concurrent order submissions cannot double-spend cash.
- Evaluation after a simulated app downtime processes missed bars in order with correct timestamps; clock jump triggers self-check.

### 10.4 Acceptance criteria
- AC-TV-PT-01: All order/check fixtures in 10.1 pass; every rejection message includes the failed rule and a suggested remedy when one exists.
- AC-TV-PT-02: Fill model fixtures match the paper spec formulas to the tick and ₹0.01 for costs, including gap, same-bar stop priority, partial-fill cap, and crypto UTC boundary.
- AC-TV-PT-03: Accounting invariants pass after every fixture step; the deliberately corrupted cache is detected and rebuilt exactly from the ledger without deleting data.
- AC-TV-PT-04: Auto-plan on/off fixtures produce the documented fills/alerts; STOP_BREACHED with auto-plan off creates no fill; duplicate trigger evaluation creates exactly one fill.
- AC-TV-PT-05: Paper and backtest fills/costs/outcomes are identical for equivalence fixtures (zero differences).
- AC-TV-PT-06: Ledger immutability triggers reject updates/deletes; a correction uses a reversing entry and is audited.
- AC-TV-PT-07: Replay/MAIN isolation holds in both directions; reset archives; multi-account operations never mix ledgers.
- AC-TV-PT-08: Trade history, legs, exports, and performance metrics tie to fills and valuations within ₹0.01 and 0.01 percentage point.

---

## 11. Database integrity and storage tests

- **Schema and migrations:** create from empty; upgrade from every prior schema version (retained fixtures); migrations are checksummed, forward-only, and run with a pre-migration backup; a failed migration rolls back; ledger rows are copied value-for-value.
- **Append-only and constraints:** direct UPDATE/DELETE on each protected table fails via trigger; foreign keys reject orphans; CHECK constraints reject negative quantities and non-decimal money where declared; money round-trips exactly with 20-digit decimals.
- **Crash and WAL:** kill the process at each stage (mid-transaction, after commit before response, during WAL checkpoint); restart leaves a valid database or recoverable backup; no partial ledger rows.
- **Quarantine:** corrupt database file and its `-wal`/`-shm` move to `recovery/` with reason; Recovery Mode lists the file and verified backups.
- **Integrity checks:** every check in the security spec section 6.1 has pass and fail fixtures; removing a trigger blocks startup; a tampered snapshot hash or broken chain fails the ledger verifier with row ids and no auto-repair; a failed backup pre-check refuses backup.
- **Parquet:** write-protocol crash points (temp, rename before registration), checksum tamper, unregistered-file cleanup, schema version mapping, manifest-only reads, path safety, compaction retirement, pruning never touching active or ledger-referenced files.
- **Backup/restore:** export → validate → restore on clean fixture; section toggles; cross-OS archive; safety backup; injected failure at swap or migration rolls back; interrupted restore resumes rollback; newer schema rejected; older schema migrates; credential scan blocks archive containing a secret; archive attacks (traversal, symlink, bomb, duplicates, size limits) rejected.
- **Merge (P1):** insert-only ledger union, duplicate skipping, conflict report, cache rebuild, no overwrite.
- **Credentials and logs:** test group in the security spec section 17.1 (leak gate, redaction, local server, vault, exports).

Acceptance:
- AC-TV-DB-01: All schema and migration fixtures pass; row counts and key values match before/after; a failed migration leaves the pre-migration backup and a readable error.
- AC-TV-DB-02: Trigger tests cover every protected table enumerated from the schema, not a hand-kept list; a new ledger table without triggers fails CI.
- AC-TV-DB-03: Crash-injection fixtures at every listed stage leave consistent state or trigger the documented recovery; no partial money or ledger rows.
- AC-TV-DB-04: Backup/restore round-trip on fixtures reproduces all selected sections with exact counts and hashes; any injected failure rolls back; an interrupted restore never serves half-restored data.
- AC-TV-DB-05: Malicious archive fixtures are rejected before preview without writing outside staging; a credential-containing archive is rejected as untrusted.
- AC-TV-DB-06: Parquet tamper and missing-file fixtures mark data stale and offer restore; no partial data is presented as complete.
- AC-TV-DB-07: All credential/logging leak tests pass; planted secrets in any scanned output fail the build.
- AC-TV-DB-08: Recovery Mode and read-only safe mode trigger on each documented failure fixture and block engines/writes appropriately.

---

## 12. API failure and resilience testing

### 12.1 Upstream data-source failures (fixture HTTP server)
| Failure injected | Expected behaviour | Pass condition |
|---|---|---|
| HTTP 429 with `Retry-After` | Wait for the stated time, retry within the try limit, respect budget | Wait ≥ Retry-After; no request before it; retries counted |
| HTTP 429 without header | Exponential backoff with jitter, base 1 s, cap 60 s, max 4 attempts | Intervals within jitter bounds; ≤ 4 attempts; then plain error, source degraded |
| HTTP 500/503 | Retries per policy; persistent failure marks DEGRADED then DOWN after 3 consecutive failures | Health states and last-error text match; other sources keep working |
| Timeout / connection reset / slow response | Timeout per request; retry; no hanging job | Job ends within bounded time; error classified retryable |
| Malformed JSON/CSV/XML, empty body, HTML error page | Parse fails, one retry max, row/file quarantined, source degraded | Quarantine rows with line/reason; no partial data silently stored |
| Provider schema change (renamed/missing/extra columns) | Adapter detects missing required fields; parse-failure rate > 1% marks DEGRADED; alert raised | No wrong values stored; degraded state visible; fixture covers extra columns tolerated and required fields missing |
| HTTP 401/403 (auth/permission) | No retry storm; plain message (subscription/token problem); key source shows NOT_CONFIGURED/invalid | No repeated auth calls beyond policy; message masked |
| HTTP 404 on NSE bhavcopy | Holiday (per calendar) → informational; trading day → error and one retry | Correct classification for both fixtures |
| CoinDCX rate-budget stress | Never exceed 100 req/min enforced, max 1,000 candles per call, spacing ≥ 650 ms | Fake-clock test over a 10-minute busy backfill shows budget respected with zero violations |
| Budget exhaustion (daily/monthly) | Source pauses until reset; priority queue serves user-critical requests first; core features unaffected | Requests blocked above quota; counters persist; no loop |
| Fallback path | Primary fails → fallback (for example CoinGecko) returns data labelled with source; conflict > 0.5% flagged | Source label shown; `SOURCE_CONFLICT` flag on conflict |
| Stale data after failures | Engines emit DATA_STALE/UNAVAILABLE; no BUY/BUY MORE; cached screens readable offline | Scan fixture with old data yields no actionable labels |
| Network offline mid-scan | Job finishes with cached fresh data where available; affected instruments stale/unavailable with reasons | Partial results with reasons; no crash; resumable |
| TLS failure / non-allow-list redirect | Request refused; no data accepted | Error recorded; allow-list check enforced |

### 12.2 Local API failures and job resilience
- Validation errors (400), not found (404), state conflict (409), rate/busy (429), server error (500) follow the standard envelope with a plain message, machine code, and trace id; exceptions never leak stack traces to Beginner clients.
- Job cancel stops within 2 seconds; cancelled jobs keep partial results flagged and never present them as final.
- SSE disconnect: client reconnects with backoff or falls back to polling; job continues; progress state correct after reconnect.
- Database locked beyond busy timeout, disk full, read-only folder, missing model file, corrupted cache: each produces the documented plain error and safe state (security spec section 15.2), with no corrupted writes or data loss.
- Chaos job-kill: kill workers at random points during scan, backtest, evaluation, backup, archive, and restore; restart re-runs idempotent work and produces the same final state as an uninterrupted run.

### 12.3 Acceptance criteria
- AC-TV-AP-01: Every row in 12.1 has a fixture test; retry counts, backoff bounds, budget limits, health transitions, and source labels match the API specification exactly.
- AC-TV-AP-02: Rate-limit tests with a fake clock prove CoinDCX ≤ 100 requests/minute, ≤ 1,000 candles/call, and NSE/Yahoo spacing with jitter; no test or code path bypasses the budget manager.
- AC-TV-AP-03: A malformed or schema-changed payload never stores wrong values; bad rows are quarantined with reasons and the source is marked DEGRADED when parse failures exceed 1%.
- AC-TV-AP-04: Stale-data fixtures produce zero BUY/BUY MORE labels and show DATA_STALE/UNAVAILABLE with timestamps; offline cached analysis remains readable.
- AC-TV-AP-05: Error envelope tests pass for every error class; Beginner responses contain no stack trace; trace ids link to logs.
- AC-TV-AP-06: Job cancel/SSE reconnect/kill-restart tests pass; a resumed job yields identical final state and no duplicate rows.
- AC-TV-AP-07: Disk-full, read-only, locked-DB, missing-model, and corrupted-cache fixtures produce the documented safe state and plain message.

---

## 13. Performance, load, and soak testing

### 13.1 Reference profile and measurement rules
- **Reference machine:** 4 physical cores (8 threads), 8 GB RAM, SSD, integrated graphics, Windows 11; CPU-only mode unless stated. Benchmarks for GPU paths are recorded separately on the documented GPU profile and are never required for P0.
- **Rules:** measure warm and cold runs separately; report median of 5 runs plus worst run; record app version, dataset hash, OS, Python version, hardware; compare with the stored baseline for the previous release on the same machine class. Tests run with the DB in a realistic state (for example 5,000 instruments, 3 years of daily bars, 20,000 predictions, 1,000 paper fills) unless the step states otherwise.
- Benchmarks are scripted (`scripts/bench.py`) and produce `benchmarks/results/<version>.json`; the release report includes the table and any deviation explanation.

### 13.2 Targets (measured; fail if exceeded by more than 20% from baseline in a release gate, or if the absolute ceiling is exceeded)
| Scenario | Target (reference profile) | Ceiling |
|---|---|---|
| Cold start to interactive dashboard (cached data) | ≤ 5 s | 8 s |
| Navigation to instrument page (2,000 instruments) | p95 ≤ 200 ms | 400 ms |
| Chart load with one indicator set (504 bars) | ≤ 1 s | 2 s |
| Technical indicators for one stock (all P0 indicators) | ≤ 50 ms | 100 ms |
| Full technical scan of 100 stocks (compute only, cached data, 4 workers) | ≤ 15 s | 30 s |
| Full daily scan, Beginner universe (100 stocks), all non-Kronos modules, cached data | ≤ 60 s | 90 s |
| Single upstream parse (bhavcopy 2,500 rows) | ≤ 2 s | 5 s |
| Fusion + decision + recording for one instrument | ≤ 100 ms | 250 ms |
| Replay step (reveal next bar + UI update + payload) | ≤ 150 ms p95 | 300 ms |
| Backtest 5 years × 100 stocks, no Kronos, 4 workers | ≤ 5 min | 10 min |
| Backtest 5 years × 300 stocks full features | ≤ 20 min | 30 min |
| Walk-forward 3 folds × 100 stocks | ≤ 15 min | 20 min |
| Replay of 250 bars (backtest core) | ≤ 30 s | 60 s |
| Evaluation job for 1,000 due predictions | ≤ 30 s | 60 s |
| Idle memory (no jobs) | ≤ 900 MB RSS | 1.5 GB |
| Peak memory during scan / backtest (100 stocks, cached) | ≤ 2.5 GB RSS | 4 GB |
| Peak memory during Kronos mini forecast (CPU) | ≤ 2.5 GB RSS | 4 GB |
| Daily scan of 100 stocks with Kronos-mini on CPU (opt-in; model installed, reference machine) | ≤ 5 min | 8 min |
| Backup export (100 MB fixture data) | ≤ 30 s | 60 s |
| Restore + verification (100 MB archive) | ≤ 60 s | 120 s |
| Local API p95 for single-record GET | ≤ 100 ms | 200 ms |
| Longest blocking JS task on screen render | ≤ 200 ms | 400 ms |

- Local API load: 200 requests over 10 s must not corrupt data or exceed memory ceiling; SQLite busy errors = 0.
- Kronos runtime and failure budget is tested with a stub and a mocked slow worker: timeout path produces FAILED with error and the scan continues with reduced coverage.

### 13.3 Soak and stress
- **8-hour soak (nightly and before release):** loop crypto scans, evaluation jobs, UI polling, periodic backups, and paper triggers on `crash400`; assert no memory growth above 50 MB after warm-up, no orphaned jobs, no DB lock errors, no increasing error rate, and stable disk usage apart from configured logs.
- **Large-state stress:** 10,000 instruments, 5 years of daily bars, 100,000 predictions, 10,000 paper fills; every interactive target in 13.2 holds (or a documented deviation is approved); database migration and integrity checks still pass.
- **Battery/low-resource note:** CPU-only mode with 4 workers is the default; tests confirm worker count respects settings and the UI stays responsive during a full scan.

### 13.4 Acceptance criteria
- AC-TV-PF-01: Every row in 13.2 has a benchmark script and recorded result; release fails if any target is missed without an approved deviation note; no result exceeds its absolute ceiling.
- AC-TV-PF-02: Release benchmark report compares against the previous baseline and flags regressions over 20%.
- AC-TV-PF-03: 8-hour soak shows RSS growth ≤ 50 MB after warm-up, zero orphaned jobs, zero DB lock errors, and flat error rate.
- AC-TV-PF-04: Large-state stress passes all interactive targets and integrity checks.
- AC-TV-PF-05: Local API load test completes 200 requests in 10 s with p95 ≤ 100 ms and zero busy errors.
- AC-TV-PF-06: Benchmarks record machine, dataset, and version metadata; results for CPU and optional GPU runs are separate.

---

## 14. Regression testing

### 14.1 Suite tiers
| Tier | Content | When | Budget |
|---|---|---|---|
| PR-fast | Unit, contract, fast integration, seeded property, critical E2E, static security/leakage checks, fixture smoke | Every pull request / commit | ≤ 15 min |
| Nightly-full | All unit and integration, wide property and fuzz, full leakage matrix, E2E all flows, 8-hour soak, large-state stress, mutation sample, dependency audit | Nightly | ≤ 12 h |
| Release-candidate | All nightly content once on frozen candidate + benchmarks + manual acceptance S1–S14 + usability/comprehension + cross-OS restore + fresh install Windows and second OS | Each release | 3 days |
| Post-release | Upgrade fixtures from previous release; old backtest inputs still reproduce; comparison of live alerting and drift monitors | Each release + 2 weeks | — |

### 14.2 Golden-output and change control
- **Golden snapshots:** decision outputs for the `golden` scenario (labels, scores, confidence buckets, reasons), explanation templates' rendered text, cost breakdowns, sizing examples, backtest outputs, and scoreboard aggregates are stored as reviewable snapshots. A code change that alters any snapshot fails CI and requires an explicit `--update-golden` with a reviewer-approved diff and a version bump of the affected formula or template.
- **Formula versioning:** changes to indicators, scoring weights, decision thresholds, costs, risk formulas, or reasoning templates bump their version; old records keep their snapshot version; a regression test confirms old records render with stored values.
- **Every bug fix:** includes a regression test on the failing fixture; the bug's ID appears in the test name and commit message.
- **Backwards compatibility:** old databases migrate with data intact; backups from the previous two minor versions import; old saved backtest configs with retired strategies show a clear "strategy retired" warning (or migrate) rather than silently running differently.
- **Data snapshot pinning:** golden tests pin fixture data hashes; changing fixture data requires a reviewed version bump and recomputed expectations.
- **Flaky test handling:** reruns detect flakes (section 2.5); a quarantined test has an owner and 14-day deadline; release blocks on quarantined P0 tests.

### 14.3 Acceptance criteria
- AC-TV-RG-01: Any unapproved change to a golden decision, explanation, cost, sizing, backtest, or scoreboard snapshot fails CI with a field-level diff; approved updates require version bump and reviewer approval.
- AC-TV-RG-02: Formula/template changes without a version bump fail a check; old stored records still render with their snapshot values (test with a retired formula version).
- AC-TV-RG-03: Every fixed bug has a regression test that fails on the parent commit (spot-audited per release and required by review checklist).
- AC-TV-RG-04: Upgrade fixtures from the previous two minor releases migrate, pass integrity checks, and keep ledger/paper/backups usable; old backups import with a preview.
- AC-TV-RG-05: All four suite tiers run on schedule; the release-candidate tier is recorded as a report attached to the release.
- AC-TV-RG-06: The nightly suite passes on the release candidate with zero P0 skips and zero quarantined P0 tests.

---

## 15. UI, accessibility, usability, and end-to-end tests

### 15.1 End-to-end flows (fixture-backed browser build)
- S1 first run: onboarding with zero keys → starter download (fixture server) → dashboard with market status and sample/real data label. Completes under 15 minutes of tester time in manual runs; automated run checks every screen and stored profile.
- S2 beginner comprehension: open the top recommendation and confirm the card answers: what it suggests, one why, what could be lost at the stop (and in a gap), what to do next.
- S3 recommendation integrity: entry, stop, targets, R:R, size, max loss, ≥ 3 reasons, and invalidation present; record in the database equals UI values.
- S4 stale data: stale source → no BUY-type label; DATA_STALE with data timestamp shown.
- S5 risk limit: order exceeding 6% heat blocked with plain message and smaller valid size; accepting succeeds.
- S6 paper lifecycle: ticket → bracket order → next-bar fill → T1 partial with breakeven → stop hit → cash, position, realized P&L, R multiple, ledger, journal link → reset archive.
- S7 ledger evaluation: 5-day fixture reaches horizon → outcome, WIN/LOSS/NEUTRAL, MFE/MAE, benchmark, scoreboard → rerun creates no duplicates.
- S8 backup/restore portability: export → import on clean folder/other OS → preview → restore exactly; no keys.
- S9 backtest honesty (P1); S10 replay hides the future (P1); S11 model honesty (P1/P2); S12 controlled retrain (P1); S13 offline (P0); S14 upgrade safety (P0). These map to the manual scenarios in MASTER section 20 and the automated equivalents in sections 5, 6, 8, 10, 11.
- Additional flows: suggestion chip → confirmation → outcome; assistant question → cited answer with no state change; glossary tip keyboard open; RTL-free layout at 200% font size; empty/error/offline states.

### 15.2 Accessibility and content checks
- Automated `axe-core` scan on every screen and modal in E2E: zero serious or critical violations. Required: labels, names, focus order, focus visibility, 44 px targets, contrast ≥ 4.5:1 text and 3:1 UI, keyboard operation of every action, no colour-only meaning, respect reduced motion.
- Manual screen-reader pass (one of NVDA on Windows, VoiceOver on macOS, Orca on Linux) for Dashboard, Instrument page, Recommendation card, Practice ticket, and Backup; findings logged and fixed.
- Font scaling 150% and 200%: no clipped critical text, no overlapping controls (screenshot snapshots per critical screen).
- Glossary coverage: every underlined term in every screen has a glossary entry; automated scan finds zero missing entries.
- Confidence wording policy: user-facing copy uses the approved bucket and score words; the wording tests scan rendered DOM and API message strings for the banned list ("sure thing", "guaranteed", "risk-free", "will go up", "80% confident", "can't lose", "sure profit", and recommendations framed as advice to buy a real asset).
- Honesty lines: every backtest report, paper report, model forecast, and AI answer includes its required disclosure; automated DOM and API checks confirm presence and non-empty text.

### 15.3 Usability and comprehension (release gate for major UI changes)
- Protocol: 3 to 5 people with no investing experience, on the reference build with fixture data; 45-minute individual session; think-aloud; observer notes only (no coaching).
- Tasks (G1): (1) find the top suggestion and say what the App suggests; (2) say one reason and one thing that could change the view; (3) say what they could lose at the stop and in a gap; (4) find where the prediction accuracy is shown and say what the small sample means; (5) start a practice trade and find where to enter the amount. Success is judged against a written answer key.
- Pass condition: all three of the first three tasks answered correctly from screen text by every participant; tasks 4 and 5 by at least 80% of participants; any catastrophic confusion about loss or reliability is a blocker and must be fixed before release.
- Comprehension of "not validated": participants who see an unvalidated model panel can say, in their own words, that the model is not validated and is not a recommendation (≥ 80% correct).

### 15.4 Acceptance criteria
- AC-TV-UI-01: All critical E2E flows pass in CI on the fixture-backed build with zero console errors and zero requests to non-allow-listed hosts.
- AC-TV-UI-02: Automated accessibility scan reports zero serious or critical issues on every screen; the manual screen-reader checklist is completed for the five named screens each release.
- AC-TV-UI-03: At 200% font scaling, screenshot tests show no clipped critical text or overlapping controls on the critical screens.
- AC-TV-UI-04: Every underlined term has a glossary entry (zero missing); banned-word scans report zero hits in rendered text and API messages; required honesty lines are present on every model, backtest, paper, and assistant surface.
- AC-TV-UI-05: Usability sessions meet the pass condition in 15.3; results and fixes are recorded; any catastrophic confusion blocks release.
- AC-TV-UI-06: Unvalidated-model panels pass the comprehension check (≥ 80%) and display the "not validated — not a recommendation" tag in every tested state.

---

## 16. Test data, fixture, and environment management

- All fixtures live in `tests/fixtures/` with a manifest: name, version, hash, origin, licence note, and the tests that use it. A test fails if it loads an unlisted fixture or a hash-mismatched file.
- Fixtures are synthetic or clearly licence-safe. No real broker or vendor credentials, no personal data, no licensed exchange data is stored in the repository; fake credentials use obvious placeholder prefixes and are scanned by the leak gate.
- Synthetic data generators are seeded and deterministic; regenerating a fixture with its seed reproduces the hash; any intentional change bumps the fixture version and is reviewed.
- Fixture HTTP server scenarios are declared per URL and test; no test reaches the internet. Live smoke tests are tagged `live`, need an explicit opt-in, never run in CI, and print a reminder that they use real network and may hit rate limits.
- Test artefacts (screenshots, coverage, benchmark results, reports) are written to a temp or `test-results/` folder that is git-ignored except the committed baseline files; temp data folders are removed after tests.
- Seed control: every stochastic call takes an explicit seed in tests; CI seeds are fixed and recorded; a separate nightly job runs wide random seeds and reports any counterexample.

Acceptance:
- AC-TV-FX-01: Every fixture is listed in the manifest with a matching hash; an unlisted or modified fixture fails the suite.
- AC-TV-FX-02: No fixture contains a real credential, personal data, or licensed data (leak scanner and reviewer checklist).
- AC-TV-FX-03: Regenerating synthetic fixtures from their recorded seeds produces identical hashes.
- AC-TV-FX-04: The CI network-blocking fixture proves zero outbound calls in the default suite; `live` tests are excluded from every quality gate.

---

## 17. Security, privacy, compliance, and validation-gate enforcement tests

### 17.1 Security and privacy tests (detail in `SECURITY_AND_LOCAL_STORAGE_SPECIFICATION.md` section 17.1)
These groups run in CI and as release gates; this document requires them and does not replace them:
- Credential leak gate: planted fake secrets scanned across data folder, SQLite, Parquet, logs, error payloads, diagnostics, exports, backups, browser responses, and git tree. Any match fails.
- Redaction unit tests (headers, query strings, bodies, exceptions, URL keys, high-entropy strings).
- Local server tests: 127.0.0.1 binding, per-launch token on every route and SSE, Host/Origin checks, CSP/security headers, no CORS, XSS/injection/path-traversal fixtures.
- Secrets backends: keyring mock, vault encrypt/decrypt/tamper/wrong passphrase vectors, unavailable-store opt-in, delete-all.
- Archive attacks: traversal, absolute paths, symlinks, duplicate names, member and size limits, zip bomb, wrong passphrase, credential-containing archive.
- Exports: CSV formula injection, RFC 4180 escaping, exact decimals, timestamps, disclaimers.
- Privacy: allow-listed hosts only; personal financial data never in outbound payloads; assistant offline; erase-all fixture writes nothing to the network.
- Compliance: disclaimers on every required surface, no real-order endpoints or broker-order code paths (route scan plus import-graph check), no guarantee or advice wording, Paper/Replay badges whenever data is simulated, About disclosures present.

Acceptance:
- AC-TV-SC-01: All security, privacy, and compliance groups in 17.1 pass in CI; a planted secret or a removed disclaimer fails the build.
- AC-TV-SC-02: The route and code-path scan confirms no real-money order endpoint or broker order function exists; adding a real-order stub fails the compliance check.
- AC-TV-SC-03: Paper and Replay badges appear on every simulated screen and report in E2E; no simulated number is shown without its badge.

### 17.2 Validation-gate enforcement tests (the core of the "no unvalidated predictions" rule)
These tests exercise the complete path from model state to stored decision, API payload, explanation, and rendered UI.
- AC-TV-GATE-01: On a fresh install with no validated learned models, every actionable label in a fixture scan is supported only by deterministic rule modules; the stored decision snapshot records model weight 0 and experimental status for installed unvalidated models; the UI shows the experimental panel with the "not validated — not a recommendation" tag.
- AC-TV-GATE-02: For each blocking state (UNVALIDATED, PROBATION over cap, DEGRADED, SUSPENDED, missing/corrupt artifact), a fixture proves: weight is zero or capped per 8.2; no BUY/BUY MORE label exists whose only positive support is that model; the state tag and banner text render correctly; the scan does not crash on missing/corrupt artifacts.
- AC-TV-GATE-03: Probability and EV are absent in API and UI whenever the calibration version is missing or the scope has fewer than 30 scored outcomes; the break-even rate and the "cannot estimate your chance of success yet" message appear instead; a DOM/API string scan finds no percentage chance in these cases.
- AC-TV-GATE-04: A Kronos-positive-only fixture produces no BUY/BUY MORE; with a passing gate its weight stays within 25–30% of the ML weight; a 30-outcome failing stream zeroes the weight, shows the banner, and leaves labels unchanged versus the no-Kronos run.
- AC-TV-GATE-05: A model with backtest-only evidence cannot be promoted and gets zero live weight; the comparison view labels the evidence as backtest-only.
- AC-TV-GATE-06: Any scoreboard block with fewer than 30 scored outcomes displays counts, warning, and interval; a bare headline hit rate is absent (API and UI checks for samples 0, 1, 29; present at 30).
- AC-TV-GATE-07: Stale, insufficient, or unavailable data fixtures produce zero BUY/BUY MORE labels and the correct system state; no risk plan is shown as current.
- AC-TV-GATE-08: An unvalidated model's forecast never appears in the supporting reasons or explanation slots of an actionable card; it may appear only in the experimental panel with its status tag (DOM and stored-record checks).
- AC-TV-GATE-09: Banned-word scans report zero hits in templates, rendered DOM, API messages, exports, and reports; required honesty lines are present on every model, backtest, paper, and assistant surface.
- AC-TV-GATE-10: Assistant fixtures for "Should I buy this?", "How reliable is this prediction?", and "Is this model validated?" return grounded answers with citations to stored records, state the sample size and interval, refuse to call unvalidated models reliable, and never give a real-money instruction.
- AC-TV-GATE-11: Validation gates cannot be disabled: no settings key, environment variable, or API flag turns them off; a test build with a removed gate fails the gate suite, and a config attempt to bypass is rejected at startup or ignored with an audit warning (packaged builds only).
- AC-TV-GATE-12: For every actionable recommendation in a fixture scan, the stored record contains validation metadata (module coverage, model states/versions, calibration version or null, gates applied, formula versions); a missing field fails the test. The release audit records one manual verification per release candidate.

---

## 18. CI pipeline, quality gates, and release process

### 18.1 Pipeline stages
| Stage | Trigger | Content | Blocking |
|---|---|---|---|
| Pre-commit (local hooks) | Developer commit | Lint/format, fast unit tests for changed modules, secret scan, static leakage lint | Yes (local) |
| PR-fast | Pull request | Unit, contract, fast integration, seeded property, critical E2E, static checks, leakage fast subset, traceability check, coverage check, golden snapshots, validation-gate subset (AC-TV-GATE-01, 02, 03, 07, 09, 11) | Yes |
| Nightly-full | Nightly and on demand | Full integration, wide property/fuzz, full leakage matrix, all E2E, 8-hour soak, large-state stress, mutation sample, dependency audit, cross-OS fixtures | Yes for release |
| Release-candidate | Tagged release candidate | All nightly content once on frozen candidate, benchmarks, manual acceptance S1–S14, usability/comprehension, screen-reader pass, fresh install on Windows and a second OS, cross-machine backup restore, upgrade from previous release(s), full validation-gate suite, release checklist | Yes |
| Post-release | After release | Upgrade check from previous version, live smoke (opt-in), drift and alert monitoring review, regression triage | Monitored |

- CI runs on a clean machine image with no internet route to data providers (fixture server only); a network-blocking test confirms this.
- Test reports, coverage, benchmark results, golden diffs, and manual scripts are stored as release artefacts.
- A red PR-fast stage blocks merge. An approved waiver is allowed only for a non-P0 flaky test with an owner and deadline; waivers are listed in the release notes.

### 18.2 Release quality gates (all P0; any failure blocks release)
1. All automated P0 tests pass; zero P0 skips and zero quarantined P0 tests.
2. Coverage targets met (AC-TV-UN-01) and mutation score target met (AC-TV-UN-02) for the release cycle.
3. Full validation-gate suite (AC-TV-GATE-01–12) passes, including a manual audit sample.
4. Full leakage suite (AC-TV-LK-01–10) passes with zero failures.
5. Golden backtest, risk, paper, and scoreboard fixtures pass; no unapproved golden diff; formula and template versions bumped for changed rules.
6. Zero open critical or high severity bugs affecting risk math, ledger integrity, backup/restore, leakage, credentials, or validation gates.
7. Benchmarks within targets, or a documented deviation with measured numbers approved by the release owner; no absolute ceiling exceeded.
8. The 8-hour soak passes on the candidate.
9. Backup/restore verified on a second machine or clean OS install; upgrade from the previous release verified.
10. Manual acceptance S1–S14 executed and recorded; usability/comprehension pass condition met for major UI changes.
11. Security, privacy, and compliance checks pass, including credential leak scan and no-real-order scan.
12. Fresh install tested on Windows 11 and one other OS; traceability check shows every P0 FR/AC mapped.
13. Help text, formula appendix, and version numbers updated for every changed rule; release notes list changes, known limits, and waivers.

Acceptance:
- AC-TV-REL-01: The PR-fast pipeline blocks merges on any failed stage, as demonstrated by a planted failing check in CI configuration tests.
- AC-TV-REL-02: The release-candidate pipeline runs every gate in 18.2 and produces a signed-off checklist; a skipped or failed gate blocks tagging.
- AC-TV-REL-03: CI proves the default suite runs without provider network access, and `live` tests never run in a gate.
- AC-TV-REL-04: Manual acceptance results (S1–S14), usability notes, benchmark table, and waiver list are stored with the release artefacts and referenced in the release notes.

---

## 19. Requirements, traceability, and change notes

### 19.1 Requirements (FR-TV)
- FR-TV-01 (P0) Validation enforcement: the App never presents an unvalidated prediction, model, or uncalibrated probability as a reliable recommendation; the presentation matrix in 1.2 is enforced by code, API, UI, and tests.
- FR-TV-02 (P0) Test levels and fixtures: unit, contract, integration, property, E2E, performance, soak, and manual tiers as in section 2, with fixture manifests, fake clock, fixture server, and determinism controls.
- FR-TV-03 (P0) Traceability: every P0 FR and AC in every specification maps to an automated test or named manual script; CI enforces the mapping.
- FR-TV-04 (P0) Unit testing by component with coverage ≥ 85% on calculation-critical modules, ≥ 70% overall, and mutation score ≥ 80% on critical modules (section 3).
- FR-TV-05 (P0) Integration testing of the seven fixture pipelines and cross-service equality (section 4).
- FR-TV-06 (P1) Historical backtesting validation: known-answer golden backtest, execution and cost fixtures, metrics, walk-forward, multi-horizon, full-market simulation, and determinism (section 5).
- FR-TV-07 (P0) Future data leakage detection: DataView guard, kernel guard, perturbation invariance, truncation equivalence, model and calibration cutoffs, feature timestamps, replay payload scan, static checks, cheat canary (section 6).
- FR-TV-08 (P0) Prediction accuracy validation: outcome evaluator fixtures, scoreboard recomputation, calibration and Brier checks, small-sample honesty, drift alerts, no-backfill (section 7).
- FR-TV-09 (P0/P1) Model comparison and validation gates: independent comparison harness vs baselines, statistical tests, validation lifecycle, skill/calibration/promotion/retraining gates, no single-model reliance (section 8).
- FR-TV-10 (P0) Risk calculation validation: golden fixtures, property and invariant tests, no-probability-input rule, independent reference check, cross-module equality, limit and drawdown fixtures (section 9).
- FR-TV-11 (P0/P1) Paper trading tests: order checks, fill model, costs and taxes, accounting invariants, rebuild, reset, isolation, equivalence with backtest/replay, concurrency (section 10).
- FR-TV-12 (P0) Database integrity and storage tests: schema, migrations, triggers, crash/WAL, quarantine, integrity checks, Parquet, backup/restore, archive attacks, merges (section 11).
- FR-TV-13 (P0) API failure and resilience tests: upstream failure matrix, rate budgets, degradation, stale safety, local error envelope, job cancel/resume, chaos restarts (section 12).
- FR-TV-14 (P0) Performance, load, and soak testing with scripted benchmarks, reference profile, targets and ceilings, 8-hour soak, large-state stress (section 13).
- FR-TV-15 (P0) Regression testing: suite tiers, golden snapshots with approved diffs, formula versioning, bug-fix tests, backwards compatibility, flaky-test handling (section 14).
- FR-TV-16 (P0) UI, accessibility, usability, and end-to-end tests: critical flows, axe checks, screen-reader pass, 200% scaling, glossary coverage, banned-word and honesty-line scans, beginner comprehension protocol (section 15).
- FR-TV-17 (P0) Test data and fixture management: manifest, hash pinning, synthetic or licence-safe data only, no real credentials, live tests excluded from gates (section 16).
- FR-TV-18 (P0) Security, privacy, and compliance tests required as in section 17.1 (delegated to the security specification).
- FR-TV-19 (P0) Validation-gate enforcement tests AC-TV-GATE-01–12 run on every PR subset and full suite before release.
- FR-TV-20 (P0) CI pipeline and release quality gates as in section 18; no release with failed or skipped P0 gates.

### 19.2 Traceability to component specifications
| Specification / component | Primary test sections in this document |
|---|---|
| `MASTER_REQUIREMENTS.md` sections 17, 20 | All; manual scenarios S1–S14 in 15.1 and 18.2 |
| `DATABASE_SCHEMA.md` | 3.2 (storage), 4.1, 11, 14 |
| `TECHNICAL_ARCHITECTURE.md` | 2, 4, 12, 13, 18 |
| `AI_MODELS_SPECIFICATION.md` (baselines, classical ML, Kronos, FinBERT, retraining) | 3.2, 6, 7, 8, 15 |
| `PREDICTION_ENGINE_SPECIFICATION.md` (decision table, fusion, probability/EV, explanations) | 3.2, 6, 7, 8, 9, 17.2 |
| `RISK_MANAGEMENT_SPECIFICATION.md` | 9, 10, 12 |
| `HISTORICAL_BACKTESTING_SPECIFICATION.md` | 4, 5, 6, 13 |
| `PAPER_TRADING_SPECIFICATION.md` | 4, 10, 12 |
| `API_INTEGRATION_SPECIFICATION.md` | 3.2, 4.2, 12 |
| `UI_UX_SPECIFICATION.md` | 2.1, 4.2, 15, 17.2 |
| `SECURITY_AND_LOCAL_STORAGE_SPECIFICATION.md` | 11, 16, 17.1 |

### 19.3 Change notes
- **CN-TV-01:** This document turns the testing rules in `MASTER_REQUIREMENTS.md` section 17 and the acceptance criteria of all component specifications into one test plan with measurable gates. Component specifications remain authoritative for product behaviour; this document specifies how behaviour is proven.
- **CN-TV-02:** The validation lifecycle states (`UNVALIDATED`, `PROBATION`, `VALIDATED`, `DEGRADED`, `SUSPENDED`, `RETIRED`) and the presentation matrix in 1.2 formalise rules from `AI_MODELS_SPECIFICATION.md` (skill gate, Kronos cap, calibrated intervals) and `PREDICTION_ENGINE_SPECIFICATION.md` (small-sample honesty, probability absent below 30 outcomes).
- **CN-TV-03:** Deterministic rule modules (technical, fundamental, sentiment, fusion, risk, baselines) are the only sources that may create actionable labels without a gate; learned models require validation gates and can never be the only support for BUY or BUY MORE. This is consistent with existing specs and is now enforced by tests AC-TV-GATE-01–12.
- **CN-TV-04:** Coverage and mutation targets, benchmark ceilings, and pipeline budgets in this document are proposed initial values; they are baselined after the first working build and may only be tightened without a version note.
- **CN-TV-05:** "The App must not present unvalidated predictions as reliable investment recommendations" is a P0 invariant checked in code and tests, not only a documentation rule; removing or weakening any gate test is a release blocker.

**End of TESTING_AND_VALIDATION_SPECIFICATION.md**

