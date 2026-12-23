# DEVELOPMENT_ROADMAP — Small Testable Phases from Empty Folder to Release

Version: 1.0 (for approval)
Date: 2026-12-18
Status: **Draft — awaiting user approval. No implementation starts until this roadmap is approved.**

Companions: all 12 specifications, `DOCUMENTATION_REVIEW.md` (resolutions referenced as RV-xx), `TESTING_AND_VALIDATION_SPECIFICATION.md` (test gates and IDs).

---

## 0. How to use this roadmap

- **Order:** build phases in number order. Every phase ends with a green test suite and a written completion record. Do not start a phase before its dependencies pass.
- **Small and testable:** each phase delivers one working slice. A phase is "done" only when its completion criteria (field 6) are met with evidence.
- **Rule:** where this roadmap and a specification differ, the specification wins; where an old spec conflicts with a resolution in `DOCUMENTATION_REVIEW.md`, the resolution wins.
- **Priorities:** P0 = first usable release (core loop, paper trading, backups, safety rules); P1 = proof and learning tools (backtesting, replay, assistant, classical ML); P2 = optional advanced (Kronos, FinBERT, fine-tuning); REL = release hardening.
- **File paths** below are relative to the repository root and follow `TECHNICAL_ARCHITECTURE.md` section 4.2 (`app/`, `tests/`, `config/`, `web/`, `scripts/`, `data/`). Tests live under `tests/` mirroring the source tree.
- **No live network in tests.** Each phase's tests use fixtures, a fake clock, and a fixture HTTP server unless stated as an opt-in `live` check.
- **Formula and template versions** start at the version written in the phase and bump whenever behavior changes.
- **No real-money code path** is created in any phase.
- **Labels:** all code uses labels v2 (BUY, BUY MORE, HOLD, PARTIAL SELL, SELL, WATCHLIST, IGNORE, NO TRADE) and system states (DATA_STALE, INSUFFICIENT_DATA, DATA_UNAVAILABLE).
- **Validation rule:** from phase 11 onward, the App never presents an unvalidated prediction, uncalibrated probability, or unvalidated learned model as a reliable recommendation (TESTING spec 1.2).

### Phase map

| # | Phase | Priority | Main output |
|---|---|---|---|
| 0 | Project skeleton, tooling, CI, fixtures | P0 | Installable empty app with quality gates |
| 1 | Domain models, ports, money/time, settings | P0 | Pure core types and settings defaults |
| 2 | SQLite core, migrations, unit of work | P0 | Schema v1 (migration base), storage adapter |
| 3 | Security baseline: secrets, logs, local server shell | P0 | Protected localhost app shell |
| 4 | HTTP layer, rate limiter, cache, source health | P0 | Polite network foundation |
| 5 | NSE-family adapters | P0 | Official Indian market data parsing |
| 6 | CoinDCX public adapter and optional sources | P0 | Crypto public data parsing |
| 7 | Market data persistence, Parquet, ingestion, staleness | P0 | Stored history and Data Health |
| 8 | News and sentiment engine | P0 | Headlines, dedupe, sentiment score |
| 9 | Fundamentals parser and engine | P0 | Point-in-time financial snapshots and score |
| 10 | Technical engine | P0 | Indicators, levels, setups, technical score |
| 11 | Market context, baselines, fusion, confidence | P0 | Composite score and honest confidence |
| 12 | Risk engine (pure calculations) | P0 | Stops, targets, size, limits, stress |
| 13 | Decision table v2 and explanation builder | P0 | Label, reasons, plain-language explanation |
| 14 | Ledger, evaluation, scoreboards | P0 | Never-overwritten predictions and honest results |
| 15 | Job runner, scheduler, analysis services and API | P0 | Working scan, API, SSE progress |
| 16 | Beginner UI core | P0 | Usable app: onboarding, dashboard, recommendation, calculator |
| 17 | Paper trading engine and service | P0 | Practice accounts, orders, fills, ledger |
| 18 | Paper trading UI and performance | P0 | Practice ticket, portfolio, journal, tax summary |
| 19 | Backtesting and walk-forward | P1 | Honest backtest reports |
| 20 | Historical replay | P1 | Step-by-step hidden-future replay |
| 21 | Local research assistant | P1 | Grounded, cited, read-only helper |
| 22 | Backup, restore, export, portability, erase | P0 | Safe portability and recovery |
| 23 | Classical ML, validation gates, model comparison UI | P1 | Learned models with enforced gates |
| 24 | Kronos optional runtime (and deferred P2 items) | P2 | Optional model, explicit download |
| 25 | Release hardening and quality gates | REL | Signed-off release candidate |

---

## Phase 0 — Project skeleton, tooling, CI, and fixture framework (P0)

1. **What to build.** Repository layout from TECH 4.2, Python 3.11+ package skeleton, dependency groups (`core`, `dev` now; `ml`, `kronos`, `finbert` declared later), install/run scripts (skeleton), configuration loader stub, logging setup, test runner, CI pipeline stages (PR-fast, nightly placeholders), fixture folder, fixture manifest tool, and `scripts/dev_check`.
2. **Files to create.** `pyproject.toml`, `requirements-core.lock`, `.gitignore`, `README.md`, `app/__init__.py`, `app/config.py`, `app/registry.py`, `scripts/install.bat`, `scripts/install.sh`, `scripts/run.bat`, `scripts/run.sh`, `scripts/dev_check.py`, `scripts/fixture_manifest.py`, `tests/conftest.py`, `tests/fixtures/MANIFEST.json`, `tests/fixtures/base/base300.csv`, `.github/workflows/ci.yml` (or documented local CI).
3. **Dependencies.** None (first phase). Tools: pytest, pytest-cov, Hypothesis, Playwright + axe-core (dev), gitleaks/detect-secrets, import-linter, ruff (or flake8).
4. **Expected functionality.** `install` creates a venv and installs `core`; `run` starts a stub that prints the version and data folder; `dev_check` runs lint, import rules, tests, and coverage; CI blocks on failures; fixture manifest check fails on unlisted or changed fixtures.
5. **Testing requirements.** Smoke test that imports every module and runs `dev_check`; import-linter test confirms core does not import adapters/services/api; fixture hash test; a deliberately unlisted fixture fails; CI config test (planted failing check blocks).
6. **Completion criteria.** Fresh clone installs on Windows and Linux with Python 3.11 and 3.12; `scripts/dev_check` passes with an empty test suite; CI PR-fast pipeline runs and fails on a planted lint/import error; no network needed; README lists Python 3.11+ requirement.

---

## Phase 1 — Domain models, ports, money and time primitives, settings defaults (P0)

1. **What to build.** Pure domain layer: canonical enums (labels v2, system states, markets, timeframes, horizons, event flags, reason codes), immutable value objects for money and prices (Decimal, currency, exact string form), IDs, clock abstraction, calendar interface types, error taxonomy with machine codes and plain messages, port protocols (MarketDataPort, FundamentalsPort, NewsPort, Storage/UnitOfWork, ModelRuntimePort, SecretsPort, Notifier, AssistantPort stub), and `config/default_settings.json` with JSON Schema validation and precedence rules (TECH 25.1).
2. **Files to create.** `app/core/models/*.py` (`money.py`, `enums.py`, `instrument.py`, `candle.py`, `recommendation.py`, `risk.py`, `errors.py`, `ids.py`), `app/ports/*.py` (`market_data.py`, `fundamentals.py`, `news.py`, `storage.py`, `model_runtime.py`, `clock.py`, `secrets.py`, `notifier.py`, `assistant.py`, `files.py`), `app/adapters/clock/system_clock.py`, `app/adapters/clock/fixed_clock.py` (test helper), `config/default_settings.json`, `config/settings.schema.json`, `tests/core/test_money.py`, `tests/core/test_settings.py`, `tests/core/test_enums.py`.
3. **Dependencies.** Phase 0. Libraries: Pydantic v2, jsonschema (or Pydantic model for settings schema), tzdata.
4. **Expected functionality.** Exact decimal money arithmetic with INR and USDT; UTC timestamps; settings load and validate; invalid settings fail with plain messages; all enums match the specifications; no I/O or network in core.
5. **Testing requirements.** Decimal round-trip and rounding tests (₹0.01); no-float rule test; settings precedence and schema failure tests; enum snapshot test against labels v2 and system states; clock port with fixed clock; port protocol conformance stubs.
6. **Completion criteria.** Unit tests pass with ≥ 95% coverage on `app/core/models`; settings file validated at startup with a clear error for missing keys; no module in `core` imports an adapter; horizon defaults match C-08 (10/40 stocks, 5/14/45 crypto).

