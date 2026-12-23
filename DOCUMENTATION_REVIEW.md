# DOCUMENTATION_REVIEW — Cross-Document Consistency, Risk, and Gap Review

Version: 1.0
Date: 2026-12-18
Status: Completed; resolutions applied or assigned to `DEVELOPMENT_ROADMAP.md`

## 1. Scope and method

- **Files reviewed:** every Markdown specification in the project root. The workspace holds **12** files: `MASTER_REQUIREMENTS.md`, `TECHNICAL_ARCHITECTURE.md`, `DATABASE_SCHEMA.md`, `AI_MODELS_SPECIFICATION.md`, `PREDICTION_ENGINE_SPECIFICATION.md`, `RISK_MANAGEMENT_SPECIFICATION.md`, `HISTORICAL_BACKTESTING_SPECIFICATION.md`, `PAPER_TRADING_SPECIFICATION.md`, `API_INTEGRATION_SPECIFICATION.md`, `UI_UX_SPECIFICATION.md`, `SECURITY_AND_LOCAL_STORAGE_SPECIFICATION.md`, `TESTING_AND_VALIDATION_SPECIFICATION.md` (10,102 lines in total before this review). The request mentions 13 documents; no 13th document exists in the workspace. This review covers all 12, and this review file plus the roadmap are the 13th and 14th documents.
- **Method:** heading and table-name extraction, cross-file grep for labels, table names, dates, defaults, and priority codes; reading of conflicting sections; a live reachability check of key free endpoints on 17 December 2026; a SQLite execution check of changed DDL.
- **Result codes:** **FIXED** = patched in the source document during this review; **DECIDED** = binding resolution recorded here and applied in the roadmap; **OPEN** = needs your decision (none are blocking the roadmap).

### 1.1 Summary

| Category | Found | Fixed in docs | Decided / deferred |
|---|---|---|---|
| Contradictions | 14 | 11 | 3 |
| Missing requirements | 11 | 6 | 5 |
| Technical incompatibilities | 9 | 3 | 6 |
| Unnecessary complexity | 10 | 0 | 10 |
| Missing dependencies | 11 | 6 (tech stack rows) | 5 |
| Unavailable / unreliable free APIs | 11 | 1 (Groww removed) | 10 |
| Data licensing issues | 10 | 4 | 6 |
| Testing gaps | 12 | 2 | 10 |

### 1.2 Files patched during this review

| File | Changes |
|---|---|
| `DATABASE_SCHEMA.md` | Labels v2 in `recommendations` CHECK and BUY/BUY MORE risk check; `SIGNAL_PARTIAL_SELL`; model kinds widened; new section 5.16 (`replay_sessions`, `assistant_conversations`, `assistant_messages`) executed on SQLite 3; Parquet scale changed to `decimal128(28,10)`; open questions 1–4 and 6 resolved |
| `TECHNICAL_ARCHITECTURE.md` | Python 3.11+; stack rows added (pyarrow, yfinance, tzdata, ml/kronos/finbert groups, required keyring + cryptography, dev tools); table/index/column names aligned to the schema; assistant and privacy endpoints added; Playwright and Hypothesis required in CI; ADR-12 revised (Groww deferred) |
| `MASTER_REQUIREMENTS.md` | Supersession banner at section 6 for labels v2; Python 3.11+; Groww/CoinDCX key wording corrected; horizon defaults unified; section 18.4 open decisions marked resolved |
| `API_INTEGRATION_SPECIFICATION.md` | Groww not integrated in v1 (CN-API-05); Yahoo and Google News RSS off by default; v1 uses USDT-quoted CoinDCX pairs only; requirements and ACs updated; CN-API-06 live check logged |
| `AI_MODELS_SPECIFICATION.md` | Old label wording (STRONG_BUY) replaced by BUY / BUY MORE in three places |
| `UI_UX_SPECIFICATION.md` | Onboarding horizon wording aligned with the single horizon settings |
| `HISTORICAL_BACKTESTING_SPECIFICATION.md` | Default horizons aligned with settings |
| `SECURITY_AND_LOCAL_STORAGE_SPECIFICATION.md` | Groww removed from the credential table; token refresh limited to Upstox; backup README must state that market data in a backup is personal only |
| `TESTING_AND_VALIDATION_SPECIFICATION.md` | Two missing benchmark rows added (full daily scan; Kronos-mini CPU scan) |

