# Financer Phase 2 Completion Report

Date: 2026-12-19
Version: 0.1.0 (platform build)
Scope: Groww-like investment research platform with an AI market-intelligence and forecasting
layer on the existing Financer code base. All work is local. **No real trading or broker path
exists. All trading is simulated paper trading.**

---

## 1. Summary

The app is now a working local investment research platform with real daily Indian market data,
a full web interface, AI views, forecasting models with a strict promotion gate, a historical
replay, portfolio intelligence, watchlists, screening, market lab tools, news and sentiment,
and paper trading with stops and targets.

The honest headline results on real data:

- **Data:** 56 instruments, 136,262 daily candles (2016-12-19 to 2026-12-19), 720 corporate
  actions, 560 news headlines. Data downloaded from Yahoo Finance, NSE and Google News RSS.
- **AI scan on real data:** 56 assets analysed. Labels: **WATCHLIST 33, NO TRADE 17,
  IGNORE 6, BUY 0**. No BUY because two check groups are missing (fundamentals and ML) and
  confidence stays capped.
- **Models:** 6 candidates trained (stocks/crypto × 1, 5 and 20 sessions). **All 6 were
  REJECTED by the promotion gate** on the unseen 2025+ test set. They still produce clearly
  labelled research forecasts, but they do not change the AI score.
- **Replay:** 5,136 forecasts scored since 2025-01-01. Hit rate 46.26%, direction accuracy
  43.63%, average net return -0.1586%, median -0.2783%. No edge is shown, and the app says so.
- **Tests:** 146 passed; coverage 87.65%; ruff, import-linter, fixture manifest, compile and
  secret scan clean.
- **End-to-end:** real API flow and a write/restart persistence test on a copy of the real
  database both passed. The UI was opened in the local preview browser: every view loads with
  real data and no console errors.

---

## 2. What genuinely works (checked, not assumed)

| Area | Evidence |
|---|---|
| Real market data update | `scripts/update_data.py` and `POST /api/data/update`; 56/56 instruments downloaded, 136,262 candles, 720 corporate actions, 52 quality reports OK and 4 WARN |
| News refresh | `scripts/refresh_news.py`: 560 items for 56 instruments, 0 errors |
| Live AI scan | `POST /api/scan` on the real database: 56 analysed in about 30 s, 0 errors, labels saved to the append-only ledger |
| Asset analysis page | `GET /api/assets/{id}`: price, quote, chart data, indicators, performance, scenarios, news, sector, related assets, explanation. RELIANCE, TCS, TRENT checked |
| Model training | `scripts/train_models.py`: 6 model versions with metrics, baselines and promotion records saved; artifacts stored in the data folder |
| Forecasts | Asset page shows 1, 5 and 20 session forecasts for stocks (3 per asset, 165 saved model forecasts across 55 instruments) labelled "research, not promoted" |
| Replay | `scripts/replay.py`: DONE, 5,136 rows, summary in the run record, rows in Prediction History |
| Screener | Filters and sort return real matches (23 stocks pass the "uptrend" default view; unusual volume and movers work) |
| Compare, sectors, market lab, regime | Correlation, sector table, regime UPTREND with real SMA values, multi-timeframe leaders/laggards, volume leaders, unusual moves |
| Portfolio intelligence | Tested on a copy of the real DB: adding RELIANCE (10 @ 1100) and BTC (0.05 @ 40000) gave INR value 12,460, P&L, weights, health grade NEEDS_ATTENTION, holding action HOLD, cash suggestion 25,000 with 9,375 per idea; USDT value 2,340.98 kept separate |
| Profile and holdings persistence | Profile, holdings, watchlists, portfolio analytics, paper accounts, trades and ledger verifier matched exactly before and after a server restart on the copied DB |
| Paper trading with stops/targets | BUY 2 RELIANCE filled at 1246.00, costs 2.94, cash 100,000.00 -> 97,505.06 (math matched); working stop, target 1/2 and open R saved; plan update worked; SELL 1 share realised -18.70 and cash 98,733.83; crypto BUY 0.01 BTC on the USDT account filled. Equity = cash + market value matched |
| Ledger integrity | Append-only trigger tables; ledger verifier returned OK after paper trades |
| Auth and serving | `/api/*` returns 401 without the token; HTML, JS and CSS return 200; CSP blocks inline styles and scripts |
| UI in preview browser | Dashboard, Markets, Stocks, ETFs, Mutual funds, Crypto, Watchlists, Portfolio, AI, Screener, Sector analysis, Market lab, News, Paper, Prediction history, Models, Settings, Compare and asset pages all loaded real data with no "Could not load" state and no console errors. Watchlist toggle (add and remove) and global search were exercised in the live page |

---

## 3. Platform features delivered

### Navigation (17 sections)

Dashboard, Indian Markets, Stocks, ETFs, Mutual Funds (honest "not available" page),
Cryptocurrency, Watchlists, Portfolio / Holdings, AI Intelligence, Market Screener,
Sector Analysis, Market Lab, News & Sentiment, Paper Trading, Prediction History,
Model Performance, Settings & Profile. Plus an asset detail page for every instrument
(`#/asset/{id}`) and a compare page (`#/compare?ids=a,b`).

### Asset page

- Price, day change, open/high/low/previous close, volume, 52-week range, 1-year volatility
  and max drawdown.
- Interactive canvas chart with 1M, 3M, 6M, 1Y, 3Y, 5Y and Max ranges, price line, SMA 20,
  SMA 50 and volume bars. Uses stored daily bars only. A note says intraday timeframes are
  not loaded.
- AI assessment: label (BUY / HOLD / SELL / WATCHLIST / NO TRADE / IGNORE / BUY MORE /
  PARTIAL SELL), score, confidence, coverage, rule id, missing groups, entry zone, stop,
  targets, R:R, suggested units, max loss, full plain-language explanation and invalidation.
- Forecasts table: horizon, up probability (only if calibrated), expected move, direction
  view, model version, "promoted" or "research, not promoted" tag and calibration error.
- Bullish, neutral and bearish scenarios built from the risk plan, with a note that they are
  not model price promises.
- Historical performance (1 week to 5 years), technical indicators (RSI, MACD, ADX, ATR,
  stochastic, SMAs, volume z-score), volume analysis, fundamentals (honestly marked not
  loaded), AI layer detail with check-group score bars, suitability for the user's profile,
  news list with tone, related assets in the same sector, sector snapshot, evidence list.