---

## Phase 2 — SQLite storage core, migrations, unit of work (P0)

1. **What to build.** SQLite adapter with the required pragmas (WAL, foreign_keys, busy_timeout, trusted_schema=OFF, secure_delete=ON, synchronous=NORMAL), forward-only migration runner with checksums and pre-migration backup, UnitOfWork and repositories for the first tables (migration 0001: `schema_migrations`, `settings`, `settings_history`, `user_profile`, `risk_profile_versions`, `audit_log`, `jobs`, `job_log`, `backup_runs`, `snapshots`; migration 0002: instruments, aliases, sources, candles, quotes, calendar tables, corporate_actions, data_quality_log, source_health, instrument_quality, parquet_files, http_cache), append-only triggers, single-writer lock and data-folder lock file, exact decimal storage helpers.
2. **Files to create.** `app/adapters/storage/sqlite/connection.py`, `unit_of_work.py`, `runner.py`, `migrations/0001_core.sql`, `migrations/0002_market_data.sql`, `repositories/*.py` (settings, audit, jobs, instruments, candles, quality), `app/adapters/files/local_files.py`, `tests/adapters/storage/*`, `tests/services/test_migrations.py`, `tests/core/test_schema_doc.py` (extracts DDL from `DATABASE_SCHEMA.md` and applies it to SQLite).
3. **Dependencies.** Phases 0–1. Library: pyarrow not yet needed (phase 7).
4. **Expected functionality.** Database created in a chosen data folder; migrations run automatically with backup; repositories store and read records; append-only tables reject UPDATE/DELETE; a second instance on the same data folder is refused with a plain message; corrupt file is quarantined to `recovery/`.
5. **Testing requirements.** Tests listed in TESTING 11 and 3.2 (storage): pragmas per connection, migration from every prior version, failed migration rollback, trigger coverage generated from the schema table list, decimal round-trip, WAL crash fixture, data-folder lock, schema-doc DDL test with all security pragmas (G-05), recovery quarantine.
6. **Completion criteria.** All storage tests pass; every append-only table in the schema has trigger tests; `schema_migrations` has checksums; rebuilding the app from an empty data folder takes under 2 s; no raw SQL outside the storage adapter (import scan).

---

## Phase 3 — Security baseline: secrets, redaction, local server shell (P0)

1. **What to build.** `SecretsPort` with OS keyring backend, encrypted vault fallback (AES-256-GCM, scrypt KDF), and delete-all flow; structured logging with rotating file handler and central redaction filter; FastAPI app factory with loopback-only binding, per-launch session token, Host/Origin checks, CSP and security headers, no CORS/cookies, standard error envelope; health endpoint; static shell page with no external assets; about/version endpoint; data-folder path and summary endpoint.
2. **Files to create.** `app/adapters/secrets/keyring_store.py`, `encrypted_vault.py`, `null_store.py`, `app/security/redaction.py`, `app/security/tokens.py`, `app/security/headers.py`, `app/logging_setup.py`, `app/main.py`, `app/api/deps.py`, `app/api/errors.py`, `app/api/routers/health.py`, `app/api/routers/privacy.py` (stub summary, erase-all in phase 22), `app/web/index.html`, `app/web/css/tokens.css`, `app/web/js/api.js`, `tests/api/test_security.py`, `tests/adapters/secrets/*`, `tests/security/test_redaction.py`, `tests/security/test_leak_gate.py`.
3. **Dependencies.** Phases 0–2. Libraries: FastAPI, Uvicorn, keyring, cryptography; dev: gitleaks/detect-secrets.
4. **Expected functionality.** App opens at `http://127.0.0.1:8810` in a browser with a launch token; requests without the token or with a foreign Origin/Host are rejected; a saved key can be stored, replaced, masked (last 4 only), and deleted; logs and error responses contain no secrets; static shell loads with CSP and no CDN.
5. **Testing requirements.** Security test groups from TESTING 17.1 (redaction, token/Host/Origin, headers, vault tamper/wrong passphrase, keyring mock, leak gate, no CORS, path checks); plain-language error envelope tests; a planted secret in a log/response fails the leak gate.
6. **Completion criteria.** All security baseline tests pass; server cannot bind to non-loopback (verified by config test); a false token gets 401/403; all response headers present; data folder created with user-only permissions; no outbound connection during shell load.

---

## Phase 4 — HTTP layer, rate limiter, cache, source health, fixture server (P0)

1. **What to build.** Shared HTTP client for adapters with timeout, retries, backoff with jitter, `Retry-After` handling, non-retryable status mapping, redacted debug logging, and allow-list enforcement; token-bucket + persistent daily/monthly quota budget manager with priority queue and 90% throttling state; `http_cache`; `SourceError` types with plain messages; health state machine (OK/DEGRADED/DOWN after failures, pause); fixture HTTP server with scenario fixtures for the failure matrix; adapter base class and shared contract test suite.
2. **Files to create.** `app/adapters/data/http_client.py`, `rate_limiter.py`, `base.py`, `errors.py`, `app/services/source_health.py`, `app/services/budget_service.py`, `app/adapters/data/fixture_server.py` (test helper), `config/source_allowlist.json`, `tests/adapters/data/test_http_client.py`, `tests/adapters/data/test_rate_limiter.py`, `tests/adapters/data/test_contract_base.py`, `tests/fixtures/http/*` (failure scenarios).
3. **Dependencies.** Phase 3. Library: httpx; dev: pytest-httpserver or respx.
4. **Expected functionality.** Any adapter built on the base gets caching, retries, budget enforcement, health updates, and safe errors automatically; a 429 with `Retry-After` waits exactly; 4xx auth errors stop retrying; CoinDCX 100 req/min and 1,000 candles/call are enforced by configuration; non-allow-listed hosts are refused before any socket opens.
5. **Testing requirements.** TESTING 12.1 failure rows at the client/limiter level: 429 with/without header, 500/503 transitions, timeouts, connection reset, malformed body, 401/403, TLS refusal, redirect to non-allow-listed host; fake-clock budget tests; quota persistence across restart; cache TTL/ETag tests; no retry storm.
6. **Completion criteria.** Contract base tests pass; failure-matrix unit tests pass with exact retry counts and backoff bounds; budget tests show zero limit violations; allow-list check blocks a planted non-listed host; all error messages have machine code and plain text.

---

## Phase 5 — NSE-family adapters (P0)

1. **What to build.** Adapters and pure parsers for: NSE UDiFF bhavcopy (dates from 2 Jan 2024), NSE legacy bhavcopy (earlier dates, stops ~5 Jul 2024), NSE `EQUITY_L.csv` master, `symbolchange.csv` / `namechange.csv`, NIFTY Indices daily CSV, BSE bhavcopy cross-check (low rate), NSE corporate actions RSS/CSV and holiday calendars. Each adapter declares capabilities, rate policy, terms note, checked date, allow-list hosts.
2. **Files to create.** `app/adapters/data/nse_bhavcopy.py`, `nse_master.py`, `nifty_indices.py`, `bse_bhavcopy.py`, `nse_actions.py`, `calendar_file.py`, `config/holiday_calendar/*.json`, `tests/adapters/data/test_nse_*.py`, `tests/fixtures/nse/*` (UDiFF sample, legacy sample, master CSV, symbol change, index CSV, BSE CSV, action RSS, 404/404-holiday/format-error cases).
3. **Dependencies.** Phase 4. No new libraries (stdlib csv/zip/xml, httpx, feedparser already present).
4. **Expected functionality.** Given a date range, download and parse daily OHLCV and turnover for all NSE equities, index history, symbol aliases, and corporate actions into canonical records with provenance; invalid rows are quarantined with reasons; holidays handled without false errors; rate spacing respected.
5. **Testing requirements.** Contract tests per adapter (request construction, UA headers, parsing fixtures, error mapping, retry, cache, staleness, timezone); legacy vs UDiFF switch by date; NSE 404 on holiday → informational, on trading day → error (G-07); cross-check conflict > 0.5% flags `SOURCE_CONFLICT`; pagination and spacing with fake clock; no live network.
6. **Completion criteria.** All NSE-family contract tests pass; a fixture date-range run produces the expected canonical candle and action rows; quarantined rows have reasons; every adapter passes the shared contract suite; one opt-in `live` smoke test is defined but excluded from CI.