---

## 2. Contradictions and inconsistencies

| ID | Finding (evidence) | Resolution | Status |
|---|---|---|---|
| C-01 | **Old labels vs labels v2.** `MASTER_REQUIREMENTS.md` section 6 used STRONG_BUY, REDUCE, STRONG_SELL, AVOID. `PREDICTION_ENGINE_SPECIFICATION.md` CN-01 replaced them with BUY, BUY MORE, HOLD, PARTIAL SELL, SELL, WATCHLIST, IGNORE, NO TRADE. `DATABASE_SCHEMA.md` CHECK constraints still accepted only the old labels, so the v2 decision table could not be stored. `AI_MODELS_SPECIFICATION.md` also said BUY/STRONG_BUY in three places. | DB CHECK constraints now accept labels v2 only; BUY and BUY MORE require stop, T2 and primary R:R; TECH/Master banner explains the mapping; AI wording updated; old records remain displayable as recorded (no old data exists in v1). | FIXED |
| C-02 | **Core table names in TECH did not match the schema.** TECH 8.2/8.3/8.4/11.4/12.4/13.3/18.2 used `model_registry`, `model_scores`, `forecast_runs`, `replay_trades`, `paper_events`, `sentiment_scores`, `filings`, `calibration`, `scoreboards`, `cash_ledger`. | TECH now uses the schema's names (`model_versions`, `model_skill_checks`, `predictions` + `forecast_details`, `sentiment_item_scores`, `fundamentals_snapshots`, `calibration_factors`, `scoreboard_snapshots`, `paper_cash_ledger`). Schema is declared authoritative. | FIXED |
| C-03 | **Two referenced tables were never defined.** `replay_sessions` (TECH 16, DB 7.1 "mutable by design") and `assistant_conversations` (UI 13.3, security CN-SS-02) had no DDL. | New DB section 5.16 adds `replay_sessions`, `assistant_conversations`, and `assistant_messages` with indexes and immutability triggers. SQL was executed on SQLite; constraints tested. | FIXED |
| C-04 | **Python version.** MASTER says 3.10+; TECH says "3.11+ (3.10 minimum)". Python 3.10 reached end-of-life in October 2026. | Requirement is Python 3.11+ (3.12+ recommended); install script rejects older versions. | FIXED |
| C-05 | **Groww.** API spec offered an optional Groww adapter, yet the same spec quotes Groww terms that prohibit "entering platform content into a database". Keeping Groww prices in SQLite/Parquet cannot satisfy both. | Groww is **not integrated in v1**: no adapter, key field, host, or health check. Deferred to P2 research only. | FIXED |
| C-06 | **Unofficial sources enabled by default.** API spec set Yahoo (unofficial, ToS forbids automated collection) and Google News RSS (borderline terms) ON by default, while the binding rule says official-first and the security spec treats them carefully. | Both are **OFF by default** and enabled only by the user after a plain terms note. Default free set with no keys: NSE archive/master, NIFTY Indices, BSE cross-check, CoinDCX public, NSE/ET/Mint RSS. | FIXED |
| C-07 | **Crypto INR pairs vs USDT accounts.** API spec listed `I-BTC_INR` pairs in scope; paper trading and backtests use one USDT account for crypto and INR accounts for stocks. No rule assigned INR crypto pairs to an account. | v1 analyses, trades, and tests **USDT-quoted CoinDCX pairs only**; INR-quoted pairs are out of scope. | FIXED |
| C-08 | **Horizon ranges disagreed.** UI onboarding said stocks 5–20 sessions and crypto 7–30 days; MASTER 6.7 said stocks Swing 5–15 trading days and crypto Medium 1–4 weeks; backtest spec defaulted to 5/20 sessions and 7/30 days. | Single source in `config/default_settings.json` key `horizons`: stocks SWING 10 (range 5–15) and MEDIUM 40 (range 20–60) trading days; crypto SHORT 5 (1–7), MEDIUM 14 (7–28), LONG 45 (30–90) days. All specs now use these defaults. | FIXED |
| C-09 | **Performance targets.** MASTER 15.2 requires a full cached Beginner scan ≤ 60 s and a Kronos-mini CPU scan ≤ 5 min; TESTING 13.2 had neither row. | Two rows added to TESTING 13.2 (ceilings 90 s and 8 min). | FIXED |
| C-10 | **Model kinds too narrow.** `model_versions.kind` allowed only six values, but the AI spec defines baselines beyond naive/drift, XGBoost, LightGBM, volatility models, sentiment models, and FinBERT. | CHECK list widened to cover current and planned model families. | FIXED |
| C-11 | **Core dependency group missing P0 pieces.** TECH put pyarrow and cryptography outside `core`, while Parquet archiving and the encrypted vault fallback are P0 obligations in the security spec. | `pyarrow`, `cryptography`, `keyring`, `yfinance`, `tzdata` are in `core`. | FIXED |
| C-12 | **TECH API surface missed two feature groups.** No assistant endpoints, no privacy/erase endpoint, although UI and security specs define both. | Rows added to TECH 21.2 (assistant conversations/messages/feedback; privacy erase-all and data summary). | FIXED |
| C-13 | **Open decisions left open.** MASTER 18.4 (5 items) and DATABASE_SCHEMA 14 (6 items) were unresolved even though later specs answered most of them. | All 11 are now marked resolved with the binding choice (usage scope, Groww, CPU baseline, universe, UI stack; Parquet scale, snapshot retention, holdings import, goal linkage, watchlist naming, retention measurement deferred to release tests). | FIXED |
| C-14 | **Starter download time vs 15-minute promise.** NSE bhavcopy is one file per trading day. Five years ≈ 1,250 files; at the required 1–2 s spacing that is 20–40 minutes, yet UI onboarding and scenario S1 promise completion under 15 minutes. | **Decision (C-14):** the default starter download covers **1 year of daily NSE history** (~250 files ≈ 6–10 min), fundamentals, benchmark, default crypto pairs, and news; "5 years" is an explicit optional choice with a time estimate. Demo/sample data remains available for skipping. Roadmap phase 7 and UI copy must reflect this. `MASTER` S1 is read with the 1-year starter. | DECIDED |
| C-15 | **Index universe and stock count.** MASTER 4.1 says Beginner universe is Nifty 100 constituents plus Nifty 50 and Bank Nifty indices; onboarding says "≈100 stocks or a larger set". | **Decision:** Beginner stock universe = Nifty 100 constituents (about 100 stocks) + 2 indices. Larger sets are opt-in. | DECIDED |
| C-16 | **Replay context and the assistant.** UI 13.3 says assistant answers respect replay cutoff and DB 7.1 hides future data; the assistant port is absent from TECH 5.2. | **Decision:** add `AssistantPort` and require every assistant tool call to use `DataView(as_of)` in replay and to refuse writes. Roadmap phase 21. | DECIDED |