### AI per asset and separation of concerns

- General quality (score, label, confidence, coverage) is separate from suitability for the
  user's profile, which is separate from the holding actions in Portfolio.
- Real stored data, model forecasts and the rule-based AI opinion are displayed separately.
- Confidence is described as agreement between checks, not a chance of profit. No probability
  is shown unless calibration error is 8% or less and test rows are at least 100.
- Every explanation carries the honest note and a banned-word check. No guaranteed future
  price is ever shown.

### Market Lab

Market regime detection (UPTREND / SIDEWAYS / DOWNTREND / VOLATILE with explanation and SMAs),
multi-timeframe movement snapshot (1 week, 1 month, 3 months leaders and laggards), unusual
price and volume moves, volume leaders, breakouts and breakdowns, moving-average structure,
pairwise comparison with correlation. All built from stored daily bars.

### Portfolio intelligence

- Two currency buckets (INR and USDT) with no assumed FX rate.
- Holdings can link to a known instrument for live prices, or stay manual with a warning.
- Value, invested cost, P&L, day change, weights, sector allocation, market mix, top holding
  concentration, diversification score, health grade with reasons and risk flags.
- Underperformers, holding actions from the latest AI scan (HOLD / REDUCE / EXIT / NO DATA)
  separate from new-purchase ideas (not held), and a cash suggestion based on your profile
  and risk settings. Protected savings are never suggested for investing.

### Screening and research tools

Screener with filters (text, market, asset class, sector, AI label, change, 1-month return,
RSI, volume z-score, trend, above SMA 50/200, 52-week distance), sorting and quick screens
(momentum, oversold, unusual volume, BUY ideas, watchlist). Sector analysis with 1-day,
1-month and 1-year averages, leaders and laggards. Market overview with movers, volatility and
internals.

### Forecasts UI

Forecast table per asset, model version and promotion status, calibration error, expected
move, forecast history (`/api/models/predictions`), live forecast accuracy from saved
forecasts (`forecast_accuracy`: direction hit rate and mean absolute return error once
horizons pass), model comparison across all versions, promotion log with reasons, and
historical replay predictions with entry, stop, target, outcome, exit reason, actual return,
net return, MFE and MAE.

### Paper trading additions

BUY orders accept optional `stop`, `target_1`, `target_2`. New endpoint
`POST /api/paper/positions/plan` updates those levels on an open position. Positions show
working stop, targets, unrealised P&L, open R and equity. Paper orders stay simulated market
orders filled at the latest stored close or a given price.

---

## 4. Real data and coverage

Data folder used on this machine: `C:\Users\devgo\AppData\Local\Financer`
(database `financer.db`). The copies used for write tests were temporary copies.

| Item | Count | Notes |
|---|---|---|
| Instruments | 56 | 50 NIFTY 50 stocks, 3 ETFs, 1 index, 2 crypto pairs |
| Candles | 136,262 | Daily bars, 2016-12-19 to 2026-12-19 (crypto starts on listing dates) |
| Stocks | 119,408 bars | 2016-12-20 to 2026-12-18, 2,466-2,471 bars each |
| ETFs | 7,407 bars | NIFTYBEES, GOLDBEES, JUNIORBEES: 2016-12-20 to 2026-12-17, 2,469 bars each |
| Index | 2,466 bars | ^NSEI, 2016-12-20 to 2026-12-18 |
| Crypto | 6,981 bars | BTC_USDT 3,653 bars from 2016-12-19; ETH_USDT 3,328 bars from 2017-11-09 |
| Corporate actions | 720 | 688 dividends, 32 splits |
| Quality reports | 56 latest | 52 OK, 4 WARN |
| News items | 560 | 10 per instrument, from Google News RSS |
| Model versions | 6 | All REJECTED (kept with reasons) |
| Saved model forecasts | 165 rows across 55 instruments | 3 horizons per stock; crypto has its own 3 horizons in model_predictions |
| Replay rows | 5,136 | From 2025-01-01, step 5 bars, horizon 5 sessions |

### Data source honesty

- **Yahoo Finance chart API** is an unofficial public endpoint. Daily adjusted history is
  good enough for learning and daily swing research, but it can change or rate-limit without
  notice and is for personal, non-commercial use. It is the only price source connected.
- **CoinDCX candles** were tested in the earlier phase. Its candle endpoint ignores `from`
  and `to` and returns only about the last 1,000 bars, so multi-year crypto history cannot be
  built from it. Crypto history therefore comes from Yahoo (`BTC-USD`, `ETH-USD`) and is
  stored with source `YAHOO`. Instrument rows keep exchange `COINDCX` because the schema
  requires that venue value. Coin prices are USD, treated as approximately USDT. This is
  documented in code and here; no FX conversion is applied.
- **NIFTY 50 constituents and sectors** come from the current NSE list. Only current members
  are loaded, so any backtest, replay or scan over history has **survivorship bias**: the
  index membership of past dates is not known to the app. Sector labels are the current NSE
  classification.
- **News** comes from Google News RSS search results. Some headlines are loosely related to
  the company (search noise). Tone is a keyword count from a small transparent lexicon; it is
  labelled "rough, not a forecast".
- **Mutual funds** are not available: no NAV source is connected. The Mutual Funds page says
  this and shows no data.

---

## 5. Models trained and actual results

Training run: 2026-12-19. Split: train rows up to 2022-12-31, validation 2023-2024, test from
2025-01-01. Costs in trading metrics: stocks 0.30%, crypto 0.60% round trip. Gate: promote to
ACTIVE only if test accuracy > both majority and momentum baselines, Brier < majority Brier,
average net return after costs > 0, and at least 100 test rows.

