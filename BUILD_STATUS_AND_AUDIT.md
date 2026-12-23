# BUILD STATUS AND AUDIT

> Note (2026-12-19): a later platform build added real market data, AI models, replay, portfolio,
> watchlists, news, screener and a full web interface. See `PHASE_2_COMPLETION_REPORT.md` for
> the current status. The sections below describe the earlier vertical slice and are kept as history.

Date: 2026-12-18
Version built: 0.1.0 (first working vertical slice)
Status: **Partial implementation. Core loop is tested. Much of the full roadmap is not built.**
Roadmap progress: **Phase 0 (project skeleton, tooling, CI config, fixture framework) is done.**

## Phase 0 status (completed 2026-12-18)

Phase 0 added the project skeleton and tooling on top of the existing vertical slice:

- `pyproject.toml`: core and dev dependency groups, ruff lint rules, import-linter contracts
  (`core` must not import `adapters`, `services`, or `main`; adapters must not import
  services or main; services must not import main), coverage settings.
- `requirements-core.lock`: pinned core runtime packages (no dev or ML packages).
- `app/registry.py`: component registry with clear errors for duplicate and unknown names.
- `app/logging_setup.py`: rotating local log file under the data folder. No secrets are
  logged. The log path is printed at startup.
- `app/__main__.py`: `python -m app` starts the app; `--version` prints the version and data
  folder and exits.
- Scripts: `scripts/install.sh`, `install.bat` (core; `--dev`; `--lock`), `run.sh`, `run.bat`.
- `scripts/fixture_manifest.py`: builds or checks `tests/fixtures/MANIFEST.json` with SHA-256
  and size. The check fails on a missing, changed, or unlisted fixture.
- `tests/fixtures/base/base300.csv`: 300-bar synthetic OHLCV fixture (no real market data).
- `scripts/dev_check.py`: five stages: compile, fixture manifest, ruff lint, import-linter,
  and pytest with coverage (minimum 60%). `--static-only` skips the test stage.
- `.github/workflows/ci.yml`: `pr-fast` job on Ubuntu and Windows with Python 3.11 and 3.12
  (ruff, import-linter, fixture manifest, detect-secrets, dev_check) and a `nightly`
  placeholder job.
- `.secrets.baseline`: detect-secrets baseline for the current tree (no findings).
- `tests/test_phase0.py`: module import smoke test, core import purity, dev_check static
  pass, planted lint and import error failures, fixture hash and tamper checks, registry,
  logging, `--version`, CI workflow config, README Python requirement.

Phase 0 checks run on 2026-12-18:

- `python scripts/dev_check.py` on Windows with Python 3.14: passed all 5 stages;
  **129 tests passed**; total coverage 89.70% (minimum 60%).
- Fresh folder copy on Windows with Python **3.11.17**: `scripts/install.sh --dev` created
  `.venv` and installed core and dev tools; `.venv/Scripts/python.exe scripts/dev_check.py`
  passed all 5 stages; `python -m app --version` printed the version and data folder.
- Fresh copy with Python 3.11.17: `scripts/install.sh --lock` installed the locked core
  versions; `scripts/run.sh --version` worked.
- Planted-error tests confirm ruff, import-linter, and `dev_check --static-only` exit
  non-zero on a planted lint error and a planted core-to-service import.
- `detect-secrets` scan: 0 findings; baseline scan exits 0.
- Not verified here: Linux, Python 3.12, GitHub-hosted Actions runs (the folder is not a git
  repository and has no remote), `install.bat` and `run.bat` execution. The CI workflow is
  configured for those platforms; local runs cover Windows with Python 3.11 and 3.14 only.
- Known layering deviation kept for later phases: services import the SQLite adapter directly
  instead of through ports. The import contracts enforce core purity as required in Phase 0.

This audit describes what exists in the repository now, what was tested, what failed or is
uncertain, and what comes next. It does not soften gaps.

---

## 1. What has been built

Working code under `app/` (about 8,200 lines including tests):