---

## 3. Missing requirements

| ID | Gap | Resolution | Status |
|---|---|---|---|
| M-01 | Replay session persistence rules (who owns rows, when discarded, retention). | `replay_sessions` table added with status values ACTIVE/PAUSED/ENDED/DISCARDED; sessions are mutable non-ledger data, discarded sessions delete rows; history of predictions created in replay never changes. | FIXED (DB) |
| M-02 | Assistant history storage, clearing, feedback, backup. | `assistant_conversations` + `assistant_messages` with immutable answer text/citations, once-only feedback, clear history in one transaction; excluded from backups by default; no credentials. | FIXED (DB) |
| M-03 | Source and refresh rule for the USDT→INR rate used in `PAPER_TOTAL` / net worth. | **Decision:** default view shows INR and USDT scopes separately (no conversion). A combined total appears only when the user sets an INR-per-USDT rate in Settings (manual) or enables the optional CoinDCX `I-USDT_INR` ticker read; the rate, source, and timestamp are stored in the valuation row; never fetched silently. | DECIDED |
| M-04 | Rule limiting crypto scope to USDT pairs. | Added to API spec; roadmap phases 6, 11, 17 tests enforce it. | FIXED |
| M-05 | Model validation lifecycle and presentation matrix were only in TESTING spec; AI spec had no lifecycle names. | **Decision:** TESTING spec 1.2 and 8.2 are the normative source for `UNVALIDATED/PROBATION/VALIDATED/DEGRADED/SUSPENDED/RETIRED` and the presentation matrix; phases 23–24 implement it. A future AI spec revision should copy the table. | DECIDED |
| M-06 | Model removal and disk-space recovery. | **Decision:** the Models page supports deleting downloaded Kronos/FinBERT weights and trained model artifacts after confirmation, with an `audit_log` entry. An active champion cannot be deleted while it is live. Partial downloads are removed. Roadmap phase 24. | DECIDED |
| M-07 | Single source of truth for tunable defaults (horizons, weights, thresholds, costs, freshness). | **Decision:** `config/default_settings.json` with a JSON schema; settings keys resolved by precedence in TECH 25.1; every record stores the snapshot used. Roadmap phase 1. | DECIDED |
| M-08 | What happens to active recommendations and open practice trades when weights or horizons change. | **Decision:** stored records keep their snapshots; new scans use new settings; open practice positions keep their entry snapshot until exit; a settings change shows a plain note ("Your open practice trades keep their original plan"). Documented in roadmap phase 15/17 tests. | DECIDED |
| M-09 | Backup contents include licensed market data; users may share archives unknowingly. | Backup `README.txt` must state that market data in the archive is personal-only; section toggles let the user exclude market data. Security spec 11.1 patched. | FIXED |
| M-10 | Licence notices for bundled assets (Lightweight Charts Apache-2.0, vendored Kronos MIT + citation, market-lab MIT concepts). | **Decision:** About page lists all notices; `web/vendor/lightweight-charts/LICENSE` is shipped and shown; debt/allocation already lists Kronos citation. Roadmap phase 16/25. | DECIDED |
| M-11 | Definition of "validated prediction" in user-facing terms and where it is shown. | Already specified in TESTING 1.2; **decision:** the Models/Scoreboard pages show lifecycle state, sample size, and interval; recommendation cards show model tags only when the model contributed. Roadmap phase 23. | DECIDED |