| Model | Algorithm | Train / Val / Test rows | Test accuracy | Majority acc. | Momentum acc. | Brier | Majority Brier | Calib. error* | Trades | Avg net return | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| IN_STOCK:h1 | logistic | 60,864 / 24,194 / 24,300 | 49.44% | 49.44% | 49.69% | 0.2498 | 0.2502 | 0.83% | 24,277 | -0.26% | REJECTED |
| IN_STOCK:h5 | logistic | 60,864 / 24,194 / 24,100 | 50.47% | 50.49% | 49.30% | 0.2502 | 0.2507 | 1.69% | 24,093 | -0.11% | REJECTED |
| IN_STOCK:h20 | xgboost | 60,864 / 24,194 / 23,350 | 52.74% | 53.43% | 48.00% | 0.2519 | 0.2496 | 4.06% | 22,157 | +0.54% | REJECTED |
| CRYPTO:h1 | logistic | 3,683 / 1,462 / 1,434 | 49.44% | 49.58% | 50.63% | 0.2513 | 0.2504 | 3.97% | 1,362 | -0.65% | REJECTED |
| CRYPTO:h5 | logistic | 3,683 / 1,462 / 1,426 | 47.34% | 45.58% | 52.66% | 0.2523 | 0.2540 | 6.57% | 1,351 | -0.79% | REJECTED |
| CRYPTO:h20 | logistic | 3,683 / 1,462 / 1,396 | 51.07% | 42.84% | 57.66% | 0.2503 | 0.2541 | 7.11% | 1,015 | -0.36% | REJECTED |

\*Calibration error = mean absolute difference between predicted probability and observed
frequency on the test set. Displayed as a percent of probability.

Why each failed (all recorded in the promotion log):

- IN_STOCK:h1 and h5: test accuracy does not beat the majority (and h5 has negative net return).
- IN_STOCK:h20: accuracy 52.74% is below majority 53.43% and Brier is worse than majority;
  the positive +0.54% average net return does not save it.
- CRYPTO:h1 and h20: accuracy below the momentum baseline; net returns negative.
- CRYPTO:h5: accuracy beats majority but not the momentum baseline (52.66%); net return negative.

What was used, and fallbacks:

- Algorithms available: logistic regression (scikit-learn pipeline with scaling) and
  gradient-boosted trees (xgboost when installed; lightgbm is not required). The logistic and
  linear fallback paths let forecasts work even when a saved artifact is a simple weight
  vector.
- Single-class training data falls back safely instead of crashing.
- Artifacts are saved with joblib under the data folder `models/` and old versions are kept.

Research forecasts vs active models:

- The latest unpromoted research model per market and horizon still produces forecasts.
  These appear on asset pages, in Prediction History and in replay, always tagged
  "research, not promoted".
- They do **not** add to the ML check group, score, coverage or confidence. Only a model
  with status ACTIVE does that. Since none is active, coverage stays 60% (stocks) and 75%
  (crypto) and the scan shows no BUY.
- Probabilities are shown only if calibration error is 8% or less and test rows are at least
  100. For example, the stock h1 model has 0.83% error and shows a probability of about 51%;
  the research tag is displayed next to it.

---

## 6. Replay (historical forecast scoring)

Run: 2026-12-19, `replay_032b9a46e0024f079ed1`, status DONE.
Parameters: start 2025-01-01, end 2026-12-19, step 5 bars, markets IN_STOCK and CRYPTO,
horizon 5 sessions. Uses only bars available at each past date (features are causal).
Costs: stock 0.30% and crypto 0.60% round trip. Stores forecasts in an append-only table.

| Metric | Value |
|---|---|
| Forecast rows | 5,136 |
| Wins / losses / neutral outcomes | 173 / 201 / 4,762 |
| Hit rate (of decided) | 46.26% |
| Direction accuracy | 43.63% |
| Average net return | -0.1586% |
| Median net return | -0.2783% |
| Positive-net signals | 46.28% |
| Average MFE / MAE | +2.92% / -2.74% |
| Errors | 0 |

Replay by market and horizon (5 sessions): IN_STOCK average net return about -0.12% per
forecast; CRYPTO about -0.86% per forecast. Most forecasts are NEUTRAL (direction not
strong enough to take a position), which is why wins and losses are a small subset.

The summary deliberately does not show a compounded equity curve or a maximum drawdown,
because overlapping 5-session forecasts on 52 assets are not an investable portfolio.

---

## 7. AI scan results on real data

Run on 2026-12-19 over 56 instruments with real data, news and background context.
Duration about 30 seconds. Saved in the recommendations ledger (append-only).

- Labels: WATCHLIST 33, NO TRADE 17, IGNORE 6, BUY 0, SELL 0.
- Example stocks: TRENT WATCHLIST score 20.9 confidence 58; TECHM WATCHLIST 46.2 / 63;
  TCS WATCHLIST 21.6 / 59; SUNPHARMA WATCHLIST 75.4 / 67; ULTRACEMCO NO TRADE 10.9 / 53;
  TMPV IGNORE -23.0 / 56.
- Stocks: coverage 60% (technical, market_context, sentiment available; fundamental and ml
  missing). Confidence is capped, so the BUY threshold cannot be reached on current groups.
- Crypto: coverage 75% (technical, market_context, sentiment; ml missing).
- Market context: NIFTY 50 regime UPTREND (index above its 200-session average and short
  average above medium average). Trend score +35.
- A few assets have very high scores (for example SUNPHARMA 75.4) but remain WATCHLIST
  because the rule table requires confidence and setup conditions that the missing groups
  hold back. This is intended behaviour, not a bug.

Suitability, holding actions and new-purchase ideas are separate outputs. The portfolio
holding insight on the test copy produced HOLD for RELIANCE with the AI label in the detail.

---

## 8. Kronos and Market Lab status

- **Kronos (the open-source foundation model for K-line data) is NOT integrated.** It is a
  research model that needs PyTorch and pretrained weights that are not installed or
  connected here. The forecasting layer in this build uses scikit-learn logistic regression
  and xgboost with a strict promotion gate. No claim of Kronos-level forecasting is made, and
  no model output is invented. The code keeps a model-adapter boundary: an unpromoted
  research artifact or a linear fallback artifact can be loaded, so a future Kronos adapter
  can plug in at the model service without changing the UI or promotion logic.
- **Market Lab–inspired research tools are built** from real stored daily data: regime
  detection, multi-timeframe movement, unusual price/volume, volume leaders, breakouts,
  moving-average structure, pairwise comparison with 1-year correlation, sector performance.
  Nothing in Market Lab uses a simulated price or a made-up metric.

---

## 9. Portfolio intelligence (details)

Inputs: financial profile (available cash INR and USDT, protected savings, monthly investment,
risk tolerance, notes) and holdings (symbol, quantity, average cost, optional buy date).
Holdings with a known symbol link to the real instrument for live valuation; manual holdings
keep cost as price and show a warning.

Outputs per currency bucket:

- Total holdings value, invested cost, total P&L and P&L %, day change, weights per holding.
- Sector allocation and market mix with bars.
- Top holding concentration, cash percentage, diversification score out of 100, health grade
  (GOOD / OK / NEEDS_ATTENTION / NO_HOLDINGS etc.) with plain reasons and risk flags.
- Underperforming holdings (those at a loss).
- Holding actions from the latest AI scan, with the reasoning and invalidation, clearly
  separated from new-purchase ideas.
- New-purchase ideas are only assets that are not held and have a positive AI view.
- Cash suggestion: suggested cash to hold and a maximum per new idea based on risk settings;
  protected savings are never suggested for investing.
- INR and USDT are computed separately; no exchange rate is assumed.

Known limit: a holding linked to an instrument shows live prices in its own currency, but the
check "is this a good fit for the user's portfolio" on the asset page only knows the profile
and whether the asset is held. It does not re-run full concentration analysis per asset page
view; that happens in Portfolio.

---

## 10. Database and migrations

Migration `0004_platform.sql` added:

- `user_profile` (single row, profile fields, timestamps)
- `holdings` (per currency, optional instrument link, manual flag)
- `watchlists` (default `wl_default` "My Watchlist", created at migration) and
  `watchlist_items` (unique per list and instrument)
- `data_quality_reports`, `corporate_actions`, `news_items`
- `model_versions` (status CANDIDATE / ACTIVE / REJECTED / RETIRED, metrics, baselines,
  split, artifact path; no-delete trigger), `model_predictions` (append-only),
  `model_promotions` (append-only), `replay_runs`, `replay_predictions` (append-only)
- Triggers prevent UPDATE/DELETE on model_predictions, replay_predictions and
  model_promotions, and DELETE on model_versions.

Earlier append-only protections on predictions, snapshots, events, recommendations and
paper ledger remain. Stored models are joblib/pickle files in `<data folder>/models/`; back
up the data folder as a whole if you want to keep them.

---

## 11. API endpoints added

All require the launch token (`X-App-Token` header or `?token=`), except `/api/health`.

- Market data and status: `POST /api/data/update`, `GET /api/data/status`
- News: `GET /api/news`, `POST /api/news/refresh`
- Market: `GET /api/market/instruments`, `/api/market/movers`, `/api/market/sectors`,
  `/api/market/regime`; `GET /api/screener`; `GET /api/compare`; `GET /api/dashboard`;
  `GET /api/assets/{id}`; `GET /api/assets/{id}/candles`
- Profile and portfolio: `GET/PUT /api/profile`, `GET/POST /api/holdings`,
  `DELETE /api/holdings/{id}`, `GET/POST /api/watchlists`, `DELETE /api/watchlists/{id}`,
  `POST /api/watchlists/items`, `DELETE /api/watchlists/{id}/items/{instrument_id}`,
  `GET /api/search`, `GET /api/portfolio`
- Models: `GET /api/models`, `POST /api/models/train`, `GET /api/models/performance`,
  `GET /api/models/predictions`
- Replay: `POST /api/replay/run`, `GET /api/replay/runs`, `GET /api/replay/predictions`
- Paper: optional stop/targets on `POST /api/paper/orders`, `POST /api/paper/positions/plan`

Errors use the existing `{error: {code, message}}` envelope. JSON content type is required
for non-GET requests with a body. Nothing in the API can place a real order.

---

## 12. API keys, paid services, dependencies, configuration

- **API keys: none.** No account, key or subscription is needed for this build.
- **Paid services: none.** Yahoo Finance, NSE archive files and Google News RSS are public
  endpoints used for personal, non-commercial learning. They are free and unofficial and may
  change.
- **New runtime dependencies:** none added to the core requirements for the platform features
  (standard library, httpx, fastapi and existing packages cover it). The core requirements
  lock is unchanged.
- **Optional ML packages:** `scikit-learn>=1.4`, `joblib>=1.3`, `numpy>=1.26`,
  `xgboost>=2.0`. Installed in the `ml` extra of `pyproject.toml` and listed in
  `requirements-ml.txt`. On this machine scikit-learn, joblib and xgboost 3.4.1 were present.
  Without them, logistic models fall back to the numpy/scikit path when available; training
  needs scikit-learn.
- **Environment variables:** `FINANCER_DATA_DIR` (optional). No credential variables.
- **Sample config:** `config/settings.sample.json` (contains no credentials; defaults shown).
- **New scripts:** `scripts/update_data.py`, `scripts/refresh_news.py`,
  `scripts/train_models.py`, `scripts/replay.py`. An AI scan runs from the UI button or
  `POST /api/scan`.

---

## 13. Bugs found and fixed during this build

1. **CSP blocked inline styles in the new UI.** The browser console reported three CSP
   violations because the script inserted `style="..."` attributes for spacing and bar
   widths. All inline style attributes were removed and replaced with CSS utility classes
   and data-driven bar widths. After the fix the page has no console errors and bars render.
2. **Score bars showed zero width.** The asset page passed a percentage string to a numeric
   width helper. Fixed to parse the number (and data no longer carries a percent sign).
   Verified bar pixel widths are non-zero in the live page.
3. **Watchlist toggle could not remove an asset.** Adding is idempotent and returned success
   even when the asset was already on the list, so the UI's "try add, on error remove" logic
   never removed anything. The UI now checks whether the button says "Watching" and calls
   add or remove directly. Verified in the live page: add -> Watching with "Added to
   watchlist"; remove -> "+ Watchlist" with "Removed from watchlist"; the default watchlist
   is back to empty.
4. **Table symbol and company name ran together.** Fixed with an asset cell wrapper and
   spacing style.
5. **Replay summary lacked median and positive-net rate.** Summary code updated and the real
   replay was re-run to store the new fields.
6. Earlier fixes kept from Phase 1: CoinDCX field order and `interval=1d`, candle-source
   limitation, DataStatus coverage numbers, and test updates for the new migration.

---

## 14. Verification performed

### Automated tests

- `python -m pytest -q`: **146 passed** (17 new platform tests plus the earlier 129).
- `python scripts/dev_check.py`: all 5 stages passed - compile, fixture manifest, ruff lint,
  import-linter, pytest with coverage. Total coverage **87.65%** (minimum 60%).
- `python -m detect_secrets scan`: no findings. Static analysis is clean.
- `node --check app/web/static/app.js`: syntax OK.