| Area | Files | Purpose |
|---|---|---|
| Config | `app/config.py`, `config/default_settings.json`, `config/cost_presets.json` | Settings load and validation, data-folder selection |
| Money and models | `app/core/money.py`, `enums.py`, `models.py` | Exact Decimal money (floats rejected), labels v2, system states, candle and instrument objects |
| Costs | `app/core/costs.py` | Shared India equity delivery and CoinDCX spot cost model |
| Indicators | `app/core/indicators.py` | SMA, EMA, RSI (Wilder), ATR (Wilder), MACD, Bollinger, ADX/DI, Stochastic, OBV, ROC, VWAP, volume z-score, pivots, 52-week range |
| Risk engine | `app/core/risk.py` | Stop candidates and selection, targets, R:R gross/net, sizing, caps, gap stress, break-even, EV, portfolio limits, drawdown controls |
| Decision table | `app/core/decision.py` | Decision table v2, labels v2, reason codes, rule ids, explanation builder, banned-word scan |
| Analysis pipeline | `app/core/analysis.py` | Data gate -> technical score -> risk plan -> decision -> explanation (pure) |
| Paper engine | `app/core/paper.py` | Simulated account, append-only ledger, fills, average cost, realized P&L, TDS split, bracket-trade simulation |
| Backtest kernel | `app/core/backtest.py` | Causal signal scan, next-open entry, shared execution, metrics |
| Ledger | `app/core/ledger.py` | Canonical snapshot hash, outcome evaluation (first touch, deadband, VOID), scoreboard, Wilson interval |
| Storage | `app/adapters/database.py`, `app/adapters/migrations/0001-0003*.sql` | SQLite pragmas, forward-only migrations with checksums, 3 migration files |
| Public data parsers | `app/adapters/data/nse.py`, `coindcx.py`, `http_client.py` | NSE UDiFF bhavcopy, NSE equity master, symbol changes; CoinDCX markets, candles, tickers; guarded HTTPS client with allow-list, retries, Retry-After, budget |
| Services | `app/services/scan_service.py`, `paper_service.py`, `backup_service.py`, `risk_service.py`, `demo.py` | Demo data, scans, ledger persistence, paper orders, backup/restore/erase, risk calculator |
| API and UI | `app/main.py`, `app/web/index.html`, `static/app.js`, `static/styles.css` | Local FastAPI server, launch token, security headers, minimal 5-tab UI |
| Scripts | `scripts/dev_check.py`, `scripts/live_smoke.py` | Local check runner; opt-in live source check |
| Phase 0 tooling | `pyproject.toml`, `requirements-core.lock`, `app/registry.py`, `logging_setup.py`, `__main__.py`, `scripts/install.*`, `scripts/run.*`, `scripts/fixture_manifest.py`, `.github/workflows/ci.yml`, `tests/fixtures/` | Install, run, lint and import checks, fixture manifest, CI config |
| Tests | `tests/` (9 test modules) | 129 tests, all passing |
| Docs | `README.md`, this file | Run instructions and status |

Specification documents (`MASTER_REQUIREMENTS.md`, `TECHNICAL_ARCHITECTURE.md`, `DATABASE_SCHEMA.md`,
`TESTING_AND_VALIDATION_SPECIFICATION.md`, etc.), `DOCUMENTATION_REVIEW.md`, and
`DEVELOPMENT_ROADMAP.md` are unchanged from the documentation phase except where this audit
notes a mismatch.

The roadmap was awaiting approval when this build request arrived. This build treats the
request to continue as approval to start implementation, but **only a vertical slice** of the
roadmap was built. It is not Phase 0 through 25.

---

## 2. What is fully functional (tested)

- **Exact money and cost math.** Buy 16 x ₹500 gives ₹9.50 costs and average cost ₹500.59.
  Sell 16 x ₹545 gives ₹24.97 including DP ₹15.93. Crypto fee and TDS are separate entries.
- **Risk engine.** Stop selection (ATR, structure, percent cap, noise floor, too-wide block),
  targets and R:R, sizing (16 units; 15 with costs in budget; caps; zero capital block), gap
  stress, break-even rate, EV only with a supplied probability, limit checks, drawdown levels
  with hysteresis. Sizing output is identical when probability changes.
- **Indicators.** Head values and prefix (causal) checks pass; no future bar affects an
  indicator value.
- **Decision table v2.** System states win over all labels. Suitability, stop-hit override,
  score bands, BUY fallbacks, BUY MORE rules, crypto +5 confidence thresholds, and the
  "no single-module BUY" result are covered by table-driven tests.
- **Explanations.** Plain text built from the stored record; every tested number matches the
  record; banned-word scan runs on every generated text; honest note is always present.