---

## Phase 6 — CoinDCX public adapter and optional sources (P0)

1. **What to build.** CoinDCX public adapter: markets/markets_details, tickers, candles (descending order reversed, max 1,000 per call, pagination by `endTime`/`startTime`, discovered history depth per pair), strict 100 requests/minute budget; instrument filter that keeps **USDT-quoted spot pairs only** (C-07); optional CoinGecko Demo fallback (keyless + user key, attribution); opt-in Yahoo adapter (OFF by default) behind the same ports; Upstox adapter skeleton (flags off) as a documented optional source.
2. **Files to create.** `app/adapters/data/coindcx.py`, `coingecko.py`, `yahoo.py`, `upstox.py` (stub with capabilities only; full in P1 if enabled), `app/services/universe_service.py` (crypto filter rules), `tests/adapters/data/test_coindcx.py`, `test_coingecko.py`, `test_yahoo.py`, `tests/adapters/data/test_inr_pairs_excluded.py` (G-04), `tests/fixtures/coindcx/*`, `tests/fixtures/coingecko/*`, `tests/fixtures/yahoo/*`.
3. **Dependencies.** Phase 4. Library: yfinance (already in `core`).
4. **Expected functionality.** Fetch CoinDCX USDT pairs, tick size/step/minima, daily and 1h candles, tickers as canonical records; INR-quoted pairs are rejected by the universe filter and never enter universes, scans, paper, or backtests; CoinGecko is used only as labelled fallback and context with attribution; Yahoo works only when enabled and is labelled unofficial.
5. **Testing requirements.** Descending candle order; 1,000-candle cap never exceeded; fake-clock 10-minute busy backfill shows ≤ 100 requests/minute; depth discovery stops cleanly; rate limit 429 pause; fallback labelling; source conflict; Yahoo default-off test (no request when disabled); allow-list tests for Yahoo hosts; CoinGecko attribution present in payload; INR-pair exclusion test.
6. **Completion criteria.** All adapter contract tests pass; crypto market scope test proves only USDT pairs are tradable/analysable; default configuration makes zero Yahoo or Google News requests; one opt-in `live` smoke test per source is documented and excluded from CI.

---

## Phase 7 — Market data persistence, Parquet archive, ingestion jobs, staleness, Data Health API (P0)

1. **What to build.** Normalizer and validator (types, duplicates, timezone, high<low, extreme jumps, NaN), quarantine writing, dataset versioning and `known_at`/`ingested_at`; candle persistence in SQLite (hot) and Parquet archive with temp-write → checksum → rename → manifest-register protocol and verifier; parquet decimal type `decimal128(28,10)` (RV-DB-04); ingestion jobs (daily bhavcopy range, NSE master weekly, NIFTY index, CoinDCX candles backfill, corporate actions), idempotent and resumable; `FreshnessEvaluator` and staleness rules; Data Health API and source status; starter download plan (default 1 year, C-14) with estimate and progress.
2. **Files to create.** `app/services/ingestion_service.py`, `market_data_service.py`, `quality_service.py`, `staleness.py`, `app/adapters/storage/parquet/writer.py`, `reader.py`, `verifier.py`, `manifest.py`, `migrations/0003_sources_and_batches.sql` if needed, `app/api/routers/data.py`, `config/default_refresh.json`, `tests/services/test_ingestion.py`, `tests/adapters/storage/test_parquet.py`, `tests/core/test_freshness.py`, `tests/fixtures/parquet/*`.
3. **Dependencies.** Phases 2, 4, 5, 6. Library: pyarrow.
4. **Expected functionality.** Fixture and real refreshes populate instruments, candles, actions, quality rows, and Parquet files; unchanged data is not re-downloaded; a crash during Parquet write leaves no unregistered file; Data Health shows per-source status, last success, row counts, quarantined rows, and staleness; starter download has a measured estimate and can be cancelled and resumed.
5. **Testing requirements.** Parquet protocol crash points, checksum tamper, manifest-only reads, path safety, scale check; ingestion idempotency/resume; quarantine reasons; staleness unit tests (session calendar, weekend, holiday, crypto UTC); freshness gate states; a full fixture refresh is deterministic (hash); Data Health API tests.
6. **Completion criteria.** Fixture refresh and re-run produce identical stored rows and no duplicates; all Parquet and ingestion tests pass; a simulated offline/failed refresh leaves cached data readable with correct staleness flags; starter 1-year download estimate is recorded and shown.

---

## Phase 8 — News adapters and sentiment engine (P0)

1. **What to build.** RSS adapters for NSE announcements/results/actions, Economic Times, Mint (ON by default); Google News RSS (OFF by default, opt-in); optional GDELT stub (OFF, P1); canonical news storage (headline, publisher, URL, published time, short snippet, query, hash — never full text); dedupe by URL and near-identical headline within 48 h; instrument entity/alias matching with false-positive checks; S-LEX lexicon scorer (versioned) + VADER baseline; negation handling, recency decay, event classification; 3-day/7-day aggregates and coverage rules; sentiment engine.
2. **Files to create.** `app/adapters/data/nse_rss.py`, `publisher_rss.py`, `google_news.py`, `gdelt.py` (stub), `app/core/engines/sentiment/lexicon.py`, `vader_adapter.py`, `matcher.py`, `aggregate.py`, `engine.py`, `config/lexicon/*.json`, `app/services/news_service.py`, `sentiment_service.py`, `migrations/0004_news.sql`, `tests/core/engines/test_sentiment.py`, `tests/adapters/data/test_rss.py`, `tests/services/test_news_service.py`, `tests/fixtures/news20/*`.
3. **Dependencies.** Phases 2, 4, 7. Libraries: feedparser, VADER lexicon (vaderSentiment or vendored lexicons).
4. **Expected functionality.** A refresh stores deduplicated headlines matched to instruments; sentiment scores and aggregates are produced with lexicon version stored; an empty or unavailable feed lowers coverage instead of guessing; Google News sends no requests unless enabled; no article pages are fetched.
5. **Testing requirements.** Fixtures `news20`: dedupe, entity/alias matching including false positives, negation, recency decay, event classification, 15:30 boundary, future item excluded; no-full-text-fetch test; stored fields whitelist test; disabling a source removes future fetches only; attribution fields present; sentiment engine scoring on fixed fixtures; tool/lexicon version stored.
6. **Completion criteria.** All news and sentiment tests pass; stored news contains only allowed fields; disabling each source works; Google News default-off test passes; sentiment engine runs on fixture data with versioned output and coverage reasoning.

---

## Phase 9 — Fundamentals parser and engine (P0)