New tests cover: Yahoo chart parsing, NSE NIFTY 50 list parsing, RSS parsing and keyword
sentiment, causal features, ML split and promotion gate, linear fallback forecasting,
replay outcome rules, portfolio math, AI behaviour for promoted vs research models,
sentiment group and explanation, profile/holdings/watchlists/portfolio/search, market data
update with a fake HTTP client, replay service and immutability, asset/screener/compare/
dashboard services, paper position plan and API flow, and the full promotion flow.

### Real API end-to-end (live server on 127.0.0.1:8810, real data folder)

Checked with a script using the real token:
- `/api/health`, `/api/status`: 56 instruments, 136,262 candles, 3 sources OK, no demo data.
- `/api/dashboard`: counts 50 stocks, 3 ETFs, 2 crypto, 1 index; regime UPTREND; 0 active
  models; movers (gainers BSE, SUNPHARMA, CIPLA; losers INDIGO, BHARTIARTL, AXISBANK);
  8 news rows on the dashboard.
- `/api/scan`: HTTP 200 in about 30 s; 56 analysed; labels 33 WATCHLIST, 17 NO TRADE,
  6 IGNORE; no errors.
- `/api/recommendations`: 56 rows; stocks coverage 60%, modules technical, market_context,
  sentiment.
- `/api/assets/ins_nse_TRENT`: 0.7 s warm; 252 bars; 3 forecasts (1, 5, 20 sessions),
  research not promoted, calibrated true, calibration error 0.8% / 1.7% / 4.1%; analysis
  WATCHLIST; 10 news items; 1 related asset; suitability appears with the "new purchase"
  note; explanation starts with the label and trigger guidance.
- `/api/screener`, `/api/compare`, `/api/market/sectors`, `/api/market/movers`: real values
  (UPTREND total 23; TRENT vs TCS 1-year correlation -0.006 over 252 common days; Healthcare
  +2.09% top sector; unusual volume TRENT, SHRIRAMFIN, BSE, SUNPHARMA, BHARTIARTL).
- `/api/models/performance`: 0 active models, 6 versions, promotion reasons saved.
- `/api/replay/runs`: latest run summary with hit rate 46.26%, direction accuracy 43.63%,
  average net -0.1586%, median -0.2783%.
- HTML 200, JS 200, CSS 200; `/api/dashboard` without token returns 401.

### Persistence test on a copy of the real database

A SQLite backup copy was made in a temp folder and a second server instance ran on
127.0.0.1:8811 with a separate token. Steps:

1. Saved profile: cash INR 100,000, USDT 1,000, protected savings 250,000, risk MEDIUM.
2. Added holdings RELIANCE 10 @ 1100 (linked to the instrument) and BTC 0.05 @ 40,000
   (linked). Portfolio: INR value 12,460.00, health NEEDS_ATTENTION, insight HOLD; USDT
   value 2,340.98; cash suggestion 25,000 hold, 9,375 per idea.
3. Created watchlist "Long term" with TCS and RELIANCE; added SUNPHARMA to the default list.
4. Paper BUY 2 RELIANCE with stop 1146.32, target 1 1345.68, target 2 1445.36: fill price
   1246.00, costs 2.94, cash 100,000.00 -> 97,505.06 (math check passed). Position showed
   those levels, unrealised -2.94, open R -0.015; equity = cash + market value passed
   (99,997.06).
5. Updated the position plan (working stop 1146.32 stayed unchanged).
6. Partial SELL 1 RELIANCE: realised P&L -18.70, cash 98,733.83.
7. Paper BUY 0.01 BTC on the USDT account: filled at 46,819.53125, cash 531.33.
8. Ledger verifier OK. Evaluation ran with 0 due and 56 skipped (horizons not passed).
9. Stopped the server, started it again on the same database, and compared: profile,
   holdings, watchlists, portfolio analytics, both paper accounts, ledger verifier and the
   asset view with analysis (label and score) were all identical. Held position and its
   stop, 2 trades and the stored profile values persisted.

The default real data folder was left without fake holdings or paper trades. Only real
data, real news, real model versions, the replay run and a real scan are stored there.

### UI in the local preview browser

Opened `http://127.0.0.1:8810/?token=...` in the preview browser and checked with
accessibility snapshots, screenshots, console logs and in-page probes:

- Dashboard renders real values, NIFTY 50, regime, saved AI views, movers, sector table,
  news, and sidebar navigation with single-letter badges. Screenshot reviewed.
- Asset page for RELIANCE and TCS renders completely; price chart canvas draws; forecast
  table shows research tags; no console errors. Full-page screenshot reviewed.
- Market Lab screenshot reviewed (regime, multi-timeframe, unusual moves, volume leaders).
- All navigation routes were loaded in the preview browser and returned real content with
  no "Could not load this page" error state: dashboard, markets, stocks, etfs, funds, crypto,
  watchlists, portfolio, ai, screener, sectors, lab, news, paper, predictions, models,
  settings, compare and asset.
- Global search for "INFY" returned one result ("INFY Infosys Ltd. STOCK | 1,098.90") in the
  live page.
- Watchlist toggle: add and remove verified in the live page; the default watchlist was left
  empty again.
- Console errors after fixes: none.

### What was NOT verified

- Mouse clicks delivered through the preview tool did not reach the page in this session
  (a capture listener saw no click event); the watchlist toggle and search were verified by
  DOM events inside the page instead. Form submissions for profile, holdings, watchlists,
  paper orders, plan update, news refresh, backup and erase were verified through the API
  and automated tests, not by mouse clicks in the browser.
- Responsive layout at narrow widths and mobile menu were not reviewed visually.
- The long-running buttons in the UI (Update market data, Run AI scan, Train models,
  Run replay) were exercised through the CLI and API, not by pressing the buttons in the
  preview. They call the same endpoints.
- Intraday charts do not exist; only daily ranges 1M to Max were checked (1Y default shown).
- Linux, Python 3.11/3.12, and GitHub Actions were not re-run for this platform build.
  Earlier Phase 0 runs passed on Python 3.11.17 and 3.14 on Windows. No git repository exists,
  so no commits were made.
- Real trading, broker integration, mutual funds, fundamentals, Kronos model and a genuinely
  calibrated active ML model are not present.

---

## 15. Known gaps, bugs and limitations