- **Paper accounting.** Buy, sell, average cost, realized P&L, partial quantity rules, crypto
  TDS, ledger sum invariant, quantity invariant, rejection paths (no state change on failure).
- **Bracket trade simulation.** Entry next open plus slippage; stop before target on the same
  bar; gap fills at the open; T1 50% partial and breakeven stop; horizon exit; invalid entry
  below stop is skipped.
- **Ledger.** Predictions, snapshots, events, and recommendations are append-only at database
  trigger level. Snapshot payload hash and per-instrument chain are verified. Tampering is
  detected (test removes a trigger and edits payload; verifier reports it without repair).
  New scans supersede the old ACTIVE record and keep the old one intact. Evaluation writes one
  idempotent outcome. Scoreboard excludes NEUTRAL and VOID, shows Wilson interval, warns below
  30 scored outcomes, and never shows a probability.
- **Backtest kernel.** Deterministic; uses only bars up to the signal bar; entry at next open;
  returns `INSUFFICIENT_DATA` on short history; account invariants empty.
- **Storage.** WAL, foreign keys, `busy_timeout=5000`, `trusted_schema=OFF`, `secure_delete=ON`,
  `synchronous=NORMAL`; migration checksums; checksum mismatch blocks startup; FK enforcement.
- **Backup service.** Export zip with manifest, SHA-256 checksum, counts, README (personal-use
  market-data notice); validation rejects tampered data, newer format, credential-flagged
  manifests, credential-like text, path traversal entries, and non-zip files; restore makes a
  safety backup first and preserves data across a round trip; erase removes database files.
- **Guarded HTTP client.** Refuses non-allow-listed hosts and plain HTTP before any socket;
  retries 429 with `Retry-After`; does not retry 401/403; stops after retry limit; timeout
  error; local budget limit.
- **Parsers.** NSE UDiFF bhavcopy (EQ filter, 09:15 IST = 03:45 UTC, bad rows quarantined);
  NSE equity master; symbol changes; CoinDCX markets, USDT-only filter (INR, stablecoin, and
  leveraged tokens rejected), candles (descending reversed to ascending, 1,000 cap, seconds and
  milliseconds), pagination windows.
- **API security.** Loopback-only Uvicorn bind; per-launch token required on `/api/*` (except
  health); wrong or missing token gives 401; foreign Host and foreign Origin give 403; CSP with
  no `unsafe-inline` and no external origins; `nosniff`, `DENY` frame, `no-referrer`, no CORS
  header; non-JSON POST is refused with 415; errors use a plain `{error:{code,message}}` envelope
  without stack traces.
- **UI preview.** Served page loads with no console errors; it calls `/api/status` and
  `/api/recommendations` with the token; PAPER ONLY and DEMO DATA - SYNTHETIC badges appear;
  recommendation cards show the explanation, stop, targets, units, risk, R:R, break-even, and
  "Probability: not shown".
- **Live source smoke check (opt-in, not in tests).** On 2026-12-18:
  NSE UDiFF file for 2026-12-16 returned HTTP 200, 2,804 EQ rows parsed, 0 quarantined;
  NSE equity master returned HTTP 200 with 2,447 instruments; CoinDCX `markets_details`
  returned HTTP 200 (967 pairs, 20 USDT pairs kept by the filter); CoinDCX candles for
  `B-BTC_USDT` returned HTTP 200 with 10 candles in ascending order.

---

## 3. What is partially implemented

- **Database schema.** Only a subset of `DATABASE_SCHEMA.md` exists: settings, audit, jobs,
  source_health, instruments, candles, predictions, snapshots, events, status, recommendations,
  outcomes, paper accounts/orders/fills/positions/cash ledger/tax entries. Missing tables
  include fundamentals, news, model versions/training, backtests, replay, assistant, calendar,
  corporate actions, portfolio valuations, journal, and backup runs. The `predictions.model_id`
  foreign key to `model_versions` was omitted because that table does not exist yet.
- **Analysis.** Only the technical module runs. Fundamental, sentiment, ML, and market context
  modules are absent. As a result coverage is 25% for stocks (33% for crypto), confidence is
  capped by the spec rule "confidence cannot exceed coverage by more than 10 points", and the
  app **cannot issue BUY or BUY MORE labels**. It currently produces WATCHLIST and NO TRADE
  (and system states). This is honest but limits the learning loop.