1. **What to build.** Adapter for NSE Integrated Filing (Financials) discovery from the newer endpoint and older financial-results pages, XBRL download and local parsing (standalone/consolidated, revenue, expenses, profit, EPS, debt, equity, cash flow, audit flags), broadcast time as the only `known_at`, XBRL content hash, parser version, sector/industry master; snapshots and metric storage; F-SCORE rules (sector-aware), red flags (pledge > 25%, negative net worth, three periods of negative operating cash flow, audit qualification), coverage and staleness (filing older than 180 days lowers coverage); backfill limits documented.
2. **Files to create.** `app/adapters/data/nse_filings.py`, `app/core/engines/fundamental/xbrl_parser.py`, `rules.py`, `red_flags.py`, `sector_rules.py`, `scoring.py`, `engine.py`, `app/services/fundamentals_service.py`, `migrations/0005_fundamentals.sql`, `tests/core/engines/test_fundamental.py`, `tests/adapters/data/test_nse_filings.py`, `tests/fixtures/filings/*` (bank, NBFC, manufacturer, loss-making, missing-field).
3. **Dependencies.** Phases 2, 4, 7. Libraries: stdlib XML parsing (no new heavy dependency); sector mapping data file.
4. **Expected functionality.** Filing XBRL is parsed into a dated snapshot with filing time and source URL; engine computes F-SCORE and red flags for eligible stocks; missing/old data reduces coverage and confidence; no fundamental data is ever backfilled with period-end dates; backtest paths can state coverage limits.
5. **Testing requirements.** Five filing fixtures plus missing field, restated period, unit variants; XBRL hash and parse version stored; broadcast-time-only test (period end must never be used as `known_at`); red-flag thresholds and sector switching; coverage/staleness rules; parser rejects malformed XML and quarantines; score output on fixed fixtures.
6. **Completion criteria.** All fundamental tests pass; five fixture companies parse to hand-verified values within tolerance; engine score reproducible; filing older than 180 days lowers coverage as specified; no future-dated fundamental can enter a snapshot.

---

## Phase 10 — Technical engine (P0)

1. **What to build.** Versioned pure formulas for the P0 indicator set (SMA, EMA, RSI, MACD, ATR Wilder, Bollinger, ADX/DI, Stochastic, OBV, ROC, VWAP, volume z-score, 52-week range, pivots), candlestick seed patterns, support/resistance clustering, gap statistics, setup classification (pullback, breakout, trend, base), multi-timeframe conflict handling, indicators cache (`indicator_definitions`, `indicator_values`), and technical score components with formula version.
2. **Files to create.** `app/core/formulas/indicators.py`, `patterns.py`, `levels.py`, `app/core/engines/technical/engine.py`, `scoring.py`, `setups.py`, `app/services/indicator_cache.py`, `migrations/0006_indicators.sql`, `tests/core/test_indicators.py`, `tests/core/engines/test_technical.py`, `tests/fixtures/golden/indicator_reference.json`.
3. **Dependencies.** Phases 1, 2, 7. Libraries: numpy, pandas.
4. **Expected functionality.** Given a candle series up to `as_of`, compute every indicator, levels, and a technical score with component breakdown and version; results are cached by inputs hash; insufficient history returns `INSUFFICIENT_DATA` with reasons; adjusted series are computed from raw prices and corporate actions on read.
5. **Testing requirements.** Reference values on `base300` within 1e-6; edge cases (flat, all-time high, spike, zero volume, missing bars, NaNs, gaps, weekend/holiday, short series, negative/zero price rejected); multi-timeframe conflict; adjusted vs raw; formula version stored; determinism; cache hit/invalidation by version.
6. **Completion criteria.** All indicator reference tests pass; technical engine output on golden fixture is stored as an approved snapshot; formula versions exist in constants; scanning 100 instruments from cache is computed only (no future data); no formula exists twice in the codebase.

---

## Phase 11 — Market context, baselines, fusion, confidence (P0)

1. **What to build.** Market context engine (index trend, breadth, volatility regime rules, sector moves), deterministic baselines (B-NAIVE, B-DRIFT, B-MAJORITY, B-BUYHOLD, volatility baselines) and their scoreboard hooks, fusion weights with redistribution for missing modules and crypto, conflict penalty, market-context adjustments, confidence formula (coverage, agreement, strength, track record neutral 50 until 30 outcomes, calibration absent), probability/EV placeholders that stay empty without calibration version and 30 outcomes, and the "no single-module BUY" and "no unvalidated model weight" hooks.
2. **Files to create.** `app/core/engines/market_context/engine.py`, `regime.py`, `breadth.py`, `app/core/engines/baselines/*.py`, `app/core/recommendation/fusion.py`, `confidence.py`, `probability.py`, `gate.py` (validation-state gate), `tests/core/test_fusion.py`, `tests/core/test_confidence.py`, `tests/core/test_probability.py`, `tests/core/test_validation_gate.py` (AC-TV-GATE-01, 03, 05, 07, 09, 11 subset).
3. **Dependencies.** Phases 1, 10. No new libraries.
4. **Expected functionality.** Module scores combine into raw and final composite S with recorded weights; confidence has five named components and bucket (Low <55, Medium 55–70, High >70); probability and EV are null unless calibration metadata exists; a learned model without `VALIDATED` state contributes zero; a BUY with only one positive module is blocked unless an override rule applies (specified in phase 13).
5. **Testing requirements.** Hand-computed fusion cases; weight sums; redistribution for crypto and missing modules; conflict penalty; confidence boundaries and track-record neutral rule; probability absent below 30 outcomes and without calibration; no-probability-input test at this level; validation-state gate tests (UNVALIDATED, DEGRADED, SUSPENDED, missing artifact); deterministic seeded output.
6. **Completion criteria.** All fusion/confidence/probability tests pass; stored output includes weights used, module coverage, confidence parts, and gate states; validation-gate subset for phases passes; extensible via registry (adding a baseline needs no fusion change).

---

## Phase 12 — Risk engine: pure calculations (P0)

1. **What to build.** Versioned pure risk module: stop candidates and selection, noise floor, max-percent cap, `STOP_TOO_WIDE_FOR_SAFE_SIZE`; targets T1/T2 and rules; R:R gross/net; cost presets and breakdown (India equity delivery, CoinDCX spot, DP once per day, GST, TDS separate), cost-in-budget flag; position sizing (floor, step, caps order, min size, BUY MORE remaining-budget add), PARTIAL SELL rounding; break-even and EV formulas, stress EV at 2× costs; gap-stress loss and "all stops hit" stress; portfolio limits (single-name, sector, crypto total, heat 6%, max positions 10); drawdown controls with hysteresis; limit checker with suggested valid size; risk calculator service entry point (no persistence).
2. **Files to create.** `app/core/risk/stops.py`, `targets.py`, `rr.py`, `costs.py`, `sizing.py`, `limits.py`, `drawdown.py`, `stress.py`, `plan.py`, `app/core/formulas/costs.py`, `config/cost_presets.json`, `app/services/risk_service.py`, `tests/core/test_risk_*.py` (one per module), `tests/fixtures/golden/risk_reference.json`.
3. **Dependencies.** Phase 1 only (can run in parallel with phases 10 and 11). No new libraries.
4. **Expected functionality.** For any valid inputs the module returns a complete risk plan with exact decimal money strings, method labels, and reasons; probability inputs never affect sizing; caps reduce units and state the valid size; every limit breach gives current value, limit, excess, and a suggested size; gap loss and 2× planned loss warnings are computed.
5. **Testing requirements.** All golden fixtures in TESTING 9.1 (₹9.50/₹24.97 costs, 16 units, 16→15 with costs in budget, ₹823 gap stress ≈ 1.7R, T2 575, rr 2.5, drawdown scenarios); Hypothesis invariants and monotonicity (seeded; 500 CI / 5,000 nightly); independent reference implementation comparison; no-probability-input test; cross-module consistency; mutation score ≥ 80% on risk modules.
6. **Completion criteria.** All golden, property, and reference tests pass within stated tolerances; risk calculator service returns identical values to the pure functions; probability cannot change any sizing output; cost presets versioned; no UI-side formula duplication.

---

## Phase 13 — Decision table v2, gates, explanation builder (P0)

