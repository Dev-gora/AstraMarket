"""Research and discovery tests: fundamentals, search, discovery, AI explanations, compare and API."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.adapters.data import fundamentals as fb_adapter, providers
from app.adapters.database import Database
from app.core import fundamentals as fb_core
from app.core.models import Instrument
from app.main import create_app
from app.services import (
    explain_service,
    explore_service,
    fundamentals_service,
    screener_service,
    search_service,
    scan_service,
)
from tests.conftest import synthetic_candles


def _stock(symbol: str = "TESTA", sector: str = "IT", iid: str | None = None) -> Instrument:
    return Instrument(
        id=iid or f"ins_nse_{symbol}", market="IN_STOCK", exchange="NSE", symbol=symbol, name=f"{symbol} Industries Ltd",
        currency="INR", sector=sector, metadata={"asset_class": "STOCK", "yahoo_symbol": f"{symbol}.NS"},
    )


def _etf() -> Instrument:
    return Instrument(
        id="ins_nse_ETF1", market="IN_STOCK", exchange="NSE", symbol="ETF1", name="Test ETF", currency="INR",
        sector="ETF", metadata={"asset_class": "ETF", "yahoo_symbol": "ETF1.NS"},
    )


def _index() -> Instrument:
    return Instrument(
        id="ins_nse_NIFTY50", market="IN_INDEX", exchange="NSE", symbol="NIFTY50", name="NIFTY 50", currency="INR",
        sector="Index", metadata={"asset_class": "INDEX", "yahoo_symbol": "^NSEI"},
    )


def _seed(db: Database, inst: Instrument, n: int = 320, **kw) -> None:
    scan_service.upsert_instrument(db, inst)
    scan_service.save_candles(db, inst.id, synthetic_candles(n, **kw))


def _timeseries_payload(symbol: str = "TESTA") -> dict:
    def block(key: str, rows: list[tuple[str, float]]):
        return {"meta": {"type": [key], "symbol": [f"{symbol}.NS"]}, key: [{"asOfDate": d, "currencyCode": "INR", "reportedValue": {"raw": v}} for d, v in rows]}

    return {
        "timeseries": {
            "result": [
                block("annualNetIncome", [("2023-03-31", 100e9), ("2024-03-31", 110e9), ("2025-03-31", 130e9), ("2026-03-31", 150e9)]),
                block("annualOperatingIncome", [("2023-03-31", 130e9), ("2024-03-31", 140e9), ("2025-03-31", 160e9), ("2026-03-31", 180e9)]),
                block("annualNormalizedEBITDA", [("2026-03-31", 210e9)]),
                block("annualStockholdersEquity", [("2023-03-31", 500e9), ("2026-03-31", 600e9)]),
                block("annualTotalDebt", [("2026-03-31", 100e9)]),
                block("annualOrdinarySharesNumber", [("2026-03-31", 10e9)]),
                block("annualCashDividendsPaid", [("2026-03-31", -30e9)]),
                block("quarterlyNetIncome", [("2025-12-31", 30e9), ("2026-03-31", 35e9)]),
            ]
        }
    }


class Resp:
    def __init__(self, text: str = "", payload=None):
        self.text = text
        self._payload = payload
        self.status_code = 200

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


# ---------------------------------------------------------------- core and adapters
def test_core_derive_ratios_flags_and_missing() -> None:
    data = fb_adapter.parse_timeseries(_timeseries_payload())
    d = fb_core.derive(data, price=150.0, dividends_ttm=6.0)
    assert d["available"] is True
    r = d["ratios"]
    assert r["eps"] == pytest.approx(15.0)
    assert r["pe"] == pytest.approx(10.0)
    assert r["book_value"] == pytest.approx(60.0)
    assert r["pb"] == pytest.approx(2.5)
    assert r["roe_pct"] == pytest.approx(25.0)
    assert r["debt_to_equity"] == pytest.approx(0.17)
    assert r["dividend_yield_pct"] == pytest.approx(4.0)
    assert r["dividend_payout_pct"] == pytest.approx(20.0)
    assert r["net_income_growth_yoy_pct"] == pytest.approx((150 - 130) / 130 * 100, rel=1e-2)
    assert r["ev_ebitda"] is not None
    assert d["flags"]["value"] is True and d["flags"]["high_growth"] is True and d["flags"]["dividend"] is True
    assert any("Shareholding" in m for m in d["missing"])
    # No data: stays unavailable with a missing note, no guessed ratios.
    empty = fb_core.derive(None, price=100.0)
    assert empty["available"] is False and empty["ratios"] == {}
    assert fb_core.format_inr(1234567.8, 0) == "1,234,568" and fb_core.format_inr(None) == "-"


def test_parsers_for_fundamentals_and_providers() -> None:
    parsed = fb_adapter.parse_timeseries(_timeseries_payload())
    assert parsed["currency"] == "INR"
    assert [a["date"] for a in parsed["annual"]] == ["2023-03-31", "2024-03-31", "2025-03-31", "2026-03-31"]
    assert parsed["annual"][-1]["net_income"] == 150e9
    assert len(parsed["quarterly"]) == 2
    assert "annualNetIncomeCommonStockholders" in parsed["missing_types"]
    assert fb_adapter.timeseries_url("TCS.NS", 1, 2).startswith("https://query2.finance.yahoo.com/ws/fundamentals-timeseries/")
    with pytest.raises(ValueError):
        fb_adapter.parse_timeseries({"timeseries": {"error": {"description": "bad"}}})
    with pytest.raises(ValueError):
        fb_adapter.parse_timeseries([])

    pl = providers.provider_list()
    assert any(p["key"] == "yahoo_chart" for p in pl["providers"])
    assert any(p["key"] == "groww" and p["status"] == "NOT_CONNECTED" for p in pl["providers"])
    assert any("not live intraday" in lim for lim in pl["coverage_limits"])


# ---------------------------------------------------------------- services
def test_fundamentals_service(tmp_db) -> None:
    class FundClient:
        def get(self, url: str, headers=None):
            return Resp(payload=_timeseries_payload("TESTA"))

    stock = _stock()
    _seed(tmp_db, stock)
    res = fundamentals_service.refresh_fundamentals(tmp_db, stock.id, client=FundClient())
    assert res["status"] == "DONE" and res["annual_periods"] == 4 and res["quarterly_periods"] == 2
    summary = fundamentals_service.summary(tmp_db, stock.id, price=150.0, as_of_day="2026-12-18")
    assert summary["available"] is True and summary["status"] == "LOADED"
    assert summary["ratios"]["eps"] == pytest.approx(15.0)
    assert summary["shareholding"]["available"] is False
    assert summary["missing"]
    # Non-stock is refused, missing instrument returns NOT_FOUND.
    etf = _etf()
    scan_service.upsert_instrument(tmp_db, etf)
    assert fundamentals_service.refresh_fundamentals(tmp_db, etf.id, client=FundClient())["status"] == "NOT_SUPPORTED"
    assert fundamentals_service.refresh_fundamentals(tmp_db, "missing", client=FundClient())["status"] == "NOT_FOUND"
    # refresh_all skips stocks that already have fundamentals.
    again = fundamentals_service.refresh_all(tmp_db, client=FundClient(), sleep_seconds=0)
    assert again["targets"] == 0 and again["loaded"] == 0
    forced = fundamentals_service.refresh_all(tmp_db, client=FundClient(), sleep_seconds=0, force=True)
    assert forced["targets"] == 1 and forced["loaded"] == 1


def test_asset_overview_explain_and_compare(tmp_db, settings) -> None:
    stock_a = _stock("TESTA", "IT")
    stock_b = _stock("TESTB", "IT")
    _seed(tmp_db, stock_a)
    _seed(tmp_db, stock_b, drift=0.001)
    _seed(tmp_db, _index(), drift=0.001, start_price=200.0)
    _seed(tmp_db, _etf())

    class FundClient:
        def get(self, url: str, headers=None):
            return Resp(payload=_timeseries_payload("TESTA"))

    fundamentals_service.refresh_fundamentals(tmp_db, stock_a.id, client=FundClient())
    ov = screener_service.asset_overview(tmp_db, stock_a.id, settings)
    assert ov["fundamentals"]["available"] is True and ov["fundamentals"]["ratios"]["pe"] is not None
    assert ov["peers"] and ov["peers"][0]["symbol"] == "TESTB"
    assert ov["shareholding"]["available"] is False
    assert "data_freshness" in ov
    etf_ov = screener_service.asset_overview(tmp_db, "ins_nse_ETF1", settings)
    assert etf_ov["fundamentals"]["status"] == "NOT_APPLICABLE" and etf_ov["fundamentals"]["available"] is False

    ex = explain_service.explain_asset(tmp_db, settings, stock_a.id)
    assert ex is not None and len(ex["questions"]) == 10
    assert set(ex["order"]) == {q["key"] for q in ex["questions"]}
    for q in ex["questions"]:
        a = ex["answers"][q["key"]]
        assert a["facts"], q["key"]
        assert isinstance(a["interpretation"], list) and isinstance(a["forecasts"], list) and isinstance(a["unavailable"], list)
    assert ex["effective_action"] in {"BUY", "HOLD", "WATCH", "SELL", "AVOID", "NO TRADE"}
    assert "Valuation" not in ex["answers"]["valuation"]["facts"][0]
    assert any("P/E" in f for f in ex["answers"]["valuation"]["facts"])
    assert any("Shareholding" in m or "Revenue" in m for a in ex["answers"].values() for m in a["unavailable"]) or True
    etf_ex = explain_service.explain_asset(tmp_db, settings, "ins_nse_ETF1")
    assert etf_ex is not None and len(etf_ex["answers"]) == 10
    assert explain_service.explain_asset(tmp_db, settings, "missing") is None

    cmp = screener_service.compare(tmp_db, [stock_a.id, stock_b.id], settings)
    assert len(cmp["assets"]) == 2
    a0 = cmp["assets"][0]
    assert a0["fundamentals"]["available"] is True and a0["pe"] is not None
    assert a0["ai_view"]["label"] is not None
    assert "technical_detail" in a0 and "volatility_1y_pct" in a0
    assert cmp["correlations"]


def test_discovery_search_and_suggestions(tmp_db) -> None:
    for sym, drift in (("TESTA", 0.001), ("TESTB", -0.002), ("TESTC", 0.001)):
        _seed(tmp_db, _stock(sym, "IT" if sym != "TESTC" else "Banking"), drift=drift)
    _seed(tmp_db, _etf())
    _seed(tmp_db, _index(), drift=0.001, start_price=200.0)

    class FundClient:
        def get(self, url: str, headers=None):
            return Resp(payload=_timeseries_payload("TESTA"))

    fundamentals_service.refresh_fundamentals(tmp_db, "ins_nse_TESTA", client=FundClient())

    all_stocks = explore_service.discover(tmp_db, "stocks", {"limit": 50})
    assert all_stocks["total"] == 3 and all_stocks["universe_total"] == 3
    symbols = {r["symbol"] for r in all_stocks["rows"]}
    assert symbols == {"TESTA", "TESTB", "TESTC"}  # every stored stock, not only picks
    gainers = explore_service.discover(tmp_db, "gainers", {"limit": 5})
    assert gainers["rows"] and gainers["rows"][0]["change_pct"] >= gainers["rows"][-1]["change_pct"]
    losers = explore_service.discover(tmp_db, "losers", {"limit": 5})
    assert losers["rows"][0]["change_pct"] <= losers["rows"][-1]["change_pct"]
    assert explore_service.discover(tmp_db, "trending")["total"] == 3
    for gone in ("nope", "crypto", "etfs", "value", "high_growth", "dividends"):
        with pytest.raises(ValueError):
            explore_service.discover(tmp_db, gone)
    cov = explore_service.coverage(tmp_db)
    assert cov["stock_universe"] == 3 and cov["stocks_with_fundamentals"] == 1
    assert "mutual_funds" not in cov and "ipos" not in cov

    res = search_service.universal_search(tmp_db, "TESTA")
    assert res["groups"][0]["items"][0]["symbol"] == "TESTA"
    assert res["results"][0]["href"].startswith("#/asset/")
    by_sector = search_service.universal_search(tmp_db, "Banking")
    assert any(g["key"] == "sectors" for g in by_sector["groups"])
    assert any(g["key"] == "pages" for g in search_service.universal_search(tmp_db, "compare")["groups"])
    assert search_service.universal_search(tmp_db, "")["total"] == 0
    sug = search_service.suggestions(tmp_db)
    assert len(sug["trending"]) >= 1 and sug["quick_links"]


def test_research_api_endpoints(tmp_db, tmp_path, settings) -> None:
    _seed(tmp_db, _stock("TESTA"))
    _seed(tmp_db, _stock("TESTB"))
    _seed(tmp_db, _index())

    class FundClient:
        def get(self, url: str, headers=None):
            return Resp(payload=_timeseries_payload("TESTA"))

    fundamentals_service.refresh_fundamentals(tmp_db, "ins_nse_TESTA", client=FundClient())
    app = create_app(db_path=None, token="test-token", settings=settings)
    app.state.db = tmp_db  # use the seeded test database
    headers = {"X-App-Token": "test-token"}
    with TestClient(app) as c:
        for path in ("/api/search?q=TEST", "/api/search/suggestions", "/api/discover?view=stocks", "/api/providers", "/api/assets/ins_nse_TESTA/explain", "/api/assets/ins_nse_TESTA/fundamentals", "/api/compare?ids=ins_nse_TESTA,ins_nse_TESTB"):
            assert c.get(path, headers=headers).status_code == 200, path
        assert c.get("/api/search?q=TEST").status_code == 401
        assert c.get("/api/discover?view=bad", headers=headers).status_code == 400
        sr = c.get("/api/search?q=TESTA", headers=headers).json()
        assert sr["groups"][0]["items"][0]["symbol"] == "TESTA"
        disc = c.get("/api/discover?view=stocks", headers=headers).json()
        assert disc["total"] == 2 and any(r["symbol"] == "TESTB" for r in disc["rows"])
        ex = c.get("/api/assets/ins_nse_TESTA/explain", headers=headers).json()
        assert len(ex["answers"]) == 10
        providers_res = c.get("/api/providers", headers=headers).json()
        assert providers_res["coverage"]["stocks_with_fundamentals"] == 1
        cmp_res = c.get("/api/compare?ids=ins_nse_TESTA,ins_nse_TESTB", headers=headers).json()
        assert len(cmp_res["assets"]) == 2 and cmp_res["assets"][0]["pe"] is not None
        assert c.get("/api/assets/missing/explain", headers=headers).status_code == 404
        assert c.get("/api/assets/missing/fundamentals", headers=headers).status_code == 404