- **Backtesting.** The kernel and metrics work, but with only one module no BUY signal appears,
  so a backtest on demo data makes zero trades. Trade mechanics are tested directly through the
  shared simulation function. Walk-forward, benchmarks, corporate actions, exports, and a
  backtest UI are not built.
- **Paper trading.** Market orders only, filled immediately at a given price or the latest
  stored close. Limit/stop/take-profit/bracket orders, cash reservation, market-hours queueing,
  corporate actions, portfolio valuation snapshots, alerts, journal, tax summary report, and
  the practice-ticket UI are not built. The bracket simulation exists for testing and future
  backtest use but is not exposed through the paper API.
- **UI.** Five simple tabs (Dashboard, Risk calculator, Paper trading, Ledger, Data and backup).
  There is no onboarding, money profile, glossary, charts, accessibility audit, or E2E suite.
  The UI calls only existing endpoints. It was checked by text snapshot, not by clicking every
  action and not at different screen sizes.
- **Backup and restore.** Export, validate, restore, and erase exist as services. Only export
  and erase are exposed through the API/UI. Restore has no API endpoint or UI flow and was
  tested directly at service level only. Scheduled backups, retention, section toggles,
  encryption, and CSV/JSON user exports do not exist.
- **Logging and secrets.** The app does not log passwords or tokens, but there is no structured
  rotating log handler or central redaction filter yet. Keyring, encrypted vault, and
  `SecretsPort` are not implemented because no API keys are needed for the current sources.
- **Source ingestion.** Parsers and the guarded HTTP client work, including against live
  endpoints, but there is **no ingestion job or API that stores live data**. The only data that
  can enter the app is `DEMO_SYNTHETIC` (clearly labelled, not real prices). There is no
  freshness evaluator or staleness job; `data_status` can only be passed by a caller.
- **Deployment.** No install script, lock file, CI workflow, linter config enforcement, or
  packaging check. `pyproject.toml` exists. `scripts/dev_check.py` runs compile and tests only.

---

## 4. What is still missing

From the roadmap phases 0–25, these are not built:

- Phase 0: CI pipeline, fixture manifest, README/run scripts for `.bat`/`.sh`, import-linter.
- Phase 2: data-folder single-instance lock, corrupt-file quarantine to `recovery/`, migration
  pre-backup, repositories layer, schema-doc DDL extraction test.
- Phase 3: keyring/vault secrets, log redaction filter, `/api/status` shell beyond basic health.
- Phase 4–7: full source health state machine, persistent quota budgets, NSE/BSE/CoinDCX
  ingestion jobs, Parquet archive, data quality quarantine table, Data Health UI.
- Phase 8: news adapters, RSS, dedupe, sentiment lexicon and engine.
- Phase 9: XBRL fundamentals parser, point-in-time snapshots, F-SCORE, red flags.
- Phase 11: market context, fusion of multiple modules, track-record and calibration inputs
  (currently fixed at neutral 50).
- Phase 14: PARTIAL_T1 outcome rows, calibration bins/Brier, bootstrap intervals, prediction
  trigger table, ledger repair tools.
- Phase 15: in-process job runner, scheduler, SSE, scan cancellation, settings/profile services.
- Phase 16–18: full beginner UI, onboarding, accessibility, practice ticket, journal, alerts.
- Phase 19–21: walk-forward backtesting, replay, local assistant.
- Phase 22: restore UI, scheduled backups, user data exports, import, Recovery Mode.
- Phase 23–25: classical ML, validation gates, Kronos, FinBERT, release hardening.

---

## 5. Tests performed and actual results

Command: `python -m pytest` (and `python scripts/dev_check.py`)

Result on 2026-12-18 (after Phase 0): **129 passed in 27.67s**; `dev_check` passed all 5
stages (compile, fixture manifest, ruff, import-linter, pytest with coverage); total
coverage 89.70%. No network calls are made by the tests; all fixtures are synthetic.
Earlier in the day the 118-test suite passed in 17.31s. The tests cover:

- `tests/test_phase0.py` — import smoke test, pure core imports, dev_check static pass,
  planted lint/import errors fail, fixture manifest hash/tamper/unlisted/missing checks,
  CI workflow gates, registry errors, local logging, `python -m app --version`.

- `tests/core/test_money_costs.py` — Decimal rules, rounding, buy/sell cost golden values,
  GST base, DP rules, crypto fee/TDS separation.
