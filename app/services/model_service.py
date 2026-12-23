"""Model training, versioning, controlled promotion, and performance reporting."""

from __future__ import annotations

import hashlib
import json
import pickle
import uuid
from pathlib import Path
from typing import Any, Callable

from ..core import features, ml
from ..core.models import iso, parse_iso, utcnow
from . import scan_service

MODEL_DIR_NAME = "models"
HORIZONS = (1, 5, 20)
_ARTIFACT_CACHE: dict[str, dict[str, Any]] = {}


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:20]}"


def clear_cache() -> None:
    _ARTIFACT_CACHE.clear()


def _artifact_dir(db: Any) -> Path:
    path = Path(db.path).parent / MODEL_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def _dump_artifact(artifact: dict[str, Any], path: Path) -> None:
    try:
        import joblib

        joblib.dump(artifact, path)
    except Exception:
        with open(path, "wb") as fh:
            pickle.dump(artifact, fh)


def _load_artifact(path: Path) -> dict[str, Any]:
    try:
        import joblib

        return joblib.load(path)
    except Exception:
        with open(path, "rb") as fh:
            return pickle.load(fh)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def find_benchmark(db: Any, market: str) -> Any | None:
    """NIFTY 50 index for stocks, BTC for crypto."""
    rows = scan_service.load_instruments(db)
    if market == "CRYPTO":
        for inst in rows:
            if inst.market == "CRYPTO" and (inst.metadata or {}).get("asset_class") == "CRYPTO" and inst.symbol.upper().startswith("BTC"):
                return inst
        return None
    for inst in rows:
        if inst.market == "IN_INDEX" and not (inst.metadata or {}).get("demo"):
            return inst
    return None


def training_universe(db: Any, market: str) -> list[Any]:
    out = []
    for inst in scan_service.load_instruments(db):
        meta = inst.metadata or {}
        if meta.get("demo"):
            continue
        if market == "CRYPTO" and inst.market == "CRYPTO" and meta.get("asset_class") == "CRYPTO":
            out.append(inst)
        elif market == "IN_STOCK" and inst.market == "IN_STOCK" and meta.get("asset_class") == "STOCK":
            out.append(inst)
    return out


def _calibration_error(bins: list[dict[str, Any]]) -> float | None:
    total = sum(int(b.get("count") or 0) for b in bins)
    if total <= 0:
        return None
    err = sum(int(b["count"]) * abs(float(b["mean_probability"]) - float(b["actual_up_rate"])) for b in bins) / total
    return round(err, 4)


def _parse_row(row: dict[str, Any]) -> dict[str, Any]:
    item = dict(row)
    for key in ("feature_names_json", "params_json", "split_json", "metrics_json", "baselines_json"):
        if key in item:
            item[key.replace("_json", "")] = json.loads(item.pop(key) or "null")
    return item


