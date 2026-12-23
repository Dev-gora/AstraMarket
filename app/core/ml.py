"""Pure model training, evaluation, calibration and promotion rules.

scikit-learn / xgboost / numpy are imported inside functions so the app starts
without the optional ml extra. Metrics are plain Python and honest: a model is
promoted only when it beats simple baselines on unseen test data.
Version: ml-1.0.0
"""

from __future__ import annotations

import math
from typing import Any

from .features import FEATURE_NAMES

ML_VERSION = "ml-1.0.0"
TRAIN_END = "2022-12-31"
VAL_START = "2023-01-01"
VAL_END = "2024-12-31"
TEST_START = "2025-01-01"
MIN_TRAIN_ROWS = 300
MIN_TEST_ROWS = 100

# Conservative round-trip cost estimates (entry + exit, fees + slippage + taxes).
ROUND_TRIP_COST_PCT = {"IN_STOCK": 0.30, "IN_INDEX": 0.05, "CRYPTO": 0.60}


def split_dataset(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Chronological split by date. No random split, no future leak."""
    train = [r for r in rows if r["date"] <= TRAIN_END]
    val = [r for r in rows if VAL_START <= r["date"] <= VAL_END]
    test = [r for r in rows if r["date"] >= TEST_START]
    return {"train": train, "val": val, "test": test}


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _std(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    m = _mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (len(values) - 1))


def classification_metrics(y: list[int], probs: list[float], threshold: float = 0.5) -> dict[str, Any]:
    n = len(y)
    if n == 0:
        return {"rows": 0}
    preds = [1 if p >= threshold else 0 for p in probs]
    tp = sum(1 for a, b in zip(preds, y) if a == 1 and b == 1)
    tn = sum(1 for a, b in zip(preds, y) if a == 0 and b == 0)
    fp = sum(1 for a, b in zip(preds, y) if a == 1 and b == 0)
    fn = sum(1 for a, b in zip(preds, y) if a == 0 and b == 1)
    accuracy = (tp + tn) / n
    base_rate = sum(y) / n
    brier = _mean([(p - t) ** 2 for p, t in zip(probs, y)])
    eps = 1e-12
    logloss = -_mean(
        [t * math.log(min(max(p, eps), 1 - eps)) + (1 - t) * math.log(min(max(1 - p, eps), 1 - eps)) for p, t in zip(probs, y)]
    )
    bins: list[dict[str, Any]] = []
    for b in range(10):
        lo, hi = b / 10, (b + 1) / 10
        idx = [i for i, p in enumerate(probs) if (lo <= p < hi) or (b == 9 and p >= hi)]
        if idx:
            bins.append(
                {
                    "bin": f"{int(lo * 100)}-{int(hi * 100)}%",
                    "count": len(idx),
                    "mean_probability": round(_mean([probs[i] for i in idx]), 4),
                    "actual_up_rate": round(_mean([float(y[i]) for i in idx]), 4),
                }
            )
    negatives = [p for p in probs]
    return {
        "rows": n,
        "threshold": round(threshold, 4),
        "accuracy": round(accuracy, 4),
        "base_rate": round(base_rate, 4),
        "majority_baseline_accuracy": round(max(base_rate, 1 - base_rate), 4),
        "precision": round(tp / (tp + fp), 4) if (tp + fp) else None,
        "recall": round(tp / (tp + fn), 4) if (tp + fn) else None,
        "brier": round(brier, 4),
        "log_loss": round(logloss, 4),
        "calibration": bins,
        "trade_signal_rate": round(sum(1 for p in negatives if p >= threshold) / n, 4),
    }


def trading_metrics(
    rows: list[dict[str, Any]],
    probs: list[float],
    threshold: float,
    *,
    cost_pct: float,
    horizon_bars: int,
) -> dict[str, Any]:
    """Equal-weight long-only simulation on rows whose predicted up probability reaches the threshold.

    Each accepted row is one independent trade over `horizon_bars` sessions, with a
    round-trip cost estimate subtracted. This is a signal-quality check, not a portfolio ledger.
    """
    picks = [i for i, p in enumerate(probs) if p >= threshold]
    if not picks:
        return {
            "trades": 0,
            "win_rate": None,
            "avg_net_return_pct": None,
            "cumulative_net_return_pct": 0.0,
            "max_drawdown_pct": 0.0,
            "sharpe": None,
            "total_cost_pct": 0.0,
        }
    nets = [rows[i]["fwd_ret"] * 100.0 - cost_pct for i in picks]
    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    for r in nets:
        equity *= 1.0 + r / 100.0
        peak = max(peak, equity)
        dd = (peak - equity) / peak * 100.0 if peak > 0 else 0.0
        max_dd = max(max_dd, dd)
    sd = _std(nets)
    periods_per_year = 252.0 / max(1, horizon_bars)
    mean_net = _mean(nets)
    sharpe = mean_net / sd * math.sqrt(periods_per_year) if sd > 0 else None
    return {
        "trades": len(picks),
        "win_rate": round(sum(1 for r in nets if r > 0) / len(nets), 4),
        "avg_net_return_pct": round(_mean(nets), 4),
        "cumulative_net_return_pct": round((equity - 1.0) * 100.0, 4),
        "max_drawdown_pct": round(max_dd, 4),
        "sharpe": round(sharpe, 4) if sharpe is not None else None,
        "total_cost_pct": round(cost_pct * len(picks), 4),
    }


def _arrays(rows: list[dict[str, Any]]):
    import numpy as np

    return np.asarray([r["x"] for r in rows], dtype=float), np.asarray([r["y"] for r in rows], dtype=int)


def _tune_threshold(rows: list[dict[str, Any]], probs: list[float]) -> float:
    best_t, best_acc = 0.5, -1.0
    for t in (0.45, 0.5, 0.55, 0.6, 0.65):
        acc = sum(1 for p, r in zip(probs, rows) if (1 if p >= t else 0) == r["y"]) / max(1, len(rows))
        if acc > best_acc:
            best_t, best_acc = t, acc
    return best_t


def _fit_logistic(train_rows: list[dict[str, Any]]) -> Any:
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    X, y = _arrays(train_rows)
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, C=0.5))
    model.fit(X, y)
    return model


def _fit_xgboost(train_rows: list[dict[str, Any]]) -> Any | None:
    try:
        from xgboost import XGBClassifier
    except Exception:
        return None
    X, y = _arrays(train_rows)
    if len(set(y.tolist())) < 2:
        return None
    model = XGBClassifier(
        n_estimators=200,
        max_depth=4,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        eval_metric="logloss",
        n_jobs=2,
        random_state=42,
    )
    model.fit(X, y)
    return model


def _probs(model: Any, rows: list[dict[str, Any]], constant: float = 0.5) -> list[float]:
    if not rows:
        return []
    if model is None:
        return [float(constant)] * len(rows)
    X, _ = _arrays(rows)
    return [float(p) for p in model.predict_proba(X)[:, 1]]


def train_and_evaluate(
    dataset: dict[str, list[dict[str, Any]]],
    *,
    market: str,
    horizon_bars: int,
    algorithm: str = "auto",
) -> dict[str, Any]:
    """Train candidate models on train rows, pick on validation, report on test.

    dataset maps instrument_id -> labelled rows (sorted by date). Returns a plain
    result dict. The fitted model object is under ["artifact"]["model"].
    """
    rows = [r for items in dataset.values() for r in items]
    rows.sort(key=lambda r: (r["date"], r.get("instrument_id", ""), r["i"]))
    split = split_dataset(rows)
    train, val, test = split["train"], split["val"], split["test"]
    result: dict[str, Any] = {
        "ml_version": ML_VERSION,
        "market": market,
        "horizon_bars": horizon_bars,
        "split": {
            "train_end": TRAIN_END,
            "val_start": VAL_START,
            "val_end": VAL_END,
            "test_start": TEST_START,
            "rows_train": len(train),
            "rows_val": len(val),
            "rows_test": len(test),
            "instruments": sorted(dataset.keys()),
        },
        "status": "INSUFFICIENT_DATA",
        "artifact": None,
        "metrics": None,
        "baselines": None,
        "promotion": {"promote": False, "reasons": []},
    }
    if len(train) < MIN_TRAIN_ROWS or len(test) < MIN_TEST_ROWS:
        result["promotion"]["reasons"] = [
            f"Not enough data: train={len(train)} (need {MIN_TRAIN_ROWS}), test={len(test)} (need {MIN_TEST_ROWS})."
        ]
        return result

    cost_pct = ROUND_TRIP_COST_PCT.get(market, 0.30)
    y_train = [r["y"] for r in train]
    base_rate = _mean([float(v) for v in y_train])
    y_test = [r["y"] for r in test]

    # Baselines: always predict the training base rate; momentum rule uses the ret_20 feature (> 0).
    ret20_idx = FEATURE_NAMES.index("ret_20")
    majority_probs = [base_rate] * len(test)
    momentum_probs = [1.0 if r["x"][ret20_idx] > 0 else 0.0 for r in test]
    majority_cls = classification_metrics(y_test, majority_probs, 0.5)
    momentum_cls = classification_metrics(y_test, momentum_probs, 0.5)
    momentum_trade = trading_metrics(test, momentum_probs, 0.5, cost_pct=cost_pct, horizon_bars=horizon_bars)
    baselines = {
        "majority": {"classification": majority_cls, "base_rate": round(base_rate, 4)},
        "momentum_20d": {"classification": momentum_cls, "trading": momentum_trade},
    }

    candidates: dict[str, Any] = {}
    best_name, best_model, best_val_brier, best_threshold, constant_prob = None, None, None, 0.5, base_rate
    candidate_report: dict[str, Any] = {}
    if len(set(y_train)) < 2:
        # Only one class in training data: fall back to the constant base-rate forecast.
        best_name = "constant"
        best_model = None
    else:
        logistic = _fit_logistic(train)
        candidates["logistic"] = logistic
        if algorithm in ("auto", "xgboost"):
            xgb = _fit_xgboost(train)
            if xgb is not None:
                candidates["xgboost"] = xgb
        elif algorithm != "logistic":
            result["status"] = "FAILED"
            result["promotion"]["reasons"] = [f"Unknown algorithm: {algorithm}"]
            return result

        # Pick the candidate with the lowest validation Brier score.
        for name, model in candidates.items():
            val_probs = _probs(model, val)
            val_cls = classification_metrics([r["y"] for r in val], val_probs, 0.5) if val else {"rows": 0}
            candidate_report[name] = {"val": val_cls}
            if val:
                brier = val_cls["brier"]
                if best_val_brier is None or brier < best_val_brier:
                    best_name, best_model, best_val_brier = name, model, brier
                    best_threshold = _tune_threshold(val, val_probs)
        if best_model is None:
            best_name = "logistic"
            best_model = logistic
            best_val_brier = None

    test_probs = _probs(best_model, test, constant_prob)
    test_cls = classification_metrics(y_test, test_probs, best_threshold)
    test_trade = trading_metrics(test, test_probs, best_threshold, cost_pct=cost_pct, horizon_bars=horizon_bars)
    up_rets = [r["fwd_ret"] for r in train if r["y"] == 1]
    down_rets = [r["fwd_ret"] for r in train if r["y"] == 0]

    best_test_accuracy = max(majority_cls["accuracy"], momentum_cls["accuracy"])
    reasons: list[str] = []
    checks = {
        "beats_baseline_accuracy": test_cls["accuracy"] > best_test_accuracy,
        "beats_majority_brier": test_cls["brier"] < majority_cls["brier"],
        "positive_net_return_after_costs": test_trade["avg_net_return_pct"] is not None and test_trade["avg_net_return_pct"] > 0,
        "enough_test_rows": len(test) >= MIN_TEST_ROWS,
    }
    for key, ok in checks.items():
        reasons.append(f"{key}: {'pass' if ok else 'fail'}")
    promote = all(checks.values())

    result.update(
        {
            "status": "OK",
            "algorithm": best_name,
            "version": f"{best_name}-{market.lower()}-h{horizon_bars}-{ML_VERSION}",
            "threshold": round(best_threshold, 4),
            "feature_names": list(FEATURE_NAMES),
            "metrics": {
                "test": test_cls,
                "trading": test_trade,
                "selection": {"chosen": best_name, "validation_brier": best_val_brier, "candidates": candidate_report},
            },
            "baselines": baselines,
            "promotion": {"promote": promote, "reasons": reasons, "checks": checks},
            "cost_pct_round_trip": cost_pct,
            "artifact": {
                "algorithm": best_name,
                "model": best_model,
                "weights": [0.0] * len(FEATURE_NAMES),
                "bias": round(math.log(max(1e-6, base_rate) / max(1e-6, 1.0 - min(1.0 - 1e-6, base_rate))), 6),
                "threshold": round(best_threshold, 4),
                "feature_names": list(FEATURE_NAMES),
                "market": market,
                "horizon_bars": horizon_bars,
                "avg_up_return": round(_mean(up_rets), 6) if up_rets else 0.0,
                "avg_down_return": round(_mean(down_rets), 6) if down_rets else 0.0,
                "trained_end": TRAIN_END,
            },
        }
    )
    return result


def _sigmoid(z: float) -> float:
    z = max(-30.0, min(30.0, z))
    return 1.0 / (1.0 + math.exp(-z))


def probabilities(artifact: dict[str, Any], rows_x: list[list[float]]) -> list[float]:
    """Up probabilities for many rows. Supports fitted sklearn models and a plain linear fallback."""
    if not rows_x:
        return []
    model = artifact.get("model")
    if model is None:
        weights = artifact.get("weights") or [0.0] * len(FEATURE_NAMES)
        bias = float(artifact.get("bias", 0.0))
        return [max(0.0, min(1.0, _sigmoid(sum(w * v for w, v in zip(weights, x)) + bias))) for x in rows_x]
    import numpy as np

    X = np.asarray(rows_x, dtype=float)
    return [float(p) for p in model.predict_proba(X)[:, 1]]


def predict_up_probability(artifact: dict[str, Any], x: list[float]) -> float:
    return probabilities(artifact, [x])[0]


def expected_return_pct(artifact: dict[str, Any], prob: float) -> float:
    up = float(artifact.get("avg_up_return", 0.0))
    down = float(artifact.get("avg_down_return", 0.0))
    return round((prob * up + (1.0 - prob) * down) * 100.0, 4)


def probability_to_score(prob: float) -> float:
    """Map an up probability to the shared -100..100 score scale."""
    return round(max(-100.0, min(100.0, (prob - 0.5) * 200.0)), 2)
