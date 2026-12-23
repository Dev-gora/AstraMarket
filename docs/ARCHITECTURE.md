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
