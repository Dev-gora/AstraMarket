# Financer

A local-first investment research and paper-trading app for Indian markets. It covers NIFTY Total Market
stocks, three NSE ETFs, six NSE indices, seven crypto pairs and about 9,552 AMFI mutual fund schemes, with reported fundamentals and an AI explanation on every asset page. It adds
an AI analysis layer, daily forecasts, a historical replay, portfolio intelligence, watchlists
and screening on top of the existing ledger and paper-trading core.

**All trading is simulated. The app has no real-order code path and no broker connection.**
It is a learning tool, not investment advice. Forecasts can be wrong.

## Requirements

- Python 3.11+ (this build was checked on Python 3.14 on Windows)
- Windows or Linux
- No API keys and no paid services
- Optional for model training: `scikit-learn`, `joblib`, `numpy`, `xgboost`
  (`python -m pip install -r requirements-ml.txt` or `python -m pip install -e ".[ml]"`)
- Internet access is needed only when you update market data or news

## Install

Windows (cmd or PowerShell):

```bat
scripts\install.bat
```

Linux (bash):

```bash
bash scripts/install.sh
```

Add `--dev` to install the development tools (pytest, pytest-cov, Hypothesis, ruff,
import-linter, detect-secrets). Add `--lock` to install exact core versions from
`requirements-core.lock`.

Manual install:

```bash
python -m pip install -e .
python -m pip install -e ".[dev]"   # development and tests
python -m pip install -r requirements-ml.txt   # model training and forecasts
```

## Run

```bat
scripts\run.bat
```

```bash
bash scripts/run.sh
```

Or run `python -m app.main` directly. `python -m app --version` prints the version and data
folder and exits. The terminal prints the local address with a per-launch token:

```
Open this address in your browser: http://127.0.0.1:8810/?token=...
```

The server listens on `127.0.0.1` only. The data folder defaults to
`%LOCALAPPDATA%\Financer` on Windows and `~/.local/share/financer` on Linux.
Set `FINANCER_DATA_DIR` to change it. Do not put the data folder in a cloud-synced folder.

## First steps with real data

The app starts empty. Fill it in this order:

```bash
# 1. Download daily history for the NIFTY Total Market universe (751 symbols), extra indices,
#    ETFs and crypto (Yahoo Finance) and NSE constituents/sectors. Takes about 8-12 minutes.
python scripts/update_data.py --years 3 --no-picks

# 1b. Load research data: reported fundamentals for all stored stocks (about 5-8 minutes),
#     AMFI mutual fund NAVAll snapshot (about 9,552 open-ended schemes) and NSE IPO list.
python scripts/refresh_research_data.py

# 2. Optional: fetch Google News RSS headlines for all instruments (about 1-2 minutes).
python scripts/refresh_news.py

# 3. Optional: train forecasting models and record the promotion decision.
python scripts/train_models.py

# 4. Optional: run the historical replay (uses stored models; about 30 seconds).
python scripts/replay.py

# 5. Open the app and press "Run AI scan" on the Dashboard (takes about 30 seconds).
#    Step 1 also refreshes AI Stock Picks automatically. To refresh picks only:
python scripts/refresh_picks.py
```

`scripts/update_data.py` accepts `--years N` (default 10), `--only SYMBOL` and `--no-picks`.
The same actions are available as buttons in the UI: **Update market data**, **Run AI scan**,
**Train models**, **Run replay**, **Refresh picks**.

The demo dataset from earlier phases is still there: in the UI, **Settings & Profile** has
the backup and erase tools, and demo data is clearly labelled `DEMO_SYNTHETIC`. Real and demo
data never mix in the same instrument row.

## What is in the app

Left navigation, in order:

