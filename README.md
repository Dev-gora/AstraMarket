# AstraMarket

A local-first research and paper-trading app for Indian stocks, made for beginners.
It runs on your own computer. It has **no real order placement**. An optional Angel One
market-data login reads live prices only; it cannot place an order.

**All trading is simulated.** AstraMarket is a learning tool, not investment advice.
Forecasts can be wrong. A stop-loss is a plan, not a promise: a price gap can make a loss bigger.

## Requirements

- Python 3.11+ (this build was checked on Python 3.14 on Windows)
- Windows or Linux
- No API keys and no paid services
- Optional for model training: `scikit-learn`, `joblib`, `numpy`, `xgboost`
  (`python -m pip install -r requirements-ml.txt`)
- Internet access is needed only when you update market data, fundamentals or news

## Install

Windows (cmd or PowerShell):

```bat
scripts\install.bat
```

Linux or macOS (bash):

```bash
bash scripts/install.sh
```

Add `--dev` to install the development tools (pytest, ruff, import-linter, detect-secrets).
Manual install:

```bash
python -m pip install -e .
python -m pip install -e ".[dev]"
```

## Run

```bash
python -m app
```

The terminal prints the local address with a per-launch token:

```
Open this address in your browser: http://127.0.0.1:8810/?token=...
```

The server listens on `127.0.0.1` only. The data folder defaults to
`%LOCALAPPDATA%\Financer` on Windows and `~/.local/share/financer` on Linux.
Set `FINANCER_DATA_DIR` to change it. The data folder name and environment variable keep
their older names so existing local data keeps working. Do not put the data folder in a
cloud-synced folder.

## First steps with real data

The app starts empty. Fill it in this order:

```bash
# 1. Daily history for the NSE NIFTY Total Market stocks and 6 indices (about 8-12 minutes).
python scripts/update_data.py --years 3 --no-picks

# 1b. Reported fundamentals for stored stocks (about 5-8 minutes).
python scripts/refresh_research_data.py

# 2. Optional: Google News RSS headlines for stored stocks.
python scripts/refresh_news.py

# 3. Optional: train forecasting models and record the promotion decision.
python scripts/train_models.py

# 4. Open the app and press "Update market data" or "Refresh picks" on the Today page.
python scripts/refresh_picks.py
```

## What is in the app

The left menu has these items:

| Menu item | What it does |
|---|---|
| **Live** (home) | The live intraday screen. Market open or closed, data source, LIVE / DELAYED / REPLAY, last update time. Buy ideas and Sell / avoid ideas, most traded now, sector strength, the full F&O stock board, the idea log. Click a stock for 5-minute candles with order blocks, VWAP and the idea lines. Replay mode plays a saved session while the market is closed |
| **Today** | Market now: NIFTY 50 level and market state, top gainers and losers, most traded stocks, unusual volume, leading and lagging sectors, saved AI views, AI stock picks, your portfolio summary, watchlist, model status and latest news |
| **Stocks** | All Indian stocks with stored prices and filters. Tabs: All stocks, Screener, Compare, Watchlists, Track record |
| **Intraday and F&O** | Watching and paper-practice area for intraday and F&O. Clear risk warning and no option-buying tips. The live charts are on the Live screen |
| **My Portfolio** | Add your holdings and cash. See value, profit and loss, weights, sector mix, risk flags, holding actions (hold, reduce, exit) and cash ideas |
| **Learn and Practice** | Short guide, paper trading with virtual cash (buy, sell, stop-loss, target), and the track record of earlier ideas |

**Settings** (under the menu) holds the financial profile, market data status, backup export
and erase. **Settings → Advanced** holds Model Performance, Prediction History and Data
Sources.

Click any stock to open its page: price, day change, OHLC, volume, 52-week range, chart with
1M to Max ranges, AI view with explanation, forecasts and scenarios, indicators,
**Ask AI (10 questions)**, fundamentals, valuation ratios, annual and quarterly statements,
corporate actions, peer comparison, news and tone, related stocks and sector snapshot.
Charts on stock pages use stored daily bars. Intraday 5-minute charts are on the Live screen.

Global search (top bar) covers stocks, indices, sectors and app pages.

## What was removed in Phase 1

- Mutual funds, cryptocurrency and IPO pages, routes, services and tests were removed.
- The separate ETF, dividend, value, high-growth and indices pages were removed.
- Markets, gainers/losers, sectors and Market Lab were merged into Today.
- Screener, Compare and Watchlists now live under Stocks.
- Model Performance, Prediction History and Data Sources now live on one Advanced page.
- The product name is now AstraMarket. Internal names (Python package `financer`, database
  file `financer.db`, environment variable `FINANCER_DATA_DIR`, backup format id) were kept
  so existing local data keeps working.

## Live screen (the home page)

- The Live screen gets 5-minute and daily bars from the free Yahoo public feed and the NSE F&O
  list. It reads prices only. No real orders can be placed from it.
- To get live ticks, open **Live data source** at the bottom of the Live screen, add your Angel One
  API key, client code, MPIN and TOTP secret, and press **Test and save keys**. The app makes one
  login to check the keys, then saves them on this computer. It never shows them again.
- **Replay** plays a saved session minute by minute while the market is closed. A fresh clone
  has a small bundled sample of real sessions, so Replay works offline. Run
  `python scripts/fetch_replay_bars.py` on a trading day evening to save more sessions.
