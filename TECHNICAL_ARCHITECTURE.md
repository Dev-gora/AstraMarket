# TECHNICAL ARCHITECTURE — Local AI Market Analysis and Investment Recommendation App

Version: 1.0 (architecture baseline)
Date: 2026-12-17
Status: Draft for design review
Companion: `MASTER_REQUIREMENTS.md` (requirements, acceptance criteria, glossary)
Audience: Engineering, design, QA

---

## 1. Purpose and constraints

This document describes how the App is built. It turns `MASTER_REQUIREMENTS.md` into modules, contracts, data flows, storage, and APIs. The main non-functional goals are:

1. **Modular:** every replaceable part sits behind a port (an interface). A new data source, analysis engine, ML model, chart library, or broker adapter can be added without editing the core.
2. **Local-first:** one Python service on `127.0.0.1`, one browser UI, one SQLite database, a local data folder. No cloud account, no telemetry.
3. **Free and open-source only:** every runtime dependency is free and permissively licensed.
4. **Deterministic and auditable:** the same inputs and versions give the same result. Every stored decision records the versions, data snapshot, and settings that made it.
5. **Point-in-time by construction:** engines and simulations can only read data through a view that is cut off at a chosen time (`as_of`). Future data is not reachable from inside an engine, a backtest, or a replay.

Decisions are recorded as Architecture Decision Records (ADRs) in section 29.

---

## 2. Technology stack

| Layer | Choice | License | Why |
|---|---|---|---|
| Language | Python 3.11+ (3.11 minimum; 3.12+ recommended) | PSF | Python 3.10 is end-of-life (Oct 2026). 3.11+ gives current SQLite, `zoneinfo`, and `tomllib` from the standard library. |
| Local HTTP API | FastAPI + Uvicorn | MIT / BSD | Free, fast, typed, automatic OpenAPI; runs on localhost only. |
| Validation and contracts | Pydantic v2 | MIT | Typed request/response and domain DTO validation. |
| Database | SQLite (stdlib `sqlite3`) in WAL mode | Public domain | Zero server, one portable file, enough for single-user workloads. |
| Migrations | Small custom migration runner over numbered SQL files | In-house | No ORM lock-in; full control; tested up/down path via backup. |
| Numeric/analytics | NumPy, pandas; `tzdata` (IANA timezone database for Windows) | BSD / Apache-2.0 | Standard for indicators, features, and backtests; `tzdata` makes `zoneinfo` work on Windows for IST/UTC conversions. |
| Classical ML | scikit-learn, joblib | BSD | Logistic regression, gradient boosting, calibration; CPU friendly. |
| Parquet storage | `pyarrow` | Apache-2.0 | Immutable Parquet archive files with decimal types and checksums. |
| Classical ML (P1, optional `ml` group) | scikit-learn, joblib; optional xgboost, lightgbm, statsmodels | BSD / Apache-2.0 / MIT | Logistic regression, gradient boosting, calibration; CPU friendly. The `core` install works without this group; ML features stay off with a clear message. |
| Kronos runtime (optional `kronos` group) | PyTorch (CPU wheel default, CUDA optional), `einops`, `safetensors`, `huggingface_hub` | BSD / MIT / Apache-2.0 | Runs Kronos locally; installed only when the user enables Kronos. |
| FinBERT sentiment (optional `finbert` group, P2) | `transformers` + PyTorch | Apache-2.0 (code); weights CC BY-NC-SA 4.0 | Optional, user-downloaded, excluded from distributable builds; never installed by default. |
| News/HTTP | `httpx` + `feedparser`; `yfinance` for the opt-in Yahoo adapter | BSD / Apache-2.0 | Async HTTP with retries; RSS parsing; Yahoo fallback stays off until the user enables it. |
| Secrets | `keyring` + `cryptography` (both required; encrypted vault is the fallback when no OS secure store exists; passphrase KDF uses stdlib `hashlib.scrypt`) | MIT / Apache-2.0 or BSD | OS credential store for API keys, encrypted fallback vault. |
| Scheduler/jobs | In-process job runner (stdlib threads + `ProcessPoolExecutor`) with a SQLite job table | In-house | No broker needed; cancellable, resumable, observable. |
| Frontend | Static HTML + CSS + JavaScript ES modules, no build step | In-house | No Node toolchain required for users; runs in any modern browser. |
| Charts | TradingView Lightweight Charts (bundled locally with its Apache-2.0 notice) behind a chart adapter | Apache-2.0 | Lightweight candlestick charts; swapable. |
| Testing (dev group) | pytest, pytest-cov, Hypothesis (required for property tests), httpx test client; Playwright + axe-core (E2E and accessibility, required in CI); mutmut, gitleaks/detect-secrets, pip-audit | MIT / Apache-2.0 / BSD | Unit, contract, property, API, E2E, mutation, and leak tests. None of these are needed by users. |
| Packaging | Python venv + `install.bat` / `install.sh` / `run.bat` / `run.sh` | In-house | Same simple pattern proven by market-lab. |

**Rejected on purpose:** Node/npm build pipeline for the UI (adds a toolchain), a server database such as Postgres (a second service), Electron (large; local web UI is enough), cloud functions or hosted ML (breaks local-first and free-first), ORMs that hide SQL (migrations stay explicit).

**Optional dependency groups (revised by review RV-TECH-01):** `core` (P0 and all non-ML P1 features: FastAPI, Pydantic v2, httpx, feedparser, yfinance, numpy, pandas, pyarrow, keyring, cryptography, Lightweight Charts), `ml` (scikit-learn, joblib; optional xgboost, lightgbm, statsmodels for P1/P2 models), `kronos` (torch + Kronos libs), `finbert` (transformers + torch, P2), `dev` (all test, lint, mutation, E2E, and scanning tools). The App starts and works with `core` only. Missing optional groups disable their features with a clear message, not a crash. `pyarrow` and `cryptography` are in `core` because Parquet archiving and the encrypted vault fallback are P0 obligations, not extras.

---

## 3. System context and process model

```
+--------------------------- User's computer (single machine) ---------------------------+
|                                                                                        |
|  Browser (http://127.0.0.1:8810)                                                       |
|    +--> Static UI files (HTML/CSS/JS) from FastAPI                                     |
|    +--> REST /api/*  (JSON)  +  SSE /api/events (job progress, alerts)                 |
|                                                                                        |
|  Python service (one supervisor process)                                               |
|    +--> FastAPI app (thread pool)                                                      |
|    +--> Job runner: IO workers (threads) + CPU workers (process pool)                  |
|    +--> Scheduler thread (due jobs, catch-up on start)                                 |
|                                                                                        |
|  Child processes (spawned, killable)                                                   |
|    +--> Scan/backtest/training worker (numpy/sklearn)                                  |
|    +--> Kronos worker (torch; loaded only when Kronos is enabled)                      |
|                                                                                        |
|  Local storage (data folder)                                                           |
|    +--> finance.db (SQLite WAL) + finance.db-wal/shm                                   |
|    +--> models/ (Kronos weights, classical model artifacts)                            |
|    +--> backups/ (scheduled and manual archives)                                       |
|    +--> logs/ (rotating) + cache/ (exports, temp)                                      |
+----------------------------------------------------------------------------------------+
          |                         |                          |
          v                         v                          v
   Free data hosts           Hugging Face Hub            (optional, user-enabled)
   NSE bhavcopy files        (Kronos weights, one-time     Groww Trading API (paid plan)
   Yahoo Finance              explicit download)           GDELT
   CoinDCX public API
   Google News RSS
```

Rules:

- The http server binds to `127.0.0.1` only. It never listens on other interfaces.
- Every API request must carry the per-launch session token (sent by the UI). The server checks `Host` and `Origin` headers. Other origins are rejected. This stops other browser tabs or local programs from driving the API.
- CPU-heavy work never runs in the web process. It runs in spawned worker processes so the UI stays responsive and a job can be cancelled by terminating the worker.
- Only one App instance may use a data folder at a time. A lock file in the data folder enforces this.
- There are no outbound connections except to the adapter hosts in the allow-list (section 4.6). Tests enforce this.

---

## 4. Codebase layout, layering, and modularity

### 4.1 Dependency rule (hexagonal architecture)

```
        +--------------------------------------------------------+
        |  app/  (composition root, config, FastAPI, job runner)  |
        +-----------------------------+--------------------------+
                                      | wires
        +-----------------------------v--------------------------+
        |  api/  (routers, request/response schemas, SSE)         |
        +-----------------------------+--------------------------+
                                      | calls
        +-----------------------------v--------------------------+
        |  services/  (use cases: ingest, scan, trade, backup...) |
        +--------------+-------------------------------+----------+
                       | uses ports                    | uses
        +--------------v---------------+   +-----------v-----------+
        |  core/  pure domain rules    |   |  ports/  Protocols     |
        |  engines, decision, risk,    |   |  (interfaces only)    |
        |  simulation kernels, ledger  |   +-----------+-----------+
        +------------------------------+               | implemented by
                                          +------------v------------+
                                          |  adapters/  (IO, SQLite, |
                                          |  HTTP sources, models,   |
                                          |  keyring, clock)         |
                                          +--------------------------+
```

- `core/` imports nothing from `services/`, `adapters/`, `api/`, or `app/`. It has no network, file, database, or wall-clock access. Time and data come in as arguments.
- `ports/` contains only `typing.Protocol` interfaces and simple DTO types. It imports only `core/` types.
- `adapters/` implements ports. An adapter never imports another adapter. Wiring happens only in `app/container.py`.
- `services/` orchestrates use cases using ports. A service never imports a concrete adapter.
- `api/` is thin: validate input, call a service, map errors to the error envelope.
- Automated import-linter tests enforce these rules in CI.

### 4.2 Directory layout

```
financer/
  app/
    __main__.py            # python -m app ; starts service and opens browser
    main.py                # FastAPI factory, middleware, static mount
    container.py           # builds adapters from settings; the only wiring file
    config.py              # config loading, precedence, validation
    registry.py            # plugin/component registry (engines, adapters, models)
    jobs/
      runner.py            # job state machine, thread/process pools, cancel
      scheduler.py         # due-job checks, catch-up on start
      events.py            # in-memory event bus feeding SSE
  api/
    routers/               # instruments, scans, recommendations, risk, paper,
                           # backtests, replay, ledger, models, backups, health
    schemas/               # Pydantic request/response models
    deps.py                # auth token check, service injection
    errors.py              # error envelope and exception handlers
  core/
    models/                # domain objects and value types (decimal money)
    formulas/              # versioned pure formulas (indicators, scoring, costs)
    engines/
      technical/           # indicators, patterns, structure, scoring
      fundamental/         # metric rules, sector rules, scoring
      sentiment/           # lexicon, aggregation, events
      market_context/      # regime, breadth, benchmark context
      ml/                  # model-backed engine (uses ModelRuntimePort output)
    recommendation/        # gates, decision table, confidence, explanation builder
    risk/                  # stops, targets, sizing, portfolio limits
    backtest/              # simulation kernel, metrics, walk-forward splits
    paper/                 # pure order/fill/cost/corporate-action rules
    ledger/                # outcome rules, scoreboards, calibration math
    training/              # dataset rules, splits, promotion rules
    replay/                # visibility rules, step state (pure parts)
  ports/
    market_data.py  fundamentals.py  news.py  storage.py
    model_runtime.py  broker.py  clock.py  secrets.py  notifier.py  files.py
  adapters/
    data/    nse_bhavcopy.py  yahoo.py  coindcx.py  groww.py  google_news.py
             gdelt.py  calendar_file.py
    storage/ sqlite/  (unit_of_work.py, repositories, migrations/*.sql, runner.py)
    models/  kronos_runtime.py  kronos_third_party/ (MIT code + LICENSE)
             sklearn_runtime.py  model_manager.py
    secrets/ keyring_store.py  encrypted_vault.py  null_store.py
    clock/   system_clock.py  fixed_clock.py (tests)
    files/   local_files.py
  services/
    ingestion.py  market_data_service.py  scan_service.py  fundamentals_service.py
    sentiment_service.py  forecast_service.py  risk_service.py
    backtest_service.py  replay_service.py  paper_service.py
    evaluation_service.py  training_service.py  model_service.py
    backup_service.py  health_service.py  settings_service.py
  web/
    index.html
    css/ (tokens.css, base.css, components.css, views.css)
    js/
      main.js  router.js  store.js  api.js  sse.js  format.js  a11y.js
      charts/ (chart_adapter.js, lightweight_adapter.js)
      components/ (recommendation_card.js, confidence_meter.js, risk_box.js,
                   glossary_tip.js, freshness_badge.js, job_progress.js, ...)
      pages/ (dashboard.js, markets.js, instrument.js, recommendations.js,
              risk_calculator.js, backtest.js, replay.js, scoreboard.js,
              models.js, practice.js, data_health.js, backup.js,
              settings.js, help.js, onboarding.js)
  tests/        # mirrors core/services/adapters + fixtures/ + contract/ + e2e/
  scripts/      # install.bat, install.sh, run.bat, run.sh, dev_check, fixtures refresh
  config/       # default_settings.json, cost_presets.json, model_manifest.json,
                # holiday_calendar/*.json, source_allowlist.json
  data/         # runtime user data (created on first run; never committed)
  docs/         # formula appendix, ADRs, user guide
```