| Section | What it does |
|---|---|
| Dashboard | AI Stock Picks block first (market now, today's best ideas, buying setups, stocks to avoid, portfolio attention, why the AI suggests them), then NIFTY 50 level and market regime, your portfolio summary, saved AI views, top gainers/losers, watchlist, sector performance, model status, latest replay, latest news |
| AI Stock Picks | Daily stock-discovery and recommendation engine on the stored NSE universe: 12 categories, BUY/WATCH/HOLD/REDUCE/EXIT/AVOID calls, conviction, thesis, entry range, stop, targets, R:R after costs, holding period; filters for horizon, risk, sector, type, action, confidence and price range. Full details page per pick |
| Pick Performance | Permanent tracking record: active and settled picks, win rate, average return and loss, R:R achieved, results by strategy, holding period and market condition, separate AVOID-call record |
| Indian Markets | Index snapshot, movers, sector performance, volatility and market internals from stored daily bars |
| All Stocks | Every supported NSE stock with stored prices (744), not only AI picks. Filters (search, sector, price, sort) and links to compare and watchlist |
| ETFs | Three NSE ETFs (NIFTYBEES, GOLDBEES, JUNIORBEES) with real daily prices |
| Mutual Funds | Real AMFI NAVAll snapshot: search and filter about 9,552 open-ended schemes by name, fund house, category and plan; detail page shows latest NAV and clearly listed missing data |
| Indices | Six NSE indices tracked with real daily bars (NIFTY 50, BANK NIFTY, NIFTY IT, NIFTY NEXT 50, NIFTY 500, NIFTY MIDCAP 50) |
| Cryptocurrency | Seven major coins (BTC, ETH, SOL, XRP, BNB, DOGE, ADA) in USDT. Prices are daily closes from Yahoo; paper trades use CoinDCX-style costs |
| IPO & New Listings | Current and upcoming NSE IPO list (4 at last refresh) plus a new-listing proxy from recent first stored bars |
| Gainers, Losers & Trending | Top gainers, top losers, most active (traded value) and a transparent trending score, with filters and sorting |
| Dividend Stocks | Stocks with cash dividends in the last 12 months, ranked by yield |
| High-Growth Companies | Stocks with positive profit and reported profit growth (rule stated on the page) |
| Value Stocks | Stocks passing clear P/E, P/B and ROE checks on reported data (rule stated on the page) |
| Compare Stocks | Select 2 to 4 assets and compare price performance, risk, technicals, fundamentals, valuation, profitability, growth, AI views, model forecasts and correlation |
| Data Sources & Coverage | Live local counts of what is stored, each provider with access notes and limits, and the full coverage-limits list |
| Watchlists | Default watchlist plus your own lists; add or remove assets |
| Portfolio / Holdings | Add your real holdings and cash. Shows value, P&L, weights, sector and market mix, concentration and risk flags, health grade, diversification score, underperformers, holding actions (hold/reduce/exit) and new-purchase ideas as two separate lists, and a cash suggestion. INR and USDT are kept separate (no FX rate is assumed) |
| AI Intelligence | Latest saved AI views with label, score, confidence, coverage, rule and explanation; active model list |
| Market Screener | Filters on market, type, sector, AI label, change, RSI, volume, trend, 52-week distance and more. Saved quick screens. Compare two assets |
| Sector Analysis | Sector performance (1 day, 1 month, 1 year), counts, leaders and laggards |
| Market Lab | Market regime, multi-timeframe leaders/laggards, unusual price and volume moves, volume leaders, breakouts, moving-average structure, pairwise comparison |
| News & Sentiment | Stored Google News headlines per asset with a rough keyword tone label and the sentiment page |
| Paper Trading | Two virtual accounts (INR and USDT), simulated market orders with optional stop, target 1 and target 2, position plan updates, fills, realised P&L, equity |
| Prediction History | Append-only live recommendations with outcomes, model forecast history, and historical replay predictions |
| Model Performance | Active models, forecast accuracy from saved forecasts, comparison of every model version, promotion log with reasons, train and replay buttons |
| Settings & Profile | Financial profile (cash INR/USDT, protected savings, risk tolerance), market data status, source health, quality checks, holdings list, backup export, erase all |

Click any asset to open its page: price, day change, OHLC, volume, 52-week range, volatility,
drawdown, canvas price chart with 1M/3M/6M/1Y/3Y/5Y/Max ranges, SMA 20, SMA 50 and volume
bars, AI assessment with explanation, forecasts and scenarios, performance table, technical
indicators, volume analysis, **Ask AI (10 questions)**, fundamentals, valuation ratios,
annual and quarterly statements, corporate actions, shareholding note, peer comparison, news
and tone, related assets and sector snapshot. The chart uses stored daily bars only;
intraday timeframes are not loaded.

Global search (top bar) covers stocks, ETFs, indices, crypto, sectors, mutual funds, IPOs and
app pages. It shows grouped results, recent searches (stored in your browser), trending
tickers from real stored activity and quick links. Enter opens the first result; "See all
results" opens a full search page.

## Investment discovery and research

- **Universe:** NIFTY Total Market constituent list from NSE (751 symbols, 744 with stored
  daily prices). This is broader than the AI picks universe used earlier, and every stock page
  works even if the AI never picked it. It is not every NSE-listed company; see the Coverage page.
- **Own data-provider layer:** `app/adapters/data/` holds one adapter per source and
  `providers.py` lists every provider, its data, access method and limits. Groww is NOT
  required and NOT integrated; it is only listed as an optional future broker.
- **Fundamentals:** Yahoo Finance fundamentals-timeseries (reported annual income items,
  balance items, cash flow, shares; quarterly net income and equity). Ratios (P/E, P/B, ROE,
  debt/equity, EV/EBITDA, dividend yield, growth) are calculated by this app from reported
  numbers and the last close. Revenue, quarterly EPS, EBITDA margin and shareholding pattern
  are not returned by this source and are shown as "not available"; no values are estimated.
- **Mutual funds:** AMFI NAVAll file. Latest NAV only; historical NAV, returns, holdings,
  expense ratio and fund ratings are not loaded and the page says so.
- **IPOs:** NSE all-upcoming-issues API (current and upcoming issues only).
- **AI explanation on every asset:** `GET /api/assets/{id}/explain` answers the 10 questions
  (why moving, worth buying, why bullish/bearish, risks, over/under-valued, chart, future
  scenarios, peer comparison, portfolio suitability, why BUY/HOLD/SELL/WATCH). Each answer
  separates **Verified facts**, **Analytical interpretation**, **Model forecasts** and items
  **not available**. It is deterministic and rule-based, not a language model: every sentence
  comes from stored data or stated rules, and missing data is named.
- **New endpoints:** `/api/search` (upgraded, grouped), `/api/search/suggestions`,
  `/api/discover?view=...`, `/api/assets/{id}/explain`, `/api/assets/{id}/fundamentals`,
  `POST /api/assets/{id}/fundamentals/refresh`, `/api/mutual-funds`,
  `POST /api/mutual-funds/refresh`, `/api/mutual-funds/{code}`, `/api/ipos`,
  `POST /api/ipos/refresh`, `/api/providers` (includes live coverage counts), and a richer
  `/api/compare`. All require the launch token like the other API routes.

## AI Stock Picks (active discovery)

Open **AI Stock Picks** in the left menu, or use the block at the top of the Dashboard.
The engine scans every supported NSE stock with stored daily bars and the existing shared
scanner (`scan_service.run_scan` → `ai_service.analyse_instrument`). No list of picks is
hardcoded.

How a call is made (pure rules in `app/core/picks.py`, service in `app/services/picks_service.py`):

- **BUY** needs zero blockers: blended score ≥ 45, confidence ≥ 55, technical ≥ 50, a second
  independent group ≥ 20 (market context, news or ML), RSI 45–70, an intact uptrend stack,
  ADX ≥ 20, reward:risk ≥ 1.8, stop 0–10% below price, market regime not DOWNTREND, news not
  NEGATIVE, and price in the upper half of its 52-week range. One failed check blocks the BUY.
- **WATCH** when the score is ≥ 15 and confidence ≥ 50, or price is near support, but a BUY
  check is missing (for example RSI over 70).
- **AVOID** when the AI label is IGNORE, the score is ≤ −15, or technical strength is very
  weak against the index.
- Neutral stocks are skipped. The app never forces a fixed number of BUYs or fills the
  screen. If no setup passes, it says so.
- **Conviction (0–100)** is an agreement score across confidence, evidence strength, R:R and
  coverage. It is not a probability of profit. Model confidence is shown separately.
- **Costs:** brokerage, taxes and slippage come from the shared cost model. Downside and
  R:R are shown after cost estimates. A stop-loss is a planned exit level, not a cap: gaps
  can fill lower, and the UI says so.
- **Categories** (each pick has one primary strategy; horizons are not mixed inside a
  category): Today's Best Opportunities, Short-Term Trading, Swing Trading, Delivery
  Investment, Long-Term Investment, Breakout, Momentum, Undervalued, Dividend, Near
  Support, Stocks to Avoid, Existing Holdings Requiring Attention.
- **Not available, and shown as such:** Undervalued Stocks (no P/E, P/B or book value data)
  and the market-cap filter. Fundamental quality reads "Not loaded". Kronos deep-learning
  forecasts are not integrated; stored research forecasts are shown but do not change the
  score unless a model passed promotion (none has).
- **Data freshness:** EOD_DAILY. Prices are stored end-of-day bars, not live quotes. When
  stored bars are newer than the last pick run, the page shows a refresh warning.

Tracking and history:

- Every run stores a `pick_runs` row and permanent `stock_picks` rows. `stock_picks`,
  `pick_updates` and `pick_outcomes` are append-only (database triggers block UPDATE and
  DELETE). Old picks are never edited or removed, including failures.
- After each run, open picks are evaluated against later stored bars: first target hit →
  success, stop hit → failure (stop checked first when both touch one bar), horizon end →
  result at the last close, with MFE, MAE, gross and net return after costs and R-multiple.
  AVOID calls are reviewed after about 20 sessions (right if price fell) and are tracked
  separately. Holding actions are for reference only and not in the setup win rate.
- A new run keeps an unchanged pick as-is. If action, strategy, tracking kind or a stop or
  target level (over 2%) changes, a new pick is stored with `previous_pick_id` and the old
  one gets a SUPERSEDED update and outcome. If a stock no longer matches any rule, its open
  pick gets a DROPPED update and a CLOSED outcome.
- **Pick Performance** shows totals, active picks, win rate on settled setups, average
  return and loss, R:R achieved, and breakdowns by strategy, holding period and market
  regime, plus the method notes (not a backtest, not real trades, small samples are noisy).

Refresh: `python scripts/refresh_picks.py` (scan + picks), `--evaluate-only` to track
without scanning, `POST /api/picks/refresh`, or the button in the UI. `update_data.py` and
`POST /api/data/update` (without `--limit`) run the picks refresh after new bars arrive.

API: `GET /api/picks` (filters `strategy`, `action`, `horizon`, `risk`, `sector`, `q`,
`min_confidence`, `min_conviction`, `min_price`, `max_price`, `limit`),
`GET /api/picks/performance`, `GET /api/picks/strategies`, `GET /api/picks/{pick_id}`,
`POST /api/picks/refresh`, `POST /api/picks/evaluate`.

## Data sources and what is real

| Data | Source | Notes |
|---|---|---|
| Daily OHLCV for supported stocks | Yahoo Finance chart API (`SYM.NS`) | Unofficial public endpoint; adjusted closes; daily bars only. Universe: NIFTY Total Market list |
| NIFTY 50 and five more indices | Yahoo Finance (`^NSEI`, `^NSEBANK`, `^CNXIT`, `^NSMIDCP`, `^CRSLDX`, `^NSEMDCP50`) | Used as benchmark and index pages |
| ETFs (NIFTYBEES, GOLDBEES, JUNIORBEES) | Yahoo Finance (`*.NS`) | Three liquid NSE ETFs |
| Crypto (7 pairs) | Yahoo Finance (`*-USD`) | BTC, ETH, SOL, XRP, BNB, DOGE, ADA. Coin history is USD, treated as approximately USDT. Paper instrument keeps the CoinDCX venue |
| Fundamentals (stocks) | Yahoo Finance fundamentals-timeseries API | Reported annual and quarterly statements; missing items stay empty |
| NIFTY Total Market list and sectors | NSE `ind_niftytotalmarket_list.csv` (fallback NIFTY 50) | Current members only; survivorship bias applies |
| Mutual fund NAVs | AMFI NAVAll (`portal.amfiindia.com`) | Latest NAV only; certificate verification disabled for this source because the local trust store fails on it |
| IPO list | NSE `all-upcoming-issues` API | Current and upcoming issues at refresh time |
| Corporate actions | Yahoo chart events | 688 dividends and 32 splits stored as reference data |
| News headlines | Google News RSS search | Title, source, date and link; no full article text |
| Sentiment tone | Keyword lexicon (positive/negative words) | Rough and transparent; not an NLP model and not a forecast |

Data quality is checked at insert time (row counts, gaps, duplicates, non-positive prices)
and stored in `data_quality_reports`. Source status is shown in **Settings & Profile**.

## How the AI view works (and its limits)

An AI view is a decision-table label with a plain explanation. It blends only the check
groups that have real data:

| Group | Coverage for stocks / crypto | Status |
|---|---|---|
| Technical (trend, momentum, volume, RSI, MACD, ADX, 52-week position) | Yes / Yes | Real daily bars |
| Market context (NIFTY 50 trend and relative strength) | Yes / Yes | Real index bars |
| News and sentiment | Yes / Yes | Real headlines, rough keyword tone |
| ML forecast | Yes / Yes | Only when a model passed the promotion gate; today none has |
| Fundamentals (earnings, P/E, debt, book value) | No / n/a | Not loaded. The app says so and does not show estimates |

That gives 60% coverage for stocks and 75% for crypto. Confidence cannot exceed coverage by
more than 10 points, so a BUY needs more groups than are available today. On real data the
scan produced **WATCHLIST 33, NO TRADE 17, IGNORE 6** and no BUY. That is the honest result.

The asset page keeps three things separate: stored market data, model forecasts, and the
AI opinion. Probability numbers are shown only when the model's test calibration error is
8% or less and the test set has at least 100 rows.

## Forecasting models, promotion, replay

- Features are built only from bars up to each date (causal): returns, moving-average
  distances, RSI, MACD, ADX, ATR, volume z-score, range position and relative strength.
- Split: train up to 2022-12-31, validation 2023-2024, test from 2025-01-01.
- Candidates: logistic regression and gradient-boosted trees (xgboost when installed),
  for horizons 1, 5 and 20 sessions, stocks and crypto.
- A candidate becomes ACTIVE only if on the unseen test set it beats the majority and
  momentum baselines on accuracy, has a lower Brier score than the majority baseline, earns
  a positive average net return after cost estimates, and has at least 100 test rows.
- **Result on 2026-12-19 real data: all 6 candidates were REJECTED** and the reasons are
  stored in the promotion log. Unpromoted research models still produce labelled forecasts
  ("research, not promoted") in the asset page, Prediction History and replay, but they do
  not change the AI score, coverage or confidence.
- Replay walks stored history from 2025-01-01, step 5 bars, horizon 5 sessions, with no
  look-ahead and cost estimates (stocks 0.30%, crypto 0.60% round trip). It reports hit
  rate, direction accuracy, average and median net return, positive-net rate, MFE and MAE.
  **Latest run: 5,136 forecasts, hit rate 46.26%, direction accuracy 43.63%, average net
  return -0.1586%, median -0.2783%.** No edge is shown. The app says this plainly.

Limitations of the models: only daily bars, no fundamentals, no order-book or intraday data,
a small universe (50 stocks + 2 crypto pairs) and a short test period. More data and better
features would be needed before any model deserves to be called active.

## Costs and paper trading

- Cost presets: India equity delivery and CoinDCX spot. Cost estimates for model tests and
  replay: 0.30% round trip for stocks, 0.05% for the index, 0.60% for crypto.
- Paper orders are simulated market orders filled at the latest stored close (or your given
  price). Optional stop, target 1 and target 2 can be attached on a BUY; use **Update stop
  or target** to change them later.
- DP charge is applied on every sell fill (not once per scrip per day). Multiple partial
  sells of one stock on the same day overstate DP by about Rs 15.93 each.

## Project layout

```
app/
  core/        pure logic: money, costs, indicators, risk, decision, analysis, paper,
               backtest, ledger, features, ml, replay, sentiment, portfolio
  adapters/    SQLite database + migrations 0001-0006, data adapters
               (NSE, CoinDCX, Yahoo, Yahoo fundamentals, AMFI, Google News, guarded HTTP client, providers)
  services/    scan, paper, risk, backup, demo, market_data, news, model, ai, replay,
               profile, screener, fundamentals, mutual_fund, ipo, explore, search, explain
  web/         index.html, static/app.js (single-page app), static/styles.css
  main.py      local FastAPI server and API endpoints
scripts/       install/run helpers, dev_check, fixture_manifest, live_smoke,
               update_data, refresh_news, train_models, replay, refresh_research_data
config/        default_settings.json, cost_presets.json, settings.sample.json (no secrets)
tests/         163 tests; synthetic fixtures only, no network
```

## Tests and checks

```bash
python scripts/dev_check.py        # 5 stages: compile, fixtures, ruff, import-linter, pytest+cov
python -m pytest -q                # tests only
node --check app/web/static/app.js # syntax check for the UI script
```

`dev_check` passed all 5 stages on 2026-12-19: **163 tests passed, total coverage 86.34%**
(minimum 60%). Tests never call the network. `detect-secrets` scan reports no findings.
Optional live parser check (writes nothing):

```bash
python scripts/live_smoke.py 2026-12-16
```

## Configuration

`config/settings.sample.json` is a clean example with no credentials. Copy it to your data
folder if you want to change defaults. The only environment variable is
`FINANCER_DATA_DIR` (optional, sets the data folder). The per-launch token is printed in the
address and is not stored in the database or backups.

## Security and privacy

- Loopback-only server, per-launch token on every `/api/*` call (except health), host and
  origin checks, strict CSP (`style-src 'self'`, no inline scripts or styles), no CORS,
  no cookies, no analytics, no CDN.
- The database is the only store. Backups contain the local SQLite file plus manifest and
  README, never API keys. Restore and erase tools: export and erase are in the UI.
- The app is a personal learning tool. Market data from Yahoo Finance and Google News is
  used for personal, non-commercial purposes only; those sources are unofficial and may change.

## Not built or not verified

See `PHASE_2_COMPLETION_REPORT.md` for the full, honest status. Short list:

- No complete Groww-level coverage: the app is standalone and needs no Groww account, but the
  stored universe is the NSE NIFTY Total Market list (744 stocks with prices of 751 symbols),
  not every NSE-listed company. No live intraday quotes, no order book, no shareholding
  pattern, no revenue or quarterly EPS (not returned by the free fundamentals endpoint), and
  mutual funds have latest NAV only. No Kronos model integration. The Coverage page shows live
  counts and limits.
- AI Stock Picks were last generated on the earlier NIFTY 50 universe and were not re-run
  over the full 744-stock universe; use "Refresh picks" (about 5-10 minutes) to update them.
  Every stock page, discovery list, comparison and AI explanation already covers all 744 stocks.
- No active ML model (all candidates rejected on test data). The shared AI scan gives no BUY
  labels on current data; the AI Stock Picks layer can still give a BUY only when all of its
  independent checks pass (today: BSE, LT, EICHERMOT, TECHM out of 50 scanned stocks).
- Holdings Requiring Attention only lists stocks that are added in Portfolio. The real
  database on this machine has no holdings added, so that list is empty until holdings exist.
- No broker connection, no real trading, no Groww API integration.
- UI was checked in the local preview browser (all views load, no console errors, watchlist
  toggle and search checked). Forms for profile, holdings, paper orders and backup were
  verified through the API and automated tests on a copied database, not by mouse clicks in
  the preview browser. Responsive layout at narrow widths was not checked.
- Linux and Python 3.11 were not re-run for this platform build (Phase 0 passed on both
  earlier for the smaller code base).