1. **What to build.** Suitability gates with priority order (each IGNORE reason code, system-state priority DATA_UNAVAILABLE > INSUFFICIENT_DATA > DATA_STALE > IGNORE > label), the full v2 decision table (all rows, held/not held, crypto thresholds, R:R gates, red-flag caps, EVENT_WAIT, low confidence downgrade, BUY MORE rules, PARTIAL SELL, WATCHLIST trigger state, risk override), lifecycle transition functions, and the template-based explanation builder (data-driven templates, slot fill only from the record, verdict line, ≥ 3 reasons, risk points, invalidation conditions, next step, reading-level check, banned-word guard, conviction/urgency tags).
2. **Files to create.** `app/core/recommendation/gates.py`, `decision_table.py`, `lifecycle.py`, `explanation.py`, `templates/en/*.json`, `app/core/recommendation/banned_words.json`, `tests/core/test_decision_table.py`, `test_gates.py`, `test_lifecycle.py`, `test_explanation.py`, `tests/fixtures/golden/decision_reference.json`.
3. **Dependencies.** Phases 1, 11, 12. No new libraries.
4. **Expected functionality.** Any assembled engine result produces one label or system state, reason codes, sub-flags, matched rule id, risk plan (for BUY/BUY MORE), and a plain explanation whose numbers equal the stored record; explanation never invents numbers; banned wording is rejected; old records keep their snapshot version.
5. **Testing requirements.** Table-driven tests for every decision-table row and boundary (S 14.99/15, 39.99/40, 69.99/70; C 54.99/55); each gate reason once; priority when two fire; system-state priority; confidence buckets; explanation slot-equality test against record; banned-word scan; explanation snapshots; single-module BUY block; probability/EV absence cases; AC-TV-GATE-02/08 related cases.
6. **Completion criteria.** 100% of decision rows and boundaries covered by named tests; golden decision snapshot approved; explanation renders from record with zero mismatched numbers; banned-word scan zero; formula/template versions recorded; all tests pass with no live data.

---

## Phase 14 — Ledger, evaluation, scoreboards (P0)

1. **What to build.** Append-only ledger persistence for `predictions`, `prediction_snapshots` (hash chain per instrument), `prediction_events`, `prediction_status`, `recommendations`, `outcomes`; outcome evaluator for all labels v2 (first-touch rules, stop-before-target, deadbands, MFE/MAE in R, benchmark return, VOID on missing data, supersede handling, stored band); scoreboards aggregation (hit rate excluding NEUTRAL/VOID, Wilson interval, < 30 outcomes warning, calibration bins, Brier, base-rate lift, time-block bootstrap for overlapping horizons); evaluation service and job; ledger verifier.
2. **Files to create.** `app/core/ledger/outcomes.py`, `scoreboard.py`, `calibration.py`, `intervals.py`, `app/services/evaluation_service.py`, `ledger_service.py`, `ledger_verifier.py`, `app/adapters/storage/sqlite/repositories/ledger.py`, `migrations/0007_ledger.sql`, `tests/core/test_outcomes.py`, `test_scoreboard.py`, `test_calibration.py`, `tests/services/test_evaluation_service.py`, `tests/services/test_ledger_verifier.py`, `tests/fixtures/golden/ledger_paths.json`.
3. **Dependencies.** Phases 2, 13. No new libraries.
4. **Expected functionality.** A saved recommendation creates immutable prediction, snapshot, recommendation, and event rows; after its horizon the evaluation job writes one outcome with WIN/LOSS/NEUTRAL/VOID and R metrics; reruns create no duplicates; scoreboards show counts, interval, and warnings below 30 outcomes; no probability appears without calibration metadata; backtest/replay rows never enter live scoreboards; a fresh ledger shows an empty state and the no-backfill statement.
5. **Testing requirements.** Every evaluator scenario in TESTING 7.1 against hand-built price paths; same-bar stop/target; idempotent re-evaluation; stored band unchanged by later settings; trigger-enforced immutability; hash-chain verify and tamper detection; scoreboard recomputation equality; small-sample 0/1/29/30; calibration Brier/ECE hand checks; base-rate and bootstrap tests; fresh-ledger empty state.
6. **Completion criteria.** All evaluator and ledger tests pass; verifier detects a tampered snapshot row and reports row ids without auto-repair; scoreboards deterministic; no probability shown below 30 scored outcomes; ledger tables reject updates/deletes.

---

## Phase 15 — Job runner, scheduler, analysis services, and API (P0)

1. **What to build.** In-process job runner (state machine in `jobs`/`job_log`, thread pool for IO, process pool for CPU, cancel, checkpoints, idempotent resume), scheduler with due checks and catch-up on start, in-memory event bus feeding SSE, single-instrument scan pipeline (DataView → engines → fusion → decision → risk → explanation → ledger save), universe scanner with chunked transactions, settings service with snapshot creation, analysis API routers (instruments, scans, recommendations, risk calculator, ledger, scoreboards, data health, settings, jobs/events), and Show-case settings-change rule (M-08).
2. **Files to create.** `app/jobs/runner.py`, `scheduler.py`, `events.py`, `app/services/scan_service.py`, `settings_service.py`, `profile_service.py`, `watchlist_service.py`, `app/api/routers/instruments.py`, `scans.py`, `recommendations.py`, `risk.py`, `ledger.py`, `scoreboards.py`, `settings.py`, `jobs.py`, `profile.py`, `watchlist.py`, `tests/services/test_scan_service.py`, `test_settings_service.py`, `tests/api/test_analysis_api.py`, `tests/integration/test_scan_pipeline.py`, `tests/integration/test_concurrency.py`.
3. **Dependencies.** Phases 3, 7, 8, 9, 10, 11, 12, 13, 14. No new libraries.
4. **Expected functionality.** Starting a scan job on a fixture universe produces stored recommendations with snapshots, one ACTIVE per instrument/horizon, progress over SSE, cancel within 2 s, and a PARTIAL result listing failures; scanning one instrument twice with the same data gives the same decision; the risk calculator endpoint returns a plan without saving; settings changes create snapshots and do not alter old records or open positions' entry plans.
5. **Testing requirements.** Pipeline integration on fixtures (ingest→scan→ledger→advance clock→evaluation→scoreboard); scan determinism (three runs identical); cancel/restart/crash-resume tests; concurrent jobs (scan + evaluation + backup later) without lock errors or duplicates; SSE reconnect; error envelope; validation-gate subset (no BUY on stale data, no probability below 30); API contract tests; source-stale scan produces zero BUY-type labels.
6. **Completion criteria.** All integration tests pass; a fixture scan of 100 stocks is deterministic and completes within the compute target; job cancel resumes safely; API responses contain validation metadata (model states, calibration null, formula versions); no network calls in tests.

---

## Phase 16 — Beginner UI core (P0)

1. **What to build.** App shell (navigation, header with data timestamp and demo/offline badges, task pages, glossary tips, error panels with plain message + copy diagnostics, accessibility basics), API client with launch token, SSE progress, charts via bundled Lightweight Charts adapter, 11-step onboarding and money profile, Dashboard, Markets, Instrument page, Recommendations list and recommendation card (plain explanation, risk box, confidence meter, effort tags, "Practice this trade" handoff stub), risk calculator page, Data Health and Data Sources pages, Settings basics, About with licence notices (M-10), demo mode sample data.
2. **Files to create.** `app/web/index.html`, `css/*` (tokens, base, components, views), `js/main.js`, `router.js`, `store.js`, `api.js`, `sse.js`, `format.js`, `a11y.js`, `charts/chart_adapter.js`, `charts/lightweight_adapter.js`, `vendor/lightweight-charts/*` + LICENSE, `components/{recommendation_card,confidence_meter,risk_box,glossary_tip,freshness_badge,job_progress,error_panel}.js`, `pages/{onboarding,dashboard,markets,instrument,recommendations,risk_calculator,data_health,settings,help,about}.js`, `config/glossary.json`, `tests/e2e/test_onboarding_to_recommendation.py`, `tests/api/test_static_assets.py`.
3. **Dependencies.** Phases 3, 15. Dev: Playwright, axe-core. No runtime Node or CDN.
4. **Expected functionality.** A new user completes onboarding with no keys, downloads starter fixture data (or picks demo mode), runs a scan, opens the top recommendation, and can answer: what is suggested, one reason, loss at stop and in a gap, next step; the calculator reproduces record numbers; every underlined term opens the glossary; stale data shows DATA_STALE with timestamp and no BUY; all numbers match the API.
5. **Testing requirements.** Critical E2E flows S1–S4 on fixture-backed build; numbers equality UI vs API (20 fields per critical screen); axe scan zero serious/critical on every page and modal; 200% font-size snapshots; glossary coverage zero missing; banned-word scan zero; honesty lines present; error/empty/offline/demo states; keyboard operation of every action.
6. **Completion criteria.** All E2E tests pass with zero console errors and zero non-allow-listed requests; automated accessibility scan clean; manual screen-reader pass for Dashboard, Instrument, Recommendation card; banned-word scan zero; all displayed numbers traceable to API fields; UI contains no client-side risk or scoring math.

