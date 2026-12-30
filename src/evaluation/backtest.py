"""Phase 2: expanding-window backtest, calibration, and later-period evaluation."""
import json
import hashlib
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support

from src.features.prematch import FEATURE_NAMES
from src.models.calibrated_ensemble import (CLASSES, CalibratedEnsemble,
    blend, component_probabilities, fit_calibration)
from src.models.train_advanced_models import TARGET, build_models, load_data, metrics
from src.settings import BACKTEST_ARTIFACTS, CONFIG, SPLITS

OUTCOMES = ["Away", "Draw", "Home"]
MODEL_NAME = "Calibrated Ensemble"


def expanding_folds(train, boundaries):
    """Each scoring window is strictly after its training window; no random splits."""
    dates = pd.to_datetime(train.date)
    edges = [pd.Timestamp(d) for d in boundaries]
    if len(edges) < 2 or any(a >= b for a, b in zip(edges, edges[1:])):
        raise ValueError("Fold boundaries must be strictly increasing")
    for start, end in zip(edges, edges[1:]):
        earlier = train.loc[dates < start]
        future = train.loc[(dates >= start) & (dates < end)]
        if earlier.empty or future.empty:
            raise ValueError(f"Empty backtest window {start.date()} to {end.date()}")
        yield earlier, future


def xy(frame):
    target = frame.result.map(TARGET)
    if target.isna().any():
        raise ValueError("Unknown result in feature dataset")
    return frame.loc[:, FEATURE_NAMES], target.to_numpy(dtype=int)


def fit_models(frame):
    X, y = xy(frame)
    models = build_models()
    for model in models.values():
        model.fit(X, y)
    return models


def period(frame):
    return {"rows": len(frame), "start": str(pd.to_datetime(frame.date).min().date()),
            "end": str(pd.to_datetime(frame.date).max().date())}


def reliability(y, p, bins=10):
    """Top-label expected calibration error plus all populated confidence bins."""
    confidence, predicted = p.max(axis=1), p.argmax(axis=1)
    bucket = np.minimum((confidence * bins).astype(int), bins - 1)
    rows, error = [], 0.0
    for i in range(bins):
        mask = bucket == i
        if not mask.any():
            continue
        count = int(mask.sum())
        mean_p = float(confidence[mask].mean())
        accuracy = float((predicted[mask] == y[mask]).mean())
        error += count / len(y) * abs(mean_p - accuracy)
        rows.append({"lower": i / bins, "upper": (i + 1) / bins, "count": count,
                     "confidence": mean_p, "accuracy": accuracy})
    return float(error), rows


def detailed_metrics(y, p):
    result = metrics(y, p)
    pred = p.argmax(axis=1)
    precision, recall, f1, support = precision_recall_fscore_support(
        y, pred, labels=CLASSES, zero_division=0)
    ece, bins = reliability(y, p)
    result.update(ece=ece, reliability=bins,
                  confusion_matrix=confusion_matrix(y, pred, labels=CLASSES).tolist(),
                  outcomes={name: {"precision": float(precision[i]), "recall": float(recall[i]),
                      "f1": float(f1[i]), "support": int(support[i]),
                      "predicted": int((pred == i).sum())}
                      for i, name in enumerate(OUTCOMES)})
    return result


def evaluate(frame, predictions):
    _, y = xy(frame)
    return {name: detailed_metrics(y, p) for name, p in predictions.items()}


def evaluate_leagues(frame, predictions):
    return {league: {"rows": int(mask.sum()), "models": {
        name: metrics(xy(frame.loc[mask])[1], p[mask]) for name, p in predictions.items()}}
        for league in sorted(frame.league.unique())
        for mask in [frame.league.to_numpy() == league]}


def draw_adjusted_decisions(p, multiplier):
    """Alternative classification rule, not a probability transformation."""
    scores = p.copy()
    scores[:, 1] *= multiplier
    return scores.argmax(axis=1)


def select_draw_multiplier(y, p):
    """Optimize macro F1 on OOF rows, not the historical test set."""
    candidates = np.linspace(1, 2.5, 61)
    return float(max(candidates, key=lambda m: f1_score(
        y, draw_adjusted_decisions(p, m), labels=CLASSES, average="macro", zero_division=0)))


def decision_metrics(y, pred):
    precision, recall, f1, support = precision_recall_fscore_support(
        y, pred, labels=CLASSES, zero_division=0)
    return {"accuracy": float(accuracy_score(y, pred)), "macro_f1": float(f1.mean()),
            "draw_recall": float(recall[1]), "draw_precision": float(precision[1]),
            "draw_predictions": int((pred == 1).sum()),
            "confusion_matrix": confusion_matrix(y, pred, labels=CLASSES).tolist()}