- Money rules on the Live screen:
  - Ideas need signal quality 55 or more out of 100 and reward-to-risk 1.5 or more **after** costs.
  - No new intraday entries after 2:45 PM IST. Open ideas get a notice to close before the
    broker square-off at about 3:15 PM.
  - The daily loss limit is 2% of your capital. When the paper idea log loses that much in a day,
    no new ideas show.
  - Every idea is marked **PRACTICE ONLY**. The rule is new and is not tested with real trades.
  - Every live idea and its result is saved in `live/ideas.json`. Replay ideas are not saved.
  - If the feed is old (more than 45 seconds), slow or failed, or the market is closed, new ideas
    are hidden and the screen says why.
- Buying / selling pressure is an **estimate** from the split of 5-minute volume on rising and
  falling bars. It is never a count of buyers or sellers.

The live engine is ported from [Market Lab](https://github.com/heysanjeevv/market-lab) under the
MIT License. The licence notice is kept in `app/live/LICENSE_market-lab.txt` and at the top of each
ported file. Layout, colours and all text on the screen are AstraMarket's own.

## Data sources and limits

| Data | Source | Notes |
|---|---|---|
| Daily OHLCV for Indian stocks | Yahoo Finance chart API (`SYM.NS`) | Unofficial public endpoint; daily bars only. Universe: NSE NIFTY Total Market list (751 symbols) |
| NIFTY 50 and 5 more indices | Yahoo Finance (`^NSEI`, `^NSEBANK`, `^CNXIT`, `^NSMIDCP`, `^CRSLDX`, `^NSEMDCP50`) | Used as benchmark and market state |
| Fundamentals | Yahoo Finance fundamentals-timeseries | Reported statements; missing items stay empty |
| News headlines | Google News RSS | Title, source, date and link; rough keyword tone |
| Corporate actions | Yahoo chart events | Dividends and splits as stored |
| Live prices (default) | Yahoo Finance + NSE public data | Free feed, labelled **DELAYED**: a few seconds behind NSE, updates every 4 to 12 seconds |
| Live ticks (optional) | Angel One SmartAPI market data | You add your own keys on the Live screen. They stay on this computer (file `settings.json`, owner-only). Labelled **LIVE** only after a real tick arrives |
| Replay bars | Bundled sample (real Yahoo 5-minute bars, 4 sessions) and your saved bars | Labelled **REPLAY**. No network needed |

Every price on the stock pages is **end of day**. The Live screen labels its prices **LIVE**
(own Angel One ticks), **DELAYED** (free public feed) or **REPLAY** (saved bars). A data quality check runs at insert
time. Source status is shown in Settings and Data Sources.

## AI view, models and honesty rules

- An AI view blends only check groups that have real data (technical, market context, news
  tone, and a model only if it passed promotion).
- Conviction, confidence and scores are **not** a chance of profit.
- No word like "guaranteed" is used. A probability is shown only when the model passed its
  calibration check.
- A model becomes ACTIVE only when it beats simple baselines on unseen test data and earns a
  positive net return after cost estimates. Today no model is active.
- Every saved pick and forecast is append-only and scored later against later bars.

## Costs and paper trading

- Paper orders are simulated market orders at the latest stored close (or a price you give).
  Stop, target 1 and target 2 can be attached on a BUY.
- Paper trading uses the same Indian equity cost model as the rest of the app.
- Default risk per trade is 1% of your capital.

## Project layout

```
app/
  core/        pure logic: money, costs, indicators, risk, decision, analysis, paper,
               backtest, ledger, features, ml, replay, sentiment, portfolio
  adapters/    SQLite database and data adapters (NSE, Yahoo, Yahoo fundamentals,
               Google News, guarded HTTP client, providers)
  services/    scan, paper, risk, backup, demo, market_data, news, model, ai, replay,
               profile, screener, fundamentals, explore, search, explain, picks
  live/        Live screen engine ported from Market Lab (MIT, see app/live/LICENSE_market-lab.txt):
               feed, market, smc, structure, replay, brokers, prices, ideas, service, sample/
  web/         index.html, static/app.js (single-page app), static/live.js, static/styles.css
  main.py      local FastAPI server and API endpoints
scripts/       install/run helpers, dev_check, fixture_manifest, update_data,
               refresh_research_data, refresh_news, train_models, replay, refresh_picks,
               fetch_replay_bars
config/        default_settings.json, cost_presets.json, settings.sample.json (no secrets)
docs/          short notes: architecture, data limits, rules and risk
tests/         synthetic fixtures only, no network
```

## Tests and checks

```bash
python scripts/dev_check.py        # compile, fixtures, ruff, import-linter, pytest+coverage
python -m pytest -q                # tests only
node --check app/web/static/app.js # syntax check for the UI script
```

Tests never call the network. `detect-secrets` scan reports no findings.

## Roadmap

- **Phase 1 (done):** cut clutter, five-item menu, AstraMarket name, one Advanced page.
- **Phase 2:** new layout, dark default, ranked Today board, market map, stock page with
  candlestick chart, order block box, support, resistance and one BUY/WAIT/AVOID card.
- **Phase 3:** intraday bars, VWAP, opening range, order blocks, fair value gaps, structure
  breaks, liquidity sweeps, news flags, read-only broker import.
- **Phase 4:** backtests after costs and slippage against NIFTY 50; unproven ideas marked.
- **Phase 5:** optional Kronos experiment behind the same promotion gate.

## Configuration and privacy

- `config/settings.sample.json` is a clean example with no credentials.
- The only environment variable is `FINANCER_DATA_DIR` (optional, sets the data folder).
- The database is the only store. Backups never contain API keys or logs.
- Loopback-only server, per-launch token on every `/api/*` call (except health), host and
  origin checks, strict Content Security Policy, no CORS, no cookies, no analytics, no CDN.