---

## Phase 17 — Paper trading engine and service (P0)

1. **What to build.** Shared pure execution and costs model (MARKET/LIMIT/STOP/TAKE_PROFIT/bracket, next-open fills, gaps, stop-before-target, partial-fill 10% volume cap, no-trade bars, queueing when closed, crypto 24/7 UTC, slippage, tick rounding); paper accounts (INR and USDT, MAIN and REPLAY separation, deposits/withdrawals, reset with archive); pre-trade checks in order (cash, reservation, limits, drawdown controls, tradability, link rules); order lifecycle and fills; average-cost holdings, realized P&L, R multiple; corporate actions and dividends; TDS option; auto-follow-plan on/off (CN-PT-01); ledger invariants and rebuild; portfolio valuations and performance snapshots; FX rate rule (M-03); paper API endpoints (accounts, preview, orders, cancel, positions, trades, cash ledger, journal, performance, tax summary).
2. **Files to create.** `app/core/paper/execution.py`, `app/core/formulas/costs.py` (shared with phase 12), `app/core/paper/orders.py`, `positions.py`, `ledger_rules.py`, `corporate_actions.py`, `app/services/paper_service.py`, `portfolio_valuation_service.py`, `app/adapters/storage/sqlite/repositories/paper.py`, `migrations/0008_paper.sql`, `app/api/routers/paper.py`, `tests/core/test_execution.py`, `test_paper_*.py`, `tests/services/test_paper_service.py`, `tests/integration/test_paper_lifecycle.py`.
3. **Dependencies.** Phases 2, 12, 14, 15. No new libraries.
4. **Expected functionality.** A recommendation-linked bracket order fills at next open with costs; T1 partial and breakeven; stop hit; cash, position, realized P&L, R, ledger rows, and journal link are correct and reproducible; reset archives the old account; auto-plan default ON for recommendation trades and OFF for manual trades; stop breach with auto-plan off creates an alert but no fill; replay account isolated; valuations write daily rows; combined INR+USDT total only when a rate is set.
5. **Testing requirements.** TESTING section 10: pre-trade checks each with plain message; fill fixtures; cost and DP/GST/TDS math (₹9.50 buy, ₹24.97 sell, 16→ avg ₹500.59, sell 8 → realized ₹299.28); accounting invariants after each step; rebuild from ledger; corrupt cache detection; auto-plan on/off; idempotency; concurrent orders; paper vs backtest later (phase 19 equivalence); reset and isolation; FX tests (G-03); INR-pair rejection.
6. **Completion criteria.** All paper tests pass; invariants hold after every fixture; fill/cost equality with the shared execution model; immutability triggers reject edits; restoring from ledger reproduces exact positions and cash; API idempotency keys replay original results.

---

## Phase 18 — Paper trading UI and performance (P0)

1. **What to build.** Practice ticket (prefill from recommendation, live cost preview, plan checkbox, validity in plain words, limit warnings with suggested size), order confirmation and plain errors, positions table with current stop/target/plan state, trade history and legs, journal (linked entry, mistakes, lessons, screenshot-free), cash ledger view, tax summary (stocks informational, crypto 30%/TDS disclaimer), portfolio performance report vs benchmarks with definitions, reset/deposit/withdraw flows with confirmation and audit, alerts for stop breaches and T1 prompts.
2. **Files to create.** `app/web/js/pages/practice.js`, `portfolio.js`, `journal.js`, `components/{practice_ticket,cost_preview,position_row,order_confirm,performance_report,alert_banner}.js`, `app/api/routers/alerts.py`, `tests/e2e/test_paper_lifecycle.py`, `tests/e2e/test_paper_reset.py`, `tests/e2e/test_alerts.py`.
3. **Dependencies.** Phases 16, 17. Dev: Playwright, axe-core.
4. **Expected functionality.** From a recommendation card the user opens a prefilled practice ticket, sees the same numbers as the record, submits, and sees fills, P&L, R multiple, and history; a risk-limit breach is blocked with a smaller suggested size; reset archives; performance report matches stored trades and valuations; every simulated screen shows the Paper badge.
5. **Testing requirements.** E2E scenarios S5, S6, S13 (offline practice), fresh empty states, errors, alerts, tax summary; UI vs API number equality; axe scan; 200% font snapshots; Paper badge present; honesty lines and "not tax advice" note.
6. **Completion criteria.** All paper E2E tests pass; UI numbers equal API; badge and disclaimers present; reset flow audited and archived; accessibility scan clean; no client-side fill or cost math.

---

## Phase 19 — Backtesting and walk-forward (P1)

1. **What to build.** Backtest kernel using the shared DataView, engines, fusion, decision, risk, and execution modules; next-open fills, corporate actions, delisting, dividends/notices, limits and drawdown controls in simulation; benchmark comparison (NIFTY 50 / BTC-USDT / buy-and-hold / equal-weight); metrics (returns, CAGR, max drawdown, Sharpe, Sortino, Calmar, profit factor, expectancy, exposure, turnover, cost drag, hit intervals); walk-forward windows with embargo and frozen parameters, multi-horizon runs and shadow accounts, full-market simulation with checkpoints; readiness check and honesty warnings (survivorship, news window, anachronistic model, dividend missing, limited intraday, fundamental coverage); backtest reports and HTML/CSV exports; jobs and API; UI page (setup, progress, report view, compare two runs, saved run rerun).
2. **Files to create.** `app/core/backtest/kernel.py`, `metrics.py`, `splits.py`, `reconcile.py`, `warnings.py`, `app/services/backtest_service.py`, `report_builder.py`, `app/adapters/storage/sqlite/repositories/backtests.py`, `migrations/0009_backtests.sql`, `app/api/routers/backtests.py`, `app/web/js/pages/backtest.js`, `components/backtest_report.js`, `tests/core/test_backtest_*.py`, `tests/integration/test_backtest_pipeline.py`, `tests/integration/test_leakage.py`, `tests/e2e/test_backtest.py`, `tests/fixtures/golden_backtest/*`.
3. **Dependencies.** Phases 7, 15, 17. No new libraries.
4. **Expected functionality.** A 5-year backtest runs in the background, shows progress, can be cancelled and resumed, and produces a report with trades, equity curve, drawdowns, metrics, benchmark comparison, warnings, and cost-stress results; rerunning from the saved config gives identical outputs; walk-forward produces OOS-only stitched results; the report never puts backtest outcomes into live scoreboards.
5. **Testing requirements.** TESTING section 5: golden backtest hand-verified outcomes; execution/cost/corporate-action/no-trade/delisting fixtures; reconciliation invariants each session; determinism hashes and byte-identical exports; walk-forward embargo and OOS reuse flag; multi-horizon and shadow accounts; full-market fixture budget; leakage tests (perturbation invariance, truncation, model cutoff, feature timestamps, static checks, cheat canary) on backtest path; warnings and readiness blocking; paper-vs-backtest fill equality.
6. **Completion criteria.** Golden backtest matches expectations within tolerances; all leakage tests pass; reruns deterministic and resumable; reports include all applicable warnings and honesty lines; 100-stock 5-year run within the time target on the reference profile (or a recorded deviation); exports match stored data.