### 4.3 Component registry (how parts are replaced)

The registry (`app/registry.py`) maps a stable name to a factory. Settings refer to names, not classes.

| Kind | Port | Registered examples | Replace by |
|---|---|---|---|
| Data source | `MarketDataPort`, `FundamentalsPort`, `NewsPort` | `nse_bhavcopy`, `yahoo`, `coindcx`, `groww`, `google_news`, `gdelt` | Writing a new adapter class + a manifest entry + passing contract tests. No core change. |
| Analytical engine | `Engine` protocol | `technical`, `fundamental`, `sentiment`, `market_context`, `ml_forecast` | New engine package + requirements declaration. Weights in settings reference the name. |
| Model runtime | `ModelRuntimePort` | `kronos_mini`, `kronos_small`, `kronos_base`, `kronos_finetuned:<id>`, `sklearn_lr`, `sklearn_gbm` | New runtime adapter + model manifest entry. |
| Storage backend | Repository ports + `UnitOfWork` | `sqlite` | New storage adapter implementing the same ports (SQLite-only features are listed in 8.7). |
| Chart library | `ChartAdapter` (JS) | `lightweight_charts` | New JS adapter exposing the same small API (`render`, `update`, `destroy`, `setMarkers`). |
| Secrets store | `SecretsPort` | `os_keyring`, `encrypted_vault`, `none` | New adapter. |
| Broker (future) | `BrokerPort` | none in v1 (paper broker is internal, not a port to real brokers) | Future real-broker adapter stays disabled by config. |
| Clock | `ClockPort` | `system_clock`, `fixed_clock` | Tests and replay use fixed time. |
| Cost model preset | data + pure function in `core/formulas/costs.py` | `india_equity_delivery`, `coindcx_spot` | Edit JSON preset or add a new documented preset. |

A plugin manifest for each component is a small dict/dataclass: `name`, `kind`, `version`, `capabilities`, `requires` (packages/data), `terms_note`, `health_check`. The registry validates names at startup and refuses unknown or duplicate names with a clear error.

---

## 5. Domain model and port contracts

### 5.1 Core domain objects (in `core/models/`)
All objects are immutable (frozen dataclasses or Pydantic models in `core`). Money uses `Decimal` with an explicit currency; prices use `Decimal`; quantities use `Decimal`; ratios use `float` only inside numerical engines. Timestamps are timezone-aware UTC `datetime`.

| Object | Key fields | Notes |
|---|---|---|
| `Instrument` | id, market, exchange, symbol, name, isin, base, quote, pair_code, currency, timezone, tick_size, qty_step, min_qty, min_value, status, listing_date, sector, category, aliases, source_map | One record per tradable/reference item. |
| `Candle` | instrument_id, timeframe, open_time, o,h,l,c,v, source, ingested_at, is_final | `is_final=false` only for a forming bar from a live quote; engines ignore non-final bars. |
| `CandleSeries` | instrument_id, timeframe, bars, adjusted flag, data_hash | Sorted, validated, gap-marked. |
| `Quote` | instrument_id, ltp, day_change, bid, ask, ts, delayed, source | Optional intraday data. |
| `CorporateAction` | instrument_id, type(split/bonus/dividend), ex_date, ratio, amount, source | Used for adjustments and paper accounting. |
| `FundamentalsSnapshot` | instrument_id, as_of_filing, periods[], metrics{}, sources[], basis, sector | Every metric carries period, unit, filing date, URL. |
| `NewsItem` | id, title, source, url, published_at, query, body_hash | Raw, immutable. |
| `NewsMatch` | news_id, instrument_id, rule, sentiment, event_types, lexicon_version | One row per match. |
| `DataSlice` | instrument_id, as_of, candles by timeframe, quote, fundamentals, news, calendar, params | Read-only input to engines; built by `DataView`. |
| `EngineResult` | engine, engine_version, formula_version, score, coverage, confidence, evidence[], sub_scores{}, metadata, inputs_hash | Deterministic output. |
| `ForecastResult` | model_id, version, horizon, stats(median_return, up_probability, quantiles, expected_path), intervals(calibrated), params, seed, paths_hash | Stored before outcome. |
| `RecommendationDraft` | all scoring fields + label + flags | Before risk plan. |
| `RiskPlan` | entry, entry_zone, stop, stop_method, t1, t2, r_unit, rr_t1, rr_primary, units, position_value, max_loss, risk_pct, costs_estimate, limits_check | Pure output of risk engine. |
| `RecommendationRecord` | draft + risk plan + explanation + snapshots(settings, weights, data hashes, model versions) + lifecycle status | Append-only ledger row. |
| `PaperOrder`, `PaperFill`, `PaperPosition`, `CashEntry`, `JournalEntry` | account_id, instrument_id, side, type, qty, limit/trigger, status, prices, costs breakdown, linked recommendation id | Ledger-backed. |
| `BacktestRun`, `ReplaySession`, `Job`, `ModelRecord`, `TrainingRun` | see sections 15–20 | |

### 5.2 Port interfaces (in `ports/`)
Every method is explicit and testable. Methods raise typed errors; adapters translate transport errors.

```
MarketDataPort
  capabilities() -> SourceCapabilities            # data types, timeframes, history depth,
                                                  # rate limits, delayed flag, needs_key, terms_note
  list_instruments(market) -> list[Instrument]
  fetch_candles(req: CandleRequest) -> CandleBatch  # instrument, timeframe, from, to, limit
  fetch_quotes(ids) -> list[Quote]
  fetch_corporate_actions(ids, date_from, date_to) -> list[CorporateAction]
  health_check() -> SourceHealth

FundamentalsPort
  capabilities() -> SourceCapabilities
  fetch_filings(instrument, since) -> list[FilingRef]
  parse_filing(ref) -> FundamentalsSnapshot         # parser may live in adapter

NewsPort
  capabilities() -> SourceCapabilities
  fetch_news(instrument_or_market, since) -> list[NewsItem]

Storage (one repository Protocol per aggregate, plus UnitOfWork)
  UnitOfWork: enter -> repos (instruments, candles, fundamentals, news, quotes,
              corporate_actions, scan_runs, recommendations, forecasts, outcomes,
              scoreboards, backtests, replay, paper_accounts, paper_orders,
              paper_fills, positions, cash, journal, models, training_runs,
              settings, audit, quality_log, jobs, cache) + commit()/rollback()
  Ledger repos expose insert() and read(); update()/delete() are absent by design.

ModelRuntimePort
  capabilities() -> RuntimeCapabilities            # installed?, device, est_speed, memory
  load(spec: ModelSpec) -> ModelHandle
  predict(handle, batch: list[ForecastRequest]) -> list[ForecastResult]
  unload(handle)

ClockPort
  now_utc() -> datetime

SecretsPort
  get(name) -> str | None ; set(name, value) ; delete(name) ; backend() -> str

Notifier / Events
  publish(event: AppEvent)   # job progress, alert; in-process bus -> SSE
```

`DataView` is the single read path for engines and simulations:

```
DataView(as_of, scope)
  candles(instrument_id, timeframe, lookback) -> CandleSeries  # only bars with open_time <= as_of and is_final
  quote(instrument_id) -> Quote | None                         # only quotes with ts <= as_of
  fundamentals(instrument_id) -> FundamentalsSnapshot | None   # only filings known <= as_of
  news(instrument_id, since) -> list[NewsMatch]                # only published_at <= as_of
  corporate_actions(instrument_id, until) -> list
  calendar() -> MarketCalendar
  benchmark(market) -> CandleSeries
```

The live scan creates `DataView(as_of = latest_closed_bar_time)`. A backtest or replay creates `DataView(as_of = current_bar_time)`. Engines never receive the database handle, a file path, or a clock. This makes look-ahead impossible by construction; the property tests in requirements section 17.F verify it.

### 5.3 Artifact hashing and reproducibility
- A canonical JSON hash (`sha256`) is computed for: a data slice (instrument, bar time range, data version ids), each engine input, each settings snapshot, and each model spec.
- Records store hashes, not copies, for large data. A small `snapshots` table keeps the settings/weights JSON used.
- Formula versions are constants in code (`FORMULA_VERSION = "2026.12"` or per-formula ids). Any threshold or formula change bumps the version and adds a changelog entry. Old records keep their version strings.

---

## 6. Data collection layer

### 6.1 Adapter structure
Each source adapter (`adapters/data/<source>.py`) has the same skeleton:

1. **Client:** `httpx.AsyncClient` (or sync client inside IO worker threads) with base URL, timeout, User-Agent `Financer/1.0 (local personal use)`, optional key from `SecretsPort`.
2. **Rate policy:** declares limits from `config/source_allowlist.json` and its capabilities (for example CoinDCX: 100 requests/minute, max 1,000 candles/call; Groww: published per-type limits; NSE/Yahoo: conservative spacing such as 1 request per 1–2 s with jitter). A shared `RateLimiter` token bucket per source enforces this across all workers.
3. **Fetcher:** builds request, parses JSON/CSV/RSS into raw records, returns typed DTOs. Pure parsing helpers are separated from HTTP so they can be unit-tested on fixtures.
4. **Error mapping:** HTTP 429/5xx/timeout/malformed payload → typed `SourceError(kind, retryable, retry_after)`. Retry with exponential backoff and jitter (base 1 s, cap 60 s, max 4 attempts), honoring `Retry-After`.
5. **Cache/ETag:** conditional requests where the source supports them; otherwise content hash in `http_cache` table with TTL to avoid repeat calls.
6. **Health:** records last success/error, counts, latency in `source_health`.

### 6.2 Source-specific notes
- **NSE bhavcopy:** primary official end-of-day source. Download per trading day (one file per day), parse the full file, store rows for all instruments, validate, and skip days already stored with the same hash. Detect holidays by calendar; a missing file on a trading day is an error with retry; on a holiday it is expected.
- **Yahoo (`yfinance` or direct chart endpoint):** used for intraday candles, adjusted daily history for charts, indices, and optional quotes. Mark all data as unofficial; store `source="yahoo"`. Use `auto_adjust=false` and keep both raw and adjusted series computed locally from corporate actions so adjusted values are stable over time.
- **CoinDCX public API:** endpoints for markets, ticker, market details (min qty/step), candles (`limit` ≤ 1000, paginate by `endTime`/`startTime`), recent trades and order book if needed. Pair codes from `Instrument.pair_code`. Public data needs no key; keys (optional) never used in v1 beyond data.
- **Groww Trading API (optional, off by default):** auth per docs (access token expires daily at 6:00 AM; API key/secret needs daily approval; or TOTP); stored tokens refreshed by a scheduled job; rate limits per type (Live Data 10/s, 300/min; 150 token calls/day); history limits (intraday ≈ 3 months, daily full per docs); `X-API-VERSION: 1.0`; errors 401/403 shown as "subscription or token problem". Only used when the user enables it. Never places orders.
- **Google News RSS:** per-instrument and per-market search queries; parse title, source, link, published time; resolve redirect links only for display; never fetch article full text. One request per query with spacing and caching.
- **GDELT (optional):** article tone for market context; off by default.