def train_all(
    db: Any,
    settings: dict[str, Any] | None = None,
    *,
    markets: tuple[str, ...] = ("IN_STOCK", "CRYPTO"),
    horizons: tuple[int, ...] = HORIZONS,
    algorithm: str = "auto",
    progress: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Train, evaluate and conditionally promote models for each market and horizon."""
    runs: list[dict[str, Any]] = []
    now = iso(utcnow())
    for market in markets:
        bench = find_benchmark(db, market)
        bench_candles = scan_service.load_candles(db, bench.id) if bench else []
        universe = training_universe(db, market)
        prepared: dict[str, tuple[list[Any], list[dict[str, Any]]]] = {}
        for inst in universe:
            candles = scan_service.load_candles(db, inst.id)
            if len(candles) < features.WARMUP + 30:
                continue
            rows = features.feature_rows(candles, bench_candles, is_benchmark=bool(bench and inst.id == bench.id))
            if rows:
                prepared[inst.id] = (candles, rows)
        for horizon in horizons:
            dataset = {
                inst_id: features.label_rows(candles, rows, horizon)
                for inst_id, (candles, rows) in prepared.items()
            }
            dataset = {k: v for k, v in dataset.items() if v}
            res = ml.train_and_evaluate(dataset, market=market, horizon_bars=horizon, algorithm=algorithm)
            model_key = f"{market}:h{horizon}"
            summary: dict[str, Any] = {
                "model_key": model_key,
                "market": market,
                "horizon_bars": horizon,
                "status": res["status"],
                "instruments": len(dataset),
            }
            if res["status"] != "OK":
                version = f"insufficient-{market.lower()}-h{horizon}"
                version_id = _id("mv")
                db.execute(
                    "INSERT INTO model_versions (id, model_key, market, horizon_bars, algorithm, version, status, feature_names_json, params_json, split_json, metrics_json, baselines_json, trained_at, notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        version_id,
                        model_key,
                        market,
                        horizon,
                        algorithm,
                        version,
                        "REJECTED",
                        json.dumps(features.FEATURE_NAMES),
                        json.dumps({"algorithm": algorithm}),
                        json.dumps(res.get("split") or {}),
                        json.dumps({"status": res["status"]}),
                        json.dumps({}),
                        now,
                        "; ".join(res["promotion"]["reasons"]),
                    ),
                )
                db.execute(
                    "INSERT INTO model_promotions (id, model_key, model_version_id, decision, reason_json) VALUES (?,?,?,?,?)",
                    (_id("mp"), model_key, version_id, "REJECTED", json.dumps({"reasons": res["promotion"]["reasons"]})),
                )
                summary.update({"version": version, "model_version_id": version_id, "promotion": res["promotion"], "metrics": None})
                runs.append(summary)
                if progress is not None:
                    progress({"market": market, "horizon": horizon, "status": res["status"]})
                continue

            test_metrics = res["metrics"]["test"]
            test_metrics["calibration_error"] = _calibration_error(test_metrics.get("calibration") or [])
            res["metrics"]["test"] = test_metrics
            artifact = res["artifact"]
            key = f"{market}:h{horizon}"
            count = db.query_one("SELECT COUNT(*) AS n FROM model_versions WHERE model_key=?", (key,))["n"]
            version = f"{res['algorithm']}-{market.lower().replace('_', '')}-h{horizon}-v{count + 1}"
            filename = f"{market.lower()}_h{horizon}_{version}.joblib"
            path = _artifact_dir(db) / filename
            artifact["version"] = version
            _dump_artifact(artifact, path)
            sha = _sha256(path)
            version_id = _id("mv")
            promote = bool(res["promotion"]["promote"])
            status = "ACTIVE" if promote else "REJECTED"
            with db.transaction() as conn:
                conn.execute(
                    "INSERT INTO model_versions (id, model_key, market, horizon_bars, algorithm, version, status, feature_names_json, params_json, split_json, metrics_json, baselines_json, artifact_path, artifact_sha256, trained_at, notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        version_id,
                        key,
                        market,
                        horizon,
                        res["algorithm"],
                        version,
                        status,
                        json.dumps(res["feature_names"]),
                        json.dumps({"threshold": res["threshold"], "algorithm": res["algorithm"], "cost_pct_round_trip": res["cost_pct_round_trip"]}),
                        json.dumps(res["split"]),
                        json.dumps(res["metrics"]),
                        json.dumps(res["baselines"]),
                        str(path),
                        sha,
                        now,
                        "Promoted on unseen test improvement." if promote else "Not promoted: test checks failed.",
                    ),
                )
                if promote:
                    conn.execute(
                        "UPDATE model_versions SET status='RETIRED' WHERE model_key=? AND status='ACTIVE' AND id<>?",
                        (key, version_id),
                    )
                conn.execute(
                    "INSERT INTO model_promotions (id, model_key, model_version_id, decision, reason_json) VALUES (?,?,?,?,?)",
                    (
                        _id("mp"),
                        key,
                        version_id,
                        "PROMOTED" if promote else "REJECTED",
                        json.dumps({"reasons": res["promotion"]["reasons"], "checks": res["promotion"].get("checks"), "test": {k: test_metrics.get(k) for k in ("accuracy", "brier", "rows")}, "trading": res["metrics"]["trading"]}),
                    ),
                )
            clear_cache()
            summary.update(
                {
                    "version": version,
                    "model_version_id": version_id,
                    "algorithm": res["algorithm"],
                    "promotion": res["promotion"],
                    "metrics": {
                        "test_accuracy": test_metrics.get("accuracy"),
                        "test_brier": test_metrics.get("brier"),
                        "calibration_error": test_metrics.get("calibration_error"),
                        "net_return_pct": res["metrics"]["trading"].get("avg_net_return_pct"),
                        "trades": res["metrics"]["trading"].get("trades"),
                    },
                    "baselines": {
                        "majority_accuracy": res["baselines"]["majority"]["classification"].get("accuracy"),
                        "momentum_accuracy": res["baselines"]["momentum_20d"]["classification"].get("accuracy"),
                    },
                }
            )
            runs.append(summary)
            if progress is not None:
                progress({"market": market, "horizon": horizon, "status": res["status"], "promoted": promote})
    return {"status": "DONE", "trained_at": now, "runs": runs}


def list_versions(db: Any, *, model_key: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    if model_key:
        rows = db.query("SELECT * FROM model_versions WHERE model_key=? ORDER BY rowid DESC LIMIT ?", (model_key, limit))
    else:
        rows = db.query("SELECT * FROM model_versions ORDER BY rowid DESC LIMIT ?", (limit,))
    return [_parse_row(r) for r in rows]


def promotions(db: Any, limit: int = 50) -> list[dict[str, Any]]:
    rows = db.query(
        "SELECT mp.*, mv.version, mv.algorithm, mv.market, mv.horizon_bars FROM model_promotions mp JOIN model_versions mv ON mv.id=mp.model_version_id ORDER BY mp.rowid DESC LIMIT ?",
        (limit,),
    )
    for r in rows:
        r["reason"] = json.loads(r.pop("reason_json") or "{}")
    return rows


def load_active_artifact(db: Any, market: str, horizon_bars: int) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    row = db.query_one(
        "SELECT * FROM model_versions WHERE market=? AND horizon_bars=? AND status='ACTIVE' ORDER BY trained_at DESC, rowid DESC LIMIT 1",
        (market, horizon_bars),
    )
    if not row or not row.get("artifact_path"):
        return None, None
    path = Path(row["artifact_path"])
    if not path.exists():
        return None, row
    key = row["id"]
    cached = _ARTIFACT_CACHE.get(key)
    if cached and cached.get("sha") == row.get("artifact_sha256"):
        return cached["artifact"], _parse_row(row)
    try:
        artifact = _load_artifact(path)
    except Exception:
        return None, _parse_row(row)
    _ARTIFACT_CACHE[key] = {"sha": row.get("artifact_sha256"), "artifact": artifact}
    return artifact, _parse_row(row)


def load_forecast_artifact(db: Any, market: str, horizon_bars: int) -> tuple[dict[str, Any] | None, dict[str, Any] | None, bool]:
    """Return the active model, or the latest trained research model when nothing is promoted.

    The third value is True only for a promoted (ACTIVE) model. Research models are shown
    with a clear label and never lift the AI score or confidence.
    """
    artifact, row = load_active_artifact(db, market, horizon_bars)
    if artifact is not None and row is not None:
        return artifact, row, True
    rows = db.query(
        "SELECT * FROM model_versions WHERE market=? AND horizon_bars=? AND artifact_path IS NOT NULL ORDER BY trained_at DESC, rowid DESC LIMIT 5",
        (market, horizon_bars),
    )
    for cand in rows:
        path = Path(cand["artifact_path"])
        if not path.exists():
            continue
        try:
            art = _load_artifact(path)
        except Exception:
            continue
        return art, _parse_row(cand), False
    return None, None, False


def forecast_history(db: Any, instrument_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    sql = (
        "SELECT mp.*, mv.algorithm, mv.version, i.symbol, i.name AS instrument_name "
        "FROM model_predictions mp JOIN model_versions mv ON mv.id=mp.model_version_id "
        "JOIN instruments i ON i.id=mp.instrument_id "
    )
    params: list[Any] = []
    if instrument_id:
        sql += "WHERE mp.instrument_id=? "
        params.append(instrument_id)
    sql += "ORDER BY mp.as_of DESC, i.symbol LIMIT ?"
    params.append(limit)
    rows = db.query(sql, params)
    for r in rows:
        r["up_probability"] = float(r["up_probability"]) if r.get("up_probability") is not None else None
    return rows


def forecast_accuracy(db: Any, instrument_id: str | None = None) -> dict[str, Any]:
    """Check saved model forecasts against what prices did later. Only completed horizons count."""
    rows = forecast_history(db, instrument_id=instrument_id, limit=5000)
    candle_cache: dict[str, list[tuple[str, float]]] = {}
    hits = 0
    checked = 0
    errors: list[float] = []
    per_model: dict[str, dict[str, Any]] = {}
    for r in rows:
        iid = r["instrument_id"]
        if iid not in candle_cache:
            candles = scan_service.load_candles(db, iid)
            candle_cache[iid] = [(c.open_time.strftime("%Y-%m-%d"), float(c.close)) for c in candles]
        series = candle_cache[iid]
        idx = {day: i for i, (day, _) in enumerate(series)}
        day = str(r["as_of"])[:10]
        if day not in idx:
            continue
        j = idx[day] + int(r["horizon_bars"])
        if j >= len(series):
            continue
        actual = (series[j][1] / series[idx[day]][1] - 1.0) * 100.0 if series[idx[day]][1] > 0 else 0.0
        prob = float(r["up_probability"])
        hit = 1 if ((actual > 0) == (prob >= 0.5)) else 0
        checked += 1
        hits += hit
        m = per_model.setdefault(
            r["version"],
            {"version": r["version"], "algorithm": r["algorithm"], "market": r["market"] if "market" in r else None, "checked": 0, "hits": 0},
        )
        m["checked"] += 1
        m["hits"] += hit
        if r.get("expected_return_pct") is not None:
            try:
                errors.append(abs(float(r["expected_return_pct"]) - actual))
            except (TypeError, ValueError):
                pass
    for m in per_model.values():
        m["direction_hit_rate_pct"] = round(m["hits"] / m["checked"] * 100.0, 2) if m["checked"] else None
    return {
        "checked": checked,
        "direction_hit_rate_pct": round(hits / checked * 100.0, 2) if checked else None,
        "mean_abs_return_error_pct": round(sum(errors) / len(errors), 4) if errors else None,
        "by_model": sorted(per_model.values(), key=lambda x: -x["checked"]),
        "note": "Only forecasts whose horizon has fully passed are checked. Small samples are unreliable.",
    }


def performance(db: Any) -> dict[str, Any]:
    versions = list_versions(db, limit=200)
    active = [v for v in versions if v["status"] == "ACTIVE"]
    return {
        "active_models": active,
        "all_versions": versions,
        "promotions": promotions(db),
        "forecast_accuracy": forecast_accuracy(db),
        "comparison": _comparison(versions),
        "note": "A model becomes active only when it beats simple baselines on unseen test data and shows a positive net return after estimated costs.",
    }


def _comparison(versions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for v in versions:
        metrics = v.get("metrics") or {}
        test = metrics.get("test") or {}
        trading = metrics.get("trading") or {}
        base = v.get("baselines") or {}
        out.append(
            {
                "model_key": v["model_key"],
                "version": v["version"],
                "algorithm": v["algorithm"],
                "status": v["status"],
                "market": v["market"],
                "horizon_bars": v["horizon_bars"],
                "test_accuracy": test.get("accuracy"),
                "majority_accuracy": ((base.get("majority") or {}).get("classification") or {}).get("accuracy"),
                "momentum_accuracy": ((base.get("momentum_20d") or {}).get("classification") or {}).get("accuracy"),
                "brier": test.get("brier"),
                "calibration_error": test.get("calibration_error"),
                "net_return_pct": trading.get("avg_net_return_pct"),
                "trades": trading.get("trades"),
                "rows_test": test.get("rows"),
            }
        )
    return out


def last_forecast_date(db: Any, instrument_id: str) -> str | None:
    row = db.query_one("SELECT MAX(as_of) AS t FROM model_predictions WHERE instrument_id=?", (instrument_id,))
    return row["t"] if row and row.get("t") else None


def parse_as_of(value: str) -> Any:
    return parse_iso(value)