---

## Phase 20 — Historical replay (P1)

1. **What to build.** Replay service and persistence using `replay_sessions` (DB 5.16): create session at a past bar, step, reveal, reset-to, pause/resume, discard; server-side visibility so every payload is built from `DataView(as_of = revealed_time)` (candles, indicators, recommendation snapshot, news, fundamentals, actions, forecasts, assistant context); isolated REPLAY practice account and trade handling; end summary with touch flags; replay UI (timeline, bar-by-bar, speed, practice ticket inside replay, saved sessions list).
2. **Files to create.** `app/core/replay/visibility.py`, `step_state.py`, `app/services/replay_service.py`, `app/api/routers/replay.py`, `app/adapters/storage/sqlite/repositories/replay.py`, `migrations/0010_replay.sql` (or included in 0001), `app/web/js/pages/replay.js`, `components/replay_controls.js`, `tests/core/test_replay_state.py`, `tests/services/test_replay_service.py`, `tests/api/test_replay_payload.py`, `tests/e2e/test_replay.py`.
3. **Dependencies.** Phases 14, 15, 17. No new libraries.
4. **Expected functionality.** Starting a replay at a past date shows only data up to that bar; each step reveals one bar, the indicators and recommendation for that bar computed from the truncated series (equal to backtest decision); no future record appears in any response; practice trades work in the isolated replay account; sessions resume; the summary shows correct stop/T1 touch flags.
5. **Testing requirements.** Payload timestamp scan for step/reveal/reset/summary (zero items after revealed time); injected future records never returned; replay decision equals backtest decision at the same bar; reset re-runs deterministically; isolation both directions from MAIN; session CRUD and discard; E2E S10; scrubbing beyond revealed rejected.
6. **Completion criteria.** All replay and payload tests pass; replay session persistence tests pass; replay step within the 150 ms p95 target on daily fixture; no future data in any replay endpoint; replay never affects live ledger or MAIN accounts.

---

## Phase 21 — Local research assistant (P1)

1. **What to build.** Read-only, local assistant: intent router for the catalogue intents (explain label, why this recommendation, risk numbers, costs, scoreboard meaning, "how reliable is this prediction", replay context), retrieval tools over stored records only (no engine scoring, no writes, no external AI, no network), template answers with number slots filled from records, groundedness validator, citation chips resolving to records, glossary tooltips, fixed disclaimer, refusal-style answers ("Should I buy?" is out of scope), conversation history in `assistant_conversations`/`assistant_messages`, clear history, feedback once, replay cutoff; optional local LLM rephrasing hook (off by default, P2 stub only); side drawer UI.
2. **Files to create.** `app/core/assistant/intents.py`, `retrieval.py`, `templates.py`, `grounding.py`, `refusals.py`, `app/services/assistant_service.py`, `app/adapters/storage/sqlite/repositories/assistant.py`, `app/api/routers/assistant.py`, `app/web/js/components/assistant_drawer.js`, `config/assistant_templates.json`, `tests/core/test_assistant.py`, `tests/services/test_assistant_service.py`, `tests/integration/test_assistant_e2e.py`, `tests/e2e/test_assistant.py`.
3. **Dependencies.** Phases 14, 15, 16, 20. No new libraries in P1 (local LLM behind optional group is P2 only).
4. **Expected functionality.** Asking a catalogue question returns an answer whose every number matches a stored record and which cites the records; asking "Should I buy X?" gives a grounded explanation plus a plain boundary statement; unvalidated models are described as not validated; replay context hides the future; clearing history works; no network request and no state change occurs.
5. **Testing requirements.** Intent fixtures for each catalogue intent; citation resolution; number equality; banned-word scan; groundedness validator; replay future-injection test (G-09); no-write test (database unchanged after conversation); history/clear/cascade; feedback immutability triggers (G-01); accessibility and disclaimer checks; no-network test.
6. **Completion criteria.** All assistant tests pass; answer numbers reconcile to records 100%; no state changes or outbound calls; history stored and cleared as specified; excluded-from-backup test passes; disclaimer always present.

---

## Phase 22 — Backup, restore, export, import, portability, erase (P0)

1. **What to build.** Backup archive export (sections toggles, manifest, checksums, row counts, README with personal-only market-data notice, credential gate, staging, deterministic zip, optional encryption later in P1), scheduled backups with retention (last 7) and `backup_runs`, archive validation pipeline (zip safety, manifest, checksums, staged DB and ledger verification, credential scan, preview, newer-schema rejection, older-schema migration), replace-restore with safety backup and rollback marker, Recovery Mode and read-only safe mode, user data exports (CSV/JSON/HTML with CSV injection escaping), imports with staging/quarantine/idempotency, merge import (P1 optional), multi-device and cross-OS portability checklist, erase-all data flow with typed confirmation and honest limits; backup/restore/privacy UI pages; backup and privacy API routers.
2. **Files to create.** `app/services/backup_service.py`, `export_service.py`, `import_service.py`, `restore_service.py`, `recovery_service.py`, `privacy_service.py`, `app/adapters/files/archive.py`, `app/api/routers/backups.py`, `privacy.py`, `app/web/js/pages/backup.js`, `data_health.js` (Recovery additions), `tests/services/test_backup_service.py`, `test_restore_service.py`, `test_export_import.py`, `test_erase.py`, `tests/integration/test_backup_roundtrip.py`, `tests/e2e/test_backup_restore.py`, `tests/fixtures/archives/*`.
3. **Dependencies.** Phases 2, 3, 7, 14, 15, 17 (plus any later tables present at this point). Stdlib zipfile/hashlib; cryptography already present.
4. **Expected functionality.** Export contains selected sections with manifest and no keys/vault/logs; a credential scan blocks a planted secret; validation previews counts before apply; restore replaces data atomically with safety backup and rollback on failure; interrupted restore never serves half-restored data; corrupt data triggers Recovery Mode; user can download CSV/JSON of recommendations, ledger, paper trades, and journal; erase-all removes data and secure-store entries; portability works across Windows/Linux fixtures.
5. **Testing requirements.** TESTING section 11 and security groups: round trip with each section toggle, checksum tamper, newer schema rejected, older migrated, failed swap rollback, interrupted restore marker, archive attacks (traversal, symlink, bomb, duplicates, size limits), credential in archive rejected, README notice text (G-10), CSV formula escaping, import staging/quarantine/idempotency, merge conflicts (if included), erase-all fixture with zero network, Recovery Mode triggers, cross-OS fixtures.
6. **Completion criteria.** All backup/restore/import/erase tests pass; descriptor S8 and S14 manual flows recorded; archive never contains credentials (leak scan); restore on a clean folder reproduces all selected sections exactly; safety backup created before every replace; Recovery Mode reachable when the database is corrupt.

---

## Phase 23 — Classical ML, validation gates, model comparison UI (P1)