- `tests/core/test_risk.py` — Stop, target, R:R, EV, break-even, sizing, caps, gap stress,
  limits, drawdown, probability-independence.
- `tests/core/test_indicators_analysis.py` — Indicator hand values, prefix stability, score
  direction, confidence formula and cap, system states, no BUY with single-module coverage,
  explanation honesty and banned words.
- `tests/core/test_decision.py` — Decision-table rows, boundaries, ordered fallbacks, crypto
  thresholds, held rules, explanation numbers.
- `tests/core/test_paper.py` — Average cost, realized P&L, invariants, deposits, TDS, partial
  quantity rounding, bracket simulation paths (T2, stop-first, gap, T1 breakeven, horizon).
- `tests/core/test_ledger_backtest.py` — Hash, outcome evaluator scenarios, scoreboard,
  Wilson interval, sample warnings, causal/truncation checks, deterministic backtest.
- `tests/adapters/test_storage_adapters.py` — Pragmas, migrations, checksums, append-only
  triggers, unique active index, backup round trip and attack cases, erase, NSE/CoinDCX parsers,
  guarded HTTP client, retry/backoff/timeout/budget.
- `tests/services/test_services_api.py` — API auth, Host/Origin checks, headers, demo load,
  scan determinism and supersession, evaluation idempotency, ledger tamper detection, risk
  endpoint, paper API flow and reset, backup export, erase, error paths.

Other checks run:

- Live smoke script (real network, opt-in): results listed in section 2. This found and led to
  fixes for two real CoinDCX API details (see section 6).
- Local server start (`python -m app.main`), HTTP checks against `http://127.0.0.1:8810`, and a
  browser preview snapshot. Status, demo load, scan, recommendations, ledger verify, risk
  calculator, paper order, backup export, and static assets all returned success. The preview
  showed no console messages and only 200 responses for styles, script, status, and
  recommendations.
- Not run: coverage measurement, mutation testing, property-based/fuzz suites, accessibility
  scans, Playwright E2E, performance benchmarks, soak test, cross-OS test on Linux, Python 3.11
  run (only Python 3.14 on Windows was available on this machine).

---

## 6. Known bugs, gaps, and limitations (honest list)

1. **No BUY/BUY MORE labels can be produced today.** Confidence is capped by coverage
   (25% -> max 35 points) and the BUY threshold is 55. This is the specified behavior with one
   module, but it means the app currently cannot demonstrate an entry recommendation or a
   backtest trade on flat data.
2. **Live data is not connected to the app.** Only demo synthetic data can be loaded via API.
   Real NSE and CoinDCX responses were fetched only by the opt-in smoke script and were not
   stored. There is no risk of mixing demo data with real data, because real data cannot be
   imported yet.
3. **CoinDCX parser fixes from the live check.** The live `markets_details` response puts the
   quote currency in `base_currency_short_name` (for example `USDT`) and the coin in
   `target_currency_short_name`. The first parser version had these swapped and kept 0 pairs;
   it is fixed and covered by tests. The candles endpoint required `interval=1d` (it returned
   HTTP 422 for `resolution` alone); the smoke script now sends `interval`. The parser handles
   the object-shaped candle response (`open/high/low/close/volume/time`).
4. **Schema currency check.** `DATABASE_SCHEMA.md` uses `CHECK (length(currency) = 3)` on
   `instruments`, which rejects `USDT`. The migration uses `CHECK (currency IN ('INR','USDT'))`.
   The specification should be corrected.
5. **DP charge is charged on every sell fill.** The spec says the DP charge applies once per
   scrip per sell day. The paper and simulation code currently charge it per sell fill.
   Multiple partial sells of the same stock on one day would overcharge DP by ₹15.93 each.
6. **Crypto "costs in budget" fixture differs from the spec example.** The spec shows 0.8000
   units for 5 USDT budget, entry 100, stop 94. The code iterates with the shared round-trip
   cost function (fee plus slippage on both legs) and gives about 0.7826 units. Units still
   round down to step and never exceed 0.8333, but the number does not equal the document
   example. A decision is needed: change the spec example or define a different cost-in-budget
   estimate for crypto.
7. **Gap-stress figure is close to, not exactly, the document example.** Code gives total
   loss ₹821.24 and 1.711R (16 units, entry 500, stop 470, 4% gap, 2x slippage, statutory costs
   at stop). The test allows ₹2.5 tolerance; the spec says ₹1 tolerance on displayed gap
   amounts. A spec update or exact cost convention is needed.