### 6.3 Ingestion jobs
Ingestion runs as jobs (section 20):
- `ingest:universe` — refresh instrument lists and aliases (stocks, indices, CoinDCX pairs and market details).
- `ingest:calendar` — load or refresh exchange holiday calendar from config file/version.
- `ingest:candles_daily` — fetch missing daily bars per source for the scan universe, with per-instrument `last_success` to make reruns idempotent (insert-or-ignore on (instrument, timeframe, open_time, source)).
- `ingest:candles_intraday` — limited window (Yahoo limits) for replay and entry timing.
- `ingest:corporate_actions` — splits, bonuses, dividends for held/scan instruments.
- `ingest:fundamentals` — discover new filings (NSE/BSE), parse and store snapshots when user runs "Update fundamentals" or on schedule.
- `ingest:news` — fetch, dedupe, map, score news for the scan universe and user watchlist.
- `ingest:quotes` — only while the UI is open and a fresh quote is needed; cached and rate-budgeted.

Idempotency keys for jobs: `type + param hash`. A second request with the same key returns the existing job.

### 6.4 Data source allow-list
`config/source_allowlist.json` lists exact hostnames and purpose. The HTTP layer reads it and rejects any other host at runtime. Live-default hosts: NSE archive/CDN hosts for bhavcopy, Yahoo Finance chart host, CoinDCX public/api hosts, Google News RSS host, Hugging Face (only when a model download is user-started). Optional: Groww API host, GDELT host. Tests assert no connection outside the list.

---

## 7. Market data processing

### 7.1 Normalizer and validator
The ingestion pipeline (implemented in services + pure core functions) applies, in order:

1. **Time normalization:** parse source time to UTC; candle `open_time` is the bar start in exchange local time converted to UTC. For NSE daily bars, open_time = session date 09:15 IST in UTC; crypto = interval start in UTC.
2. **Validation rules:** reject non-positive prices, high < low, negative volume, missing required columns, duplicate timestamps (merge or quarantine per rule), out-of-order rows (sort), weekend bars for stocks (quarantine), bars outside calendar sessions, and extreme jumps beyond a configured sanity multiple of ATR (flag + warn, keep).
3. **Quarantine:** invalid rows go to `data_quality_log` with raw payload; valid rows only enter `candles`.
4. **Gap detection:** compare stored bar dates with the exchange calendar (stocks) or expected interval sequence (crypto). Missing trading days are recorded as gaps; they are not interpolated. Crypto gaps are flagged.
5. **Quality score (0–100):** starts at 100; deductions for missing bars vs calendar, stale data, unresolved gaps, duplicate quarantines, unexplained corporate-action discontinuities, missing volume where required. Stored on the instrument summary and refreshed per ingest.
6. **Corporate-action adjustment:** from raw + actions build adjusted series on demand (multiply factors back through history for splits/bonuses; price and volume adjustments; dividends per configured policy for total-return charts where available). Raw prices are never overwritten. Adjustment logic is pure and tested with known ratios.
7. **Derived series:** all indicators are computed on demand from the adjusted series and cached by `(instrument, timeframe, formula_version, last_bar_time, params_hash)` in an in-memory LRU plus optional `calc_cache` table.

### 7.2 Timeframes and resampling
- Stored stock timeframes: `1d` (primary), and `60m`, `5m` when fetched. Indices: `1d`.
- Stored crypto timeframes: `1h`, `4h`, `1d`, `1w` (built from 1h/1d or fetched directly within CoinDCX intervals).
- Resampling (for example 1h → 4h or 1d) uses left-labeled UTC buckets aligned to crypto convention, and session-aligned buckets for stocks. Resampled bars mark source and are not mixed with source-native bars of the same timeframe unless hashes match.
- Timeframes are identifiers (`TF_1D`, `TF_60M`, ...), so new ones can be added by configuration + adapter capability.

### 7.3 Market calendar service
- `MarketCalendar` (core, pure) with holiday lists per year, session times, and helpers: `is_trading_day`, `last_completed_session(now)`, `next_open(now)`, `expected_bars(tf, from, to)`, `session_phase(now)`.
- For crypto the calendar is always open with UTC day boundaries.
- Calendar data is versioned (`calendar_version`) and stored; it is part of the data snapshot hash for stock scan records.
- The staleness rules from requirements section 5.3 are implemented as a `FreshnessEvaluator` that takes calendar + latest bar + clock and returns `FRESH / STALE / MISSING` with reasons.

---

## 8. Local database design

### 8.1 SQLite setup
- One file: `<data_dir>/finance.db`. Pragmas: `journal_mode=WAL`, `synchronous=NORMAL`, `foreign_keys=ON`, `busy_timeout=5000`, `temp_store=MEMORY`, `cache_size` bounded.
- Connections are short-lived per unit of work from a connection factory; the web process and workers each open their own connections. One writer at a time by design: long jobs batch writes in transactions; reads use WAL snapshots.
- Money columns: `TEXT` storing canonical decimal strings (or INTEGER minor units) — never REAL. Prices: `TEXT` decimal. Timestamps: `TEXT` ISO-8601 UTC. JSON payloads: `TEXT` with `json_valid` checks where useful.
- `PRAGMA user_version` mirrors the migration version. Integrity check on startup; on failure, quarantine the file and offer restore.
- Backups use the SQLite online backup API, so a live database is copied consistently even while jobs run.

### 8.2 Tables (core)

| Domain | Tables | Key columns / notes |
|---|---|---|
| Instruments | `instruments`, `instrument_aliases`, `instrument_sources` | PK instrument_id; unique (market, exchange, symbol); alias index; status; metadata JSON. |
| Market data | `candles`, `quotes`, `corporate_actions`, `calendar_versions`, `http_cache` | `candles` PK/unique (instrument_id, timeframe, open_time, source); index (instrument_id, timeframe, open_time DESC); raw + source; `ingested_at`. |
| Fundamentals | `fundamentals_snapshots`, `fundamental_metrics` | Snapshot per filing/period; metric rows (name, value, unit, period, filing_date, source_url, basis); unique (instrument_id, period, metric, basis). |
| News | `news_items` (unique url/hash), `news_matches`, `sentiment_item_scores`, `sentiment_aggregates` | Published_at index; lexicon_version; per-item score; event types JSON. |
| Quality/health | `data_quality_log`, `source_health`, `instrument_quality` | Quarantine payloads; last success/error; quality score and reasons. |
| Analysis | `scan_runs`, `engine_results`, `predictions`, `forecast_details`, `recommendations`, `snapshots` | `recommendations` extends `predictions` 1:1 and stores risk plan, evidence, explanation, scores; one ACTIVE recommendation per (instrument, horizon) via partial index. `snapshots` holds immutable settings/weights JSON referenced by records. |
| Ledger | `predictions`, `prediction_snapshots`, `prediction_events`, `prediction_status`, `outcomes`, `scoreboard_snapshots`, `calibration_factors` | `outcomes` unique per prediction; append-only triggers on predictions, snapshots, events, and outcomes. |
| Backtest | `backtest_runs`, `backtest_trades`, `backtest_metrics`, `backtest_events` | Config JSON, data hash, status, progress; trades rows; metrics JSON. |
| Replay | `replay_sessions` (plus paper tables with `account_type='REPLAY'`) | State: instrument, tf, start, revealed_index, speed, isolated replay account (section 5.16 of the schema). |
| Paper trading | `paper_accounts`, `paper_orders`, `paper_fills`, `paper_positions`, `paper_cash_ledger`, `paper_tax_entries`, `journal_entries`, `alerts` | Append-only fills and cash ledger; positions derived/updated transactionally; account currency and type (MAIN/REPLAY). |
| Models | `model_versions`, `training_runs`, `model_downloads`, `model_skill_checks` | Unique champion per (kind, market, timeframe, horizon) partial index; artifact paths; metrics JSON. |
| Jobs/ops | `jobs`, `job_log`, `schedules`, `settings`, `settings_history`, `audit_log`, `alerts` | Job checkpoints + progress + cancel flag; audit actions; in-app alerts. |
| Assistant | `assistant_conversations`, `assistant_messages` | Local chat history and citations; excluded from backups by default; never uploaded. |
| Backup | `backup_runs` | History of exports/imports with manifest hashes. |

### 8.3 Append-only rules
The ledger tables (`predictions`, `prediction_snapshots`, `prediction_events`, `outcomes`, `paper_fills`, `paper_cash_ledger`, `paper_tax_entries`, `recommendations`, `audit_log`, `journal_entries` corrections) are append-only. Table names follow `DATABASE_SCHEMA.md`, which is authoritative:
- No repository method updates or deletes rows.
- SQLite triggers `BEFORE UPDATE` and `BEFORE DELETE` raise an error for these tables (a controlled migration can drop/recreate triggers only).
- Corrections are new rows: `supersedes_id`, `reason`, `created_at`.
- Positions and account balances are derived inside the same transaction from ledger rows, with a snapshot row for fast reads; a rebuild function can recompute positions from the ledger and verify equality (self-check job).

### 8.4 Indexes (main)
`candles(instrument_id, timeframe, open_time)`, `recommendations(instrument_id, created_at DESC)`, `recommendations(label, horizon, created_at)`, `predictions(eval_due_at, status)`, `news_items(published_at DESC)`, `news_matches(instrument_id, published_at)`, `paper_orders(account_id, status)`, `paper_fills(account_id, ts)`, `paper_cash_ledger(account_id, ts)`, `jobs(state, created_at)`, `model_versions(kind, status)`, plus partial unique indexes for one active recommendation per (instrument, horizon) and one champion per (kind, market, timeframe, horizon).

### 8.5 Migrations
- Numbered SQL files `migrations/0001_init.sql`, `0002_*.sql`, ... each with a checksum recorded in `schema_migrations`. Forward-only. Runner: take an automatic file backup (SQLite backup API) before running, apply inside a transaction, verify integrity, record version. On failure: restore backup automatically and abort startup with a clear message.
- A migration test recreates every prior version and upgrades to head, comparing expected row counts and key values.
- Destructive changes (drop column/table) require an explicit data-copy step; never silent.

### 8.6 Data retention and pruning
- Daily candles and all ledger/paper/model rows: kept indefinitely.
- Intraday candles: configurable keep window (default 2 years for 60m/4h, 90 days for 5m/1m).
- News: default 2 years. Logs: 30 days. HTTP cache: 7 days except calendar/actions.
- `calc_cache`: capped by size, LRU eviction.
- Pruning is a scheduled job that reports freed rows; it never touches ledger tables.

### 8.7 SQLite-specific dependencies (portability note)
The repository ports hide SQL. The following rely on SQLite features and would need replacement in another storage adapter: WAL/backup API, triggers for append-only, partial unique indexes, `json_extract` queries for filters, and full-text search if added (`FTS5` is optional and used only for the Help glossary, not core data). No core logic depends on SQLite.

### 8.8 Files outside the database
- `models/kronos/<model_name>/` — weights, tokenizer, manifest with sha256 and license.
- `models/ml/<model_id>/` — `model.joblib`, `metadata.json`, `card.md`.
- `backups/` — archives; `logs/` — rotating text logs; `cache/` — temporary exports and staging for import.
- A `data_dir.json` pointer file inside the app folder records the chosen data directory.

---

## 9. Analytical engine framework

### 9.1 Engine contract
Every analysis method implements the same protocol in `core/engines/base.py`:

```
class Engine(Protocol):
    name: str                      # "technical", "fundamental", "sentiment", "market_context", "ml_forecast"
    version: str                   # semver of the engine code/rules
    formula_version: str           # version of thresholds/formulas used
    markets: set[Market]           # which markets it applies to
    def requirements(self) -> DataRequirements   # min bars per timeframe, needs fundamentals/news/model,
                                                 # required fields, max staleness
    def compute(self, data: DataView, params: EngineParams) -> EngineResult
```

Rules:
- `compute` is pure and deterministic (randomness only through an explicit seeded generator). No IO. No access to `ClockPort`; time comes from `data.as_of`.
- `EngineResult.score` is clamped to [-100, 100]. `coverage` is 0–100 computed from satisfied versus required inputs (never a silent 0 score on missing data). Every score contribution adds an `EvidenceItem {code, title, plain_text, direction, magnitude, raw_values, sub_score, weight}`.
- Unknown extra fields go in `metadata` (sub-scores, indicator snapshot, patterns) and are stored for explainability and tests.
- `requirements()` is used before compute to check data sufficiency (INSUFFICIENT_DATA) and to estimate coverage.

### 9.2 Pipeline and orchestration (`services/scan_service.py`)

