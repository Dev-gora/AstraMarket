# Data and limits (short)

- Prices are stored **end-of-day daily bars** from Yahoo Finance. They are not live quotes.
  Every page that shows a price says so.
- Stock universe: NSE NIFTY Total Market list (current members only). History has
  survivorship bias. It is not every NSE-listed company.
- Indices: NIFTY 50 plus 5 more NSE indices, used as benchmarks and for market state.
- Fundamentals: Yahoo Finance fundamentals-timeseries. Ratios (P/E, P/B, ROE, debt/equity,
  dividend yield, growth) are calculated by the app from reported numbers and the last close.
  Missing items stay empty; nothing is estimated.
- News: Google News RSS titles only. Tone is a rough keyword score, not an analysis.
- No intraday bars, order book, shareholding pattern or revenue line yet.
- No mutual funds, crypto or IPO data. Those features were removed in Phase 1.
- If a value is missing, the app says it is missing. It never invents data.