8. **Default T2 is 2.0R, not the 2.5R in the written example.** With no resistance and no
   justification, `select_targets` returns T2 = entry + 2.0R (R:R 2.0), as the rule text says.
   The 2.5R figure in the example assumes a structure target. Risk tests check the explicit
   575 target separately.
9. **Decision table overlap at S = -15.** R-09 (`-40 < S <= -15`) and R-10 (`-15 <= S < 15`)
   both contain -15. The implementation applies R-09 first ("first match wins"). Tests record
   this. The spec table should be made non-overlapping.
10. **Drawdown control thresholds overlap.** With the default 10% limit, the soft trigger and
    the de-risk trigger are both 5%. The implementation applies the stronger control (DERISK)
    at that point. The SOFT level is effectively unreachable at the default limit. The spec
    should define distinct thresholds.
11. **Outcome evaluation simplifications.** T1-then-breakeven is scored as WIN with a fixed
    0.75R convention; neutral labels are recorded as NEUTRAL (never win/loss); MFE/MAE use
    high/low against entry; benchmark return is not filled. The full TESTING 7.1 matrix is not
    covered.
12. **Time handling is simplified.** Daily stock bars use 03:45 UTC (09:15 IST) for parsed NSE
    data, but demo bars use 00:00 UTC. Horizon due dates add calendar days, not trading days.
    There is no holiday calendar.
13. **No environment isolation for tests beyond temp folders.** Tests pass `tmp_path`; nothing
    writes into OneDrive or the user's real data folder during tests. The default app data
    folder is `%LOCALAPPDATA%\Financer` on Windows, which is outside the project folder.
14. **No git repository.** This folder is not a git repository, so no commits were made.
15. **Playwright/axe/browser automation not installed or run.** Accessibility and responsive
    layout are unverified.
16. **Not tested on Python 3.11 or on Linux.** Code targets 3.11+ but only Python 3.14 on
    Windows was exercised.
17. **`testserver` is accepted as a Host name.** This makes FastAPI's TestClient work. A local
    attacker cannot use the DNS rebinding path because the port must be loopback-bound and the
    Host must still resolve to localhost, but the allow-list should be tightened for release
    (for example allow it only when an environment flag for tests is set).

---

## 7. APIs, dependencies, and services requiring configuration

- **API keys:** none required. The app runs with no keys and no paid services.
- **Network:** the running app makes **no outbound requests** in normal use in this build.
  `scripts/live_smoke.py` makes optional requests to NSE archives and CoinDCX public
  endpoints. Yahoo and Google News are not implemented and send no requests.
- **Environment variables:** `FINANCER_DATA_DIR` (optional) sets the data folder. No others.
- **Launch token:** generated at each start; printed in the terminal URL and required as
  `X-App-Token` (or `?token=`). It is not stored in the database or in backups.
- **Python packages used at runtime:** fastapi, uvicorn, httpx, pydantic, cryptography (present
  in the environment but not yet used by any module), jsonschema (installed, not yet used),
  tzdata. `pyarrow`, `hypothesis`, `feedparser`, and `keyring` are installed on the machine
  but are not imported by runtime code. `pyproject.toml` lists them for future phases.
- **Test packages:** pytest. hypothesis is listed in the dev extra but property tests are not
  written yet.
- **Optional future sources (not configured, not active):** Upstox (free API, needs user
  account and token), CoinGecko Demo key (optional fallback), Yahoo Finance (off by default,
  unofficial, needs user opt-in). Groww Trading API is excluded from v1 because it is paid and
  its terms restrict storing platform content.

---

## 8. Costs and paid subscriptions that may eventually be required

- **Current build:** ₹0. No paid service, key, or subscription is needed.
- **Default planned sources:** NSE archive files and CoinDCX public data are free but limited
  (CoinDCX about 100 requests/minute and 1,000 candles per call, personal and non-commercial
  use). No cost, but terms and availability can change.
- **Optional, not built:** Upstox API is free with a user account; CoinGecko Demo is free with
  rate limits; a paid CoinGecko plan or a keyed news provider would cost money only if the
  user later chooses one. Groww Trading API costs about ₹499/month + GST or ₹4,999/year + GST
  and is not part of this app.