```
ScanJob(scope, horizon, params)
  -> resolve universe (instruments, filters, excluded)
  -> for each instrument (parallel chunks in worker process):
       1. FreshnessEvaluator       -> fresh? gate state (DATA_STALE / UNAVAILABLE / INSUFFICIENT)
       2. EligibilityGates         -> IGNORE reasons (liquidity, age, price, status, quality)
       3. DataView(as_of)          -> build once per instrument
       4. MarketContextEngine      -> regime context
       5. TechnicalEngine          -> EngineResult
       6. FundamentalEngine        -> EngineResult (stocks only)
       7. SentimentEngine          -> EngineResult (uses precomputed news matches)
       8. MLForecastEngine         -> EngineResult (calls ForecastService -> classical/Kronos)
       9. Fusion                   -> composite S, confidence C, weights applied, penalties
      10. DecisionTable            -> label + flags + reasons
      11. RiskEngine               -> RiskPlan (entry, stop, targets, R:R, size, limits)
      12. ExplanationBuilder       -> plain-language explanation
      13. RecommendationRecord     -> persist + append predictions/forecast rows
  -> finish scan_run (counts per label, errors, partial flag), publish event
```

- Steps 1–2 short-circuit to system/gate labels but still produce a stored record with no risk plan (except where the requirements allow).
- Engine results are cached in `engine_results` by `inputs_hash = hash(engine name+version+formula_version + data slice hash + params hash)` and reused during a scan, a backtest re-run, and replay stepping. Cache entries carry their own timestamp and are invalidated by version changes.
- A scan is split into chunks (for example 20 instruments per work unit) so it can checkpoint progress and resume after restart.
- Each engine runs in its own try/except boundary: a failing engine returns a failed status with coverage 0 and an error record; the scan continues and the recommendation notes the missing module. A failing critical step (risk, persistence) fails the instrument only.

### 9.3 How the fusion uses engines
Fusion is engine-name driven and config driven (`weights` in settings). It never hard-codes engine internals. Adding a new engine only requires registering it, adding a weight, and declaring its data requirements. If a weight is set to 0 or the engine does not apply to a market, its weight is redistributed proportionally.

---

## 10. Analysis engines

### 10.1 Technical engine (`core/engines/technical/`)
- Sub-modules: `indicators.py` (pure vectorized functions), `patterns.py` (candlesticks), `structure.py` (pivots, support/resistance, BOS/CHoCH/order blocks/FVG/liquidity sweeps, chart patterns), `scoring.py` (sub-scores and aggregation).
- Input: `DataView.candles` for the instrument at required timeframes (daily primary plus weekly context; intraday optional) on adjusted prices, only final bars.
- Indicator functions take arrays and parameters, return arrays; a registry maps `(name, params) -> function` and documents formulas. Reference-value tests in section 17 of requirements protect them.
- Multi-timeframe policy lives in `scoring.py`: higher timeframe direction is a context input; lower timeframe only affects entry zone/trigger/timing evidence and can add negative evidence, never flip the primary direction alone.
- Sub-score weights and setup classification (trend-following, pullback, breakout, reversal) are formula-versioned. Patterns always carry the bar range and confidence; a pattern without valid structure is omitted, not guessed.

### 10.2 Fundamental engine (`core/engines/fundamental/`)
- `sector_rules.py` maps sector/industry to a metric set (banks, NBFCs, insurers, manufacturers/services, others) and thresholds.
- `metrics.py` reads `FundamentalsSnapshot` (point-in-time from `DataView`), computes growth, margins, ratios, sector percentile ranking using the peer set in storage as of `as_of`.
- `scoring.py` produces growth/profitability/valuation/balance-sheet/quality sub-scores, red flags, and coverage based on required metrics present and filing freshness (≤ 180 days).
- Parsing of XBRL filings is an adapter concern (section 6); the engine consumes normalized snapshots.
- Horizon adjustment: for Swing, a configured share of fundamental weight shifts to technical and the record notes it.