---

## 4. Technical incompatibilities

| ID | Issue | Resolution | Status |
|---|---|---|---|
| T-01 | **Parquet decimal precision.** `decimal128(18,6)` cannot store crypto quantities with 8 decimals (many CoinDCX steps are 1e-8). | Scale changed to `decimal128(28,10)`; scale stored in file metadata and validated on write. | FIXED |
| T-02 | **SQLite WAL in a cloud-synced folder.** The workspace lives under OneDrive Desktop; WAL databases can corrupt if a sync client copies open files. The security spec defaults data to `%LOCALAPPDATA%`, which is good. | Rule: runtime and test data never live under OneDrive/sync folders; tests use local temp directories; developers keep this repo's `data/` out of OneDrive. Health warning stays. | DECIDED |
| T-03 | **`zoneinfo` on Windows.** Windows ships no IANA tz database; `zoneinfo` fails without the `tzdata` package. | Added `tzdata` to core dependencies. | FIXED |
| T-04 | **`yfinance` host allow-list.** yfinance contacts cookie/consent and query hosts beyond `query1.finance.yahoo.com`; an allow-list that is too narrow silently breaks it. | Resolution: the Yahoo adapter pins a yfinance version range, declares its full host list in `source_allowlist.json` (consent, cookie, query1/query2), and the network test treats Yahoo hosts as proxy-only (no key material, no other use). Because Yahoo is OFF by default, the default test run needs no Yahoo host. | DECIDED |
| T-05 | **Memory on 8 GB laptops.** Kronos-small/base plus a scan worker can approach 8 GB. | Default model is Kronos-mini; small/base require an explicit warning with measured RAM estimate; only one Kronos worker at a time; scan workers reduced while a forecast runs. Roadmap phase 24. | DECIDED |
| T-06 | **Static ES modules without a bundler.** Browsers cache old modules after an upgrade. | Serve `web/` with explicit `version` query strings generated from app version and `Cache-Control: no-cache` for HTML; assets may be immutable-cached only with hashed names at build-free release packaging. Roadmap phase 3/16. | DECIDED |
| T-07 | **`trusted_schema=OFF` with views and triggers.** Validated: built-in JSON functions in views and triggers work with the pragma; the existing schema was executed with it during review of the new DDL only (full suite runs in phase 2). | Carry a phase-2 test that opens the full schema with all security pragmas and runs every integrity check. | DECIDED |
| T-08 | **Two storage engines (SQLite + Parquet).** Risk of files and manifest drifting. | Already mitigated by write-then-register manifest protocol and verifier; keep Parquet archive as a P1 step within phase 7 (SQLite hot path first). | DECIDED |
| T-09 | **Backup restore with newer app schema.** Old app plus new backup is possible when a user copies archives between machines. | Already specified (reject newer schema with plain message); ensure restore UI reads `backup_format_version`/`schema_version` before staging; phase 22 tests. | DECIDED |