1. **No active ML model and no BUY labels.** The promotion gate rejected all 6 candidates.
   The scan cannot reach BUY because ML and fundamental groups are missing (coverage 60% for
   stocks, 75% for crypto, confidence capped). This is the honest result of the data, not a
   target to bypass.
2. **Replay shows no edge.** Hit rate 46.26%, average net return -0.16% per forecast. Do not
   read the replay as a trading strategy.
3. **Survivorship bias.** Only today's NIFTY 50 members are loaded.
4. **Yahoo Finance is an unofficial source.** No SLA; adjusted prices may change after
   corporate actions; no real-time or intraday bars.
5. **Crypto proxy data.** Yahoo USD prices are treated as approximately USDT; CoinDCX venue
   label kept for schema compatibility. No INR crypto conversion.
6. **No fundamentals.** Earnings, P/E, debt and book value are not loaded. The fundamental
   check group stays missing and the UI says so everywhere.
7. **No mutual fund NAV source.** The page is an honest placeholder.
8. **Sentiment is a keyword count.** Not NLP, can misread headlines, and some Google News
   results are loosely related. Shown only as a rough tone.
9. **News age.** Stored headlines are from the refresh date; they do not update themselves
   unless the refresh script or button is run.
10. **Kronos not integrated.** No foundation-model forecasts are shown; only logistic and
    xgboost research models and the rule-based AI opinion.
11. **Fundamentals and ML missing from AI context.** If a future model is promoted, AI
    coverage and confidence will change automatically; until then views stay conservative.
12. **DP charge on every sell fill.** Multiple partial sells of one stock in a day overstate
    DP by about Rs 15.93 each (kept from earlier audit).
13. **Time handling.** Daily bars use UTC midnight timestamps from Yahoo; horizon due dates
    add calendar days, not trading days; no holiday calendar for NSE.
14. **Paper orders** are simulated market orders only; no limit, stop-loss orders, queueing
    or corporate-action adjustments to paper positions. Stop and targets are plan levels
    shown on the position, not automatic exit orders.
15. **Model artifacts** live outside the database. Backups exported from the app include the
    SQLite database but not the `models/` joblib files; copy the data folder to keep models.
    Forecast history in the database is preserved either way.
16. **Forecast accuracy** starts empty; it fills only when saved forecasts pass their
    horizon dates (1, 5, 20 sessions). At the time of this report, checked count was 0.
17. **Clear cache** is needed only in code tests after changing model status; the running
    server caches model artifacts per process, so a model promoted by the CLI is picked up
    after a server restart or a new scan. Normal use (train from the UI/API) refreshes it.
18. **Clear limitations from the earlier audit still apply where relevant:** the test server
    Host value is accepted for tests; no rate limiting on the local API; launch token is in
    the URL query; no encryption at rest; no scheduled backups.
19. **Two check-group names in explanation** can show missing groups "fundamental, ml" as
    designed. A reader might expect fundamentals in this release; the UI labels it clearly
    as not loaded.
20. **Sector averages** use current NIFTY 50 sector labels and only loaded stocks. Sectors
    with one stock have a count of 1.

---

## 16. How to launch

### Normal start (uses the real data already downloaded on this machine)

```bash
cd C:\Users\devgo\OneDrive\Desktop\financer
python -m app.main
```

Or `scripts\run.bat` on Windows. Open the printed address, for example
`http://127.0.0.1:8810/?token=...`. The token changes each launch.

The default data folder `%LOCALAPPDATA%\Financer` already holds the real data, news, models
and replay described in this report. To start with an empty database, set a different
`FINANCER_DATA_DIR` and run `scripts/update_data.py` and optionally the other scripts.

### Rebuild data from scratch

```bash
python scripts/update_data.py          # ~1-2 min, Yahoo + NSE
python scripts/refresh_news.py         # ~1-2 min, Google News RSS
python scripts/train_models.py         # ~1-3 min, needs scikit-learn (xgboost optional)
python scripts/replay.py               # ~30 s
# then press "Run AI scan" in the UI (or POST /api/scan with the launch token)
```

Check the commands and options with `python scripts/update_data.py --help` and similar.
The UI buttons on the Dashboard and Model Performance pages call the same operations through
the API; the scan takes about 30 seconds, data update about 1 minute, training a few minutes,
and replay about 30 seconds on this machine. Keep the page open while they run.

### Checks

```bash
python scripts/dev_check.py
node --check app/web/static/app.js
```

### Optional ML install

```bash
python -m pip install -r requirements-ml.txt
# or
python -m pip install -e ".[ml]"
```

### Configuration

Copy `config/settings.sample.json` into the data folder if you want to adjust defaults.
Set `FINANCER_DATA_DIR` to move the data folder. No API keys are needed.

---

## 17. Files added or changed in this build

### New core modules
- `app/core/features.py`: causal feature builder for ML and context
- `app/core/ml.py`: split, logistic/xgboost training, baselines, promotion gate, linear
  fallback probabilities
- `app/core/replay.py`: causal replay rules and outcome scoring
- `app/core/sentiment.py`: keyword lexicon, tone scoring, headline parsing helpers
- `app/core/portfolio.py`: portfolio analytics, health, allocation, flags, cash suggestion

### New or changed adapters and migration
- `app/adapters/migrations/0004_platform.sql`
- `app/adapters/data/yahoo.py` (chart fetch, URL encoding, corporate actions)
- `app/adapters/data/news.py` (Google News RSS parser)
- `app/adapters/data/nse.py` (NIFTY 50 list parser)
- `app/adapters/data/http_client.py` (allowed hosts for news and CoinDCX)

### New services
- `market_data_service.py`, `news_service.py`, `model_service.py`, `ai_service.py`,
  `replay_service.py`, `profile_service.py`, `screener_service.py`

### Changed
- `app/core/analysis.py`, `app/core/decision.py` (AI context hook and explanation lines)
- `app/services/scan_service.py`, `app/services/paper_service.py`
- `app/main.py` (new endpoints and error handling)
- `app/web/index.html`, `app/web/static/styles.css`, `app/web/static/app.js` (new SPA)
- `tests/test_platform.py` (new, 17 tests), `tests/adapters/test_storage_adapters.py`,
  `tests/core/test_indicators_analysis.py`
- `pyproject.toml` (`ml` extra includes numpy and xgboost)

### Scripts and docs
- `scripts/update_data.py`, `scripts/refresh_news.py`, `scripts/train_models.py`,
  `scripts/replay.py`