### 10.3 Sentiment engine (`core/engines/sentiment/`)
- Ingestion, dedupe, entity matching, and per-item scoring live in pure functions plus the news adapter/service. The engine reads `DataView.news(as_of)` (only items with `published_at <= as_of`).
- `lexicon.py` holds versioned positive/negative finance words, negation and intensity rules; lexicon version stored on every score.
- `aggregate.py`: recency-weighted mean with half-life (48h stocks, 24h crypto), buzz vs 30-day baseline, source diversity, event counts, coverage (# items in 14 days, source diversity).
- `events.py`: keyword/regex event classifier (results, dividend, bonus/split, management change, regulatory action, fraud/insolvency, upgrade/downgrade, order win, partnership, hack/exploit, regulation, listing/delisting, unlock). Emits event flags for the red-flag rule; never makes a label alone.
- Plain-language limits and every contributing headline are returned in metadata and rendered in the evidence panel.

### 10.4 Market context engine (`core/engines/market_context/`)
- Regime classification from benchmark candles: index above/below SMA200, slope, drawdown from 52-week high, volatility percentile; crypto: BTC trend, dominance proxy if available, total market direction from pair breadth.
- Breadth for stocks: share of universe above SMA50/200, advance/decline proxy from daily changes.
- Outputs a context score (optional weight for crypto, 10% default) and override signals used by the decision table (market downtrend raises the BUY bar; BTC bear regime reduces crypto confidence by 10).
- Uses only stored data via `DataView` and benchmark mapping in the instrument record.

### 10.5 ML forecast engine (`core/engines/ml/`)
This engine is a thin bridge between the pipeline and `ForecastService`:
- Inputs: `as_of`, horizon, instrument, DataView. It builds (or reuses) the feature vector for the model through `core/training/features.py`, which reads only `DataView`.
- Calls `ModelRuntimePort` for the champion classical model and (if enabled) Kronos variants, containing their outputs in a strict time box.
- Converts model outputs to an engine score/confidence with calibration and skill weights (details in sections 11–13).
- If no runtime is available or inference fails/times out, the engine returns coverage 0 and an explanatory evidence item; the scan continues.

---

## 11. Kronos integration

### 11.1 Packaging and isolation
- Kronos code is vendored unmodified under `adapters/models/kronos_third_party/` with its MIT LICENSE and citation, so the App is reproducible offline.
- Torch is an optional dependency group. `adapters/models/kronos_runtime.py` imports torch/Kronos lazily. If the group is missing, the registry marks Kronos unavailable and the UI disables it with an install hint; nothing else breaks.
- Kronos inference runs in a dedicated spawned worker process (`kronos_worker`), separate from scan/backtest workers. This isolates torch memory, lets the user cancel by terminating the worker, and allows loading the model once and serving many forecasts. Worker protocol: newline-delimited JSON over pipes (request: model name, input bars, timestamps, params; response: paths/statistics or error).
- One model is loaded per worker at a time (default `Kronos-mini`). Switching model unloads and loads the other to bound memory. GPU is used only if the user enables it and `torch.cuda.is_available()`.

### 11.2 Model manifest and download manager
`config/model_manifest.json` entries: name, HF repo id, tokenizer repo id, parameter count, context length, approximate disk size, license, citation, sha256 per file (verified after download), default lookback, and notes ("large is not public; not supported").
- Download is a user-started job with progress and disk-space check. Files go to `data/models/kronos/<name>/`. Verification failure deletes the partial folder and reports.
- Offline loading uses local paths only; `HF_HUB_OFFLINE=1` is set in the worker environment after download so no silent network access happens.
- `ModelManager` (adapter) lists installed models, sizes, hashes, and deletion. It also keeps a small `kronos_meta` record (name, files, downloaded_at, license).

### 11.3 Inference contract
The App builds inputs; the model never touches storage.
- `InputBuilder`: select the last `lookback` final bars at the requested timeframe (default 400 for small/base, up to 2048 for mini; capped by context), columns open/high/low/close/volume/amount-like value (volume × close if amount unavailable), and `x_timestamps`. Future `y_timestamps` are generated by the App from the market calendar and timeframe (for example next 5 trading days for stocks skipping weekends/holidays; next 24 UTC hours for crypto), strictly after the last input bar. A dedicated test covers weekends, holidays, timezone conversion, and ordering (the known upstream timestamp issue).
- `params`: pred_len (horizon bars), T (temperature, default 1.0), top_p (default 0.9), sample_count (default 5 for decisions, min 3 for probability, max 20), seed (recorded; used to seed torch/numpy in the worker), device, clip (if supported).
- `KronosWorker` loads tokenizer + model, runs `predict`/`predict_batch`, and returns raw path arrays. Normalization/denormalization stays inside Kronos's predictor, as in the upstream library.

### 11.4 Post-processing and honest uncertainty
`core/engines/ml/kronos_post.py` (pure, unit-tested with fixture paths):
- From N paths: median path, median forecast return at horizon, `up_probability = share of paths with final close > last close`, quantiles (10/50/90) per step, path range, and optional predicted volatility.
- Intervals are calibrated before display: a multiplicative factor `k(model, timeframe, horizon)` is stored in `calibration_factors`, initialized conservatively (default 2.0 width factor from known under-coverage) and updated from the model's own scored outcomes by comparing nominal vs empirical coverage (empirical quantiles when ≥ 30 outcomes). The UI calls them "calibrated spread of sampled paths", never "80% confidence".
- Score mapping: `expected_edge = median_return / expected_move` normalized to [-100,100] with a configured sensitivity; confidence from up-probability distance from 50%, path agreement, and calibration quality. Each Kronos variant is a separate model id, scoreboard, and calibration row.

### 11.5 Skill gate, caching, and resource control
- Kronos starts at a bounded weight inside the ML module (default 25–30% of ML weight) and is re-weighted by measured skill. A scheduled check computes its rolling hit rate vs the random-walk baseline over ≥ 30 outcomes; if not better at the configured significance (p < 0.10), its effective weight goes to 0 and the UI shows the reason. Re-enable happens only when the condition clears on new outcomes or by explicit Advanced action (logged).
- Forecast cache key: `hash(model_id+version, weights_sha, input_hash, params incl. seed, horizon, future_timestamps_hash)`. Cached results are reused within the same day/session only when identical; ledger rows still store the parameters and returned statistics.
- Resource governor: default CPU threads = min(4, cores−1); optional GPU toggle; pre-run time estimate from a short calibration run stored per machine/model; disk check; jobs queue so only one Kronos inference job runs at once; memory cap enforced by worker limits.
- Cancellation: terminate worker process; cached loaded model is reloaded on next use.

### 11.6 Failure behaviour and tests
- Model missing, download corrupt, torch import error, worker crash, timeout (configurable; default 10 min per instrument forecast on CPU), OOM: mark this forecast FAILED, store the error, ML engine continues with classical/baselines, scan marks the module degraded. Never block other engines.
- Tests use a stub runtime returning fixture paths and a tiny deterministic fake model where possible; a separate opt-in `live` test runs the real `Kronos-mini` for one short forecast and asserts shape/statistics, not accuracy.

---

## 12. Classical ML prediction pipeline

### 12.1 Feature builder (`core/training/features.py`)
- One pure function builds a feature row from a `DataView` at time t: lagged returns (1/5/20), volatility, ATR%, RSI, MACD histogram, distance to SMA20/50/200, volume z-score, Bollinger %B, relative strength, market regime flags, lagged sentiment score, lagged fundamental score (stocks), calendar features, BTC trend (crypto).
- Every feature records `known_at` (the timestamp of the last input used). The builder asserts `max(known_at) <= t`. This assertion also runs for every training row.
- Feature schema is versioned (`feature_set_version`); models store the version they were trained on and inference refuses mismatched schemas.
- Labels: forward return over horizon from bar t close to t+h close, and direction class using the stored deadband (UP/FLAT/DOWN).

### 12.2 Models and runtime
- `sklearn_runtime.py` supports `logistic_regression` (default direction model) and `hist_gradient_boosting` (direction and quantile/point return). Artifacts: joblib model + metadata.json (feature set version, markets, horizon, params, seed, library versions, metrics) + readable model card.
- Probability calibration: `CalibratedClassifierCV` or isotonic regression fitted on the validation window only; calibration objects stored with the model.
- Inference in the scan/backtest worker (cheap, CPU). Model loading is cached per process. Missing library or failed load → coverage 0 with error evidence.

### 12.3 Training workflow (`services/training_service.py`)
Runs as a CPU job in a worker process with checkpoints:
1. **Build dataset:** iterate stored history chronologically, build features/labels per instrument using `DataView(as_of=t)`, exclude invalid/suspended periods, enforce minimum history, dedupe, record dataset hash and counts.
2. **Split:** chronological train/validation/frozen test (last 20% or 12 months, whichever larger), embargo ≥ horizon between sets; refuse if samples < 500 or test < 50.
3. **Train + tune:** bounded grid on validation; seeds fixed; time/memory budget enforced.
4. **Evaluate on test:** accuracy, balanced accuracy, log loss, Brier, calibration error, MAE for regression, skill vs random walk and drift, confusion matrix; write metrics to registry.
5. **Create candidate:** registry row with status `candidate`, artifacts saved under `models/ml/<model_id>/`, audit log entry.
6. **Promotion:** separate pure rule (`core/training/promotion.py`) compares candidate vs champion and baselines with margin + significance; Beginner mode requires user approval; Advanced may auto-promote if enabled. Promotion updates registry atomically (new champion, old → fallback). Rollback is one transaction.

### 12.4 Versioning and lineage
- `model_versions` (renamed from `model_registry` in this document; the schema is authoritative): id, kind, name, version, market, timeframe, horizon_bars, status (`CANDIDATE`, `CHAMPION`, `FALLBACK`, `RETIRED`, `REJECTED`), artifact_path, artifact_sha256, spec_json, feature_set_version, dataset_hash, train/val/test ranges, metrics_json, calibration_json, parent_model_id, created_at, promoted_at, retired_at, created_by.
- Unique partial index: one champion per (kind, market, horizon).
- Every forecast stores model_id and a hash of model metadata. Retiring never deletes artifacts while any prediction references the model.
- `training_runs`: job id, trigger (schedule/manual/degradation), data snapshot, config, status, metrics, candidate id, decision, reasons.

---

## 13. Recommendation engine

### 13.1 Components (`core/recommendation/`)
1. `gates.py` — system states (DATA_UNAVAILABLE > INSUFFICIENT_DATA > DATA_STALE) and suitability gates (IGNORE reasons) with priority order.
2. `confidence.py` — confidence formula from five components (coverage, agreement, strength, track_record, calibration), all computed from inputs and stored.
3. `fusion.py` — weights map, redistribution for inapplicable or missing engines, conflict penalty, market-context adjustments, raw and final composite S.
4. `decision_table.py` — one pure function implementing the full table from requirements 6.5 including position context (held/not held), crypto confidence bump, R:R gates, red-flag caps, EVENT_WAIT cap, low-confidence downgrade, risk override. Returns label, sub-labels, reason codes, and the matched rule id for audit/tests.
5. `explanation.py` — template-based plain-language builder. Templates are data-driven (strings + slot fill from the record). It never invents numbers; every number comes from the record. Outputs verdict line, 3+ why points, risk points, invalidation conditions, next step, and a reading-level check (sentence length limits).
6. `lifecycle.py` — state transitions (ACTIVE, TRIGGERED, SUPERSEDED, INVALIDATED, EXPIRED, HORIZON_ENDED, SCORED, CLOSED) with allowed transitions as pure functions; persistence in service.

### 13.2 Risk override and evaluation hooks
The decision function receives an optional `position_context` (paper position or real-life flag) and an optional `risk_events` list (stop breached, invalidation met, red flag from news). It can emit SELL/AVOID with `RISK_OVERRIDE` without a full score. Invalidation and stop checks are computed from stored prices by the evaluation service and passed in, so the recommendation module stays pure.

### 13.3 Snapshots and lifecycle persistence (`services/scan_service.py`)
- Before saving, a settings/weights/formula/thresholds snapshot JSON is hashed and stored (`snapshots`). The recommendation row references it.
- Saving is one transaction per instrument chunk: insert `predictions` row, `prediction_snapshots` row, `recommendations` row (status ACTIVE), insert `predictions` rows of kind `MODEL_FORECAST` with their `forecast_details` rows, append `prediction_events`, close the previous ACTIVE recommendation for the same (instrument, horizon) as SUPERSEDED with an event and timestamp (storage-level partial unique index makes this race-safe), update scan progress checkpoint.
- WATCHLIST triggers: `TriggerEvaluator` checks trigger price/condition and invalidation on closed bars; it creates a new lifecycle event (TRIGGERED) and an in-app alert; the next scan re-evaluates the instrument normally.
- Evaluation of outcomes is separate (section 18) and references the immutable prediction rows.

---

## 14. Risk management engine

### 14.1 Pure calculation module (`core/risk/`)
- `stops.py`: computes three candidates (structure stop with 0.5×ATR buffer, ATR stop 2.0× stocks / 2.5× crypto, max-percent cap 8% / 10%), applies minimum noise distance (1.0×ATR), selection rule, and `STOP_TOO_WIDE_FOR_SAFE_SIZE` detection. Structure levels come from the technical engine's pivot/support metadata; if structure is unavailable, that candidate is skipped with reason.
- `targets.py`: T1 and T2 rules from resistance levels or default R multiples, primary R:R, and gate flags.
- `sizing.py`: units = floor((capital × risk_pct) / (entry − stop)), quantity step / minimum value adjustments (stocks 1 share step; crypto step and min from `Instrument`), single-position cap reduction. Decimal math with explicit rounding rules; returns both the calculated and the adjusted size with reason.
- `limits.py`: portfolio checks (total open risk 6%, 10 positions, single stock 20%, single crypto 10%, crypto total 25%, sector 30%, optional correlation warning). Input is a `PortfolioState` snapshot; returns pass/block with the breached limit and a suggested reduced size (binary search on units).
- `cost_estimate.py`: uses the shared cost functions (same as backtest/paper) to estimate round-trip costs for the proposed trade.

### 14.2 Service integration (`services/risk_service.py`)
- Bindings used by the scan pipeline and by the UI Risk Calculator (`POST /api/risk/plan`), so both compute with the same code.
- Risk profile and limits come from settings; the effective profile is snapshotted on each recommendation.
- Portfolio state for recommendations (held or not) comes from the active paper account or the user's "real-life" holdings flag. The UI shows which context was used.
- No risk numbers are produced when the label is a system state, IGNORE, or data is stale; the API returns `risk_plan: null` with a reason.

---

## 15. Backtesting subsystem

### 15.1 Design goal: same brain, different clock
The backtest reuses the production engines, decision table, risk engine, and execution costs. The only differences are the data view time (`as_of = current bar`) and an in-memory portfolio instead of the database-backed paper account. No separate "backtest strategy language" is needed for the recommendation-engine strategy.

### 15.2 Components
- **Simulation kernel (`core/backtest/kernel.py`):** deterministic event loop over a merged timeline of all instruments in scope.
  - At each bar close t: build `DataView(as_of=t)` for each instrument; run the same pipeline as a scan (cached per inputs hash); generate entry/exit intents subject to the chosen strategy mode and portfolio rules.
  - Orders are placed into a `PendingOrderBook` and also passed to the shared `ExecutionModel` (below). They can fill no earlier than the next bar.
  - Portfolio state: cash by currency, positions, average cost, realized/unrealized P&L, open risk, equity marks at each bar close. Corporate actions applied to positions and prices as of their ex-date; dividends credited per cost policy.
  - Stop-before-target rule when both are touched in one bar; gap handling; circuit/no-trade bars; delisted instrument handling (close at last price with warning, no new entries).
- **ExecutionModel (`core/paper/execution.py`):** one pure implementation of fills, slippage, costs, partial-fill cap (by bar volume share), order validity (DAY/GTC), and cost breakdown shared by backtest and paper trading. This guarantees identical mechanics.
- **Cost presets (`core/formulas/costs.py` + `config/cost_presets.json`):** India equity delivery and CoinDCX spot defaults with component breakdown and version label; each run stores the preset snapshot used.
- **Metrics (`core/backtest/metrics.py`):** total return, CAGR, max drawdown and duration, trades, win rate, avg win/loss, profit factor, expectancy in R, Sharpe/Sortino/Calmar, exposure, turnover, avg holding period, monthly returns, R distribution, benchmark comparison, equity and drawdown curves. Pure functions on the equity/trade series.
- **Splits (`core/backtest/splits.py`):** in-sample/out-of-sample dates, walk-forward generator (train window, test window, embargo ≥ horizon). Parameters are frozen before test evaluation; evidence of tuning on test invalidates the run (stored flag).
- **Strategies:** `RecommendationStrategy` (runs full pipeline), `IndicatorRuleStrategy` (configured pure rule using technical sub-modules), `ModelStrategy` (uses registered model predictions only where prediction timestamps are in the past within the walk-forward), `KronosStrategy` (same with Kronos, with runtime warnings). Strategy is a small class implementing `on_bar(ctx) -> list[OrderIntent]`; this extension point is where new strategies plug in.

### 15.3 Jobs, storage, and reports
- Backtests run as CPU jobs in worker processes with progress per processed bar/month, checkpoint/resume, and cancel. Results saved in `backtest_runs` (config JSON, data hash, cost preset, code/formula/model versions, split info, warnings), `backtest_trades`, and `backtest_metrics`. `run_hash` enables exact rerun and duplicate detection.
- Warnings are first-class: low trade count (< 30), out-of-sample reuse, survivorship risk, missing dividends, stale data periods in range, stop/target same-bar assumptions, limited intraday history.
- Reports are generated server-side as a static HTML document and CSV trade list in `cache/exports/` (no external assets), downloadable via API. Charts in the UI reuse the chart adapter.

### 15.4 What the backtester must never do
- Read bars after `as_of`, or use a model trained on data after t (the training service enforces split ranges; the strategy checks model `train_end < t`).
- Fill at the signal bar close (default; optional next-open is fixed, not configurable to same-bar).
- Hide costs or warnings.
- Run unbounded: bar count, universe, and time budgets are checked; a job exceeding the budget stops with a partial result marked incomplete.

---

## 16. Historical replay subsystem

### 16.1 Server-side visibility
Replay is the point-in-time design applied interactively. A replay session stores: instrument, timeframe, start bar index/time, revealed bar index, end date, speed, and an isolated replay paper account id.

Every replay API response is built by `ReplayService` from `DataView(as_of = revealed_bar_time)` and message DTOs that reject records beyond that time. The API layer never queries repositories directly for replay payloads. News items, fundamentals, and corporate actions are filtered by their own known-at time (published_at / filing date / ex-date ≤ revealed time). A dedicated test asserts no payload field contains a timestamp later than revealed time.

### 16.2 Stepping and performance
- `POST /api/replay/sessions/{id}/step {n}` advances the revealed index by n bars (default 1) and returns: the newly revealed bar(s), updated indicator values (computed from the truncated series; cached by inputs hash), the recommendation snapshot for that bar (computed through the same scan pipeline on a single instrument, or taken from cached engine results), and new news items up to that time.
- `POST .../reveal` explicitly reveals the next bar (used only on user action). Play mode is driven by the client requesting steps at the chosen speed (0.5×–16× with a minimum interval), so the server remains stateless and cancellable; SSE may push pre-fetched next steps only when they are already revealed.
- Scrub slider can only set an index ≤ revealed index. Jumping forward requires confirm and recomputes the session from the start (deterministic seeds), so no partial reveal leaks data.
- End summary: label at start, price change, whether stop/T1 were touched (from revealed bars), benchmark change, and a note that this is the past.
- Sessions persist in `replay_sessions`; resume restores revealed index. Replay practice trades use the shared `ExecutionModel` and are stored with `account_type=replay`; they never affect the main paper account.

---

## 17. Paper trading subsystem

### 17.1 Structure
- **Accounts (`services/paper_service.py`):** one or more practice accounts, each with a currency (INR or USDT), type (`main` or `replay`), starting cash, and status. Cash is tracked in an append-only `paper_cash_ledger` (deposit, withdraw, trade cash movement, fee, tax, dividend, adjustment). Balance = sum of entries; a cached balance column is updated in the same transaction and can be rebuilt.
- **Order lifecycle:** `PENDING → FILLED | PARTIALLY_FILLED → CANCELLED | REJECTED | EXPIRED`. Orders store idempotency key, type (MARKET/LIMIT/STOP/TAKE_PROFIT/BRACKET), side (buy/sell; long-only), quantity, limit/trigger, validity (DAY/GTC), linked recommendation id, timestamps, and full rejection reason.
- **Pre-trade checks:** a pure `validate_order(order, portfolio_state, instrument, calendar, settings)` runs before accepting: market status, instrument tradable, cash including costs, holdings for sells, step/min value, portfolio limits (with override only via Advanced with logged confirmation), bracket consistency (stop < entry < target). The API preview endpoint returns the same computation with costs and risk before the user confirms.
- **Fill engine:** the shared `ExecutionModel` (section 15.2) evaluates pending orders against each new closed bar (or a fresh quote inside market hours when the user chooses "use live quote", marked delayed). Stock orders only act during sessions; crypto 24/7. Fills are written as `paper_fills` with cost breakdown. Cash, positions, and realized P&L update in one transaction. Idempotent per (order, bar) so reruns cannot double-fill.
- **Positions:** derived from fills (average cost, quantity); snapshot rows for fast UI reads, rebuildable and verified by a periodic self-check. T1 handling: if the linked recommendation specified a 50% partial at T1 and move-stop-to-breakeven, the App creates a pending exit alert and adjusts the position's working stop when T1 is touched (with an audit event); auto-exit at horizon is off by default.
- **Corporate actions:** scheduled job applies splits/bonuses (quantity × ratio, cost ÷ ratio) and dividends (cash entry, when action data exists) with ledger entries; positions and history stay consistent.
- **Fees and taxes:** shared cost functions; crypto TDS option creates a separate `tax` cash entry if enabled and always appears in the tax summary.
- **Journal:** entries linked to a position/trade/recommendation with free-text fields and timestamps; edits are append-only revisions.
- **Performance analytics:** computed on demand from fills and equity marks using the same metrics module as backtesting (win rate, profit factor, drawdown, benchmark comparison, per-label breakdown, "compare with the App" using BUY signals from the ledger).
- **Reset:** archives the account (status=archived, ledger kept), creates a new account id with opening cash, and writes an audit record; nothing is deleted.

### 17.2 Isolation and safety
- Replay accounts are separate; the replay service cannot address main accounts. The paper service has no real-broker dependency. The `BrokerPort` exists only for future use and is not wired in v1.
- All API actions that change money are idempotent via client-supplied idempotency keys and are written to the audit log.

---

## 18. Prediction evaluation and scoreboards

### 18.1 Evaluation job (`services/evaluation_service.py`)
Triggered by schedule (after stock close; hourly plus daily for crypto), on app start catch-up, and on demand. Steps:
1. Select predictions with status ACTIVE/TRIGGERED whose evaluation is due (horizon end, validity close, or lifecycle closed earlier with a recorded closing time).
2. For each, build `DataView` over the evaluation window (bars after creation up to horizon or close), fetch benchmark series, and call pure outcome functions in `core/ledger/outcomes.py`.
   - Inputs: prediction snapshot (entry, stop, T1, T2, R, band stored at creation, horizon, label), price path, benchmark path, stored invalidation conditions.
   - Computes: status (STOPPED, T1_HIT, T2_HIT, HORIZON_ENDED, SUPERSEDED, EXPIRED, INVALIDATED), outcome (WIN/LOSS/NEUTRAL/VOID), return %, return in R, MFE/MAE in R, which of stop/target came first (first-touch scan; stop wins same-bar ties), benchmark return, delay notes for missing bars, reasons.
3. Insert `outcomes` row (unique on prediction_id + kind) inside a transaction; update prediction status only through an allowed lifecycle transition stored in an event row (predictions remain immutable; status changes live in a separate `prediction_status` table or as lifecycle events, so the original row is never edited).
4. Trigger scoreboard refresh and alert checks (degradation, calibration drift, Kronos skill gate).
5. Mark unmatchable cases VOID with reason (data missing beyond allowed window). Never guess.

### 18.2 Scoreboards (`core/ledger/scoreboard.py`)
- Pure aggregation over scored predictions joined to outcomes: counts, hit rate (WIN/(WIN+LOSS)), average return, average R, average MFE/MAE, by label, market, horizon, confidence bucket, model version, date range.
- Model scoreboards: direction accuracy, MAE/MAPE, calibration bins, Brier score, skill vs random walk/drift/buy-and-hold with a significance test (binomial sign test or bootstrap, pure implementation), sample counts and confidence intervals.
- Calibration: bins (deciles or configured), observed vs predicted frequency, ECE/Brier; writes `calibration_factors` rows used by the confidence formula and Kronos interval factor. Neutral defaults (50, width factor 2.0) until 30 scored outcomes.
- Small samples: any bucket with < 30 outcomes is displayed with a warning and CI; never a bare percentage.
- Results cached in `scoreboard_snapshots` keyed by (scope, filter hash, ledger version counter) and recomputed when new outcomes arrive.
- "No backfill" rule: scoreboards only include predictions created by this installation since first run; the UI states this.

---

## 19. Model training, versioning, and governance

(Core workflow in section 12; this section covers orchestration, jobs, and Kronos fine-tuning.)

### 19.1 Triggers (`scheduler.py` + `model_service.py`)
- Scheduled monthly check for classical models; sample-count check after each evaluation batch (≥ 200 new outcomes); degradation alert from scoreboards; feature drift check (PSI) as an optional trigger; manual "Retrain now" in Advanced mode with a plain-language confirmation.
- Gates before a run: enough samples and classes, disk space, no conflicting training job, optional compute budget. Each skipped trigger is logged with a reason.
- Training runs as a separate CPU job; one at a time. The current champion stays active regardless of job outcome.

### 19.2 Candidate evaluation, promotion, rollback
- Pure promotion rule compares candidate to champion and baselines on the frozen test window (margin: hit-rate +2 points or Brier −0.02; significance p < 0.10; majority-class floor). Returns promote/reject with reasons.
- Beginner mode: UI prompt with plain metrics and a recommendation. Advanced mode: auto-promote only if the user enabled it.
- Promotion is a single transaction: old champion → fallback, candidate → champion, audit entry. Rollback swaps back instantly; both stay scored. Retired models keep artifacts while referenced by forecasts.
- Registry and artifacts are included in backup metadata; model artifacts are optional in the archive.

### 19.3 Kronos fine-tuning pipeline (P2, explicit only)
- Preconditions: supported GPU or explicit long-CPU consent, ≥ 2 years of stored history, user-read warning, free disk space for checkpoints, no running inference job. The job runs in its own process; cancellation cleans partial checkpoints.
- Pipeline steps: export training windows from local point-in-time data (same chronological split and embargo rules) → adapt the MIT fine-tuning scripts (predictor first; tokenizer optional) → validate on held-out window with direction accuracy, MAE vs random walk, interval coverage, and checks for known failure modes (mean-reversion pull, narrow intervals, collapse) → register as a separate model id (`kronos_finetuned:<id>`, parent = zero-shot model) as a candidate.
- Promotion uses the same rule, comparing against the zero-shot Kronos on the same window as well as baselines. Fine-tuned models never auto-promote.
- Artifacts stored under `models/kronos_finetuned/<id>/` with metadata: training config, data hash, base model, metrics, seed, hardware. The zero-shot model is never overwritten.

---

## 20. Background jobs, scheduler, and events

### 20.1 Job model (`jobs` table + `services`/`runner`)
Fields: id, type, params JSON, idempotency_key (unique), state (`QUEUED, RUNNING, PAUSED, CANCELLING, CANCELLED, DONE, FAILED, PARTIAL`), progress (0–100), message, checkpoint JSON, result_ref, error, priority, attempts, created_at, started_at, finished_at, worker_pid.

- **Two pools:** IO pool (threads) for ingestion/news, CPU pool (`ProcessPoolExecutor`, spawn) for scan chunks, backtests, training, evaluation; a dedicated single-slot Kronos worker for torch jobs. Pool sizes from settings and hardware detection.
- **Cancellation:** set a flag in DB; worker checks at checkpoints (per chunk/bar/month). If stuck, terminate the process and mark CANCELLED. No partial ledger rows are left because writes happen per completed chunk in transactions.
- **Resume:** checkpoints store progress (last processed instrument/bar/date). On restart, jobs in RUNNING become QUEUED (with attempts+1) and resume from the last checkpoint.
- **Idempotency:** job key = hash(type + normalized params). Re-posting returns the existing job unless explicitly forced.
- **Events (`events.py`):** in-process pub/sub; API streams `/api/events` via SSE (heartbeat every 15 s). Failures degrade to polling `/api/jobs/{id}`. Events also add rows to `alerts` for important items (staleness, limit breach, model degradation, backup done).

### 20.2 Scheduler
A single scheduler thread wakes every 30 seconds and checks `schedules` (cron-like rows): daily post-close refresh (18:30 IST on trading days), evaluation due check, scheduled backup, news refresh, optional retrain check, optional quote refresh while the UI is active. On startup it computes missed runs since last run and triggers each once (catch-up), logging the catch-up time. Wall-clock time comes from `ClockPort`.

### 20.3 Scheduled job catalogue
| Job | When | Pool | Notes |
|---|---|---|---|
| Refresh daily candles (stocks) | After close, trading days | IO | Idempotent per bar day. |
| Refresh crypto candles (universe) | Hourly / daily | IO | For scan timeframes. |
| Refresh quotes | Only while UI open, market hours | IO | Respects freshness and rate limits. |
| Refresh news | Every 2–4 hours during market hours; daily otherwise | IO | Dedupe + score. |
| Update fundamentals | Weekly check; manual button | IO | Only new filings. |
| Corporate actions | Daily | IO | For held and scan instruments. |
| Scan | After refresh, or manual | CPU | Saves recommendations + ledger. |
| Evaluate outcomes | After close, hourly crypto | IO/CPU | Idempotent per prediction. |
| Trigger/invalidation check | After each candle refresh | CPU | For active WATCHLIST/positions. |
| Scoreboard refresh | After evaluation | CPU | Cached. |
| Scheduled backup | Daily after scan (default) | IO | Keeps last 7. |
| Retrain check | Monthly + after evaluation thresholds | CPU | Runs only if gates pass. |
| Prune data | Weekly | IO | Never ledger. |
| Self-check paper positions | Daily | CPU | Rebuilds positions from ledger and compares. |

---

## 21. API surface and conventions

### 21.1 Rules
- Base `/api`, JSON only, UTF-8, snake_case fields, timestamps ISO-8601 UTC with `Z`, money as decimal strings with currency field, ids as prefixed UUIDv7 strings (`ins_`, `rec_`, `job_`, `ord_`, `acc_`).
- Auth: per-launch token in header `X-App-Token`, injected into the served HTML. `Host`/`Origin` checked. No cookies, no CORS for other origins.
- Errors use one envelope: `{ "error": { "code": "LOW_LIQUIDITY", "message": "Plain language message.", "details": {...}, "trace_id": "..." } }` with stable machine codes and human text. HTTP status mapping: 400 validation, 404 not found, 409 state conflict (already exists/limit), 422 unprocessable, 429 rate/busy, 500 unexpected (details only in logs/Advanced).
- Pagination: `limit` (max 500) + cursor; lists return `{items, next_cursor}`. Long operations return `202 {job_id}` and progress via SSE or `GET /api/jobs/{id}`.
- POST actions that change data accept `Idempotency-Key` header where applicable (orders, scan start, import, promotion).
- Every response that shows analysis includes data timestamp, source, and staleness flag.

### 21.2 Endpoint groups
| Group | Endpoints (representative) |
|---|---|
| System | `GET /api/health` (db, sources, disk, version), `GET /api/app-info`, `GET /api/glossary`, `GET /api/demo/status` |
| Settings | `GET/PUT /api/settings`, `GET /api/settings/schema`, `POST /api/settings/reset-weights` (audit), `GET/PUT /api/profile` |
| Onboarding | `GET /api/onboarding/state`, `POST /api/onboarding/complete`, `POST /api/onboarding/disclaimer` |
| Instruments | `GET /api/instruments?query=&market=&label=&cursor=`, `GET /api/instruments/{id}`, `GET /api/instruments/{id}/candles?tf=1d&from=&to=`, `GET /api/instruments/{id}/news`, `GET /api/instruments/{id}/fundamentals`, `GET /api/instruments/{id}/forecasts`, `GET /api/instruments/{id}/quality` |
| Watchlist | `GET/POST /api/watchlist`, `DELETE /api/watchlist/{instrument_id}`, `PUT /api/watchlist/{instrument_id}/note` |
| Scans | `POST /api/scans` (202 job), `GET /api/scans`, `GET /api/scans/{id}`, `POST /api/scans/{id}/cancel` |
| Recommendations | `GET /api/recommendations?label=&market=&horizon=&from=&to=&cursor=`, `GET /api/recommendations/{id}`, `GET /api/recommendations/{id}/explanation`, `GET /api/instruments/{id}/recommendation` (latest active) |
| Risk | `POST /api/risk/plan` (calculator, no persistence), `GET /api/risk/limits`, `GET /api/risk/portfolio` (current usage) |
| Backtests | `POST /api/backtests` (202), `GET /api/backtests`, `GET /api/backtests/{id}` (report JSON), `GET /api/backtests/{id}/export?format=html csv`, `POST /api/backtests/{id}/cancel` |
| Replay | `POST /api/replay/sessions`, `GET /api/replay/sessions/{id}`, `POST /api/replay/sessions/{id}/step`, `POST /api/replay/sessions/{id}/reveal`, `POST /api/replay/sessions/{id}/reset-to`, `DELETE /api/replay/sessions/{id}` |
| Paper | `GET/POST /api/paper/accounts`, `POST /api/paper/accounts/{id}/deposit withdraw reset`, `POST /api/paper/orders/preview`, `POST /api/paper/orders`, `GET /api/paper/orders`, `POST /api/paper/orders/{id}/cancel`, `GET /api/paper/positions`, `GET /api/paper/trades`, `GET /api/paper/cash-ledger`, `GET/POST /api/paper/journal`, `GET /api/paper/performance`, `GET /api/paper/tax-summary` |
| Ledger | `GET /api/ledger/predictions`, `GET /api/ledger/predictions/{id}`, `GET /api/ledger/outcomes`, `GET /api/scoreboards?scope=&market=&horizon=&label=`, `GET /api/scoreboards/models`, `POST /api/scoreboards/refresh` |
| Models | `GET /api/models` (registry + installed), `POST /api/models/kronos/{name}/download` (202), `DELETE /api/models/kronos/{name}`, `GET /api/models/runtime` (hardware), `GET /api/training/candidates`, `POST /api/training/runs` (202), `GET /api/training/runs/{id}`, `POST /api/models/{id}/promote`, `POST /api/models/{id}/rollback`, `POST /api/models/{id}/retire` |
| Data | `GET /api/data/health`, `GET /api/data/sources`, `POST /api/data/refresh` (202), `GET /api/data/quality/{instrument_id}`, `GET /api/data/calendar`, `POST /api/data/calendar/import` |
| Backups | `POST /api/backups/export` (202), `GET /api/backups`, `POST /api/backups/import/validate` (preview), `POST /api/backups/import/apply`, `GET /api/backups/{id}/download`, `DELETE /api/backups/{id}` |
| Jobs/events | `GET /api/jobs`, `GET /api/jobs/{id}`, `POST /api/jobs/{id}/cancel`, `GET /api/events` (SSE), `GET /api/alerts`, `POST /api/alerts/{id}/dismiss` |
| Files | `GET /api/files/exports/{name}`, `POST /api/files/open-data-folder` (local only) |
| Assistant | `GET/POST /api/assistant/conversations`, `GET /api/assistant/conversations/{id}`, `POST /api/assistant/conversations/{id}/messages`, `POST /api/assistant/messages/{id}/feedback`, `DELETE /api/assistant/conversations/{id}` (clear history; read-only over data) |
| Privacy | `POST /api/privacy/erase-all` (typed confirmation; destructive), `GET /api/privacy/data-summary` |

OpenAPI docs are generated but served only on localhost; no external CDN references.

---

## 22. Frontend architecture

### 22.1 Stack and module boundaries
- Static files served by FastAPI. No build step, no npm runtime. ES modules with `type="module"`. All third-party assets (chart library, fonts) are bundled locally; no CDN.
- **Shell (`main.js`):** boots config (token, app info), router, store, SSE, mounts pages into `#view`, global banner area (offline, stale, demo, disclaimer).
- **Router (`router.js`):** hash routes (`#/dashboard`, `#/instrument/ins_x`, `#/backtests/bt_x`), route guards (onboarding redirect), scroll/focus restoration, accessible route announcements.
- **Store (`store.js`):** tiny observable store with selectors; server data is the source of truth; no business rules duplicated in JS. Derived display values (e.g., "Medium (62/100)") come with API or a small pure formatter.
- **API client (`api.js`):** fetch wrapper with token header, timeout, error envelope handling, idempotency keys for POST actions, retry only for safe GETs. **`sse.js`:** event stream with reconnect/backoff and polling fallback.
- **Components:** small custom elements or render functions in `web/js/components/`: `recommendation-card`, `risk-box`, `confidence-meter`, `evidence-list`, `glossary-tip`, `freshness-badge`, `label-chip` (text + icon + colour), `job-progress`, `data-table`, `confirm-dialog`, `error-panel`, `chart-panel`.
- **Pages:** one module per screen in requirements 14.2. Each page declares its data needs, loading/empty/error states, and a visible data timestamp.
- **Chart adapter (`charts/chart_adapter.js`):** API `create(el, opts)`, `setSeries(candles, overlays, markers)`, `update(bar)`, `destroy()`. `lightweight_adapter.js` wraps the bundled library. Replay and backtest charts can switch to a simpler canvas renderer without touching pages.
- **Formatting (`format.js`):** INR with Indian grouping and lakh/crore plain equivalents, USDT decimals by price, percentages, signed changes with arrows. All money strings are rendered from API decimal strings without re-floating.
- **Accessibility (`a11y.js`):** focus trap for dialogs, live-region announcements for job completion and label changes, chart summary tables generated from the same data, keyboard handlers. WCAG AA contrast checked in tokens.

### 22.2 State and data flow
UI action → API call → job (if long) → SSE progress → page refreshes its data on `job.finished` or on navigation. Recommendations, ledger, paper, and backups are never computed in JS; the UI renders server contracts. This keeps behavior testable server-side and enables a future replacement UI/desktop shell without logic loss.

### 22.3 Beginner-first UI behaviour encoded in the architecture
- Two rendering modes driven by one setting: `beginner` hides advanced panels (raw sub-scores, metadata, logs) in collapsed "Show the work" sections. Risk numbers and reasons are never hidden.
- Glossary terms use a registry (`glossary.js` loaded from `/api/glossary`); every technical term in a template is wrapped with `glossary-tip` by the template, and a test scans rendered strings for known jargon that lacks a tooltip.
- Every label chip includes text; colour is decorative only. Reduced-motion support; no celebratory win animations; losses shown plainly.
- Demo mode: pages read the same APIs backed by bundled sample data flagged `demo=true`; a global banner is always visible.
- Error and empty states are components, not ad-hoc text: `{title, what_happened, what_to_do, action}`.
- Localization-ready: UI strings live in `web/js/i18n/en.js` as a flat dictionary; v1 ships English only, and adding a language later is a dictionary file (no hard-coded strings in components).

---

## 23. Backup and portability implementation

### 23.1 Export (`services/backup_service.py`)
1. Takes a consistent snapshot with the SQLite online backup API into a temp file (WAL-safe even while jobs run).
2. Collects non-secret settings, watchlists, calendar version, model registry metadata, and optionally model files (off by default) and model metadata always.
3. Writes `manifest.json`: `format_version`, `app_version`, `schema_version`, `created_at`, `sections`, per-table row counts, date ranges, `sha256` of each member, `keys_excluded: true`, `licenses_and_notes`.
4. Streams members into a zip (`finance_backup_YYYYMMDD_HHMMSS.zip`) with deflate; optional passphrase encryption using a standard encrypted archive format (P1) with a clear "lost passphrase = unrecoverable" warning.
5. Snapshots are never edited after creation. The archive is written to a temp file and atomically renamed on success; interrupted exports leave no partial archive.

### 23.2 Import
1. **Validate stage:** open archive in a temp folder with path-traversal protection (reject absolute paths, `..`, symlinks, excessive sizes/compression ratio). Verify manifest, checksums of every member, `format_version`, and schema compatibility. Return a preview (counts, date ranges, app version, sections, conflicts for merge).
2. **Apply stage (Replace):** create an automatic safety backup of the current data folder → close open connections / pause jobs → replace DB with imported snapshot in a staging directory and run migrations if older schema → verify integrity and key table counts → swap atomically (rename) → restart services/worker connections → write audit row. On any failure, roll back to the safety backup and report.
3. **Merge (P1):** attach imported DB, union tables by primary key; append-only tables insert only non-existing ids; conflicts are listed and skipped (never overwritten); recommendations/settings conflicts resolved by newest created_at with a report; post-merge integrity checks. Requires confirmation and produces a merge report.
4. Cross-OS: no absolute paths stored; line endings normalized; timestamps UTC; model files stored with relative paths and checksums.

### 23.3 Scheduled backups
A daily job after the scan writes to the user's chosen folder (default `data/backups`), keeps the last 7, never deletes manually named archives, and records results in `backup_runs`. A prominent reminder appears if the last successful backup is older than 7 days.

---

## 24. Security and privacy

- **Local only:** server binds 127.0.0.1; per-launch token; Host/Origin checks; no CORS; CSP header allows only self; no external assets; X-Frame-Options DENY. Local API is not reachable from other machines by default.
- **Secrets:** `SecretsPort` with backends in order: OS keyring (`keyring`), encrypted vault (AES-GCM with key derived via scrypt/Argon2 from a user passphrase), or explicit opt-in plaintext with warning. Keys are never sent to the frontend (only masked last-4 display), never logged, never included in exports, diagnostics, or stack traces. Log filters redact known header names and key patterns. A test scans logs, exports, error payloads, and backup members for key values.
- **Network allow-list:** enforced in the HTTP client wrapper; only hosts in `config/source_allowlist.json`; TLS verification on; no proxies by default; optional user proxy setting documented.
- **Input safety:** Pydantic validation on all requests; parameterized SQL only; HTML escaping in all rendered strings (no `innerHTML` with untrusted data; templates use DOM text nodes or an escape helper); CSV export escapes formula-leading characters (`= + - @`); archive import path checks.
- **Files:** data folder permissions documented; logs rotate and are local; temp files cleaned; import staging directory deleted after apply/fail.
- **Privacy:** zero telemetry; explicit opt-in local diagnostic export (user views and copies it). No user accounts, no passwords, no email.
- **Dependency safety:** pinned versions with hashes in requirements lock files; optional heavy dependencies separated; `pip-audit` (dev tool) run at release.

---

## 25. Configuration and settings

### 25.1 Configuration layers (lowest to highest precedence)
1. `config/default_settings.json` (shipped defaults, formula thresholds, weights, limits, freshness rules, horizons, deadbands).
2. User settings in `settings` table (edited via UI).
3. Environment overrides for development only (for example data dir); never required for users.

Secrets live only in `SecretsPort`. `config/cost_presets.json`, `config/model_manifest.json`, `config/source_allowlist.json`, and `config/holiday_calendar/*.json` are versioned files with checksums shown in Data Health.

### 25.2 Settings model
- Typed schema with validation ranges (for example risk_per_trade 0.1–2.0 for beginners; weights sum normalized; horizons fixed enums). `GET /api/settings/schema` feeds the UI so forms and validation are generated from the schema, not duplicated.
- Versioned settings snapshot: each recommendation stores the snapshot hash; `settings_history` keeps every change (who=user, when, old, new, reason).
- Weight/threshold changes require Advanced mode and a plain-language confirmation that explains the impact and that past records keep their old settings.
- Reset-to-defaults is explicit, confirmed, logged, and does not rewrite history.

---

## 26. Extensibility guide (replace a part without rebuilding the App)

| To replace… | Do this | Do not touch |
|---|---|---|
| A data source (for example Yahoo → another free source) | Implement `MarketDataPort` (and `capabilities`) in `adapters/data/new_source.py`; add an entry to the source registry and allow-list; run the shared adapter contract tests; map instrument ids in `instrument_sources`; enable it in settings. | Engines, services, API, UI. |
| Fundamentals source | Implement `FundamentalsPort` + parser; map filing refs to snapshots; contract tests with filing fixtures. | Fundamental engine, recommendation rules. |
| News or sentiment source | Implement `NewsPort`; keep the existing scoring pipeline; contract tests for dedupe/matching inputs. | Sentiment engine core rules (unless lexicon scoring itself changes). |
| An analysis engine | Create a package implementing `Engine` with `requirements()` and pure `compute()`; register name/version/formula_version; add a weight in default settings; add explanation evidence codes and glossary terms. | Fusion, decision table (weights are config), pipeline code (discovered via registry). |
| Kronos or another forecasting model | Implement `ModelRuntimePort` or add a model manifest entry; define post-processing to `ForecastResult`; register model id, calibration row, scoreboard mapping. | ML engine bridge, ledger, scoreboards (generic by model id). |
| Classical model family | Add runtime support + feature set version; register as a model kind; reuse training/promotion workflow. | Scan pipeline, registry schema. |
| Fusion weights or thresholds | Edit settings (Advanced) or formula constants with a version bump; add tests for new boundaries. | Storage, engine code. |
| Risk rules | Change pure functions in `core/risk/` with formula version bump + tests; presets in config. | Recommendation table except the gates it reads. |
| Cost model | Edit/add preset in `config/cost_presets.json` and pure cost function; one place shared by backtest, paper, risk estimates. | Backtest kernel, paper service. |
| Chart library | Add a JS adapter implementing `ChartAdapter`; switch setting. | Pages and API. |
| Frontend entirely | Build another client against the same REST/SSE API. | Backend. |
| Storage engine | Implement repository ports + `UnitOfWork` for a new database; pass storage contract tests; note SQLite-specific behavior from 8.7. | `core/`, engines, decision, risk, simulations. |
| Scheduler/job runner | Replace `app/jobs/` behind the job service API used by routes. | Services/domain. |
| Real broker (future) | Implement `BrokerPort` separately from paper; keep disabled by config and compliance gates; add explicit opt-in and audit. | Paper trading internals, which stay independent. |

### 26.1 Plugin checklist (for any new component)
1. Manifest with name, kind, version, capabilities, license, terms note.
2. Port implementation with typed errors; no direct imports from other adapters.
3. Shared contract test suite passes (same suite runs for all implementations of a port).
4. Fixtures checked in for offline tests.
5. Glossary and help text for any new user-visible concept.
6. Traceability: requirement/AC ids and test ids recorded.
7. No new outbound host without allow-list entry and review.

---

## 27. Testing architecture

### 27.1 Pyramid and locations
| Level | Tooling | Location | Network |
|---|---|---|---|
| Unit (pure core: indicators, formulas, decision table, risk, costs, outcome rules, metrics, split, promotion, features) | pytest, Hypothesis (required in the `dev` group for property tests) | `tests/core/` | none |
| Contract (each port implementation: adapters, storage, runtimes, secrets) | pytest shared suites | `tests/contract/` | mocked HTTP only |
| Integration (services with temp SQLite, fake clock, fixture adapters, job runner) | pytest | `tests/services/` | none |
| API (routers via test client, envelope, token, auth checks) | pytest + httpx | `tests/api/` | none |
| UI E2E (critical flows) | Playwright + axe-core (dev-only; required in CI per `TESTING_AND_VALIDATION_SPECIFICATION.md`), against fixture-backed server | `tests/e2e/` | none |
| Live smoke (one real call per source; real Kronos-mini short run) | pytest tag `live`, excluded by default | `tests/live/` | yes, opt-in |
| Performance/soak | scripts with recorded results | `tests/perf/` | none |

### 27.2 Fixtures and determinism
- Fixtures live in `tests/fixtures/`: synthetic OHLCV (300+ bars with hand-checked indicator values), edge-case series (flat, gaps, splits, circuit/no-trade, duplicate timestamps, NaNs, negative prices), 5 sample filings, RSS samples with duplicates/false positives, CoinDCX and bhavcopy payloads, Kronos stub paths.
- `FixedClock` and seeded RNG for all tests; stochastic components accept a seed. Golden files store expected outputs for indicators, decision table rows, cost calculations, and a small backtest.
- Test database is created per test in a temp folder with migrations; no shared state; tests may run in parallel by process.
- Deterministic job runner mode for tests (synchronous execution).

### 27.3 Key automated guards (tie to requirements section 17)
- Import-linter: core never imports adapters/services/api; adapters never import each other.
- DataView leakage: property test compares truncated vs full decisions at bar t; replay payload has no timestamps > revealed time.
- Append-only: attempts to update/delete ledger tables raise.
- Leakage in training: feature `known_at <= t` assertion; chronological split validator; shuffled-label sanity test.
- Network allow-list: socket/host interceptor asserts no unlisted host during the full suite.
- Secrets: scan logs/exports/backups/diagnostics for planted secret values.
- Backup round-trip, corrupted archive, cross-schema import, safety backup.
- API auth: requests without token or with foreign Origin are rejected.
- Accessibility smoke: label chips contain text; charts expose summary data; contrast token check.
- Performance budgets as failing thresholds when configured on the reference machine.

### 27.4 Local quality commands
`scripts/dev_check` runs lint, import rules, unit + contract + integration + API tests with coverage thresholds, and prints a summary. CI (optional local GitHub Actions) runs the same without live tests. Release checklist follows requirements 17.4.

---

## 28. Performance, resources, and packaging

### 28.1 How the performance targets are met
- **Caching layers:** HTTP cache (TTL/ETag) → SQLite data → `engine_results` cache by inputs hash → in-memory indicator LRU → forecast cache. Re-scans of unchanged data are close to free.
- **Vectorization:** indicators and features use NumPy/pandas over whole arrays, not per-bar Python loops. Backtest decision calls are the main cost; cached engine results and chunk-level parallelism absorb it.
- **Process pools:** CPU jobs in spawned workers (default = min(4, cores−1)), each with its own SQLite connection and NumPy thread limits (`OMP_NUM_THREADS` etc. set per worker to avoid oversubscription).
- **Kronos:** single dedicated worker, model loaded once; `Kronos-mini` default; `sample_count` default 5; pre-run time estimate per machine from a calibration forecast; batching where `predict_batch` applies (same lookback/pred_len groups); CPU threads capped; GPU opt-in.
- **UI:** no build assets, small JS modules, server-side pagination, incremental rendering for large tables, charts downsampled for long ranges on the server if > 5,000 bars.
- **Database:** covering indexes on hot paths, WAL reads during writes, batch inserts (executemany) in transactions, `ANALYZE` after large ingests, bounded cache size.
- **Budgets:** every job has a row/bar/time cap; memory guard reduces batch size and logs; peak memory reported in Data Health.

### 28.2 Packaging and run
- `install.bat` / `install.sh`: check Python version, create `.venv`, install locked `core` requirements, create data folders, optionally install `kronos` group on request, print clear next step.
- `run.bat` / `run.sh`: activate venv, start `python -m app` which finds a free port on 127.0.0.1 (default 8810), takes the data-folder lock, opens the browser, logs to `logs/`.
- First run does not auto-download large data or models without user action. Starter data download is an explicit onboarding job with progress.
- Uninstall = delete the app folder (and the data folder if the user chooses). The README and About page show exact paths.
- Version info surfaced in the API and About: app version, schema version, formula version, model versions, license notices (market-lab MIT, Kronos MIT + citation, libraries).

---

## 29. Architecture Decision Records (summary)

| ID | Decision | Reason | Consequence |
|---|---|---|---|
| ADR-01 | Python monolith with local web UI; no cloud, no microservices | Single user, free, easy install | One process to ship; clear module boundaries keep it replaceable |
| ADR-02 | FastAPI + static ES-module frontend, no Node build | No user toolchain; free | UI is plain JS; framework can be added later against the same API |
| ADR-03 | SQLite WAL, single file, explicit SQL migrations | Zero-server portability, backups easy | Single writer; storage adapter port hides it for future swap |
| ADR-04 | Ports and adapters with a dependency rule enforced by tests | Replaceable sources, engines, models | More interfaces; some boilerplate |
| ADR-05 | `DataView(as_of)` as the only engine read path | Look-ahead impossible by construction | Engines must be pure; cache keys include data slice hashes |
| ADR-06 | Append-only ledger and fills with DB triggers | Auditability, predictions cannot be edited | Corrections are superseding rows; positions derived and rebuildable |
| ADR-07 | Same simulation kernel for backtest and paper trading | Honest backtests; one place for costs/fills | Kernel must stay pure and well tested |
| ADR-08 | Heavy ML as optional dependency; Kronos in its own worker | App works without torch; isolate crashes/memory | Two requirements groups; worker protocol to maintain |
| ADR-09 | Formula/settings snapshot stored with every recommendation | Reproducibility; old records never change meaning | Storage overhead for snapshots (small JSON) |
| ADR-10 | Deterministic seeds and fixed clock port | Testability and exact reruns | Stochastic outputs differ when seed differs (recorded) |
| ADR-11 | Honest uncertainty: calibration from own ledger, skill gates vs baselines | Kronos and ML can be weak; user must see truth | Defaults conservative (50, width factor 2.0) until enough outcomes |
| ADR-12 | Free data first; paid Groww adapter not integrated in v1 (Groww terms bar entering platform content into a database; deferred P2 research only) | Vision constraint; Groww data is paid and its terms conflict with local storage | Free sources may be delayed/flaky; adapters and stale flags handle it. No paid dependency exists in v1. |

---

## 30. Technical risks, debt, and future work

| Item | Type | Plan |
|---|---|---|
| Free sources change/block | Risk | Adapter isolation, contract tests, health page, optional Groww adapter, cached offline analysis |
| SQLite write contention during scans + UI trades | Risk | Short transactions, chunked writes with checkpoints, retry on busy, WAL; measure in soak tests |
| Kronos CPU time on large scans | Risk | Mini default, per-machine time estimate, opt-in heavy scans, batch grouping, forecast cache |
| Kronos upstream issues (timestamp handling, interval width, mean-reversion pull) | Risk | App-built future timestamps + tests, calibrated intervals, own scoreboard, skill gate, documented limits |
| Parsing XBRL from many companies | Risk/debt | Start with a curated set of metrics with explicit mapping and coverage reporting; never guess missing values |
| Intraday history depth from free sources | Limitation | Daily is primary; intraday features are optional and labelled limited |
| JS tests without a build tool | Debt | Keep rendering logic thin; server contracts carry logic; optional Playwright for E2E |
| Custom migration runner | Debt | Small surface, strong migration tests, automatic pre-migration backup |
| Full-universe scan time | Debt | Default beginner universe; full scan opt-in background job with progress |
| Multi-currency FX conversion in paper | Future | Off by default; simple explicit rate entry if enabled later |
| Real broker integration | Future | Separate `BrokerPort`, disabled by config, requires SEBI/exchange-aware onboarding and explicit user action |
| Plugin sandboxing | Future | v1 registry is trusted local code only; no third-party plugin loading |
| Additional languages | Future | i18n dictionary structure already in place |
| More data sources (BSE-only, on-chain) | Future | New adapters under the same ports |

---

## 31. Traceability to requirements

| Requirements area (`MASTER_REQUIREMENTS.md`) | Architecture sections |
|---|---|
| 4 Markets and universes | 4 (instruments), 7.3 (calendar), 8.2 (instruments tables), 6.3 (universe ingest) |
| 5 Data sources, adapters, quality | 4.3 (registry), 6 (adapters, jobs, allow-list), 7 (validation, staleness, quality), 8 (quality/health tables) |
| 6 Recommendation system | 5 (domain objects), 9 (pipeline), 13 (gates, confidence, fusion, decision table, lifecycle, explanation) |
| 7.1 Technical engine | 10.1 |
| 7.2 Fundamental engine | 10.2 (engine), 6.2/adapter (parsing) |
| 7.3 Sentiment engine | 10.3 |
| 7.4 ML, baselines, Kronos | 10.5, 11 (Kronos), 12 (classical, registry), 18 (scoring) |
| 7.5 Fusion and explanations | 9.3, 13.1 (fusion, explanation) |
| 8 Risk management | 14 (stops, targets, sizing, limits, costs) |
| 9.1 Backtesting | 15 |
| 9.2 Replay | 16 |
| 10 Prediction ledger and evaluation | 8.3 (append-only), 13.3 (persist), 18 (evaluation, scoreboards) |
| 11 Retraining and validation | 12.3–12.4, 19 |
| 12 Paper trading | 17, 15.2 (shared execution) |
| 13 Storage, privacy, backups | 8 (database), 23 (backup), 24 (security) |
| 14 UX and screens | 21 (API), 22 (frontend) |
| 15 Non-functional | 1–3 (process model), 20 (jobs), 28 (performance, packaging) |
| 16 Compliance | 2 (no order placement), 22.3 (disclaimers/labels), 26 (future broker gated) |
| 17 Testing requirements | 27 |
| 18–20 Risks, phases, scenarios | 29 (ADRs), 30 (risks), 19 (phases via priorities) |

**End of TECHNICAL_ARCHITECTURE.md**