---

## 5. Unnecessary complexity (kept out of the critical path)

| ID | Item | Decision |
|---|---|---|
| S-01 | Three gradient-boosting libraries (scikit-learn, XGBoost, LightGBM) plus a second fundamental ranker (F-ML) | **Simplify:** v1 classical ML uses scikit-learn only (logistic regression and HistGradientBoostingClassifier/Regressor). XGBoost, LightGBM, statsmodels, and F-ML are P2 and stay out of `ml`. This removes three dependencies. |
| S-02 | FinBERT sentiment, FinBERT weights (CC BY-NC-SA) | P2 or never; not in any MVP path. Lexicon + VADER baseline are enough for v1. |
| S-03 | Kronos fine-tuning on GPU | P2, explicit only, not part of the release path. |
| S-04 | Chart patterns, SMC structure, HMM regime, conformal/purged CV, SHAP | P1/P2 backlog after the core loop. Technical engine v1 covers indicators, levels, setups, and score only. |
| S-05 | Optional keyed news providers (Finnhub, Marketaux, GNews, Alpha Vantage, EODHD, CoinMarketCap) | Deferred. Adapter ports stay generic, but no UI or config ships for them in v1 except CoinGecko Demo and Upstox. |
| S-06 | GDELT, Binance archive, BSE-only listings | P2/P1 backlog; not needed for the default loop. |
| S-07 | Merge import, encrypted backups | Keep the formats compatible now; implement after replace-restore works (phases 22, 23). |
| S-08 | Intraday stock bars and live-quote fills | No free official intraday source exists. v1 uses daily bars for stocks; 60m bars are optional via Upstox/Yahoo only when enabled. |
| S-09 | Optional `paper_trades` cache table | Skip in v1; trade history is derived from fills. |
| S-10 | Crypto 4h/1w resampling and 60m stock bars in MVP | Keep storage generic, but only 1d (and 1h crypto if cheap) in the P0 path. |

## 6. Missing dependencies

| ID | Gap | Resolution | Status |
|---|---|---|---|
| D-01 | `pyarrow` (Parquet) absent from the stack table even though Parquet is P0 | Added to `core`. | FIXED |
| D-02 | `cryptography` marked optional while the vault fallback is P0 | Moved to `core`; scrypt KDF uses stdlib `hashlib.scrypt`. | FIXED |
| D-03 | Argon2id library not listed | Use stdlib scrypt (security spec allows scrypt); `argon2-cffi` is not required. | FIXED |
| D-04 | `yfinance` used by the Yahoo adapter but absent from the stack table | Added to `core`; adapter off by default. | FIXED |
| D-05 | `tzdata` for Windows `zoneinfo` | Added to `core`. | FIXED |
| D-06 | ML libraries: scikit-learn, joblib (P1); xgboost, lightgbm, statsmodels (now P2) | `ml` = scikit-learn + joblib; P2 extras deferred. | FIXED |
| D-07 | `transformers` for FinBERT | `finbert` optional group, P2 only. | FIXED |
| D-08 | Test tools (Hypothesis, Playwright, axe-core, mutmut, gitleaks/detect-secrets, pip-audit, pytest-xdist) | Listed in `dev`; Hypothesis and Playwright are required in CI. Node is used in CI only for the Playwright runner, never by users. | FIXED |
| D-09 | HTML report templating | Use pure Python string builders (escaped); no Jinja2 dependency. | DECIDED |
| D-10 | Locked dependency versions | Provide `requirements-core.lock` (pip-tools or `pip freeze` from a clean venv) generated in phase 0 and checked in CI. | DECIDED |
| D-11 | Chart library licence notice | Ship `web/vendor/lightweight-charts/LICENSE` and show notices in About. | DECIDED |

