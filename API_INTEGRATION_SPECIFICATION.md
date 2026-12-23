# API_INTEGRATION_SPECIFICATION — Data Sources, Adapters, Limits, Licensing, and Fallbacks

Version: 1.0
Date: 2026-12-17
Status: Draft for design review
Companions: `MASTER_REQUIREMENTS.md` (section 5), `TECHNICAL_ARCHITECTURE.md` (sections 6, 20), `DATABASE_SCHEMA.md`, `HISTORICAL_BACKTESTING_SPECIFICATION.md` (sections 5, 6), `AI_MODELS_SPECIFICATION.md`

Facts in this document were checked against public documentation and provider pages in December 2026. Providers change prices, limits, endpoints, and terms without notice. Every adapter therefore carries a `checked_on` date, a `terms_note`, and a health check, and the App shows the latest verification date in Settings → Data Sources. This is not legal advice; users must follow each provider's terms.

---

## 1. Purpose and binding rules

This document specifies how the App connects to outside data: which sources are used for each data type, how they are authenticated, their limits, what history they provide, their licence terms, what happens when they fail, and which alternatives exist. The App is local-first, personal, non-commercial, and beginner-first.

Binding rules:

1. **Free first, no purchases.** The App must work fully with free sources and must never require a paid subscription, trial, or card. The App never buys subscriptions, never asks for payment details, and never enables a paid feature by itself. Optional sources that need the user's own account (for example Upstox) stay off by default and are the user's own choice. No paid data source is integrated in v1.
2. **No real trading.** No adapter places real orders. Groww and CoinDCX **trading** endpoints and private account endpoints are out of scope. Paper trading is simulated locally (see `PAPER_TRADING_SPECIFICATION.md`). Optional user keys, where supported, are used for data read only; CoinDCX public market data needs no key at all.
3. **Modular adapters.** Every source is one adapter behind the same interfaces (`MarketDataPort`, `FundamentalsPort`, `NewsPort`, `CorporateActionsPort`, `InstrumentMasterPort`, and related data ports). No engine or UI module calls a network host directly. Adding or removing a source changes only its adapter and the source configuration; it never changes the engines. Each adapter declares its capabilities, limits, auth needs, and terms note.
4. **One canonical model.** Adapters convert provider payloads into canonical records (instruments, bars, fundamentals snapshots, corporate actions, news items) with provenance: source name, source record id, fetch time, known-at time, and a parse version. Engines see only canonical records.
5. **Local and private.** Downloaded data stays in the user's local database. The App does not redistribute, publish, or share data, and backups are for personal portability only (see section 6). News is stored as headline, source, link, published time, and a short snippet only. Full article text is never stored.
6. **Polite and within limits.** Every adapter obeys its rate budget through one shared `RateLimiter` (token bucket per source) and a quota tracker. Requests use a clear User-Agent, exponential backoff with jitter on 429/5xx, and honor `Retry-After`. No login-only page is ever scraped and no paywall is bypassed.
7. **Honest labels.** Every value carries its source, timestamp, and quality flags. Unofficial sources are labelled "unofficial" (for example Yahoo). Delayed quotes carry a DELAYED badge. Unverified provider details are marked "verify at runtime" and tested; the App never claims data is official when it is not.
8. **Offline works.** After download, analysis, backtests, replay, paper trading, and reports work with no network. Network is needed only for new data, first-time model download, and news refresh.

---

## 2. Architecture: ports, adapters, and data priorities

### 2.1 Adapter contract
Every data adapter implements:

| Element | Requirement |
|---|---|
| `source_id` and `display_name` | Stable id (for example `nse_bhavcopy`, `coindcx_public`, `yahoo_unofficial`) |
| `capabilities` | Which canonical datasets it provides (daily bars, intraday bars, quotes, index series, fundamentals, corporate actions, news, instrument master, crypto market rules) and for which markets |
| `auth` | `NONE`, `OPTIONAL_KEY`, or `USER_KEY` with detail (section 4); public sources must work with no key |
| `rate_policy` | Requests/min or sec, burst, per-day/month quota, max page size, concurrency = 1 per source by default |
| `terms_note` | Short plain summary, commercial-use flag, attribution text, redistribution permission (`NO_REDISTRIBUTION` for every source in this document) |
| `checked_on` | Date of last verification against provider docs |
| `allowed_hosts` | Exact hostnames for the source allow-list (`config/source_allowlist.json`); the HTTP layer rejects all other hosts |
| `fetch(...)` | Builds requests, handles pagination, returns canonical raw records |
| `parse(...)` | Pure functions from payload to canonical DTOs; unit-tested on local fixtures; no network |
| `validate(...)` | Row checks (missing fields, high < low, negative volume, timezone, duplicate timestamps, extreme jumps); bad rows go to quarantine with reasons |
| `health_check()` | Lightweight call that verifies reachability, auth (if any), and schema shape |

All adapters share: HTTP client with timeout, cache (`http_cache` with content hash and TTL/ETag where supported), `SourceError(kind, retryable, retry_after, plain_message)`, error mapping, and `source_health` updates. Tests run only on fixtures and never access the live network.

### 2.2 Data types and canonical outputs
| Data type | Canonical record | Notes |
|---|---|---|
| Instrument master | Symbol, name, market, exchange, ISIN (stocks), pair code (crypto), status, listing date, tick size, quantity step, minimum order value, sector/industry, aliases | Dated effective versions; symbol/name changes stored as aliases |
| Bars (candles) | instrument, timeframe, open time (UTC), open, high, low, close, volume, turnover (if given), source, adjusted flag, flags | Stored in Parquet with manifest; daily primary |
| Quotes (optional) | instrument, last price, change, volume, quote time, delay seconds, source | Delayed badge; only used when fresh |
| Index series | index id, date, open/high/low/close (and total-return close where given), source | Benchmark and market context |
| Corporate actions | instrument, action type (SPLIT, BONUS, DIVIDEND), ratio or amount, ex-date, record date, announcement date, source | Drives adjustment and portfolio events |
| Fundamental snapshot | instrument, period end, statement basis (standalone/consolidated), accounting standard, reported values (revenue, expenses, profit, EPS, debt, equity, cash flow, etc.), filing/known-at time, source URL, XBRL hash, parse version | Only stored with a true filing time; never backdated |
| News item | id (hash), instrument matches, headline, source publisher, url, published_at (known-at), fetched_at, snippet, language, query, sentiment version later | No full text; dedupe by URL or near-identical headline |
| Crypto market rules | pair code, base/quote, status, tick size, min/max quantity, quantity step, minimum notional (if given) | From CoinDCX market details |

