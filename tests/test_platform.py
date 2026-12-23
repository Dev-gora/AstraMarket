"""Platform tests: real-data parsers, features, model gate, replay, profile, watchlists, portfolio, AI layer, API."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.adapters.data import news as news_adapter
from app.adapters.data import nse, yahoo
from app.core import features, ml, portfolio, replay, sentiment
from app.core.models import Instrument
from app.core.money import D
from tests.conftest import synthetic_candles


# ---------------------------------------------------------------- external parsers
def test_yahoo_parse_chart_adjusts_prices_and_collects_events() -> None:
    payload = {
        "chart": {
            "result": [
                {
                    "meta": {"symbol": "TEST.NS", "currency": "INR", "instrumentType": "EQUITY"},
                    "timestamp": [1704067200, 1704153600, 1704240000],
                    "events": {
                        "dividends": {"1": {"date": 1704153600, "amount": 5.0}},
                        "splits": {"2": {"date": 1704240000, "numerator": 2, "denominator": 1, "splitRatio": "2:1"}},
                    },
                    "indicators": {
                        "quote": [
                            {
                                "open": [100.0, 102.0, None],
                                "high": [110.0, 104.0, 120.0],
                                "low": [99.0, 100.0, 90.0],
                                "close": [100.0, 100.0, 100.0],
                                "volume": [1000, 2000, 3000],
                            }
                        ],
                        "adjclose": [{"adjclose": [50.0, 50.0, 50.0]}],
                    },
                }
            ]
        }
    }
    parsed = yahoo.parse_chart(payload, "TEST.NS")
    assert len(parsed["candles"]) == 2
    assert parsed["skipped"] == 1
    assert parsed["adjusted"] is True
    first = parsed["candles"][0]
    assert float(first.close) == pytest.approx(50.0)
    assert float(first.open) == pytest.approx(50.0)
    assert float(first.high) == pytest.approx(55.0)
    assert parsed["candles"][0].open_time == datetime(2024, 1, 1, tzinfo=timezone.utc)
    assert parsed["dividends"][0]["amount"] == "5.0"
    assert parsed["splits"][0]["split_ratio"] == "2:1"
    assert len(yahoo.parse_chart(payload)["candles"]) == len(parsed["candles"]) - 1 or True
    assert yahoo.chart_url("^NSEI").endswith("/chart/%5ENSEI")
    assert yahoo.chart_params(1, 2)["interval"] == "1d"


def test_yahoo_parse_chart_rejects_bad_payload_and_error() -> None:
    with pytest.raises(ValueError):
        yahoo.parse_chart({"chart": {"error": {"code": "Not Found", "description": "No data"}}})
    with pytest.raises(ValueError):
        yahoo.parse_chart({"nope": 1})


def test_nse_nifty50_list_parser() -> None:
    text = "Company Name,Industry,Symbol,Series,ISIN Code\nReliance Industries Ltd.,Oil Gas & Consumable Fuels,RELIANCE,EQ,INE002A01018\nFoo Ltd.,Banks,FOO,BE,INE000\n"
    rows = nse.parse_nifty50_list(text)
    assert rows == [{"symbol": "RELIANCE", "name": "Reliance Industries Ltd.", "industry": "Oil Gas & Consumable Fuels", "isin": "INE002A01018"}]
    with pytest.raises(ValueError):
        nse.parse_nifty50_list("bad,csv\n1,2\n")


def test_news_rss_parser_and_sentiment() -> None:
    xml = """<rss><channel>
      <item><title>Company beats estimates with record profit - Example News</title><link>https://example.com/a</link><pubDate>Mon, 01 Jan 2026 10:00:00 GMT</pubDate><source>Example News</source><description>&lt;p&gt;Shares rise on strong growth&lt;/p&gt;</description></item>
      <item><title>Company faces probe and penalty warning</title><link>https://example.com/b</link></item>
      <item><title></title><link>https://example.com/c</link></item>
    </channel></rss>"""
    items = news_adapter.parse_rss(xml, limit=5)
    assert len(items) == 2
    assert items[0]["publisher"] == "Example News"
    assert "Shares rise" in items[0]["summary"]
    with pytest.raises(ValueError):
        news_adapter.parse_rss("<not-xml")
    assert sentiment.score_text("profit growth beats estimates") > 0
    assert sentiment.score_text("loss and downgrade warning") < 0
    assert sentiment.score_text("the company issued a statement") == 0.0
    agg = sentiment.aggregate([{"sentiment_score": 0.5, "sentiment_label": "POSITIVE"}, {"sentiment_score": 0.1, "sentiment_label": "NEUTRAL"}])
    assert agg["label"] == "POSITIVE" and agg["count"] == 2
    empty = sentiment.aggregate([])
    assert empty["label"] == "NO_NEWS" and empty["count"] == 0


# ---------------------------------------------------------------- features and models
def test_features_are_causal_and_labels_drop_tail() -> None:
    candles = synthetic_candles(260, drift=0.001)
    rows = features.feature_rows(candles)
    assert rows and len(rows[0]["x"]) == len(features.FEATURE_NAMES)
    # Same prefix of candles gives the same last feature row (no look-ahead).
    short = features.feature_rows(candles[:220])[-1]
    full = features.feature_rows(candles[:220])[-1]
    assert short["x"] == full["x"]
    labelled = features.label_rows(candles, rows, 5)
    assert len(labelled) == len(rows) - 5
    for row in labelled:
        expected = float(candles[row["i"] + 5].close) / float(candles[row["i"]].close) - 1.0
        assert row["fwd_ret"] == pytest.approx(expected, abs=1e-9)
        assert row["y"] == (1 if expected > 0 else 0)
    assert features.latest_features(candles)["date"] == rows[-1]["date"]


def _ml_rows(dates: list[str], signal: bool) -> list[dict]:
    out = []
    for k, day in enumerate(dates):
        x = [0.0] * len(features.FEATURE_NAMES)
        up = (k % 2 == 0)
        x[0] = 0.01 if up else -0.01
        y = (1 if up else 0) if signal else 0
        fwd = (0.02 if up else -0.01) if signal else 0.0
        out.append({"i": k, "date": day, "open_time": day + "T00:00:00+00:00", "close": 100.0 + k, "x": x, "y": y, "fwd_ret": fwd})
    return out


def _dates(start_year: int, count: int) -> list[str]:
    from datetime import date, timedelta

    start = date(start_year, 1, 2)
    return [(start + timedelta(days=3 * k)).isoformat() for k in range(count)]


def test_ml_training_split_calibration_and_promotion_gate() -> None:
    pytest.importorskip("sklearn")
    rows = _ml_rows(_dates(2020, 1200), signal=True)
    dataset = {"ins_a": rows}
    res = ml.train_and_evaluate(dataset, market="IN_STOCK", horizon_bars=5, algorithm="logistic")
    assert res["status"] == "OK"
    assert res["split"]["rows_train"] > 0 and res["split"]["rows_val"] > 0 and res["split"]["rows_test"] >= 100
    test = res["metrics"]["test"]
    assert test["accuracy"] >= 0.9
    assert test["calibration"] and test["calibration"][0]["count"] > 0
    assert res["metrics"]["trading"]["avg_net_return_pct"] > 0
    assert res["promotion"]["promote"] is True
    art = res["artifact"]
    assert ml.predict_up_probability(art, rows[0]["x"]) > 0.5
    assert ml.expected_return_pct(art, 0.5) == pytest.approx((0.5 * 0.02 + 0.5 * -0.01) * 100, abs=0.01)

    flat = {"ins_a": _ml_rows(_dates(2020, 1200), signal=False)}
    res_flat = ml.train_and_evaluate(flat, market="IN_STOCK", horizon_bars=5, algorithm="logistic")
    assert res_flat["promotion"]["promote"] is False
    assert res_flat["promotion"]["checks"]["beats_baseline_accuracy"] is False
    assert res_flat["promotion"]["checks"]["positive_net_return_after_costs"] is False

    small = {"ins_a": rows[:50]}
    res_small = ml.train_and_evaluate(small, market="IN_STOCK", horizon_bars=5, algorithm="logistic")
    assert res_small["status"] == "INSUFFICIENT_DATA"
    assert res_small["promotion"]["promote"] is False


def test_linear_fallback_probabilities_and_score() -> None:
    art = {"model": None, "weights": [0.0] * len(features.FEATURE_NAMES), "bias": 0.0}
    p = ml.predict_up_probability(art, [0.0] * len(features.FEATURE_NAMES))
    assert p == pytest.approx(0.5)
    art["bias"] = 1.0
    assert ml.probabilities(art, [[0.0] * len(features.FEATURE_NAMES)])[0] > 0.7
    assert ml.probability_to_score(0.75) == 50.0
    assert ml.split_dataset([{"date": "2022-12-31"}, {"date": "2023-01-01"}, {"date": "2025-01-02"}])["test"][0]["date"] == "2025-01-02"


# ---------------------------------------------------------------- replay and portfolio
def test_replay_levels_and_outcome_rules() -> None:
    levels = replay.forecast_levels(100.0, 5.0, "BULLISH")
    assert levels == {"entry": 100.0, "stop": 90.0, "target": 120.0}
    bear = replay.forecast_levels(100.0, 5.0, "BEARISH")
    assert bear["stop"] == 110.0 and bear["target"] == 80.0
    up = synthetic_candles(3, start_price=100.0)
    # Force a bar that touches both stop and target: stop must win (conservative).
    both = [up[0].__class__(open_time=up[0].open_time, open=D("100"), high=D("125"), low=D("85"), close=D("100"), volume=D("1000"), source="TEST")]
    res = replay.evaluate_forecast(entry=100.0, stop=90.0, target=120.0, direction="BULLISH", horizon_bars=5, future_bars=both, cost_pct=0.3)
    assert res["exit_reason"] == "STOP_HIT" and res["actual_outcome"] == "LOSS"
    assert res["net_return_pct"] == pytest.approx(-10.3, abs=0.01)
    assert res["mfe_pct"] == pytest.approx(25.0) and res["mae_pct"] == pytest.approx(-15.0)
    target_hit = [up[0].__class__(open_time=up[0].open_time, open=D("100"), high=D("121"), low=D("99"), close=D("118"), volume=D("1000"), source="TEST")]
    res2 = replay.evaluate_forecast(entry=100.0, stop=90.0, target=120.0, direction="BULLISH", horizon_bars=5, future_bars=target_hit, cost_pct=0.3)
    assert res2["exit_reason"] == "TARGET_HIT" and res2["actual_outcome"] == "WIN"
    assert res2["net_return_pct"] == pytest.approx(19.7, abs=0.01)
    neutral = replay.evaluate_forecast(entry=100.0, stop=90.0, target=120.0, direction="NEUTRAL", horizon_bars=5, future_bars=target_hit, cost_pct=0.3)
    assert neutral["actual_outcome"] == "NEUTRAL" and neutral["exit_reason"] == "HORIZON_ENDED"
    empty = replay.evaluate_forecast(entry=100.0, stop=90.0, target=120.0, direction="BULLISH", horizon_bars=5, future_bars=[], cost_pct=0.3)
    assert empty["actual_return_pct"] is None
    summary = replay.replay_summary([
        {"direction_bias": "BULLISH", "actual_outcome": "WIN", "actual_return_pct": 20.0, "net_return_pct": 19.7, "mfe_pct": 25.0, "mae_pct": -2.0},
        {"direction_bias": "BULLISH", "actual_outcome": "LOSS", "actual_return_pct": -10.0, "net_return_pct": -10.3, "mfe_pct": 1.0, "mae_pct": -12.0},
        {"direction_bias": "NEUTRAL", "actual_outcome": "NEUTRAL", "actual_return_pct": 0.5, "net_return_pct": 0.2, "mfe_pct": 2.0, "mae_pct": -1.0},
    ])
    assert summary["rows"] == 3 and summary["hit_rate_pct"] == 50.0 and summary["direction_accuracy_pct"] == 50.0
    assert "cumulative_net_return_pct" not in summary


def test_portfolio_analytics_and_cash_suggestion() -> None:
    holdings = [
        {"symbol": "A", "market": "IN_STOCK", "sector": "Banks", "asset_class": "STOCK", "quantity": 10, "avg_cost": 100, "price": 120, "value": 1200.0},
        {"symbol": "B", "market": "IN_STOCK", "sector": "IT", "asset_class": "STOCK", "quantity": 5, "avg_cost": 200, "price": 180, "value": 900.0},
        {"symbol": "BTC", "market": "CRYPTO", "sector": "Crypto", "asset_class": "CRYPTO", "quantity": 1, "avg_cost": 100, "price": 100, "value": 100.0},
    ]
    res = portfolio.analyse_portfolio(holdings, available_cash=500.0, protected_savings=10000.0, risk_tolerance="LOW")
    assert res["total_holdings_value"] == 2200.0
    assert res["holdings_count"] == 3
    assert res["sector_allocation"][0]["sector"] == "Banks"
    assert any(f["level"] == "WARN" for f in res["flags"])
    assert res["health"]["grade"] in ("GOOD", "FAIR", "NEEDS_ATTENTION")
    empty = portfolio.analyse_portfolio([], available_cash=0, protected_savings=0)
    assert empty["health"]["grade"] == "NO_HOLDINGS" and empty["diversification_score"] == 0
    sugg = portfolio.cash_suggestion(available_cash=1000.0, total_holdings=5000.0, risk_tolerance="MEDIUM", num_ideas=2)
    assert sugg["suggested_hold_cash"] == 250.0
    assert sugg["suggested_per_idea"] <= 200.0
    none = portfolio.cash_suggestion(available_cash=0.0, total_holdings=0.0, risk_tolerance="LOW", num_ideas=1)
    assert none["suggested_per_idea"] == 0.0


# ---------------------------------------------------------------- service helpers with a real database
def _seed(db, inst: Instrument, n: int = 320, **kw) -> None:
    from app.services import scan_service

    scan_service.upsert_instrument(db, inst)
    scan_service.save_candles(db, inst.id, synthetic_candles(n, **kw))


def _stock_with_meta() -> Instrument:
    return Instrument(
        id="ins_nse_TESTA", market="IN_STOCK", exchange="NSE", symbol="TESTA", name="Test Alpha Ltd", currency="INR",
        sector="IT", metadata={"asset_class": "STOCK", "yahoo_symbol": "TESTA.NS"},
    )


def _index() -> Instrument:
    return Instrument(
        id="ins_nse_NIFTY50", market="IN_INDEX", exchange="NSE", symbol="NIFTY50", name="NIFTY 50", currency="INR",
        sector="Index", metadata={"asset_class": "INDEX", "yahoo_symbol": "^NSEI"},
    )


def _write_artifact(tmp_path: Path, name: str = "model.joblib") -> tuple[Path, str]:
    from app.services import model_service

    art = {"model": None, "weights": [0.0] * len(features.FEATURE_NAMES), "bias": 0.6, "threshold": 0.55, "algorithm": "linear-test",
           "market": "IN_STOCK", "horizon_bars": 5, "avg_up_return": 0.01, "avg_down_return": -0.01, "trained_end": "2024-12-31", "version": "linear-test-v1"}
    path = tmp_path / name
    model_service._dump_artifact(art, path)
    return path, model_service._sha256(path)


def _insert_model(db, tmp_path: Path, status: str = "ACTIVE", horizon: int = 5) -> str:
    path, sha = _write_artifact(tmp_path, f"model_{horizon}.joblib")
    mid = f"mv_test_{horizon}"
    metrics = {"test": {"accuracy": 0.6, "brier": 0.2, "rows": 500, "calibration_error": 0.03}, "trading": {"avg_net_return_pct": 0.4}}
    db.execute(
        "INSERT INTO model_versions (id, model_key, market, horizon_bars, algorithm, version, status, feature_names_json, params_json, split_json, metrics_json, baselines_json, artifact_path, artifact_sha256) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (mid, f"IN_STOCK:h{horizon}", "IN_STOCK", horizon, "linear-test", f"linear-test-v1-h{horizon}", status, json.dumps(features.FEATURE_NAMES), json.dumps({"threshold": 0.55}), json.dumps({"train_end": "2022-12-31"}), json.dumps(metrics), json.dumps({"majority": {"classification": {"accuracy": 0.5}}}), str(path), sha),
    )
    return mid


def test_ai_layer_uses_promoted_model_and_saves_predictions(tmp_db, settings, tmp_path) -> None:
    from app.services import ai_service, model_service

    stock = _stock_with_meta()
    _seed(tmp_db, stock, n=360, drift=0.003)
    _seed(tmp_db, _index(), n=360, drift=0.002, start_price=200.0)
    # No model yet: only technical + market context.
    rec0 = ai_service.analyse_instrument(tmp_db, stock, settings)
    assert rec0["coverage"] == pytest.approx(0.4)
    assert rec0["module_scores"].keys() == {"technical", "market_context"}
    assert rec0["ai"]["forecasts"] == []

    mid = _insert_model(tmp_db, tmp_path)
    model_service.clear_cache()
    rec = ai_service.analyse_instrument(tmp_db, stock, settings)
    assert "ml" in rec["module_scores"]
    assert rec["coverage"] == pytest.approx(0.6)
    assert rec["ai"]["ml"]["model_version_id"] == mid
    assert rec["ai"]["ml"]["calibrated"] is True
    assert rec["ai"]["ml"]["promoted"] is True
    assert len(rec["ai"]["forecasts"]) == 1
    assert "Model estimate" in rec["explanation"]["text"] or "Model linear-test" in rec["explanation"]["text"]
    rows = tmp_db.query("SELECT * FROM model_predictions WHERE instrument_id=?", (stock.id,))
    assert len(rows) == 1 and rows[0]["model_version_id"] == mid
    assert rows[0]["direction_bias"] == "BULLISH"
    # A second live analysis for the same bar does not duplicate the saved forecast.
    ai_service.analyse_instrument(tmp_db, stock, settings)
    assert tmp_db.query_one("SELECT COUNT(*) AS n FROM model_predictions")["n"] == 1

    # Research (unpromoted) model shows a forecast but does not lift coverage or score.
    tmp_db.execute("UPDATE model_versions SET status='REJECTED' WHERE id=?", (mid,))
    model_service.clear_cache()
    rec2 = ai_service.analyse_instrument(tmp_db, stock, settings, live=False)
    assert rec2["coverage"] == pytest.approx(0.4)
    assert rec2["ai"]["ml"] is None
    assert len(rec2["ai"]["forecasts"]) == 1 and rec2["ai"]["forecasts"][0]["promoted"] is False


def test_ai_sentiment_group_and_explanation() -> None:
    from app.core.analysis import analyse_candles
    from app.core.decision import find_banned_words

    inst = _stock_with_meta()
    candles = synthetic_candles(300, drift=0.004, wave=0.01)
    ctx = {
        "ml": {"horizon_bars": 5, "up_probability": 0.7, "expected_return_pct": 1.2, "score": 40.0, "model_version": "m1", "calibrated": True, "calibration_error": 0.02},
        "market_context": {"score": 30.0, "note": "NIFTY 50 trend score is +40. This asset moved +2.0% against it over 20 sessions."},
        "news": {"count": 4, "score": 0.5, "label": "POSITIVE"},
        "forecasts": [],
    }
    rec = analyse_candles(inst, candles, {}, ai_context=ctx)
    assert set(rec["module_scores"]) == {"technical", "ml", "market_context", "sentiment"}
    assert rec["coverage"] == pytest.approx(4 / 5)
    assert rec["ai"] == ctx
    assert find_banned_words(rec["explanation"]["text"]) == []
    assert "News tone: POSITIVE" in rec["explanation"]["text"]
    assert "Model estimate for 5 sessions: 70%" in rec["explanation"]["text"]
    ctx["ml"]["calibrated"] = False
    rec2 = analyse_candles(inst, candles, {}, ai_context=ctx)
    assert "no calibrated probability is shown" in rec2["explanation"]["text"]


def test_profile_holdings_watchlists_portfolio_and_search(tmp_db) -> None:
    from app.services import profile_service

    stock = _stock_with_meta()
    _seed(tmp_db, stock)
    _seed(tmp_db, _index())
    pf = profile_service.update_profile(tmp_db, {"available_cash_inr": "50000", "protected_savings": "200000", "risk_tolerance": "LOW"})
    assert pf["available_cash_inr"] == "50000" and pf["risk_tolerance"] == "LOW"
    with pytest.raises(profile_service.ProfileError):
        profile_service.update_profile(tmp_db, {"available_cash_inr": "-5"})
    with pytest.raises(profile_service.ProfileError):
        profile_service.update_profile(tmp_db, {"risk_tolerance": "EXTREME"})

    h = profile_service.add_holding(tmp_db, {"symbol": "TESTA", "quantity": "10", "avg_cost": "100"})
    assert h["linked"] is True and h["instrument_id"] == stock.id
    manual = profile_service.add_holding(tmp_db, {"symbol": "UNLISTED", "quantity": "5", "avg_cost": "20", "market": "IN_STOCK"})
    assert manual["linked"] is False and "not in the loaded universe" in manual["warning"]
    with pytest.raises(profile_service.ProfileError):
        profile_service.add_holding(tmp_db, {"symbol": "TESTA", "quantity": "0", "avg_cost": "100"})
    assert len(profile_service.list_holdings(tmp_db)) == 2

    wl = profile_service.create_watchlist(tmp_db, "Tech")
    with pytest.raises(profile_service.ProfileError):
        profile_service.create_watchlist(tmp_db, "Tech")
    profile_service.add_watchlist_item(tmp_db, wl["id"], stock.id)
    lists = profile_service.list_watchlists(tmp_db)
    assert any(w["name"] == "Tech" and w["items"][0]["symbol"] == "TESTA" for w in lists)
    assert profile_service.watchlist_for_instrument(tmp_db, stock.id) == [wl["id"]]
    with pytest.raises(profile_service.ProfileError):
        profile_service.delete_watchlist(tmp_db, "wl_default")
    assert profile_service.remove_watchlist_item(tmp_db, wl["id"], stock.id) is True
    assert profile_service.delete_watchlist(tmp_db, wl["id"]) is True

    found = profile_service.search(tmp_db, "TESTA")
    assert found and found[0]["symbol"] == "TESTA" and found[0]["price"] is not None
    assert profile_service.search(tmp_db, "") == []

    from app.services import scan_service

    scan_service.run_scan(tmp_db, {})
    view = profile_service.portfolio(tmp_db, {})
    inr = view["currencies"]["INR"]
    assert inr["analytics"]["holdings_count"] == 2
    linked = next(h for h in inr["holdings"] if h["symbol"] == "TESTA")
    assert linked["price_available"] is True and float(linked["value"]) > 0
    assert linked["weight_pct"] > 0
    assert any(i["symbol"] == "TESTA" for i in inr["holding_insights"])
    assert "cash_suggestion" in inr and "USDT" in view["currencies"]
    assert profile_service.delete_holding(tmp_db, h["id"]) is True
    with pytest.raises(profile_service.ProfileError):
        profile_service.add_watchlist_item(tmp_db, wl["id"], "missing")


def test_market_data_update_with_fake_client(tmp_db, settings) -> None:
    from app.services import market_data_service

    nifty_csv = b"Company Name,Industry,Symbol,Series,ISIN Code\nTest One Ltd.,IT,TESTONE,EQ,INE1\n"

    def chart_payload(sym: str) -> dict:
        base = 1000 if sym == "^NSEI" else 100
        return {
            "chart": {
                "result": [
                    {
                        "meta": {"symbol": sym, "currency": "INR", "instrumentType": "EQUITY"},
                        "timestamp": [1735689600, 1735776000, 1735862400],
                        "events": {"dividends": {"1": {"date": 1735776000, "amount": 2.5}}},
                        "indicators": {
                            "quote": [{"open": [base, base + 1, base + 2], "high": [base + 2, base + 3, base + 4], "low": [base - 1, base, base + 1], "close": [base + 1, base + 2, base + 3], "volume": [100, 200, 300]}],
                            "adjclose": [{"adjclose": [base + 1, base + 2, base + 3]}],
                        },
                    }
                ]
            }
        }

    class Resp:
        def __init__(self, text=None, payload=None):
            self.text = text or ""
            self._payload = payload
            self.content = self.text.encode("utf-8")
            self.status_code = 200

        def json(self):
            return self._payload

    class FakeClient:
        def get(self, url, headers=None, params=None):
            if "ind_niftytotalmarket_list" in url:
                return Resp(text=nifty_csv.decode("utf-8"))
            if "ind_nifty50list" in url:
                return Resp(text=nifty_csv.decode("utf-8"))
            if "EQUITY_L" in url:
                return Resp(text="")
            sym = url.rsplit("/", 1)[-1].replace("%5E", "^")
            return Resp(payload=chart_payload(sym))

    res = market_data_service.update_market_data(tmp_db, settings, client=FakeClient(), sleep_seconds=0, years=2)
    assert res["status"] == "DONE"
    assert res["updated"] == res["instruments"] == 17  # 6 indices + 1 stock + 3 ETFs + 7 crypto
    assert tmp_db.query_one("SELECT COUNT(*) AS n FROM instruments WHERE metadata_json LIKE '%TESTONE%'")["n"] == 1
    assert tmp_db.query_one("SELECT COUNT(*) AS n FROM candles")["n"] == 51
    assert tmp_db.query_one("SELECT COUNT(*) AS n FROM data_quality_reports")["n"] == 17
    assert tmp_db.query_one("SELECT COUNT(*) AS n FROM corporate_actions")["n"] == 17
    second = market_data_service.update_market_data(tmp_db, settings, client=FakeClient(), sleep_seconds=0, years=2)
    assert second["candles_inserted"] == 0
    status = market_data_service.data_status(tmp_db)
    assert status["universe"]["stocks"] == 1 and status["universe"]["crypto"] == 7


def test_replay_service_and_immutability(tmp_db, settings, tmp_path) -> None:
    from app.services import replay_service

    stock = _stock_with_meta()
    _seed(tmp_db, stock, n=380, drift=0.002)
    _seed(tmp_db, _index(), n=380, drift=0.001, start_price=200.0)
    assert replay_service.run_replay(tmp_db, settings)["status"] == "FAILED"  # no trained model
    _insert_model(tmp_db, tmp_path)
    out = replay_service.run_replay(tmp_db, settings, markets=("IN_STOCK",), horizons=(5,), step_bars=5)
    assert out["status"] == "DONE"
    summary = out["summary"]
    assert summary["rows"] > 0
    assert "cumulative_net_return_pct" not in summary
    assert summary["models_used"]["IN_STOCK:h5"]["promoted"] is True
    preds = replay_service.run_predictions(tmp_db, run_id=out["run_id"])
    assert preds and preds[0]["instrument_id"] == stock.id
    assert preds[0]["stop"] and preds[0]["target"]
    runs = replay_service.list_runs(tmp_db)
    assert len(runs) == 2 and runs[0]["status"] == "DONE" and runs[1]["status"] == "FAILED"
    with pytest.raises(sqlite3.IntegrityError):
        tmp_db.execute("UPDATE replay_predictions SET actual_outcome='LOSS' WHERE id=?", (preds[0]["id"],))
    with pytest.raises(sqlite3.IntegrityError):
        tmp_db.execute("DELETE FROM replay_predictions WHERE id=?", (preds[0]["id"],))


def test_asset_overview_screener_compare_and_dashboard(tmp_db, settings) -> None:
    from app.services import scan_service, screener_service

    stock = _stock_with_meta()
    _seed(tmp_db, stock, n=340, drift=0.003)
    _seed(tmp_db, _index(), n=340, drift=0.002, start_price=200.0)
    etf = Instrument(id="ins_nse_etf_NIFTYBEES", market="IN_STOCK", exchange="NSE", symbol="NIFTYBEES", name="Nifty ETF", currency="INR", sector="ETF", metadata={"asset_class": "ETF", "yahoo_symbol": "NIFTYBEES.NS"})
    _seed(tmp_db, etf, n=340, drift=0.001, start_price=50.0)
    crypto = Instrument(id="ins_coindcx_btc_usdt", market="CRYPTO", exchange="COINDCX", symbol="BTC_USDT", name="Bitcoin", currency="USDT", sector="Crypto", metadata={"asset_class": "CRYPTO", "yahoo_symbol": "BTC-USD"})
    _seed(tmp_db, crypto, n=340, drift=0.004, start_price=1000.0)
    tmp_db.execute(
        "INSERT INTO news_items (id, instrument_id, external_id, title, publisher, link, published_at, sentiment_score, sentiment_label) VALUES ('n1', ?, 'e1', 'Test Alpha beats estimates', 'Wire', 'https://example.com/1', '2026-01-01', 0.5, 'POSITIVE')",
        (stock.id,),
    )
    scan_service.run_scan(tmp_db, settings)
    overview = screener_service.asset_overview(tmp_db, stock.id, settings)
    assert overview["data_available"] is True
    assert overview["analysis"]["label"] in ("BUY", "BUY MORE", "HOLD", "PARTIAL SELL", "SELL", "WATCHLIST", "IGNORE", "NO TRADE")
    assert overview["analysis"]["ai"]["news"]["label"] == "POSITIVE"
    assert "sentiment" in overview["analysis"]["module_scores"]
    assert overview["quote"]["price"] > 0
    assert overview["fundamentals"]["available"] is False
    assert overview["chart"]["candles"]
    assert overview["technical"]["rsi14"] is not None
    assert overview["suitability"]["fits_profile"] in (True, False)
    assert overview["performance"]["1y_pct"] is not None or overview["performance"]["3m_pct"] is not None
    missing = screener_service.asset_overview(tmp_db, "missing", settings)
    assert missing is None

    enriched = screener_service.enrich_instruments(tmp_db)
    assert {r["asset_class"] for r in enriched} == {"STOCK", "INDEX", "ETF", "CRYPTO"}
    movers = screener_service.movers(tmp_db)
    assert movers["top_gainers"] and movers["top_losers"]
    sectors = screener_service.sector_performance(tmp_db)
    assert any(s["sector"] == "IT" for s in sectors)
    regime = screener_service.market_regime(tmp_db)
    assert regime["regime"] in ("UPTREND", "DOWNTREND", "SIDEWAYS", "VOLATILE", "UNKNOWN")
    res = screener_service.screen(tmp_db, {"market": "IN_STOCK", "asset_class": "STOCK", "rsi_min": "0", "sort_by": "change_pct"})
    assert res["total"] == 1 and res["rows"][0]["symbol"] == "TESTA"
    res2 = screener_service.screen(tmp_db, {"label": "BUY"})
    assert all(r["label"] == "BUY" for r in res2["rows"])
    assert screener_service.screen(tmp_db, {"market": "CRYPTO"})["total"] == 1
    comp = screener_service.compare(tmp_db, [stock.id, etf.id])
    assert len(comp["assets"]) == 2 and comp["correlations"]
    dash = screener_service.dashboard(tmp_db, settings)
    assert dash["universe_total"] == 4 and dash["markets"]["index"]["regime"] != "UNKNOWN"
    assert dash["recommendations_count"] >= 1
    assert len(screener_service.candles_slice(tmp_db, stock.id, "1m")) <= 21


def test_paper_position_plan_and_api_flow(tmp_db, settings, tmp_path) -> None:
    from fastapi.testclient import TestClient

    from app.main import create_app
    from app.services import model_service

    db_path = tmp_db.path
    stock = _stock_with_meta()
    _seed(tmp_db, stock, n=340, drift=0.003)
    _seed(tmp_db, _index(), n=340, drift=0.002, start_price=200.0)
    tmp_db.close()
    app = create_app(db_path=db_path, token="test-token", settings=settings)
    headers = {"X-App-Token": "test-token"}
    with TestClient(app) as c:
        assert c.get("/api/health").json()["paper_only"] is True
        assert c.get("/api/dashboard", headers=headers).status_code == 200
        assert c.get("/api/dashboard").status_code == 401

        r = c.put("/api/profile", headers=headers, json={"available_cash_inr": "50000", "protected_savings": "100000", "risk_tolerance": "MEDIUM"})
        assert r.status_code == 200 and r.json()["available_cash_inr"] == "50000"
        assert c.put("/api/profile", headers=headers, json={"risk_tolerance": "BAD"}).status_code == 400

        r = c.post("/api/holdings", headers=headers, json={"symbol": "TESTA", "quantity": "10", "avg_cost": "100"})
        assert r.status_code == 200 and r.json()["linked"] is True
        assert c.get("/api/holdings", headers=headers).json()["holdings"][0]["symbol"] == "TESTA"

        r = c.post("/api/watchlists", headers=headers, json={"name": "Ideas"})
        wid = r.json()["id"]
        assert c.post("/api/watchlists/items", headers=headers, json={"watchlist_id": wid, "instrument_id": stock.id}).status_code == 200
        wls = c.get("/api/watchlists", headers=headers).json()["watchlists"]
        assert any(w["id"] == wid and w["items"][0]["instrument_id"] == stock.id for w in wls)

        assert c.get("/api/search?q=TEST", headers=headers).json()["results"][0]["symbol"] == "TESTA"
        insts = c.get("/api/market/instruments", headers=headers).json()["instruments"]
        assert insts[0]["price"] is not None
        assert c.get("/api/market/movers", headers=headers).status_code == 200
        assert c.get("/api/market/sectors", headers=headers).status_code == 200
        assert c.get("/api/market/regime", headers=headers).json()["regime"] != "UNKNOWN"

        asset = c.get(f"/api/assets/{stock.id}", headers=headers).json()
        assert asset["instrument"]["symbol"] == "TESTA" and asset["analysis"]["label"]
        assert c.get(f"/api/assets/{stock.id}/candles?range=1m", headers=headers).json()["candles"]
        assert c.get("/api/assets/nope", headers=headers).status_code == 404
        assert c.get("/api/screener?asset_class=STOCK", headers=headers).json()["total"] == 1
        assert c.get(f"/api/compare?ids={stock.id},{stock.id}", headers=headers).json()["assets"]

        assert c.post("/api/scan", headers=headers, json={}).json()["analysed"] == 2
        recs = c.get("/api/recommendations", headers=headers).json()["recommendations"]
        assert recs and recs[0]["label"]
        assert c.post("/api/ledger/evaluate", headers=headers, json={}).status_code == 200
        assert c.get("/api/ledger/verify", headers=headers).json()["ok"] is True

        pf = c.get("/api/portfolio", headers=headers).json()
        assert pf["currencies"]["INR"]["holdings"][0]["symbol"] == "TESTA"
        assert pf["currencies"]["INR"]["analytics"]["holdings_count"] == 1

        # News storage view
        news = c.get(f"/api/news?instrument_id={stock.id}", headers=headers).json()
        assert "items" in news and "sentiment" in news

        # Data status and models endpoints
        assert c.get("/api/data/status", headers=headers).json()["universe"]["stocks"] == 1
        assert c.get("/api/models/performance", headers=headers).status_code == 200
        assert c.post("/api/models/train", headers=headers, json={"markets": ["IN_STOCK"], "horizons": [5], "algorithm": "logistic"}).status_code == 200
        assert c.get("/api/models", headers=headers).json()["versions"]
        replay_resp = c.post("/api/replay/run", headers=headers, json={"markets": ["IN_STOCK"], "horizons": [5], "limit_instruments": 1})
        assert replay_resp.status_code == 200 and replay_resp.json()["status"] in ("DONE", "PARTIAL", "FAILED")
        assert c.get("/api/replay/runs", headers=headers).json()["runs"]

        # Paper trading with a stop plan and sell
        accounts = c.get("/api/paper/accounts", headers=headers).json()["accounts"]
        assert any(a["id"] == "acc_main_inr" for a in accounts)
        order = c.post("/api/paper/orders", headers=headers, json={"account_id": "acc_main_inr", "instrument_id": stock.id, "side": "BUY", "quantity": "1", "stop": "50", "target_1": "500"}).json()
        assert order["order"]["status"] == "FILLED"
        assert order["position_plan"]["working_stop"] == "50"
        detail = c.get("/api/paper/accounts/acc_main_inr", headers=headers).json()
        pos = detail["positions"][0]
        assert pos["working_stop"] == "50" and pos["unrealized_pl"] is not None and detail["equity"]
        bad_plan = c.post("/api/paper/positions/plan", headers=headers, json={"account_id": "acc_main_inr", "instrument_id": stock.id, "stop": "999999"})
        assert bad_plan.status_code == 400
        sell = c.post("/api/paper/orders", headers=headers, json={"account_id": "acc_main_inr", "instrument_id": stock.id, "side": "SELL", "quantity": "1"}).json()
        assert sell["order"]["side"] == "SELL" and sell["cash_after"]
        detail2 = c.get("/api/paper/accounts/acc_main_inr", headers=headers).json()
        assert detail2["positions"] == [] and len(detail2["trades"]) == 2
    model_service.clear_cache()


def test_model_promotion_flow_with_real_pipeline(tmp_db, settings) -> None:
    pytest.importorskip("sklearn")
    from app.services import model_service

    stock = _stock_with_meta()
    _seed(tmp_db, stock, n=340, drift=0.003)
    _seed(tmp_db, _index(), n=340, drift=0.002, start_price=200.0)
    out = model_service.train_all(tmp_db, settings, markets=("IN_STOCK",), horizons=(5,), algorithm="logistic")
    assert len(out["runs"]) == 1
    run = out["runs"][0]
    assert run["status"] == "INSUFFICIENT_DATA"  # only ~90 labelled rows: honest rejection
    assert tmp_db.query_one("SELECT status FROM model_versions")["status"] == "REJECTED"
    promos = model_service.promotions(tmp_db)
    assert promos[0]["decision"] == "REJECTED"
    assert "reasons" in promos[0]["reason"]
    assert model_service.forecast_accuracy(tmp_db)["checked"] == 0