1. **What to build.** Feature builder from `DataView(as_of)` with `known_at_max ≤ t` assertion and feature-set version; chronological split with embargo; scikit-learn models (logistic regression direction, HistGradientBoosting classifier/regressor) with calibration (isotonic/Platt on validation); training workflow with sample minimums, seeds, reproducibility, failure/cancel safety; model registry (`model_versions`, `training_runs`) and champion/candidate status; skill gate, calibration gate, promotion rule (margin, p-value, majority-class floor, no auto-promote in Beginner mode), rollback; scoreboards per model with sample size, interval, and statistical comparison vs baselines; models API and UI (models list, cards with limits and licence, comparison table, training runs, approve/rollback, "not validated" tags); validation lifecycle states and presentation matrix enforcement (TESTING 1.2/8.2) including probability/EV unlock only after gates.
2. **Files to create.** `app/core/training/features.py`, `splits.py`, `promotion.py`, `calibration.py`, `app/adapters/models/sklearn_runtime.py`, `app/services/training_service.py`, `model_service.py`, `app/core/ledger/model_scoreboard.py`, `app/api/routers/models.py`, `training.py`, `app/web/js/pages/models.js`, `scoreboard.js`, `components/model_card.js`, `model_compare_table.js`, `tests/core/test_training.py`, `test_promotion.py`, `tests/services/test_model_service.py`, `tests/e2e/test_models.py`, `tests/fixtures/ml/*`.
3. **Dependencies.** Phases 14, 15, 16. Library group `ml`: scikit-learn, joblib (xgboost, lightgbm, statsmodels deferred to P2).
4. **Expected functionality.** With enough fixture samples a training run produces a candidate with recorded splits and metrics; comparison table shows candidate, champion, and baselines on the same test window with p-values; promotion requires the rule and user approval in Beginner mode; rollback restores the champion in one transaction; unvalidated or failing models get zero weight and show the experimental tag; probability remains hidden until a calibration exists with ≥ 30 outcomes.
5. **Testing requirements.** Feature timestamp and leakage tests; shuffled-time training at chance or worse flagged; split/embargo validation; insufficient-sample refusal; seed reproducibility; calibration monotonicity; promotion boundary fixtures (exact margin/significance, below, majority-class fail); rollback; lifecycle presentation tests (AC-TV-GATE-01–12 full suite); comparison metric table vs hand checks; scoreboard sample warnings; model card and licence display; no auto-promotion in Beginner mode; failed training leaves champion untouched.
6. **Completion criteria.** Full validation-gate suite passes; comparison harness outputs immutable records with data hashes and test details; promotion and rollback audit entries exist; zero-weight default proven for unvalidated models; model pages show "not validated — not a recommendation" correctly in every state.

---

## Phase 24 — Kronos optional runtime and deferred P2 extras (P2)

1. **What to build.** Vendored Kronos code (third-party, MIT licence + citation) with adapter layer and dedicated worker process (NDJSON protocol, lazy torch import, timeout, cancel, memory/CPU limits); model manifest with repo ids, sizes, sha256, licence; user-started download job with disk check, hash verification, offline loading; input builder with calendar-generated future timestamps; post-processing (median return, up-probability, quantiles, calibrated interval width × k with default 2.0, "calibrated spread" wording); Kronos weight cap 25–30% of ML weight behind skill gate, auto-zero on 30-outcome failure; forecast cache; Models UI download/licence/limits and delete; optional P2 stubs (FinBERT with licence gate, XGBoost/LightGBM/statsmodels, fine-tuning) stay out of the default build.
2. **Files to create.** `app/adapters/models/kronos_third_party/*` (+ LICENSE), `app/adapters/models/kronos_runtime.py`, `kronos_worker.py`, `kronos_post.py`, `model_manager.py`, `config/model_manifest.json`, `app/services/forecast_service.py`, `app/api/routers/models.py` (download/delete), `app/web/js/pages/models.js` (Kronos panel), `tests/core/test_kronos_post.py`, `tests/adapters/models/test_kronos_runtime.py`, `tests/services/test_forecast_service.py`, `tests/e2e/test_kronos_panel.py`.
3. **Dependencies.** Phase 23. Library group `kronos` (torch CPU, einops, safetensors, huggingface_hub).
4. **Expected functionality.** User downloads Kronos-mini explicitly after seeing size and licence; a forecast runs in the worker without blocking the UI; results are stored as `predictions` kind MODEL_FORECAST with `forecast_details`; the forecast is labelled balanced and calibrated; a missing/corrupt model or timeout degrades coverage to 0 without breaking scans; an unvalidated or failing model contributes zero weight; model delete is blocked for a live champion and audited.
5. **Testing requirements.** Stub runtime tests (no torch in CI): path parsing, quantiles, width factor, wording scan ("80% confident" banned), future timestamp generation (weekends/holidays/timezone), deterministic seed; failure paths (missing, corrupt hash, torch import error, worker crash, timeout); skill-gate 30-outcome fixture (weight zero + banner); cap test; model card/licence/disk checks; deletion and champion protection (G-11); offline load; CPU-only path; optional opt-in live smoke excluded from CI.
6. **Completion criteria.** All Kronos wrapper and gate tests pass without torch in CI; model download and offline load work on the reference machine (opt-in test result recorded); Kronos never creates BUY alone and weight stays within cap; forecast output is text and statistics only; model panel wording verified; uninstall and delete free disk space.

---

## Phase 25 — Release hardening and quality gates (REL)

1. **What to build.** No new features. Complete the release checklist: scripted benchmarks and baseline file, 8-hour soak, large-state stress, full leakage matrix, mutation testing report, security leak gate, full validation-gate suite, manual acceptance S1–S14, usability/comprehension sessions, screen-reader pass, fresh install on Windows 11 and one other OS, upgrade from previous build (if any), cross-machine backup restore, documentation/help/formula appendix update, version and release notes, About notices, install/run script polish.
2. **Files to create.** `scripts/bench.py`, `scripts/soak.py`, `benchmarks/baseline.json`, `benchmarks/results/<version>.json`, `tests/perf/*.py`, `tests/manual/*` (scripts S1–S14 and usability template), `docs/formula_appendix.md`, `docs/user_guide.md`, `RELEASE_CHECKLIST.md`, `CHANGELOG.md`, `THIRD_PARTY_NOTICES.md`, packaging updates in `scripts/`.
3. **Dependencies.** All P0 phases (0–18, 22) and any P1 phases included in the release (19–21, 23). Phase 24 optional; release can ship without Kronos.
4. **Expected functionality.** The release candidate passes every gate in TESTING 18.2 and MASTER 17.4; benchmarks are recorded and compared; install on a clean machine works with no keys; the first usable release includes the full learning loop, practice trading, and backups.
5. **Testing requirements.** Full CI tiers (PR-fast, nightly, release-candidate); benchmark rows and ceilings (including the two added rows); soak and stress; mutation score ≥ 80% on critical modules; coverage targets; manual S1–S14; usability (G1) and accessibility; security/compliance scans; backup restore on another machine; no-real-order scan; traceability check all P0 FR/AC mapped.
6. **Completion criteria.** Every gate in TESTING 18.2 checked and signed; zero open critical/high bugs in risk, ledger, backup, leakage, credentials, or validation gates; all waivers documented; `RELEASE_CHECKLIST.md` signed; known limits listed in release notes; roadmap items deferred to P2 listed explicitly.

---

## 11. First usable release (P0) and P2 backlog

- **P0 release scope:** phases 0–18 and 22 (with phase 25 hardening). This delivers: free official data with no keys, technical/fundamental/sentiment analysis, risk engine, decision table v2, explanations, never-overwritten ledger with honest scoreboards, onboarding and beginner UI, paper trading, backups/restore/erase, and all validation rules.
- **P1 after P0:** phases 19 (backtesting), 20 (replay), 21 (assistant), 23 (classical ML and gates); P1 items inside P0 phases (merge import, encrypted backups) can trail as minor releases.
- **P2 backlog:** phase 24 (Kronos, FinBERT, fine-tuning), XGBoost/LightGBM/statsmodels/F-ML, chart patterns/SMC/HMM, GDELT, Binance archive, optional keyed news providers, encrypted data folder/app PIN, local LLM assistant rephrasing, future data-folder encryption.

## 12. Approval checklist for the user

- [ ] Approve the phase list and order (0–25).
- [ ] Confirm P0 scope (phases 0–18, 22) as the first usable release.
- [ ] Confirm Groww is out of v1 and Yahoo/Google News RSS are opt-in (C-05, C-06).
- [ ] Confirm v1 uses USDT-quoted CoinDCX pairs only (C-07).
- [ ] Confirm the 1-year default starter download (C-14).
- [ ] Confirm the horizon defaults (stocks 10/40 trading days; crypto 5/14/45 days) (C-08).
- [ ] Confirm classical ML uses scikit-learn only in P1 (S-01).

On approval, implementation starts with **Phase 0**. No code is written before this sign-off.

**End of DEVELOPMENT_ROADMAP.md**