def file_digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    train, validation, test = load_data()
    if not (train.date.max() < validation.date.min() and validation.date.max() < test.date.min()):
        raise ValueError("Overlapping training, validation or test dates")
    # Three complete rolling seasons, all inside the training partition.
    end = pd.Timestamp(CONFIG["splits"]["train_end"])
    boundaries = [(end - pd.DateOffset(years=i)).strftime("%Y-%m-%d") for i in (3, 2, 1, 0)]
    oof_parts, labels, folds = {}, [], []
    for earlier, future in expanding_folds(train, boundaries):
        models = fit_models(earlier)
        X, y = xy(future)
        components = component_probabilities(models, X)
        for name, p in components.items():
            oof_parts.setdefault(name, []).append(p)
        labels.append(y)
        fold = {"train": period(earlier), "evaluation": period(future),
                "metrics": {name: metrics(y, p) for name, p in components.items()}}
        folds.append(fold)
        print(f"Walk-forward: {fold['train']['rows']:,} train -> {fold['evaluation']['rows']:,} matches ({fold['evaluation']['start']} to {fold['evaluation']['end']})", flush=True)

    oof = {name: np.concatenate(parts) for name, parts in oof_parts.items()}
    y_oof = np.concatenate(labels)
    weights, temperature = fit_calibration(oof, y_oof)
    oof_blend = blend(np.stack(list(oof.values())), list(weights.values()), temperature)
    draw_multiplier = select_draw_multiplier(y_oof, oof_blend)
    print(f"Calibration weights: {weights}; temperature: {temperature:.4f}", flush=True)
    models = fit_models(train)
    ensemble = CalibratedEnsemble(models, weights, temperature)
    _, y_train = xy(train)
    prior = np.bincount(y_train, minlength=3) / len(y_train)

    def predictions(frame):
        X, _ = xy(frame)
        result = component_probabilities(models, X)
        result["Training class prior"] = np.tile(prior, (len(frame), 1))
        result[MODEL_NAME] = ensemble.predict_proba(X)
        return result

    val_predictions, test_predictions = predictions(validation), predictions(test)
    val_metrics, test_metrics = evaluate(validation, val_predictions), evaluate(test, test_predictions)
    decision_policy = {"description": "Experimental draw-weighted decision rule, selected for macro F1 on OOF rows. Does not change probability forecasts or default argmax classification.",
                       "draw_multiplier": draw_multiplier}
    for name, frame, preds in (("validation", validation, val_predictions), ("test", test, test_predictions)):
        y, p = xy(frame)[1], preds[MODEL_NAME]
        decision_policy[name] = {"argmax": decision_metrics(y, p.argmax(axis=1)),
            "draw_weighted": decision_metrics(y, draw_adjusted_decisions(p, draw_multiplier))}
    report = {
        "schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
        "feature_names": list(FEATURE_NAMES), "class_order": OUTCOMES,
        "periods": {name: period(frame) for name, frame in
                    (("train", train), ("validation", validation), ("test", test))},
        "protocol": "Expanding training windows, OOF-only calibration, fixed models evaluated on later validation and historical test periods. Test period was used in prior project evaluation and is not a pristine prospective holdout.",
        "split_sha256": {name: file_digest(SPLITS / f"{name}.csv") for name in ("train", "validation", "test")},
        "folds": folds, "calibration": {"weights": weights, "temperature": temperature,
            "oof_rows": len(y_oof), "fitted_oof_metrics": detailed_metrics(y_oof, oof_blend)},
        "validation": val_metrics, "test": test_metrics,
        "experimental_decision_policy": decision_policy,
        "test_by_league": evaluate_leagues(test, test_predictions),
        "validation_best_log_loss": min(val_metrics, key=lambda k: val_metrics[k]["log_loss"]),
    }
    BACKTEST_ARTIFACTS.mkdir(parents=True, exist_ok=True)
    joblib.dump(ensemble, BACKTEST_ARTIFACTS / "calibrated_ensemble_model.joblib", compress=3)
    (BACKTEST_ARTIFACTS / "backtest_report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    for name, row in test_metrics.items():
        print(f"{name:24s}: test accuracy {row['accuracy']:.2%} | log loss {row['log_loss']:.4f} | ECE {row['ece']:.4f} | draw recall {row['outcomes']['Draw']['recall']:.2%}", flush=True)
    return report


if __name__ == "__main__":
    main()