- `config/settings.sample.json`, `requirements-ml.txt`
- `README.md` (rewritten for the platform), this report
- `BUILD_STATUS_AND_AUDIT.md` (a note added pointing to this report)

---

## 18. Recommended next steps

1. Add a fundamentals source (NSE/BSE filings or a free fundamentals provider) with
   point-in-time snapshots to unlock the fundamental group and raise coverage.
2. Add proper point-in-time index membership to remove survivorship bias.
3. Connect a real intraday source (with explicit terms and rate limits) before adding
   intraday timeframes or day-trading features.
4. Revisit the ML gate with walk-forward validation, more history, and better features.
   Do not promote a model unless it beats baselines on unseen data with positive net return.
5. Add a Kronos adapter behind the existing model-service boundary with its own validation
   gate and clear labelling; do not mix it into the score until it passes promotion.
6. Add a mutual fund NAV source if a permitted one is available.
7. Add limit and bracket order handling in paper trading and DP once per sell day.
8. Add a model-artifact copy step to backup export, or store models inside the database
   backup manifest.

---

## 19. Addendum (same day): AI Stock Picks active discovery engine

Added after the sections above: an active stock-discovery and recommendation layer on top of
the existing scanner, analysis and cost model. No scanner or AI logic was duplicated.

### How it reuses the platform

- `scan_service.run_scan(..., return_records=True)` now also returns the analysed records
  and candles; the picks service calls it instead of re-implementing analysis.
- Signals come from `ai_service.analyse_instrument` (technical, market context, news tone,
  research model forecasts) plus stored candles, `screener_service` regime/sector data,
  `profile_service` holdings and the shared `core.costs` model for brokerage, taxes and
  slippage. Pure rules and outcome tracking live in `app/core/picks.py`; orchestration and
  storage in `app/services/picks_service.py`.

### Rules (and what they refuse to do)

- BUY needs zero blockers (score, confidence, technical, a second independent group, RSI
  45-70, uptrend stack, ADX, R:R >= 1.8, stop distance, regime, news tone, 52-week range).
  WATCH = setup forming with a missing check. AVOID = IGNORE label, score <= -15, or very
  weak technicals against the index. Neutral stocks are skipped.
- No fixed number of BUYs. Undervalued Stocks and the market-cap filter are marked not
  available because no valuation or market-cap data is loaded. Fundamental quality reads
  "Not loaded". Kronos is not integrated; unpromoted research forecasts are shown and do not
  change the score.
- Conviction is an agreement score, not a probability of profit, and is separate from model
  confidence. Stop-loss text states that a gap can exceed the planned loss. Costs are in
  downside, R:R and tracked net returns.

### Real-data result (default database, 2026-12-19)

- 50 of 50 supported NSE stocks analysed; regime UPTREND; data as of 2026-12-18 (EOD_DAILY).
- 35 recommendations stored: **BUY 4, WATCH 27, AVOID 4**; 31 setups and 5 "Today's Best".
- BUY (all passed every check): BSE (conviction 65.1), LT (62.1), EICHERMOT (60.1),
  TECHM (57.4). Overbought high scorers such as SUNPHARMA (RSI 78.2) stay WATCH.
- AVOID: ADANIENT, JIOFIN, TMPV, COALINDIA. No existing holdings were added to this
  database, so Holdings Requiring Attention is empty until holdings exist.
- Categories with picks: Swing 8, Breakout 7, Delivery 5, Momentum 4, Dividend 3, Long-Term 2,
  Near Support 2, Avoid 4. Short-Term 0 as a primary strategy; Undervalued not available.
- Tracking starts with the first stored bars after the pick date, so at the time of writing
  0 picks are settled (win rate honestly shown as "-", not 0% and not a backtest).

### Storage, tracking and updates

- Migration `0005_picks.sql`: `pick_runs`, `stock_picks`, `pick_updates`, `pick_outcomes`.
  The last three are append-only via database triggers (UPDATE and DELETE blocked).
- Outcome tracking per pick: target 1 hit = success, stop hit = failure (stop checked first
  when one bar touches both), horizon end = close-based result, with gross and net return
  after cost estimates, R-multiple, MFE and MAE. AVOID calls are scored separately after
  about 20 sessions. Holding actions are reference-only and excluded from the setup win rate.
- Refresh keeps unchanged picks, creates a linked new pick (previous_pick_id) with a
  SUPERSEDED event when action/strategy/levels material change, and closes picks that no
  longer pass any rule (DROPPED + CLOSED). Old rows are never edited.
- Refresh triggers: `POST /api/picks/refresh`, `python scripts/refresh_picks.py`, the
  Dashboard/AI Stock Picks buttons, and after `POST /api/data/update` or
  `python scripts/update_data.py` (unless `--limit` / `--no-picks`).
- EOD data is labelled EOD_DAILY, and a warning appears when stored bars are newer than the
  last pick run.

### UI

- New sidebar items: **AI Stock Picks** (top of Invest) and **Pick Performance** (Research).
- Home screen: a prominent AI Stock Picks block above the old dashboard content answers the
  six questions (market state, interesting stocks today, buying setups, stocks to avoid,
  portfolio attention, why the AI suggests them) with a Refresh picks button.
- AI Stock Picks page: 12 category tabs with counts and honest unavailable/empty notes,
  filters (horizon, risk, sector, recommendation type, action, confidence, price range,
  search; market cap disabled with reason), pick cards showing every required field.
- Pick detail page: why selected, expectation, what could go wrong, entry conditions,
  invalidation, risk plan and cost estimates, position sizing from profile cash and risk
  limits, suitability, evidence per AI group, stored model forecasts with promotion status,
  news tone, live tracking, outcome history and change history.
- Pick Performance page: totals, active, settled, win rate, average return/loss, R:R
  achieved, breakdowns by strategy, holding period and market regime, AVOID record and
  method warnings.

### Checks performed

- `python scripts/dev_check.py`: all 5 stages passed; total coverage 87.00%; ruff and
  import rules clean; fixture manifest and compile checks passed.
- `tests/test_picks.py` (10 tests): BUY/WATCH/AVOID rules and no forced BUY, conviction not
  confidence, cost-aware risk metrics, plain-language texts, outcome evaluation (target,
  stop-first, expiry, AVOID, holding), append-only triggers, refresh keeping records,
  re-run idempotency, crash scenario (stop settled / closed with history), holding
  attention, open-pick evaluation and performance metrics, API auth/404/refresh/filters.
