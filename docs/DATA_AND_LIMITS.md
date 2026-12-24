# Data and limits (short)

- Stored stock prices are **end-of-day daily bars** from Yahoo Finance. They are not live quotes.
  Every page that shows a price says so.
- The Live screen uses a free public feed (Yahoo Finance intraday bars and the NSE F&O list) and
  labels it **DELAYED**. Prices are a few seconds behind NSE and update every 4 to 12 seconds.
  The feed can be slow or blocked; then new ideas are hidden and the screen says why.
- Live ticks need your own Angel One market-data login. They are labelled **LIVE** only after a
  real tick arrives; otherwise the screen falls back to the free feed and says why.
- Replay uses saved 5-minute bars: a small bundled sample of real Yahoo sessions on a fresh clone,
  plus any bars you save with `scripts/fetch_replay_bars.py`. Value traded in replay is an estimate.
- Buying / selling pressure is an estimate from 5-minute volume on rising vs falling bars. It is
  not a count of buyers or sellers.
- Stock universe: NSE NIFTY Total Market list (current members only). History has
  survivorship bias. It is not every NSE-listed company.
- Indices: NIFTY 50 plus 5 more NSE indices, used as benchmarks and for market state.
- Fundamentals: Yahoo Finance fundamentals-timeseries. Ratios (P/E, P/B, ROE, debt/equity,
  dividend yield, growth) are calculated by the app from reported numbers and the last close.
  Missing items stay empty; nothing is estimated.
- News: Google News RSS titles only. Tone is a rough keyword score, not an analysis.
- No order book, shareholding pattern or revenue line yet. Intraday bars exist only on the
  Live screen (public feed, your broker ticks, or replay).
- No mutual funds, crypto or IPO data. Those features were removed in Phase 1.
- If a value is missing, the app says it is missing. It never invents data.