- **Cloud/LLM:** none. The local assistant in the planned P1 scope uses templates and stored
  records, with no paid model call. Any future hosted LLM would be opt-in and paid by the user.

---

## 9. Security and data-storage concerns

What is in place:
- Server binds to `127.0.0.1` and the UI uses a per-launch random token. Requests without the
  token, with a foreign Host header, or with a foreign Origin are rejected.
- Responses carry CSP (`default-src 'self'`, no inline script), `nosniff`, frame deny,
  no-referrer, and no CORS header. The UI uses no CDN, no analytics, and no cookies.
- No secrets are stored in the database, code, or backups. No API key storage exists yet.
- The database is the only persistent store. Backups include the SQLite file plus manifest and
  README; validation runs before any restore, and a safety backup is created first.
- Tests confirm that append-only tables reject UPDATE and DELETE and that tampered snapshots
  are detected.
- Demo data is clearly labelled `DEMO_SYNTHETIC` in the database, API, and UI. It is never
  presented as real market data.

Concerns and limits:
- The launch token appears in the browser URL query string (by design for easy local opening).
  It can remain in browser history. The token is regenerated each launch and is not a password.
  A header-only cookie flow would be safer for release.
- No rate limiting on the local API. Any local process that reads the token from the URL or
  session storage can call it.
- No central log redaction filter has been built yet. The code does not log tokens or keys, but
  later phases must add and test redaction.
- No encryption at rest for the database or backups. File permissions rely on the OS user
  profile. The data folder should not be placed in a synced folder (OneDrive and similar).
- Backup restore replaces the live database in place using the SQLite backup API. If the
  process crashes during the swap, the safety backup in `backups/` is the recovery path. There
  is no automatic Recovery Mode UI yet.
- The app is a learning tool. Nothing in it is investment advice; every explanation includes
  the honest note, and every recommendation shows "Probability: not shown".

---

## 10. Instructions to run the application locally

Requirements: Python 3.11 or newer on Windows or Linux. On this machine Python 3.14 is used.

```bash
# In the project folder
python -m pip install -e .
python -m pip install pytest
python -m app.main
```

Open the address printed by the app (it includes `?token=...`), normally
`http://127.0.0.1:8810/`.

Then in the page:
1. Click **Load demo data (synthetic, not real)**.
2. Click **Run scan**.
3. Open **Risk calculator**, **Paper trading**, **Ledger**, or **Data and backup**.

Run the tests with no network:

```bash
python scripts/dev_check.py
```

Optional real-source parser check (not part of tests, writes nothing to the database):

```bash
python scripts/live_smoke.py 2026-12-16
```

Data folder: `%LOCALAPPDATA%\Financer` on Windows, `~/.local/share/financer` on Linux.
Override it with the `FINANCER_DATA_DIR` environment variable. Do not use a synced folder.

A local preview was left running during this session at `http://127.0.0.1:8810/` with a
temporary data folder. It stops when the process or desktop session ends. Start it again with
`python -m app.main` to get a fresh token and your normal data folder.

---

## 11. Next recommended development steps

Small steps in this order. Each one should end with tests passing.

1. **Close the audit's open decisions in the specs:** currency check, DP once per day, the
   crypto cost-in-budget example, gap-stress tolerance, S = -15 boundary, drawdown thresholds.
2. **Build NSE and CoinDCX ingestion into the app.** Store real candles and instruments with
   source, `known_at`, and quality status; add a freshness evaluator; expose source health.
   Keep demo data and real data separate and clearly labelled.
3. **Add the missing analysis modules one at a time** (fundamentals, news/sentiment, market
   context). Each must carry its own coverage so confidence and BUY labels can legitimately
   rise above the current cap. Do not raise confidence without real module data.
4. **Finish paper order handling:** limit/stop/bracket orders, cash reservation, market-hours
   queueing, DP once per scrip per sell day, valuation snapshots, and order history UI.
5. **Expose restore and scheduled backups** in the API/UI, then test a restore into a clean
   data folder.
6. **Complete Phase 0 hygiene:** CI workflow, lock file, install scripts, import rules, and
   fixture manifest.
7. **Then P1:** walk-forward backtesting with leakage tests, replay, local assistant, and
   classical ML with the full validation-gate suite.

Until steps 2 and 3 are done, keep the app in learning/demo mode and keep the "no BUY label"
behavior. It is the honest result of the current data coverage.

**End of BUILD_STATUS_AND_AUDIT.md**
