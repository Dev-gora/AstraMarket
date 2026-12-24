# Architecture (short)

- `app/core`: pure logic only. No network, no database, no web code.
  Money, costs, indicators, risk sizing, decision rules, analysis, paper ledger, backtest,
  features, ML training gate, replay scoring, sentiment, portfolio analytics.
- `app/adapters`: storage (`Database`, SQLite migrations) and data adapters
  (NSE lists, Yahoo chart, Yahoo fundamentals, Google News RSS, guarded HTTP client,
  provider registry). Adapters never import services or the app entry.
- `app/services`: one module per job (scan, picks, paper, risk, profile, screener,
  fundamentals, explore, search, explain, news, market data, model, replay, backup, demo).
- `app/web`: one page app (`index.html`, `static/app.js`, `static/styles.css`). No CDN,
  no inline script or style.
- `app/main.py`: FastAPI server on 127.0.0.1 only, per-launch token on `/api/*`
  (except `/api/health`), host and origin checks, strict security headers.

Import rules are enforced by import-linter in `pyproject.toml`.

Data flow: adapters fetch and parse -> services store in SQLite and compute -> API routes
return JSON -> the browser renders. No service places a real order.

## Live screen

- `app/live/` holds the intraday engine ported from Market Lab (MIT): `smc.py`, `structure.py`,
  `market.py`, `feed.py`, `replay.py` and `brokers.py` (Angel One market data only).
- `prices.py` keeps broker keys in `<data folder>/live/settings.json` (owner-only), calls the one
  login, reads the tick websocket and masks secrets in errors. It has no order methods.
- `ideas.py` holds the money rules and the idea log. `service.py` builds the Live screen payload
  for live and replay frames, the chart data and the source status.
- `app/web/static/live.js` draws the screen: top bar, idea cards, most traded, sectors, F&O board,
  idea log, data source panel and the canvas 5-minute chart. The page polls
  `/api/live/snapshot` every 4 seconds. Replay uses `/api/live/replay`.
- No CDN, no inline script or style: the page keeps the strict content security policy.