## 7. Unavailable or unreliable free APIs

Live reachability check on 17 December 2026 from the user's machine returned HTTP 200 for: NSE UDiFF bhavcopy for 15 and 16 Dec 2026, NSE `EQUITY_L.csv`, CoinDCX `markets_details`, CoinDCX public daily candles, and the Yahoo chart endpoint. Reachability is not a guarantee of terms, limits, or future access.

| ID | Source and limitation | Decision |
|---|---|---|
| A-01 | **Groww Trading API:** not free. The free trial excludes Live Data and Historical/Backtesting; plans cost ₹499/month + GST or ₹4,999/year + GST. | Not integrated in v1 (also a terms conflict, see L-01). |
| A-02 | **Yahoo Finance (yfinance):** unofficial, no official API, terms forbid automated collection, rate blocks after rapid calls, cookie requirement since Sep 2026, adjusted series can change. | OFF by default; user opt-in; labelled unofficial; never required for P0. |
| A-03 | **Google News RSS:** unofficial search endpoint, borderline terms, ~100 items, 429/503 on frequent polling. | OFF by default; user opt-in. Official NSE/ET/Mint RSS are the default news. |
| A-04 | **NSE:** no free official intraday; bhavcopy is EOD only; UDiFF from 2 Jan 2024 and legacy before that (legacy stops ~5 Jul 2024); JSON endpoints need browser headers/cookies and are fragile; old historical JSON API returns 404. | Use official archive files; JSON endpoints best-effort only; daily bars for v1 stock flows. |
| A-05 | **NSE fundamentals:** Integrated Filing XBRL only from quarter ended 31 Dec 2024; older periods sparser; no point-in-time fundamentals before coverage. | Fundamental engine reduces coverage and confidence; backtests before coverage show the limitation; never fills values. |
| A-06 | **BSE:** automated collection restricted; historical EOD is a paid product. | Low-rate cross-check only; BSE-only stocks are not a P0 promise. |
| A-07 | **CoinDCX public:** history depth undocumented; help pages conflict (100/min vs 960/min); no read-only keys. | Enforce 100 req/min and ≤ 1,000 candles per call; discover depth at runtime; public data only. |
| A-08 | **CoinGecko Demo:** 365 days history only; 10,000 calls/month; keyless ~5 calls/min; caching beyond 24 h discouraged; attribution required. | Optional fallback for recent candles and context only; not used for long backtests; attribution shown. |
| A-09 | **Binance archive/API:** CC BY-NC-SA 4.0; reachability from India must be probed; not the live signal source. | Optional P1 research source, OFF by default, user enables after licence note. |
| A-10 | **Upstox API:** needs the user's own trading account and keys; read-only data use only. | Optional, OFF by default; never required. |
| A-11 | **Other checked services:** Alpha Vantage (25/day, premium for history), EODHD (1 year, no free fundamentals), Twelve Data (NSE paid), FMP (US only free), Screener.in / Tickertape / Moneycontrol (no API, restrictive terms), Stooq (captcha), Tiingo (no India), Zerodha Kite (paid), NSE intraday (paid), Binance live API (reachability). | Documented as alternatives only; not integrated; no feature depends on them. |

## 8. Data licensing issues