- Full test suite: all tests passed (156 collected). detect-secrets: 0 findings.
- Live server on 127.0.0.1:8810 with the real database: Dashboard, AI Stock Picks,
  undervalued empty state, a BUY detail page and Pick Performance were loaded in the preview
  browser; every expected section text was present and the browser console had no errors.
  The Refresh picks button was verified through the API and CLI, not by a mouse click in the
  browser.

### Limits

- Prices are end-of-day, not live intraday. Win rate and average returns stay empty until
  stored bars settle picks; no backtest is presented as live performance.
- No fundamentals, valuation, market-cap or Kronos data; fundamentals and ML groups are
  missing from coverage, so BUY rules rely on technicals, market context and news tone plus
  a risk plan.
- Holdings attention is empty on a database with no holdings (verified by tests on a
  temporary database instead).

---

## 20. Addendum: investment discovery and research update

This addendum adds a standalone discovery and research layer. Groww is not required and is
not integrated; it is listed only as an optional future broker on the Data Sources page.

### What was added

- **Universe:** switched to the NSE NIFTY Total Market list (751 symbols, 744 with stored
  daily prices) with a NIFTY 50 fallback, plus five more indices, and crypto expanded from
  two to seven pairs. The full 3-year download added 484,328 daily bars and 2,295 corporate
  actions on this machine.
- **New data adapters and services:** Yahoo fundamentals-timeseries, AMFI NAVAll (via
  `portal.amfiindia.com`), NSE all-upcoming-issues IPO API, a provider registry
  (`app/adapters/data/providers.py`), and services for fundamentals, mutual funds, IPOs,
  discovery, universal search and AI explanation.
- **Migration `0006_research.sql`:** tables `fundamentals`, `mutual_funds`,
  `mutual_fund_meta`, `ipo_issues`.
- **Asset page additions:** real fundamentals and calculated ratios, annual and quarterly
  reported statements, corporate actions, shareholding "not available" note, peer table with a
  compare link, and an "Ask AI" block that answers 10 fixed questions. Every answer is split
  into Verified facts, Analytical interpretation, Model forecasts and Not available.
- **Compare:** 2 to 4 assets; price performance, volatility, drawdown, RSI/ADX/MACD/SMA,
  trend, fundamentals, valuation, profitability, growth, screen flags, AI view, risk plan,
  stored model forecasts and return correlation.
- **Discovery pages:** all stocks, ETFs, indices, crypto, gainers, losers, most active,
  trending, dividend stocks, high-growth, value, IPO and new listings, plus a Data Sources
  and Coverage page that shows live local counts and limits.
- **Universal search:** grouped results for instruments, sectors, mutual funds, IPOs and app
  pages, with recents (browser localStorage), trending tickers and quick links.
- **Script:** `scripts/refresh_research_data.py` (fundamentals, AMFI funds, NSE IPOs).

### Verified on the real database

- Fundamentals loaded for **744 of 744** target stocks, 0 errors.
- AMFI snapshot: **9,552 open-ended schemes**, NAV date 18-Dec-2026.
- NSE IPO list: **4** current/upcoming issues.
- Stored instruments with prices: **744 stocks, 3 ETFs, 6 indices, 7 crypto**.
- Screens from real fundamentals: value **196**, high-growth **495**, dividends **567**
  stocks. Rules are printed on each page. New-listings proxy returned **0** (no stored stock
  has a first bar inside 180 days); the official NSE IPO list is shown separately.
- Sample calculated ratios: TCS P/E 18.67, P/B 8.57, ROE 45.89%, dividend yield 4.41%;
  RELIANCE P/E 20.87, P/B 1.87, ROE 8.93%; HDFCBANK P/E 19.14, P/B 1.65, ROE 8.63%.
- TCS asset page in the preview browser: 10 Ask AI blocks, 21 ratio rows, 2 statement
  tables, 7 peer rows, compare link with peers. Searched "bank" (instruments, mutual funds,
  pages), opened stocks/value/dividends/movers/IPO/funds/coverage/compare/search pages and a
  fund detail page. Every network call returned 200 and the browser console had no errors.
- Real API checked with curl (token required): search, suggestions, discover, providers,
  mutual funds list and detail, IPOs, TCS asset page and TCS explain (action WATCH, 10
  answers).

### Bugs found and fixed

- AMFI URL redirected to `portal.amfiindia.com` and the HTTP client did not follow redirects;
  the NSE IPO endpoint redirected to `www.nseindia.in`. Fixed the AMFI URL, added the hosts
  to the allow list and enabled redirects for the IPO call.
- `screener_service._METRIC_CACHE` keyed only on instrument id and last candle time, so a
  second database with the same instrument id could get stale metrics. The key now includes
  the database path. Tests had exposed this.

### Checks

- `python scripts/dev_check.py`: 5/5 passed. **163 tests passed, coverage 86.34%**.
- `python -m ruff check app scripts tests`: clean.
- `node --check app/web/static/app.js`: clean.
- `python -m detect_secrets scan`: no findings.

### Limits (stated in the app)

- Prices are stored end-of-day bars from Yahoo Finance, not live intraday quotes.
- The stock universe is the NIFTY Total Market list at the last update, not every NSE-listed
  company. One list symbol (`DUMMYINXGN`) returned 404 from Yahoo and has no prices.
- Fundamentals come from Yahoo's free timeseries endpoint. Revenue, quarterly EPS, EBITDA
  margin and shareholding pattern were not returned and are shown as not available. Ratios
  are calculated by the app from reported numbers and the last close.
- Mutual funds: latest AMFI NAV only. No history, returns, expense ratio, holdings or AI
  rating. The AMFI source certificate fails local trust-store checks, so that one source is
  fetched with certificate verification disabled and the app says so.
- AI explanations are deterministic rule-based text over stored data, not a language model.
- AI Stock Picks were generated before the universe expansion (NIFTY 50 universe) and were
  not re-run over all 744 stocks in this update.
- Watchlist and portfolio actions from new discovery tables use the existing tested
  endpoints; they were not clicked one by one in the preview browser.

---

End of report. All numbers in this report come from the real runs stored in
`C:\Users\devgo\AppData\Local\Financer\financer.db` on 2026-12-19 unless marked as a test on a
temporary copy.