### 2.3 Source priority chains (free first)
| Data type | Primary | Secondary / cross-check | Optional fallback (labelled) |
|---|---|---|---|
| Stock daily bars, corporate-action-adjusted series | NSE bhavcopy archive (official) | BSE bhavcopy CSV (cross-check) | Opt-in Yahoo (unofficial) for adjusted/intraday; optional Upstox API (user's free account) for deep intraday/daily |
| Stock index history (benchmark, market context) | NIFTY Indices daily index CSV (official) + NSE index files | Yahoo index symbols (`^NSEI`) for convenience with label | Optional Upstox |
| Stock intraday bars | None free from exchanges | — | Yahoo (very short history, labelled limited); optional Upstox API (from Jan 2022 for minutes) |
| Stock quotes (delayed) | Yahoo delayed quote only when the user enables Yahoo (labelled DELAYED) | — | None in v1 (Groww deferred; no paid source) |
| Stock corporate actions | NSE corporate actions (JSON/CSV/RSS) | BSE corporate actions CSV | Yahoo events as a flag only |
| Fundamentals | NSE Integrated Filing / financial results XBRL with broadcast time | BSE XBRL filings with submission date | User CSV import (P2); Yahoo fundamentals displayed separately, never used as point-in-time input |
| Crypto bars, tickers, market rules | CoinDCX public API (no key) | CoinGecko Demo (365 days, attribution) | Binance public API/archive for long daily history (non-commercial; verify reachability); CoinMarketCap Basic (1 year) |
| News headlines | NSE RSS (announcements/results/actions) + publisher RSS (Economic Times, Mint) + Google News RSS search | GDELT DOC API (metadata only) | Finnhub free (key), Marketaux free (key), GNews free (key), user news import CSV/JSON |
| Exchange calendar | NSE/BSE published holiday lists (stored version) | Official year calendars | Internal bundled calendar file |

### 2.4 Fallback rules
- Fallback runs only when the primary fails (error, empty file, missing range) or lacks a capability (for example intraday history). The record and UI show the actual source; a fallback is never silent.
- Official data is preferred. If the official source and a fallback disagree on a daily close by more than 0.5% (after adjusting for corporate actions), the conflict is logged, the instrument shows a data-quality warning, and the official value is used with a `SOURCE_CONFLICT` flag.
- The engine uses one chosen series per instrument-timeframe-range (a pinned "series selection" stored with data versions), not a mix of sources inside one series. Adjusted series are computed locally from raw prices plus stored corporate actions, so they are stable and reproducible.
- A fallback never bypasses a rate limit, login, or paywall.

---

## 3. Source catalogue

Each entry gives: what it is used for, access and authentication, price and free tier, limits, history, licence and redistribution, and our decision.

### 3.1 Groww (Groww Trading API / Groww Cloud)
**What it is.** An official developer API from Groww (base `api.groww.in`) covering Indian equities (NSE/BSE cash) and derivatives (F&O), with modules for Instruments, Orders, Smart Orders (GTT/OCO style), Portfolio, Margin, Live Data, Historical/Backtesting, and User Profile. MCX/commodities are not available.

| Topic | Facts (checked December 2026) |
|---|---|
| Prerequisite | A Groww account plus an active Trading API plan. The API is not open without it. |
| Pricing | Free trial: ₹0, includes authentication, instruments, orders, smart orders, portfolio, margin endpoints — **excludes Live Data and Historical/Backtesting**. Monthly ₹499 + GST; yearly ₹4,999 + GST (about ₹417/month). The App never buys this. |
| Historical data | `GET /v1/historical/candles` with 1-minute to 1-month intervals. Docs say data from 2020; marketing text mentions "up to 3 months" for historical data in one bundle and intraday limited to the last 3 months. **Treat the exact depth as unconfirmed.** The older `/v1/historical/candle/range` endpoint is deprecated. |
| Live data | `GET /v1/live-data/quote`, `/ltp`, `/ohlc` — snapshot quotes, up to 50 instruments per call; real-time. Requires paid plan. |
| Authentication | Access token (expires daily 6:00 AM) or API key + secret/TOTP to create a token. Auth endpoint: 5 req/s, 30/min, **150 requests per 24 hours**. Order placement requires a whitelisted static IP (SEBI retail-algo rule); not needed for data-only use. |
| Rate limits (per category) | Orders 10/s and 250/min; Live Data 10/s and 300/min; non-trading 20/s and 500/min; WebSocket up to about 1,000 instruments per subscription; 25 modifications per order; 5 sessions per user. |
| Public free asset | **Instrument master CSV** (`growwapi-assets.groww.in/instruments/instrument.csv`) is public with no login or plan (about 140k rows including NSE/BSE/MCX instrument metadata). Metadata only, no prices. |
| Sandbox | No sandbox environment is documented; do not assume one. |
| Licensing | Groww Terms of Use grant a limited licence for using Groww services only and prohibit copying, reproducing, redistributing, publishing, or entering platform content into a database. Personal use is contemplated; redistribution is not. |
| Recent changes | Historical Data API and expiries (Oct 2025); option chain (Nov 2025); User Profile (Dec 2025); deprecation of the old range endpoint. |

**Decision (revised by documentation review RV-API-01).**
- **Not integrated in v1.** No Groww adapter, no Groww key fields, and no Groww health check ship. No App feature depends on Groww, and the free trial excludes live and historical data, so Groww was never a free-data fallback.
- **Why:** Groww's terms prohibit copying, reproducing, or entering platform content into a database, while the App's core design stores every downloaded price locally (SQLite and Parquet). An optional adapter therefore cannot comply with both the terms and the App's own data model. The free public instrument master CSV is also Groww platform content and is not imported for the same reason.
- **Never used:** order placement, smart orders, holdings/portfolio endpoints, or any private trading endpoint. The App has no real-money path (see `PAPER_TRADING_SPECIFICATION.md`).
- **Deferred:** if Groww publishes terms that allow local personal storage, a display-only (non-persistent) adapter could be considered at P2 with its own licence review. It is out of scope for the roadmap.

### 3.2 CoinDCX
**What it is.** An Indian crypto exchange (FIU-IND registered) with public market-data REST and WebSocket endpoints, plus private trading/account endpoints. The App uses **public market data only**, with no API key.

| Topic | Facts (checked December 2026) |
|---|---|
| Base hosts | `api.coindcx.com` (for example `/exchange/ticker`, `/exchange/v1/markets`, `/exchange/v1/markets_details`, `/market_data/candles`, `/market_data/trade_history`, `/market_data/orderbook`) and `public.coindcx.com`. |
| Authentication | **Public market data needs no key.** Private endpoints (orders, balances) need an API key + secret with HMAC-SHA256 signature. No read-only keys exist. **Never used by this App.** Since **28 October 2026** new private API keys must be IP-bound (existing keys had to be regenerated). This does not affect public market data. |
| Market data endpoints | Ticker for all markets; markets and `markets_details` (tick size, quantity step, min/max quantity, min notional); candles `GET /market_data/candles?pair=B-BTC_USDT&interval=1d&limit=...&startTime=...&endTime=...`; recent trades (limit max 500); order book depth (values 1, 5, 10, 20, 50, 100, 200). |
| Candles | `limit` default 500, **max 1,000 per call**; `startTime`/`endTime` in milliseconds; results arrive in **descending** time order (reverse before storing). Intervals: `1m`, `5m`, `15m`, `30m`, `1h`, `2h`, `4h`, `6h`, `8h`, `1d`, `3d`, `1w`, `1M` — the docs body lists fewer intervals than the help page; **verify at runtime and store only intervals the API accepts**. |
| History depth | **Not documented.** Paginate backwards with `endTime`/`startTime` until the API returns no new data; the earliest available date per pair is discovered at runtime and displayed. Do not promise full history from listing. |
| Rate limits | Docs FAQ: general **16 requests/second, 960 requests/minute**. Older help/error page still mentions **100 requests/minute**. The App enforces the stricter limit: **100 requests/minute**, one request at a time with spacing. No separate published public-data quota was found; treat the general limit as applying. |
| WebSocket | Socket.IO endpoints (`stream-spot.coindcx.com`); public channels for trades, order book, candles (1m/15m/1h/1d), current prices. Not required for the App (polling is enough); no published message-rate limit. |
| Fees and sandbox | Public API access is currently free of charge; CoinDCX reserves the right to charge later. No public sandbox/test environment is documented. |
| Licensing | CoinDCX API Terms: restricted, revocable licence; **no redistribution, display, or dissemination of market data or data/charts/analytics derived from it to any third party**. Platform terms allow personal, non-transferable use only. Local single-user use fits; sharing or hosting data does not. |
| Market scope | Spot pairs. **v1 uses USDT-quoted pairs only** (for example `B-BTC_USDT`) for analysis, paper trading, backtests, and default universes, matching the USDT practice account. INR-quoted pairs (`I-BTC_INR`) and futures are out of scope for v1 (review RV-API-02). |

**Decision.**
- **Primary crypto source, enabled by default, no key.** Used for: pair master and market rules (tick size, quantity step, minimums), daily and intraday candles (paginated), tickers (for mark prices and display; labelled with time), and recent trades if needed.
- Backfill job discovers history depth per pair and records it; stored data is immutable and deduplicated.
- Health check uses the markets endpoint. A 429 or repeated 5xx pauses the source with backoff and shows a plain message; fallback is CoinGecko (section 3.4) with a visible source label.
- **Never used:** private keys, balances, orders, deposits/withdrawals. The App cannot trade on CoinDCX.

### 3.3 Historical stock market data (India)

#### 3.3.1 NSE India official archive files (primary)
| Topic | Facts (checked December 2026) |
|---|---|
| Daily bhavcopy (current format) | CM-UDiFF Common Bhavcopy final: `https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_YYYYMMDD_F_0000.csv.zip` — one CSV per trading day with all cash-market securities (symbol, series, ISIN, OHLC, previous close, turnover, volume, trades). Verified working back to **2 January 2024**. Use this for all current dates. |
| Legacy bhavcopy | `https://nsearchives.nseindia.com/content/historical/EQUITIES/YYYY/MON/cmDDMONYYYYbhav.csv.zip` — the older per-day format for earlier years (third-party probes reach about 2010; the legacy file pattern returns 404 for dates after **5 July 2024**). **Date range must be tested at runtime**; the App stores the exact range it could fetch. |
| Delivery data | `https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_DDMMYYYY.csv` — prices plus deliverable quantity and delivery percentage; verified from 2020 onward in third-party probes. Useful for liquidity and delivery-based context, optional. |
| Historical format change | NSE discontinued the old "CM – Bhavcopy" and "Common Bhavcopy" files from **8 July 2024** (circular 62424, 12 June 2024); the UDiFF format replaced them. The adapter must handle both formats by date. |
| Authentication | None for `nsearchives.nseindia.com`; a normal browser-like User-Agent is required. No login, no key. |
| Frequency | **End-of-day only.** Exchange intraday history is a paid NSE Data product; there is no free official intraday archive. |
| Rate limits | NSE publishes no numeric quota for archive access. The App uses conservative spacing: 1 request per 1–2 seconds with jitter, one worker, and no parallel fetching. |
| Terms | NSE Terms of Use restrict copying, storing, reproducing, or distributing content without prior written permission. NSE's Data Sharing Policy for Research and Analysis (list updated 28 July 2025) names bhavcopy archives, security-wise price-volume, historical index data, and FII/DII data among publicly available data. Local, private, non-commercial use with attribution fits best; **redistribution or public hosting needs an NSE licence**. |
| Also available | NSE all-reports page (`nseindia.com/all-reports`), symbol master `EQUITY_L.csv` (with ISIN, listing date, lot, face value), SME list, `symbolchange.csv`, `namechange.csv`, ETF lists. |
| Undocumented JSON endpoints | `/api/corporate-announcements`, `/api/corporates-corporateActions`, `/api/corporate-board-meetings`, `/api/event-calendar` answered in late 2026 with date filters, but they need browser headers/cookies and are fragile. The old `/api/historical/cm/equity` returned **404 in January 2026** and is not used. Treat JSON endpoints as **optional, best-effort, non-critical**; prefer official CSV/RSS. |

#### 3.3.2 NIFTY Indices (official index history)
- `niftyindices.com/reports/historical-data` provides daily/monthly CSV downloads of historical index values (OHLC), P/E, P/B, dividend yield, and total-return index values; daily reports and constituent CSV files (for example `nsearchives.nseindia.com/content/indices/ind_nifty50list.csv`) are also published.
- Free, official, end-of-day, no key. Rates: conservative spacing.
- Terms: NIFTY Indices disclaimer prohibits reproduction or transmission without written permission; use for products needs a licence. Local benchmark use is the intended personal-use case.
- Used for: NIFTY 50 benchmark series, market context regime features, index constituent lists.

#### 3.3.3 BSE India
- **Bhavcopy CSV:** `bseindia.com/markets/marketinfo/BhavCopy` offers the latest and historical daily bhavcopy (Equity UDiFF CSV such as `BhavCopy_BSE_CM_0_0_0_YYYYMMDD_F_0000.CSV`), no key. Used as a **cross-check** of NSE closes and for BSE-only instruments (rare in scope).
- **Corporate filings (free web):** announcements, financial results, corporate actions, shareholding pattern, board meetings, XBRL filings with submission dates, and CSV downloads on BSE pages.
- **Terms:** BSE website policy allows viewing/printing/downloading for personal, non-commercial, or educational use; copying, republishing, or distributing needs written permission. Automated collection is restricted without consent; keep request rates very low, prefer official download links, and treat BSE as secondary.
- Historical EOD products are paid (BSE sells EOD data since 1990); not used.

#### 3.3.4 Yahoo Finance via `yfinance` (unofficial fallback, OFF by default; review RV-API-03)
- Package `yfinance` (Apache-2.0 code licence) reads Yahoo endpoints for `.NS`/`.BO` tickers, indices (`^NSEI`, `^NSEBANK`), quotes, and fundamentals. No key.
- **Terms:** Yahoo's Terms of Service prohibit automated collection without permission and redistribution. There is no official Yahoo Finance API. Because of this, the adapter is **off by default**: the user may turn it on in Settings → Data Sources after reading a plain terms note. When enabled it is used only as a **labelled unofficial local fallback** for convenience data (adjusted daily series, indices, delayed quotes, limited intraday), with the source shown on every value. No P0 feature depends on Yahoo (NSE bhavcopy, NIFTY Indices, and CoinDCX cover the P0 data needs).
- **Limits:** no published quota. Blocks appear after about 100 rapid requests and clear in about 30 seconds; `YFRateLimitError` on HTTP 429. Since **September 2026** Yahoo refuses chart requests without a session cookie, which recent `yfinance` versions handle. The App spaces calls (1 request per 2 seconds with jitter), caches, and backs off on 429.
- **History:** daily history is long (years to decades per ticker); 1-minute bars about the last 30 days and 5-minute bars about 60 days; intraday cannot extend past the last 60 days. Adjusted closes agreed within 1% with exchange data for about 97% of the 50 most-traded NSE names in an independent 2026 check; misses came from ticker renames and adjustment conventions.
- **Data quality:** no filing dates for fundamentals; adjusted series may change over time. The App stores raw prices and corporate actions locally and computes its own adjusted series (technical architecture 6.2).

#### 3.3.5 Other stock-data services checked
| Service | Free tier | India coverage | History | Verdict |
|---|---|---|---|---|
| **Upstox API** (official broker API; user's own free account) | Free API with an Upstox account; no exchange licence needed for private use per its API Usage Policy; local storage/retention allowed; no redistribution | NSE/BSE | Historical candles v3: minutes/hours from Jan 2022; days/weeks/months from Jan 2000; one-request windows up to 1 decade for daily | **Optional alternative** for deep daily history and intraday timing. Needs an Upstox trading account and API keys; off by default; read-only use; never places orders |
| **Alpha Vantage** | 25 requests/day; compact daily only (last 100 bars); full history, adjusted daily, intraday, and Company Overview are premium-only | BSE symbols such as `RELIANCE.BSE` exist in docs; NSE not verified | Limited on free | **Not used by default**; optional key allowed only for a small data check; cannot support a stock universe |
| **Twelve Data** | 8 credits/min, 800/day | **NSE requires Grow+ (paid)** | — | Not usable free for India |
| **EODHD** | 20 calls/day; 1 year of EOD; no fundamentals on free | India exchange unclear (NSE code appears in the v2 exchange list; ticker format to be verified) | 1 year on free | **Not relied on**; optional key only; coverage must be verified by the user's health check |
| **Stooq** | Free key now required (CAPTCHA); personal use only | No verified NSE/BSE coverage | Bulk files | Not used |
| **Tiingo** | 50/hour, 1,000/day, 500 symbols/month | US/China only | — | Not used for India |
| **Nasdaq Data Link** | Keyed free datasets exist | No free Indian equity dataset found | — | Not used |
| **Zerodha Kite Connect** | Paid (about ₹500/month); free "Personal" plan has no market data | NSE/BSE | — | Not used (requires payment) |

#### 3.3.6 Stock data decision
1. Download daily bhavcopy for every trading session from NSE archive (UDiFF for dates from 2 Jan 2024; legacy format for earlier dates where available), spaced and cached. This is the official EOD series that feeds engines, backtests, paper fills, and valuation.
2. Cross-check a sample (or all) sessions against BSE bhavcopy; flag differences above 0.5%.
3. Use Yahoo only when the user enables it (OFF by default) for: adjusted daily convenience check, index convenience, and limited intraday windows for replay/entry timing, always labelled unofficial and limited. Engines prefer exchange data where present.
4. Use NIFTY Indices files for benchmark and constituent history.
5. Offer optional Upstox (user's own account, read-only) for users who want deeper intraday or daily history. Off by default; never required. Groww is deferred (section 3.1).

### 3.4 Cryptocurrency market data

CoinDCX public API is the primary source (section 3.2). The table below covers the alternatives checked in December 2026.

| Source | Auth and free limits | History | Licence / redistribution | Verdict |
|---|---|---|---|---|
| **CoinDCX public API** | No key; general limit stated as 16 req/s and 960/min in docs FAQ, older page says 100/min; App enforces **100 req/min** and 1,000 candles per call | Undocumented depth; paginate by time; spot pairs `B-BTC_USDT` and INR pairs | No third-party redistribution or display; personal use; fees currently none | **Primary**: pairs, rules, candles, tickers, mark prices |
| **CoinGecko API** (Demo key) | Free Demo key (`x-cg-demo-api-key`): **100 calls/min, 10,000 calls/month**; keyless public API about 5 calls/min shared per IP; no card needed | Daily/hourly history for the **last 365 days** only on Demo; OHLC above 30 days is 4-day granularity; full history from 2013 needs a paid plan | **Attribution required** ("Data provided by CoinGecko") on all plans; Demo is a trial/testing tier, no redistribution or resale; caching discouraged beyond 24 hours | **Secondary / fallback** and for market context (global market cap, dominance, trending, coin metadata). Used with attribution and a visible source label |
| **Binance public API and archive** (`data.binance.vision`) | No key; **6,000 request weight/min per IP**; klines weight 2, max 1,000 candles per request; archive has monthly and daily ZIP/CSV files; 429 then 418 IP ban (minutes to days) on abuse | **Long daily history from 2017** (BTC/USDT; altcoins from listing) | Live API personal, revocable licence. **Historical archive files are CC BY-NC-SA 4.0** — non-commercial only (personal study, non-monetised education, non-commercial open source), attribution and ShareAlike, no hosting or redistribution. Binance is FIU-IND registered and says it serves Indian users; API host reachability from India must be tested at runtime | **Optional long-history source** for crypto backtests of BTC/USDT and major pairs, **non-commercial only**, off until the user enables it after reading the licence note. Not used for live signals when CoinDCX has the pair |
| **CoinMarketCap Basic** | Free key: **15,000 credits/month, 50 calls/min**; keyless public endpoints also exist with limits | **1 year daily**, 1 month intraday | Pricing/FAQ say Basic includes commercial use with attribution; the commercial API terms page conflicts (paid plan / personal end-user wording). Treat as personal non-commercial until confirmed in writing | Not used by default; optional fallback with attribution |
| **Kraken public API** | No key; about 1 request/second; OHLC returns only about the **last 720 candles** | Not suitable for long backfill via API | Personal benefit only; commercial use needs permission | Not used |
| **Coinbase public API** | No key; 10 req/s per IP (burst 15); candles max 300 per request | Limited by paging; incomplete where no ticks | Market Data Terms (Aug 2026): personal/research only, no redistribution or derived works; AI/ML training prohibition added | Not used |
| **CoinCap** | Key required; free tier listed as **500 credits/month, 5 calls/min** (older docs page says 4,000 credits — conflicting) | Claims history to 2010 but bulk backfill is impractical on the quota | Personal/non-profit licence; no redistribution | Not used |
| **CCXT library** | MIT-licensed open-source library with a unified `fetchOHLCV` for 100+ exchanges | Depends on exchange | Library licence does not change exchange data terms | Not required. **CoinDCX is not supported by CCXT**, so the App uses its own CoinDCX adapter. CCXT may be used internally for optional Binance/CoinGecko-style extras, but adds a dependency without benefit in v1 |

**Crypto decision and chain.**
1. CoinDCX public API: pair list, market rules, candles (all stored pairs), tickers. No key; strict 100 requests/minute budget; pagination by `endTime`/`startTime`; descending output reversed.
2. CoinGecko Demo (optional user key): fallback for candles when CoinDCX fails and for market context (global market cap, dominance). Attribution displayed on every screen that uses it. At most a few calls per scan cycle to stay far below 10,000/month.
3. Binance public archive/API (off by default, non-commercial licence shown): optional long-history download for research backtests when the user wants 2017+ history for BTC/USDT and major pairs. The report states the source, and symbols not on CoinDCX are used only for research, not for recommendations.
4. CoinMarketCap / Kraken / Coinbase / CoinCap: documented alternatives, not integrated unless a user enables an optional key (P2).

### 3.5 Financial fundamentals (India)

#### 3.5.1 NSE Integrated Filing – Financials (primary, point-in-time)
- **Change:** SEBI's circular of 31 December 2024 created the **Integrated Filing (Financials)** in XBRL form, applicable from the quarter ended **31 December 2024**. Filing results as PDF was discontinued from **1 April 2025**. From **3 January 2026** the single filing system (one exchange to the other) applies to Integrated Filing (Financials).
- **Pages:** `nseindia.com/companies-listing/corporate-integrated-filing` (newer quarters) and `nseindia.com/companies-listing/corporate-filings-financial-results` (older), with CSV export, XBRL links, and **broadcast date/time**.
- **Machine-readable endpoint:** the NSE `integrated-filing-results` JSON endpoint answered in November 2026 with tens of thousands of filings and the newest filing same-day. The older `corporates-financial-results` JSON endpoint still answers but returned only the quarter ended 31 December 2024 in a third-party test — a stale-data trap. The adapter must use the newer endpoint and verify freshness on every run.
- **Known-at time:** the broadcast/filing date and time is the point-in-time stamp. The App stores it and never uses the period end date as the known-at date.
- **Parsing:** XBRL files are parsed locally (taxonomy tags for revenue, expenses, profit, EPS, assets, liabilities, cash flow, standalone vs consolidated, audit qualification flags). Each snapshot stores the source URL, XBRL content hash, filing time, period end, basis, and parser version.
- **Access:** no key; browser-like headers; conservative spacing. NSE terms: personal non-commercial use with attribution; redistribution needs permission.

#### 3.5.2 BSE XBRL filings (cross-check)
- `bseindia.com/corporates/xbrldetails` exposes an **XBRL submission date**; financial results and corporate announcements pages offer CSV downloads.
- Used as a cross-check and second source for filing dates. BSE terms are stricter (no reproduction/redistribution); automated collection without consent is restricted. Very low request rate, official download links only, secondary priority.

#### 3.5.3 Company master, sectors, corporate actions (free, official)
| Data | Source | Notes |
|---|---|---|
| Stock master | NSE `EQUITY_L.csv` (symbol, company name, series, listing date, paid-up value, market lot, ISIN, face value), SME list, ETF list | Free, official; refresh weekly |
| Renames and symbol changes | NSE `symbolchange.csv`, `namechange.csv` | Essential to avoid broken tickers and for survivorship honesty |
| Sector/industry | NSE Indices Industry Classification (macro sectors, sectors, industries, basic industries) and classification PDF | Stored per instrument with effective date where available |
| Corporate actions (split, bonus, dividend) | NSE corporate actions page (purpose, face value, ex-date, record date; CSV and RSS `nsearchives.nseindia.com/content/RSS/Corporate_action.xml`), optional JSON endpoint, BSE corporate actions CSV | Used for adjusted prices, backtests, paper holdings |
| Index constituents | `nsearchives.nseindia.com/content/indices/ind_nifty50list.csv` and similar index lists from NIFTY Indices | Historical membership changes are limited; survivorship warning applies (backtest spec 6.3) |
| Board meetings / announcements | NSE RSS feeds (announcements, board meetings, results, insider trading) | Event flags with known-at time |

#### 3.5.4 Other fundamentals sources checked
| Source | Free? | Point-in-time filing date? | Verdict |
|---|---|---|---|
| Yahoo Finance via `yfinance` (`info`, statements) | No key, unofficial | **No filing dates**; quality uneven | Display-only optional field, **never used for recommendation scoring or backtests** |
| Alpha Vantage fundamentals | Company Overview and statements are paid/premium; free key is 25 calls/day with compact prices only | No | Not usable free for India |
| Financial Modeling Prep | 250 calls/day, **US data only**; India needs a paid global tier | Has filing dates on paid | Not used |
| EODHD fundamentals | **Excluded from free plan**; standalone fundamentals are a paid product | — | Not used |
| Screener.in | No API (support page says no APIs); terms: personal, non-commercial transitory viewing only; data licensed from CMOTS; CSV export needs Premium | No API | Not scraped; user may manually export for personal notes only, not as an adapter |
| Tickertape | No public API; terms restrict to personal non-commercial use; unofficial JSON endpoints exist but are not sanctioned | No | Not used |
| Moneycontrol | No API; terms forbid putting content into a machine-readable database or redistributing | No | Not used |
| SEBI corporate filings page | Link directory only; no dataset | — | Not a data source |
| User CSV import (P2) | User's own data | User supplies timestamps if available | Allowed, labelled `user_import`, versioned batch |

#### 3.5.5 Fundamentals decision and honest limits
- Primary path: NSE Integrated Filing XBRL (from quarter ended December 2024) plus older NSE financial-results filings for earlier quarters where the filings page provides XBRL/PDF-derived data; parse locally into canonical snapshots with broadcast time.
- Coverage is **incomplete by nature**: not every company files clean XBRL in every period, older periods are sparser, and parsing errors happen. Every fundamental field shows its source, period, filing time, and parse version. Missing or old data (last filing older than 180 days) lowers coverage and confidence exactly as the live rules require (`MASTER_REQUIREMENTS.md` 5.3); the engine never fills in numbers.
- **No point-in-time fundamentals means no backtest scoring of the fundamental engine before the covered period.** Backtest reports state the fundamental coverage for their range; the engine runs with low-coverage penalty where data is missing, never with future fundamentals.
- No third-party fundamentals aggregator is scraped. The App relies only on official filings and user imports.

### 3.6 Financial news

#### 3.6.1 Free sources checked
| Source | Access, limits | History | Personal use vs redistribution | Verdict |
|---|---|---|---|---|
| **NSE RSS feeds** (`nseindia.com/static/rss-feed`) | Free, no key; announcements, corporate actions, board meetings, financial results, insider trading; no documented rate limit | Current rolling feed | NSE copyright: view/print/download for personal, non-commercial or educational use with acknowledgement; no redistribution | **Primary official news/events source** (company announcements, results, actions) |
| **Economic Times RSS** (`economictimes.indiatimes.com/rss.cms`) | Free, many official feeds (markets, top stories); headlines and excerpts; no documented limit | Rolling recent items | Personal use permitted; no aggregation, hosting, or distribution without consent | **Enabled by default** (personal use), attribution and links |
| **Mint / LiveMint RSS** (`livemint.com/static/rss`) | Free official feeds; headlines and brief descriptions | Rolling recent items | Terms: feeds are for individuals in newsreaders for personal non-commercial use | **Enabled by default** (personal use), attribution and links |
| **Google News RSS** (`news.google.com/rss/search?q=...`) | No key; unofficial search endpoint; about 100 latest items per query; no deep archive; polling more than about once per 15–30 minutes triggers 429/503 | Recent only | Google News terms: display only in a personal feed reader for personal, non-commercial use; no public display or republishing | **Optional, OFF by default (user enables it; review RV-API-03)**, one query per instrument per 15+ minutes, cached; see 3.6.3 |
| **Business Standard RSS** | Official feed list; some feeds return 403 in tests | Recent | No express RSS licence; terms prohibit reproduction/redistribution without consent | Not enabled by default; optional with warning |
| **Moneycontrol RSS** | Official RSS page has no working list; feeds stale since 2024 or return 403/410 | — | Restrictive | **Not used** |
| **Yahoo Finance RSS** | Undocumented endpoint; Yahoo terms bar automated collection and redistribution | — | Restrictive | **Not used** |
| **GDELT DOC API** (`api.gdeltproject.org`) | Free, no key; default window last 3 months; up to 250 records/query; practical spacing 1 request per 5 seconds; metadata, URL, title, domain only | 3 months default (timeline modes longer) | Unlimited use (academic/commercial/government) with citation and link to gdeltproject.org; article text remains publisher's | **Optional** market-context adapter, off by default; good for broad global/India event awareness |
| **Finnhub free** | Key required; 60 calls/min (30/s cap); company news free for 1 year plus real-time updates | 1 year company news | Personal use only; no redistribution | Optional, off by default (user key) |
| **Marketaux free** | Key required; 100 requests/day, 3 articles/request | Recent | Personal non-commercial; snippets and links only | Optional, off by default |
| **GNews free** | Key required; 100 requests/day, 10 articles/request, 12-hour delay, last 30 days, 250-character snippets | 30 days | Personal/evaluation use only | Optional, off by default |
| **NewsAPI.org Developer** | Key; 100 requests/day, 24-hour delay, 1-month history | 24-hour delayed, 1 month | **Development/testing only**, not even internal production use | **Not used** |

#### 3.6.2 What is stored and shown
- Stored per item: headline, publisher/source name, URL, published time (known-at, as given by the feed), fetched time, short snippet (from the feed only), query used, matched instruments with the matching rule, duplicate hash. **No full article text or images are stored; no article page is fetched for content.**
- Every news card shows the publisher name, publish time, and a click-through link to the original. The App never shows a headline as its own text.
- Sentiment is computed locally from the stored headline/snippet by the lexicon model (and optional FinBERT, off by default; see `AI_MODELS_SPECIFICATION.md`).
- Deduplication: same URL or near-identical headline within 48 hours is one item with multiple sources listed.

#### 3.6.3 News limits and decisions
- RSS feeds return only recent items (pages typically around 100 items, no deep archive). **News history for backtests is therefore only what was stored at the time, or imported by the user.** Backtests label ranges without stored news as `NEWS_WINDOW_UNAVAILABLE` (backtest spec section 5).
- Because Google News RSS is an unofficial endpoint intended for personal feed readers and carries borderline terms for a custom app, it is **OFF by default** and toggleable in Settings with a plain note. Official NSE and publisher RSS feeds provide the default news; the App never budgets on Google News being reachable.
- Polling schedule: NSE RSS and publisher feeds every 15–30 minutes during market hours and hourly otherwise; Google News queries one instrument per 15–30 minutes staggered; GDELT at most 1 request per 5 seconds; all cached in `http_cache` with hash and TTL. No parallel bursts.
- Optional keyed sources (Finnhub, Marketaux, GNews) are off by default, require the user's own free key, and are labelled with their limits. NewsAPI.org is not integrated because its free plan is development-only.
- GDELT is metadata-only; it is used for event context (for example, broad market or geopolitical event volume) and its citation is shown wherever it is used.

#### 3.6.4 News acceptance note
All news adapters must pass a test that no full-text article fetch occurs, that stored fields contain only allowed fields, that attribution and links appear in the UI, and that disabling a source removes it from future fetches without deleting already stored items.

---

## 4. Authentication, keys, and secrets

### 4.1 Authentication classes
| Class | Sources | How it works |
|---|---|---|
| **No key (default)** | NSE archive/files/endpoints, NIFTY Indices, BSE pages/files, CoinDCX public API, CoinGecko keyless (very small limits), NSE RSS, Economic Times RSS, Mint RSS | Nothing stored; requests use a clear User-Agent `Financer/1.0 (local personal use; contact: local user)` and browser-like headers only where the host requires them for normal access (NSE archive) |
| **No key, OFF by default (user enables)** | Google News RSS, GDELT, Yahoo (unofficial) | No key stored; the user turns each on in Settings after a plain terms note; every value is labelled with its source |
| **Optional free key (off by default)** | CoinGecko Demo, Alpha Vantage, EODHD, CoinMarketCap, Finnhub, Marketaux, GNews | User creates a free account at the provider, pastes the key in Settings → Data Sources, runs the health check; the App stores it in the OS secure store |
| **Optional account (off by default, user's own)** | Upstox (free account with API credentials); Zerodha not supported; Groww not integrated in v1 | User enters credentials; read-only data endpoints only; health check explains account requirements and limits |
| **Never used** | CoinDCX private/trading endpoints, Groww order/portfolio endpoints, any broker order placement | No code path exists; tests assert that order endpoints are never referenced |

### 4.2 Secret storage and handling rules
1. Keys and tokens are stored only in the OS secure store (Windows Credential Manager via `keyring`; encrypted fallback file protected by the OS user profile). They are never written to SQLite, logs, crash reports, exports, or backups by default. Backup manifest states "no API keys included".
2. Keys are shown masked in Settings; the user can replace or delete them at any time. A health check shows only success/failure and plain error text, never the key.
3. No token, key, or signature is ever logged in HTTP debug logs; the HTTP client redacts `apikey`, `token`, `api_key`, `X-AUTH-*`, and authorization headers.
4. Upstox access tokens (if the user enables Upstox) expire daily; a scheduled refresh job runs only when Upstox is enabled and the user supplied a refreshable credential method. Token failures show "account or token problem", never a raw provider error alone. Groww has no token refresh job because it is not integrated in v1.
5. CoinDCX private keys are **not requested or accepted** by the App. Optional Upstox keys are used only for read-only historical candle endpoints; the app never calls order APIs.
6. Users are warned not to paste keys into shared backups, screenshots, or chat. The App never sends keys to any host except the provider's own API host in the allow-list.
7. Deleting a key removes it from secure storage immediately; pending jobs for that source stop with a plain message.

### 4.3 Acceptance criteria
- AC-AU-01: With no keys at all, the default source set (NSE, NIFTY Indices, CoinDCX public, BSE, NSE/ET/Mint RSS) completes a full data refresh; health shows PASS for each available source. Google News RSS and Yahoo appear as OFF optional sources, not as failures.
- AC-AU-02: A saved key appears masked in Settings and never appears in SQLite, logs, `http_cache`, or a backup archive (test scans files).
- AC-AU-03: Optional sources are off by default; enabling one without a key shows a plain setup message and keeps other sources working.
- AC-AU-04: No Groww adapter, key field, allow-list host, or health check exists in v1 (static scan); the optional Upstox health check without keys shows a plain setup message and does not fail other sources.
- AC-AU-05: Static and runtime tests confirm no code references CoinDCX private endpoints, Groww order/portfolio endpoints, or any real-order endpoint.
- AC-AU-06: Deleting a key stops that source's jobs and removes it from secure storage; no key remains in memory after restart.

---

## 5. Rate limits, quotas, budgets, and retry policy

### 5.1 Effective budgets enforced by the App (conservative, below provider limits)
| Source | Provider limit (checked Dec 2026) | App-enforced budget | Page/size rule |
|---|---|---|---|
| NSE archive (bhavcopy, master, corporate actions) | None published | 1 request per 1–2 s with jitter; 1 worker; pause on 403/429 | One file per request; daily bhavcopy is one file per session |
| NSE JSON endpoints (optional) | None published | 1 request per 3 s; max 100 requests/hour; best-effort only | Used only for corporate announcements/actions if RSS/CSV miss |
| NIFTY Indices CSV / index files | None published | 1 request per 2 s | One index file per request |
| BSE pages/CSV | None published; automated collection restricted | 1 request per 3 s; only on fallback/cross-check | Sample cross-checks, not bulk crawling |
| Yahoo (yfinance) | No published quota; blocks after about 100 rapid requests | 1 request per 2 s with jitter; max 300 requests/hour; backoff on 429 | Batch tickers only through yfinance's built-in batching; cache 12 h for quotes, long TTL for EOD |
| CoinDCX public API | Stated 16 req/s and 960/min; older error page says 100/min | **100 requests/minute**; 1 request at a time; spacing ≥ 650 ms; max 1,000 candles per call | Paginate by `endTime`/`startTime`; reverse descending results |
| CoinGecko Demo (optional key) | 100 calls/min, 10,000/month | 10 calls/min; 500/month soft cap; keyless: 5 calls/min | Cache 24 h for market context; candles only for fallback |
| Binance (optional, non-commercial) | 6,000 weight/min per IP; klines weight 2 | 600 weight/min; 100 ms spacing; archive files preferred for bulk | Max 1,000 candles per kline call; archive ZIPs for long history |
| Alpha Vantage (optional key) | 25 requests/day | 20 requests/day | Compact daily only; core stock engines never depend on it |
| CoinMarketCap (optional key) | 15,000 credits/month, 50 calls/min | 12,000 credits/month soft cap; 10 calls/min | Cache long |
| EODHD (optional key) | 20 calls/day, 20/min | 15 calls/day | Health check and small checks only |
| Upstox (optional, user account) | 50 req/s, 500/min, 2,000 per 30 min | 5 req/s, 100/min | Read-only historical candles; one-decade windows for daily |
| Groww Trading API (not integrated in v1; facts kept for reference only) | Orders 10/s + 250/min; Live Data 10/s + 300/min; non-trading 20/s + 500/min; auth 150/24 h | Not applicable (no requests are made) | Not applicable |
| Google News RSS | Not official; 429/503 on aggressive polling | 1 query per 15–30 min per instrument; max 60 queries/hour; max 150/day | Cache 30 min; one instrument per query |
| NSE RSS / ET RSS / Mint RSS | None published | Poll every 15–30 min; 1 request per feed per cycle | ETag/hash cache |
| GDELT (optional) | No published limit; practical 1 per 5 s | 1 request per 5 s; max 100/day | 250 records per query |
| Finnhub (optional key) | 60 calls/min | 30 calls/min; max 2,000/day | Cache company news 1 h |
| Marketaux / GNews (optional keys) | 100 requests/day each | Shared under 80 requests/day total | Small fallback only |

Where provider pages conflict, the App enforces the lower figure. The source configuration stores the provider-stated limits and the enforced budget separately, so a user can raise the enforced budget after verifying the provider's current terms.

### 5.2 Budget manager rules
1. **Token bucket per source** shared by all workers, plus a **persistent quota counter** per source per day/month (stored in SQLite, reset per provider's stated reset time, usually midnight UTC or provider-local). A job asks the budget manager before every request; when the budget is near (≥ 90%), only high-priority requests are allowed (user-triggered refresh, missing data for an open position) and background backfill pauses.
2. **Priority order when budgets are tight:** (1) data needed for today's scan of user's watchlist/holdings; (2) current paper positions and open recommendations; (3) scheduled maintenance; (4) historical backfill; (5) optional context. This order is implemented as job priorities in the queue.
3. **Retry policy:** on HTTP 429/503 honor `Retry-After`; otherwise exponential backoff with jitter, base 1 s, cap 60 s, max 4 attempts. HTTP 401/403/404 are not retried as-is: 401/403 → auth/permission message, 404 on an archive date → mark as holiday (after calendar check) or missing file error. Malformed payloads → parse error, quarantine, one retry max. Network timeouts → retries per policy. No retry loop can exceed the source budget.
4. **No bypass:** the App never rotates proxies, user agents to evade blocks, or parallelizes beyond the budget. A source that keeps failing is marked DOWN and the user sees the error and a retry button.
5. **Conflict handling:** where provider pages disagree (for example CoinDCX 100/min vs 960/min; CoinCap 500 vs 4,000 credits; CoinMarketCap commercial-use wording), the App stores both notes in `source_notes` and enforces the stricter limit.
6. **Caching:** `http_cache` keyed by URL + parameters with content hash, ETag where supported, and TTL per data type (EOD data: immutable per completed session; quotes: 12 h or short TTL; news: 30 min–24 h; market context: 24 h). A cached response is reused across jobs and restarts; a hash change marks the dataset version new.

### 5.3 Acceptance criteria
- AC-RL-01: CoinDCX requests never exceed 100/minute and each candle call requests at most 1,000 candles; pagination fixture covers a 5,000-candle backfill with correct ordering.
- AC-RL-02: NSE/Yahoo spacing with jitter is enforced; a 429 fixture triggers backoff honoring `Retry-After` and no more than 4 attempts, then a plain error.
- AC-RL-03: Budget manager blocks requests above the daily/monthly quota; counters persist across restarts; priority order holds when quota is at 95%.
- AC-RL-04: A 404 on a trading day's bhavcopy is treated as an error and retried once; a 404 on a holiday is expected and logged as informational.
- AC-RL-05: Cached responses are reused on rerun (no second network call in fixture); hash change creates a new dataset version.
- AC-RL-06: No proxy rotation or UA evasion code exists (static check); DOWN source shows last error and a retry button after 3 consecutive failures.
- AC-RL-07: Optional source budgets (Alpha Vantage 20/day, CoinGecko 500/month, etc.) are enforced; core features keep working when they are exhausted.

---

## 6. Licensing, privacy, and compliance

### 6.1 Licence summary (checked December 2026; not legal advice)
| Source | Personal local use | Redistribution / hosting | Attribution requirement | Notes |
|---|---|---|---|---|
| NSE archive, NIFTY Indices, RSS | Personal, non-commercial, educational with acknowledgement | **Prohibited without written permission / licence** | NSE / NIFTY Indices | Terms prohibit copying/storing/reproducing beyond personal use |
| BSE | Personal, non-commercial, educational | **Prohibited** | BSE | Automated collection restricted; very low rate |
| Groww Trading API / instrument CSV | Personal use under Groww terms; entering platform content into a database is prohibited | Not applicable (not integrated) | Groww | Not integrated in v1 because the App stores data locally; terms conflict (RV-API-01) |
| CoinDCX public API | Personal, non-commercial use | **No third-party display/dissemination** | CoinDCX | Free today, can change; no key needed |
| Yahoo / yfinance | Unofficial; ToS bars automated collection without permission | Prohibited | Yahoo (unofficial) | Optional fallback; data has no licence for redistribution |
| CoinGecko Demo | Personal/exploration tier | No resale, sublicensing, or redistribution; cache limits | **Attribution required** | Commercial licence needs a paid plan |
| Binance archive / API | Personal non-commercial; archive CC BY-NC-SA 4.0 | No hosting/redistribution; ShareAlike for derived data | Binance | Non-commercial only; optional |
| CoinMarketCap Basic | Personal until confirmed | No standalone redistribution | Required with link | Terms conflict noted |
| Alpha Vantage / EODHD / Finnhub / Marketaux / GNews | Personal, non-commercial free tier | Prohibited | Provider | Optional keys only |
| CoinCap / Kraken / Coinbase | Personal use | Prohibited | Provider | Not integrated |
| NSE RSS / ET RSS / Mint RSS | Personal feed reading | No republication without licence | Publisher / NSE | Headline + link only |
| Google News RSS | Personal feed reader, personal non-commercial | No public display, no republishing | Publisher + Google News | Optional toggle |
| GDELT | Unlimited use with citation | Allowed with citation | **Cite GDELT** with link | Metadata only; article text still publisher's |
| NewsAPI.org | Development/testing only | Not allowed | — | Not integrated |

### 6.2 How the App stays inside these terms
1. **Single-user, local only.** The App runs on the user's computer on 127.0.0.1. It does not host a public website, share data between users, or upload data to any server. No telemetry.
2. **No data sharing.** Backup archives and fixture exports contain data for the user's own portability only; the App labels the export "personal use only — data may be licensed by the source and must not be redistributed". Fixture sharing of licensed market data is not encouraged; tests use synthetic or clearly allowed fixtures.
3. **Labels and attribution.** Every data screen has a "Data sources and terms" link listing each source with its terms note and checked date. CoinGecko attribution is displayed wherever its data appears; GDELT citation where used; news shows publisher and link.
4. **Only headlines and short snippets** are stored for news; no article fetching for content.
5. **No scraping of login pages, no paywall bypass, no proxy rotation, no UA spoofing to evade blocks.** Browser-like headers are used only where the host's public archive expects a browser User-Agent for normal file download (NSE archive).
6. **Respect blocks.** If a provider returns 403/429, the App backs off, marks the source degraded or down, and does not retry aggressively.
7. **Model weights.** Kronos (MIT) is user-downloaded. FinBERT weights are CC BY-NC-SA 4.0 (non-commercial) and optional. LightGBM (MIT), XGBoost (Apache-2.0), scikit-learn/arch/statsmodels/MAPIE (BSD) are permissive. Licence texts and notes are shown before any model download.
8. **Regulatory notes.** SEBI registered research analyst rules apply to public buy/sell calls; this App is a personal learning tool and must not publish public recommendations. Retail algo rules (static IP, order tagging, 10 orders/second threshold) apply to real automated trading, which this App does not do. Crypto is regulated in India (30% flat tax on gains, 1% TDS; CoinDCX is FIU-IND registered). The App shows plain disclaimers and never guarantees returns.
9. **User responsibility.** Settings → Data Sources lists each enabled source, its terms summary, and the last verification date, and lets users disable non-official or restrictive sources (for example Yahoo, Google News RSS, Binance).

---

## 7. Historical availability matrix (what free sources actually give)

| Data | Free depth (checked Dec 2026) | Gaps and honest notes |
|---|---|---|
| NSE daily bhavcopy (all stocks, official) | UDiFF format from **2 January 2024**; legacy `cmDDMONYYYYbhav.csv.zip` for earlier years (third-party probes reach about 2010; exact start tested at runtime) | One file per trading day; holidays have no file; missing sessions are gaps |
| NSE delivery data (`sec_bhavdata_full`) | From about **2020** in third-party probes | Optional context; same gaps |
| BSE daily bhavcopy | Current daily files available; older history is paid | Cross-check only |
| NIFTY 50 / index history | Long daily history via NIFTY Indices CSV downloads; total-return series available | EOD only; membership history partial → survivorship warning |
| Stock intraday bars | **No free official archive.** Yahoo: 1-minute about 30 days, 5-minute about 60 days (cannot extend past 60 days) | Labelled limited; replay of older intraday periods is not possible without optional Upstox (from Jan 2022) or purchased data |
| Stock quotes | None by default; Yahoo delayed quotes only if the user enables Yahoo | Marked DELAYED with timestamp and "unofficial" label; no paid real-time quote source in v1 |
| Stock corporate actions | NSE corporate actions lists (current and upcoming/historical as published), RSS; BSE CSV | Historical coverage depends on NSE listing pages; missing dividend amounts produce notices (backtest spec 6.3) |
| Fundamentals | NSE Integrated Filing XBRL from quarter ended **31 December 2024**; older NSE results pages and BSE XBRL with submission dates; coverage partial | **No free point-in-time fundamentals before the XBRL era.** Backtests before coverage show low-coverage penalties; parsing errors are logged with parse version |
| Stock symbol/sector master | NSE master files with ISIN, listing dates, symbol/name change files, industry classification | Point-in-time membership of sectors is limited; current classification used with warning |
| Crypto bars — CoinDCX | **Undocumented earliest date**; paginate by time, 1,000 candles per call; daily data available for stored pairs; intraday intervals accepted vary by docs | Earliest date discovered at runtime per pair and shown in Data Health; does not promise history back to listing |
| Crypto bars — CoinGecko Demo | **Last 365 days** daily/hourly; 4-day granularity for OHLC beyond 30 days | Fallback and market context only |
| Crypto bars — Binance (optional, non-commercial) | BTC/USDT from **2017**; altcoins from listing; archive ZIP/CSV files or API pagination | CC BY-NC-SA 4.0; not for live CoinDCX-only pairs; host reachability from India tested at runtime |
| Crypto institutional/market context — CoinGecko | Current global market cap, dominance, coin metadata | Daily history only 365 days on Demo |
| News — NSE RSS, ET/Mint RSS, Google News RSS | Rolling recent items only (tens to about 100 per feed/query; no deep archive) | Backtests before the install date have **no stored news** → `NEWS_WINDOW_UNAVAILABLE`; user import CSV/JSON allowed for archives they have rights to use |
| News — GDELT (optional) | DOC API default last **3 months** | Metadata only, 250 records per query |
| Exchange calendar | NSE/BSE published holiday lists for the current and next year, bundled and refreshable | Versioned; stored per year |

**Consequence for the backtester:** free data supports multi-year **daily** stock backtests with official prices and corporate actions, plus partial fundamentals from 2025 onward and news only from when the App stored it. Multi-year crypto daily backtests from 2017 need the optional Binance archive under its non-commercial licence. Anything deeper (older intraday, long history fundamentals, older news) requires a user-supplied import or an optional user account/paid source. The backtest readiness check (backtest spec 6.1) reports exactly what is missing.

---

## 8. Canonical normalization, quality, and staleness

### 8.1 Normalization rules
- **Instrument identity:** stocks keyed by ISIN with NSE/BSE symbol aliases (symbol changes and renames stored as aliases with effective dates); crypto keyed by exchange pair code (`B-BTC_USDT`) with base/quote assets. Provider ids stored alongside but never used as the internal key.
- **Time:** all bar timestamps in UTC with session date in IST for stocks; CoinDCX millisecond timestamps converted and reversed from descending; feed `published_at` parsed with timezone; never replaced by fetch time.
- **Bars:** OHLCV with source and `adjusted=false` for raw stored series; the App computes adjusted series locally from stored corporate actions (factor by ex-date), stored as a derived artifact with its own version; volume and turnover kept as given (turnover used for liquidity gates when present).
- **Fundamentals:** canonical metrics mapped from XBRL tags with a parser version; store period end, basis (standalone/consolidated), accounting standard, filing/broadcast time (`known_at`), source URL, content hash, and audit flags. Unparseable or unknown tags are stored as raw and listed as missing fields, never guessed.
- **Corporate actions:** ratio for splits/bonuses (parsed from purpose/face value/ex-date), dividend amount if given, ex-date, record date, announcement time where available; conflicting NSE/BSE values flagged.
- **News:** URL canonicalized (strip tracking parameters), hash = sha256(canonical URL) and near-duplicate key = normalized headline + date bucket + source; match to instruments by symbol/company-name rules with the rule version stored.
- **Unverified fields** (for example CoinDCX historical start and accepted intervals): discovered at runtime by probing and shown as facts in Data Health, not assumed.

### 8.2 Quality checks (aligned with `MASTER_REQUIREMENTS.md` 5.4)
On ingest: duplicate timestamps (merge identical, quarantine conflicting), missing fields, high < low, non-positive prices, negative volume, timezone errors, out-of-order bars (sort), extreme jumps beyond the sanity threshold (flag, keep, warn), split/bonus continuity check, and provider schema changes (parse failure rate > 1% marks the adapter degraded and raises an alert). Bad rows go to the quarantine table with reason; never into calculations. Each instrument gets a quality score 0–100 and a badge below 80.

### 8.3 Staleness (aligned with `MASTER_REQUIREMENTS.md` 5.3)
Stock daily candles stale after one missing completed session; crypto candles stale after two timeframes; quotes stale after the freshness limit; fundamentals low-coverage when last filing is older than 180 days; news stale after 24 hours without a successful fetch. Stale data blocks actionable labels exactly as the engines require and shows the timestamp and source on every screen.

### 8.4 Acceptance criteria
- AC-NM-01: Parsers for NSE UDiFF and legacy bhavcopy fixtures produce identical canonical bars for the same session; ISIN maps to the internal instrument id.
- AC-NM-02: CoinDCX candles arrive descending and are stored ascending with UTC timestamps; milliseconds converted correctly.
- AC-NM-03: Adjusted series computed locally from a split fixture equals hand calculation, and changing adjustment settings never modifies raw stored bars.
- AC-NM-04: Fundamentals snapshot stores filing/broadcast time and never uses period end as known-at; XBRL parse failure rates above 1% mark the adapter degraded.
- AC-NM-05: News URL canonicalization and 48-hour near-duplicate merge work on fixtures; stored fields exclude full text.
- AC-NM-06: Quarantine catches high < low, negative volume, duplicate conflicting timestamps; quality score updates.
- AC-NM-07: Staleness rules trigger the documented engine states; timestamps and sources show on every screen.

---

## 9. Free-first configuration defaults

| Source | Default state | Key needed | Data provided |
|---|---|---|---|
| NSE archive (bhavcopy, master files, symbol-change lists) | **ON** | No | Stock EOD, master, symbol changes |
| NIFTY Indices files | **ON** | No | Index history, benchmark |
| BSE bhavcopy and pages | **ON (low-rate cross-check)** | No | Cross-check, BSE filings |
| CoinDCX public API | **ON** | No | Crypto master, rules, candles, tickers |
| NSE RSS, Economic Times RSS, Mint RSS | **ON (personal use)** | No | Corporate announcements/actions, market news |
| Google News RSS | OFF (optional; user enables with terms note) | No | Per-instrument headlines |
| Yahoo (yfinance) | OFF (optional; user enables; labelled unofficial) | No | Adjusted daily fallback, indices, delayed quotes, limited intraday |
| GDELT | OFF (optional) | No | Event context metadata |
| CoinGecko Demo | Available: keyless mode limited; ON as fallback/market context; full limits with user's free Demo key | Optional free key | Market context, 365-day fallback prices, attribution |
| Binance (non-commercial archive/API) | OFF (optional) | No | 2017+ crypto history for research |
| Upstox (user's account) | OFF (optional) | User's account keys | Deep daily history, intraday from Jan 2022 |
| Groww Trading API | Not integrated in v1 (Groww terms bar entering platform content into a database; deferred P2 research only) | — | None; documented as a paid alternative only |
| Alpha Vantage / EODHD / CoinMarketCap / Finnhub / Marketaux / GNews | OFF (optional free keys) | User's keys | Small fallback data or news |
| Paid-only services (Kite Connect, BSE historical, NSE intraday, Twelve Data Grow+, FMP global) | Not integrated | — | Documented as alternatives only; never required |

A clean install with no keys and no optional sources can: download NSE daily history and index data, download CoinDCX crypto history, load fundamentals for the covered period, fetch official/publisher news, run all engines, backtests, replay, and paper trading.

- AC-CF-01: On a clean install with no keys and no optional sources, the default refresh downloads NSE daily history, index data, CoinDCX history, covered fundamentals, and official/publisher news; all engines, backtests, replay, and paper trading run; Data Health lists no missing required source.

---

## 10. Optional user-owned sources (accounts or paid plans)

- The App **never asks for payment details and never purchases anything.** Optional sources appear under "Advanced → Connect optional data source" with: what it adds, what it costs from the provider (plain words and current figure with date), what licence applies, and a "not required" label.
- **Upstox (free with user's own account):** read-only historical candle fetch; the user's API credentials are stored in the secure store; the app never calls order or portfolio endpoints. Adds deep daily history (from Jan 2000) and intraday from Jan 2022. Its API usage policy allows private local storage and research; redistribution is prohibited.
- **Groww Trading API:** not integrated in v1 (see section 3.1 decision and section 9). No key fields, adapter, or health check exist for it.
- **Free-key extras:** CoinGecko Demo, Alpha Vantage, EODHD, CoinMarketCap, Finnhub, Marketaux, GNews. Health check validates the key and shows the free-tier limits; core features must keep working when these fail or run out (tested).
- Turning an optional source off returns its data to read-only history already stored, keeps provenance labels, and stops future fetches. No engine changes are needed because sources are adapters behind data ports.

---

## 11. Adapter implementation, jobs, and data mapping

### 11.1 Implementation requirements per adapter
- One file per source in `adapters/data/` (for example `nse_bhavcopy.py`, `nifty_indices.py`, `bse.py`, `yahoo.py`, `coindcx_public.py`, `coingecko.py`, `binance_archive.py`, `nse_filings.py`, `nse_rss.py`, `publisher_rss.py`, `google_news_rss.py`, `gdelt.py`, `optional_alphavantage.py`, `optional_groww.py`, `optional_upstox.py`). Shared base class holds client, rate policy, error mapping, cache, health.
- Pure parse functions separated from HTTP; every parser has golden fixtures (sample payloads with sensitive fields removed) and tests for schema changes (unexpected fields, missing fields, renamed columns). NSE legacy and UDIFF bhavcopy headers differ: both parsers tested.
- Host allow-list in `config/source_allowlist.json`: only exact hosts for enabled sources are permitted; the HTTP layer rejects anything else; tests assert no connection outside the list.
- Source notes in `config/source_notes.json`: limits, terms, checked_on, display attribution text, toggle availability, defaults. Settings → Data Sources renders from this file so notes stay with the code.
- New sources are added by implementing the contract and registering them; engines, UI, and database schemas stay unchanged unless canonical fields expand.

### 11.2 Ingestion jobs and idempotency
| Job | Schedule | Behaviour |
|---|---|---|
| `ingest:universe` | Weekly and on demand | Refresh NSE master, symbol changes, industry classification, CoinDCX pairs/rules; update effective-dated records |
| `ingest:calendar` | Yearly and on demand | Load NSE/BSE holiday lists; store versioned calendar |
| `ingest:candles_stock_daily` | After each NSE close (and app open when due) | Determine last stored session, fetch each missing day's bhavcopy from NSE (fallback Yahoo only if NSE fails and Yahoo is enabled), validate, store; skip days whose file hash is already stored |
| `ingest:candles_crypto` | Every 15 min while app open / hourly otherwise | Fetch new CoinDCX bars for stored pairs via `startTime`; backfill paginates historically within budget |
| `ingest:corporate_actions` | Daily after close | Fetch NSE corporate actions feed/files; merge BSE; store ex-dates and amounts |
| `ingest:fundamentals` | Daily during results season / weekly otherwise / on demand | Discover new Integrated Filings and results; download XBRL, hash, parse; store snapshots with broadcast time |
| `ingest:news` | Every 15–30 min in market hours | Fetch enabled feeds, dedupe, match instruments, store allowed fields |
| `ingest:quotes` | Only while UI open and needed | Fetch delayed quotes within budget; cache short TTL |
| `ingest:indices` | After close and on demand | Update NIFTY 50 and other stored benchmark series |

All jobs are keyed by `type + parameter hash`, resume safely after interruption, use insert-or-ignore on (instrument, timeframe, open_time, source), and never overwrite stored rows. Corrections from a provider create a new dataset version and a correction record; the old version remains for backtest reproducibility.

### 11.3 Data mapping to storage (see `DATABASE_SCHEMA.md`)
- `source_health`, `http_cache`, `data_quality_log` (quarantine), `parquet_files` (manifest with source and hash), `instruments` (with aliases and provider ids), `exchange_calendar`, `corporate_actions`, `fundamentals_snapshots` (with known_at, basis, source_url, parse_version), `news_items`/`news_matches`, `settings` (source toggles and budgets), and `secrets` only via `SecretsPort` (never in SQLite).
- Every stored data row carries `source`, `fetched_at`, `source_record_id` (where available), and `parse_version`. Dataset versions are included in backtest `data_snapshot_hash`.

### 11.4 Acceptance criteria
- AC-IM-01: Each adapter has golden fixtures and parser tests, including NSE legacy and UDIFF formats and a CoinDCX descending candle payload.
- AC-IM-02: Jobs are idempotent: rerunning on the same day creates no duplicates and skips files with the same hash.
- AC-IM-03: HTTP layer rejects any host not in the allow-list; tests assert no connection outside the list.
- AC-IM-04: A provider schema change (missing/renamed column) produces a clear degraded status and quarantine rows, not wrong data.
- AC-IM-05: Every stored row carries source, fetched time, source record id (where given), and parse version; backtest snapshot hash includes dataset versions.
- AC-IM-06: Adding a stub adapter implements the contract without changes to engines, UI, or schema (architecture test).

---

## 12. Monitoring, data health, and user-facing notes

- **Data Health screen** shows for each source: enabled state, auth state (no key / key saved / error), last success time, last error with plain message, rows added last run, quota used vs limit (day/month), enforced rate, dataset freshness, and a Retry button. Source states: OK, DEGRADED (errors or parse failure > 1%), DOWN (3 consecutive failures), DISABLED, NOT_CONFIGURED.
- **Terms and attribution panel:** lists each source with a short plain sentence about personal use, redistribution limit, attribution, and the checked-on date. CoinGecko attribution and GDELT citation appear where their data is shown; news items show publisher and link.
- **Plain error messages:** for example "The NSE file for 28 Feb 2022 was not found. It may be a holiday or not published yet. The App will retry once." / "CoinDCX asked us to slow down. The App will wait and retry. Other data keeps working." / "Upstox needs your account keys before this optional source can start. Free data sources stay on."
- **No silent fallback:** when a fallback supplies data (for example Yahoo for an index), the value shows the fallback source name and an "unofficial" tag.
- AC-MN-01: Data Health shows all fields above for every configured source; DOWN requires 3 consecutive failures and shows the last error plus a retry button.
- AC-MN-02: Attribution or citation appears wherever required (CoinGecko, GDELT, news publishers).
- AC-MN-03: Fallback values show the source and an unofficial label.
- AC-MN-04: The Terms panel renders from `source_notes.json` and matches the checked dates.

---

## 13. Requirements and traceability

### 13.1 Requirements (FR-API)
- FR-API-01 (P0) Adapter contract, registry, source allow-list, and `source_notes.json` with limits, terms, attribution, checked dates, and defaults.
- FR-API-02 (P0) A clean install with no keys performs a full refresh from free sources and runs all features offline afterwards.
- FR-API-03 (P0) NSE archive adapter: UDIFF bhavcopy (from Jan 2024) and legacy bhavcopy (earlier years), browser UA, low rate, holiday handling, hash-based skip, legacy+UDIFF parsers.
- FR-API-04 (P0) NIFTY Indices adapter for index/benchmark history and NSE index constituent files.
- FR-API-05 (P0) BSE adapter: bhavcopy cross-check and filings/XBRL as secondary source at very low rate.
- FR-API-06 (P0) Yahoo adapter: OFF by default and enabled by the user after a terms note; labelled unofficial fallback for chart/index/delayed quote/limited intraday, cookie session handling, backoff on 429.
- FR-API-07 (P0) CoinDCX public adapter: markets/market details, candles (≤1,000 per call, ≤100 req/min, descending order, pagination), tickers; no keys, no private endpoints.
- FR-API-08 (P0) CoinGecko adapter: Demo key optional, keyless very limited mode, attribution, 365-day fallback, market context cache.
- FR-API-09 (P1) Binance archive/API adapter (off by default, non-commercial licence display, long-history facts only, reachability probe).
- FR-API-10 (P0) NSE fundamentals adapter: Integrated Filing (financials) discovery + XBRL download/parse with broadcast time; older results pages; BSE filing dates cross-check; coverage and staleness reporting.
- FR-API-11 (P0) Instrument master and corporate actions adapters: NSE master/symbol-change files, industry classification, corporate actions RSS/CSV, BSE CSV; CoinDCX pair rules.
- FR-API-12 (P0) News adapters: NSE RSS, ET RSS, Mint RSS (ON by default), Google News RSS (OFF by default, user enables), GDELT (optional, OFF); canonical dedupe, instrument matching, headline/snippet/link only, no article fetch.
- FR-API-13 (P0) Secrets via OS secure store; redaction in logs; no keys in DB/exports/backups; key delete flow.
- FR-API-14 (P0) Budget manager: per-source token bucket + persistent daily/monthly quota + priority queue; conservative effective budgets table; 90% throttling.
- FR-API-15 (P0) Retry/backoff policy: Retry-After honored, exponential backoff with jitter, max 4 attempts, non-retryable status mapping, plain errors.
- FR-API-16 (P0) Optional user sources (Upstox read-only; free-key extras) off by default; health check messages; core features independent of them. Groww is not integrated in v1.
- FR-API-17 (P0) Canonical normalization, provenance fields, dataset versioning, quality checks, quarantine, quality score, staleness rules.
- FR-API-18 (P0) Fallback chain and conflict flagging; no silent fallback; series pinned per instrument-range; local adjusted series from raw + corporate actions.
- FR-API-19 (P0) Ingestion jobs with idempotency, resume, scheduling, and metadata-driven source notes.
- FR-API-20 (P0) Data Health screen, terms/attribution panel, plain error messages, DOWN after 3 failures with retry.
- FR-API-21 (P0) Static and runtime tests: no real-order/private endpoints, no non-allow-list hosts, no key leakage, no article full-text fetch.
- FR-API-22 (P1) User import for news/fundamentals CSV/JSON with batch provenance; optional user CSV fundamentals.

### 13.2 Traceability
| Area | Section | Also |
|---|---|---|
| Free-first rules, no purchases, no real orders | 1, 10 | MASTER 5.2; paper spec 1, 16 |
| Adapter architecture and priority chains | 2 | TECH 6 |
| Groww | 3.1 | TECH 6.2; MASTER 5.1, 5.5 |
| CoinDCX | 3.2 | TECH 6.2; MASTER 5.1 |
| Historical stock data | 3.3 | MASTER 5.1; backtest spec 6 |
| Crypto data | 3.4 | Backtest spec 7 |
| Fundamentals | 3.5 | AI spec 6; backtest spec 5, 6 |
| News | 3.6 | Backtest spec 5 |
| Authentication and secrets | 4 | MASTER 5.2; TECH 6.1 |
| Rate limits and budgets | 5 | MASTER 5.5; TECH 6.1 |
| Licensing and compliance | 6 | MASTER 5.2, 13 |
| Historical availability | 7 | Backtest spec 6.1 |
| Normalization, quality, staleness | 8 | MASTER 5.3, 5.4 |
| Defaults and optional sources | 9, 10 | MASTER 5.1, 5.5 |
| Adapter implementation and jobs | 11 | TECH 6.3, 6.4 |
| Monitoring | 12 | MASTER 5.4, 5.6 |

### 13.3 Change notes and verification log
- **CN-API-01:** This document refines `MASTER_REQUIREMENTS.md` 5.1 with current facts: NSE bhavcopy format changed to UDiFF from 2 January 2024 (legacy format discontinued 8 July 2024); NSE Integrated Filing (Financials) XBRL applies from the quarter ended 31 December 2024 with PDF results discontinued 1 April 2025; CoinDCX docs list 16 req/s and 960/min while an older page says 100/min (the App keeps 100/min); CoinDCX private API keys became IP-bound on 28 October 2026 (public data unaffected); Yahoo chart requests require a session cookie since September 2026 (handled by yfinance); Binance historical archives are CC BY-NC-SA 4.0 (non-commercial only).
- **CN-API-02:** Additional free/optional sources are documented that were not in the earlier source map: Upstox API (official, user's own free account, private local storage allowed, no redistribution), NIFTY Indices CSV, CoinGecko Demo, NSE/publisher RSS feeds, GDELT (metadata only), and optional free-key APIs (Finnhub, Marketaux, GNews). None is required; defaults remain free, keyless, official-first.
- **CN-API-03:** Verified December 2026. Unverified details to test at runtime: earliest date of NSE legacy bhavcopy, CoinDCX candle history depth and accepted intervals, Groww paid historical depth (docs "from 2020" vs marketing "up to 3 months"), EODHD India coverage on the free plan, Alpha Vantage NSE support (BSE documented). The App discovers and displays these rather than promising them.
- **CN-API-04:** NSE official intraday history is not free; free stock intraday is limited to about the last 60 days via Yahoo (unofficial, opt-in) unless the user connects their own Upstox account. Backtest readiness and report warnings must state this.
- **CN-API-05 (documentation review RV-API-01/02/03):** (a) Groww is not integrated in v1 because its terms prohibit entering platform content into a database; (b) Yahoo and Google News RSS are OFF by default (unofficial or borderline terms) and enabled only by the user; (c) v1 analyses and trades USDT-quoted CoinDCX pairs only; INR-quoted pairs are out of scope. Default source set with no keys: NSE archive and master files, NIFTY Indices, BSE cross-check, CoinDCX public API, NSE/ET/Mint RSS.
- **CN-API-06:** Live reachability check on 17 December 2026 from a user machine: NSE UDiFF bhavcopy files (15 and 16 Dec 2026), NSE `EQUITY_L.csv`, CoinDCX `markets_details`, CoinDCX public candles, and the Yahoo chart endpoint returned HTTP 200. This confirms reachability only; terms, limits, and depth remain as documented and are still verified at runtime by health checks.

**End of API_INTEGRATION_SPECIFICATION.md**