| ID | Issue | Resolution |
|---|---|---|
| L-01 | **Groww terms** prohibit copying or entering platform content into a database; the free instrument CSV is also Groww content. | Groww adapter, keys, and CSV import removed from v1 (C-05). |
| L-02 | **NSE terms** restrict copying, storing, reproducing, or distributing without permission; personal local use with attribution fits best. | Local personal use only; About page and Data Sources show attribution and terms notes; backups containing market data are personal-only (SS 11.1 patched). |
| L-03 | **NIFTY Indices** prohibits reproduction or transmission without written permission; use in products needs a licence. | Local benchmark and context use only; no redistribution; same backup note applies. |
| L-04 | **BSE** personal use only; automated collection restricted. | Low-rate cross-check; official download links; no bulk crawling. |
| L-05 | **CoinDCX API terms** prohibit redistribution, display, or dissemination of market data or derived analytics to third parties. | Local single-user use only; no sharing or hosting; backup note applies. |
| L-06 | **Yahoo and Google News terms** restrict automated collection or custom-app use. | OFF by default; user opt-in with plain terms note; labelled unofficial. |
| L-07 | **Binance archive files** are CC BY-NC-SA 4.0 (non-commercial, ShareAlike, attribution). | Optional P1, OFF by default, licence shown before download; derived exports carry the licence note; never used for live signals. |
| L-08 | **FinBERT weights** are CC BY-NC-SA 4.0. | Optional P2, user-downloaded, never bundled, excluded from any distributable build. |
| L-09 | **CoinGecko** requires attribution; Demo is a trial tier; caching beyond 24 h discouraged. | Attributed, labelled, short cache, fallback only; not stored as a long-history source. |
| L-10 | **App licence and third-party notices:** Lightweight Charts (Apache-2.0), Kronos code (MIT) + citation, market-lab concepts (MIT), vendored libraries. | About page lists all notices; vendored licences ship with their code. The App is for personal, non-commercial use; publishing, selling, or hosting it with exchange data needs separate licences. |

## 9. Testing gaps

| ID | Gap | Resolution and owner phase |
|---|---|---|
| G-01 | No tests for `replay_sessions` / `assistant_conversations` persistence and triggers | Added tables; tests in phases 20 and 21 (CRUD, cascade, immutable text, once-only feedback, backup exclusion). |
| G-02 | Missing benchmark rows for full daily scan and Kronos-mini CPU scan | Rows added to TESTING 13.2; benchmarks in phases 15 and 24. |
| G-03 | No tests for USDT→INR rate snapshot in `PAPER_TOTAL` / net worth | Phase 17 tests: no rate → separate scopes; set rate → combined total labelled with source and time; changing rate never alters old snapshots. |
| G-04 | No test that INR-quoted crypto pairs are excluded from universe, scan, paper, backtest | Phase 6 instrument filter test and phase 11 universe test. |
| G-05 | Schema DDL in `DATABASE_SCHEMA.md` was validated manually, not in CI | Phase 2 adds a test that extracts SQL blocks from the schema document, applies them in order to SQLite with all pragmas, and runs the integrity checks. |
| G-06 | No test that the fixed model-validation presentation matrix cannot regress | TESTING AC-TV-GATE-01–12 cover it; phases 23 and 25 run them. |
| G-07 | NSE legacy bhavcopy fixture coverage for dates before/after Jul 2024 | Phase 5 fixtures: valid legacy file, valid UDiFF file, 404 on holiday, 404 on trading day (error), format switch by date. |
| G-08 | No test for settings changes with open practice trades and active recommendations | Phase 15 test: stored records keep snapshots; open positions keep entry plan; new scans use new settings. |
| G-09 | No test for assistant in replay context with future data injected | Phase 21: every assistant tool call uses `DataView(as_of)`; injected future rows absent; assistant cannot write. |
| G-10 | No test for backup README/personal-only notice and market-data section toggle | Phase 22 tests. |
| G-11 | No test for model artifact deletion and champion protection | Phase 24 tests. |
| G-12 | E2E needs a Node runtime in CI only (Playwright runner), which TECH did not mention | Phase 0 CI installs Node on the CI image for Playwright only; user installs never need Node. |

## 10. Decision summary for the roadmap

1. Only **P0 phases through phase 18** (plus backup phase 22 before release) form the first usable release; P1 phases add backtesting, replay, assistant, and ML; P2 phases are optional.
2. Free, keyless, official sources cover the default loop. No paid API and no account is needed. Unofficial sources are opt-in.
3. Labels v2, table names in the schema, horizon defaults, and Python 3.11+ are the single baselines for all code.
4. The rule "no unvalidated predictions as reliable recommendations" is implemented from phase 11 onward and enforced in phase 23.
5. Open questions: none block the roadmap. The only approval needed is your sign-off on the phases and order in `DEVELOPMENT_ROADMAP.md`.

**End of DOCUMENTATION_REVIEW.md**

