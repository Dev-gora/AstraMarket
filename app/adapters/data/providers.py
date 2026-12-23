"""Data-provider registry: who supplies what, how it is accessed, and its limits.

This is the single place that describes the app's own data-provider architecture.
Groww is not required and is not integrated; it is listed as an optional future broker.
"""

from __future__ import annotations

from typing import Any

PROVIDERS: list[dict[str, Any]] = [
    {
        "key": "yahoo_chart",
        "name": "Yahoo Finance chart API",
        "status": "CONNECTED",
        "assets": ["Indian stocks", "ETFs", "Indices", "Crypto"],
        "data": ["Daily open/high/low/close/volume", "Adjusted prices", "Historical prices (up to 10 years)"],
        "access": "Free public JSON endpoint, no API key. Unofficial and without a service-level agreement.",
        "limits": "One request per symbol. Prices are end-of-day, not live intraday quotes. Rate limited locally (retry with backoff). Check Yahoo terms before commercial use.",
        "verified": "Used for all stored candles on this machine.",
    },
    {
        "key": "yahoo_fundamentals",
        "name": "Yahoo Finance fundamentals-timeseries API",
        "status": "CONNECTED",
        "assets": ["Indian stocks"],
        "data": ["Annual income items (net income, operating income, EBIT, EBITDA, pretax income, tax)", "Annual balance items (equity, assets, debt, cash)", "Annual cash flow (operating, free, dividends paid)", "Shares outstanding", "Quarterly net income and equity"],
        "access": "Free public JSON endpoint, no API key. Unofficial.",
        "limits": "Revenue, quarterly EPS and shareholding pattern are not returned by this endpoint on tested symbols. Figures are reported history, not forecasts. Values rounded by the source.",
        "verified": "Tested on TCS.NS (annual 2023-2026, quarterly to 2026-09-30).",
    },
    {
        "key": "nse_lists",
        "name": "NSE archive index constituent lists",
        "status": "CONNECTED",
        "assets": ["Indian stocks"],
        "data": ["NIFTY Total Market constituent list (symbol, company name, industry, ISIN)"],
        "access": "Public CSV in the NSE archives. No API key.",
        "limits": "Current members only, so history has survivorship bias. NSE real-time quote APIs are not used (they need licensed access).",
        "verified": "List downloaded from nsearchives.nseindia.com / archives.nseindia.com.",
    },
    {
        "key": "nse_ipo",
        "name": "NSE IPO issue API",
        "status": "CONNECTED",
        "assets": ["IPOs and new listings"],
        "data": ["Upcoming and current IPO issues (company, price band, size, dates, status)"],
        "access": "Public JSON endpoint on www.nseindia.com (it redirects to www.nseindia.in). No API key.",
        "limits": "Shows only the issues NSE lists at refresh time. No grey-market premium, no subscription data, no allotment data.",
        "verified": "Endpoint answered with 4 current issues.",
    },
    {
        "key": "amfi_nav",
        "name": "AMFI NAVAll file",
        "status": "CONNECTED",
        "assets": ["Mutual funds"],
        "data": ["Open-ended scheme list (AMC, category, plan, option, latest NAV, NAV date, ISIN)"],
        "access": "Public daily NAV text file from portal.amfiindia.com. No API key.",
        "limits": "Latest NAV only. Historical NAV, returns, portfolio holdings and fund AI ratings are not loaded. The AMFI site certificate could not be verified with the local trust store, so this one source is fetched with verification disabled and the app says so.",
        "verified": "File parsed into about 13,000 open-ended scheme rows.",
    },
    {
        "key": "google_news",
        "name": "Google News RSS",
        "status": "CONNECTED",
        "assets": ["Indian stocks", "ETFs", "Indices"],
        "data": ["Recent headlines per asset", "Keyword tone score"],
        "access": "Public RSS feed per search query. No API key.",
        "limits": "Headlines fetched per asset on demand. Tone is a rough keyword count, not an analysis of the business.",
        "verified": "Used for stored news items.",
    },
    {
        "key": "coindcx",
        "name": "CoinDCX (crypto venue label and cost preset)",
        "status": "PARTIAL",
        "assets": ["Crypto"],
        "data": ["Cost model preset for paper trading", "Venue label"],
        "access": "Public market-data endpoints exist; this app currently reads crypto daily prices from Yahoo Finance.",
        "limits": "Not used as the price source for stored crypto candles.",
        "verified": "Cost preset only.",
    },
    {
        "key": "groww",
        "name": "Groww (optional broker / data partner)",
        "status": "NOT_CONNECTED",
        "assets": ["Broking"],
        "data": ["Would add live quotes, fundamentals and order routing if a partner API is contracted"],
        "access": "No public self-serve API without a partner agreement. Not required by this app.",
        "limits": "The app works without Groww. All trading here is paper trading only; there is no real-order path.",
        "verified": "Not integrated.",
    },
]

COVERAGE_LIMITS: list[str] = [
    "Stock universe: NSE index constituent list stored at the last data update. It is not every NSE-listed company. NSE lists about 2,000+ equity series in total; this app loads the broad index list it can download officially without a licence.",
    "Prices are end-of-day daily bars from Yahoo Finance, not live intraday quotes.",
    "Mutual funds: latest NAV only from AMFI. No historical NAV, returns, holdings or fund recommendations.",
    "Shareholding pattern, order book, management guidance and segment results are not available from the connected free sources.",
    "Total revenue and quarterly EPS are not returned by the Yahoo fundamentals endpoint on tested symbols. Those fields are shown as not available.",
    "IPOs: only the issues NSE lists at refresh time. No grey-market premium or allotment data.",
    "Real-time NSE/BSE licensed feeds, broker APIs and Groww are not connected. All trading is paper trading.",
]


def provider_list() -> dict[str, Any]:
    return {"providers": PROVIDERS, "coverage_limits": COVERAGE_LIMITS, "note": "Each provider is connected directly by this app. No provider is required for the app to work except the ones marked CONNECTED."}
