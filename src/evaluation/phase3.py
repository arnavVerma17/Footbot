"""Phase 3 experiment: compare richer pre-match strength features against Phase 2."""
import argparse
import json
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from xgboost import XGBClassifier
from threadpoolctl import threadpool_limits

from src.evaluation.backtest import (detailed_metrics, expanding_folds, file_digest, period,
    decision_metrics, select_draw_multiplier, draw_adjusted_decisions)
from src.features.prematch import FEATURE_NAMES, replay
from src.features.strength import STRENGTH_NAMES, StrengthState
from src.models.calibrated_ensemble import fit_calibration, blend
from src.models.strength_ensemble import DrawAwareClassifier, StrengthEnsemble, logistic, strength_components
from src.models.train_advanced_models import TARGET, metrics
from src.settings import (CONFIG, MASTER, PHASE3_MASTER, PHASE3_FEATURES, BACKTEST_ARTIFACTS, PHASE3_ARTIFACTS)

BASELINE = "Phase 2 Calibrated Ensemble"
CHALLENGER = "Phase 3 Strength Ensemble"
FRESH_START = pd.Timestamp("2025-07-01")
FEATURE_MANIFEST = PHASE3_FEATURES.with_suffix(".manifest.json")


def source_master():
    return PHASE3_MASTER if PHASE3_MASTER.exists() else MASTER


def build_features():
    source = source_master()
    frame, _ = replay(pd.read_csv(source, low_memory=False), state_class=StrengthState)
    PHASE3_FEATURES.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(PHASE3_FEATURES, index=False)
    FEATURE_MANIFEST.write_text(json.dumps({"source_sha256": file_digest(source),
        "feature_sha256": file_digest(PHASE3_FEATURES), "feature_names": list(STRENGTH_NAMES)}, indent=2), encoding="utf-8")
    print(f"Phase 3: {len(frame):,} matches, {len(STRENGTH_NAMES)} pre-match features", flush=True)
    return frame


def xy(frame):
    y = frame.result.map(TARGET)
    if y.isna().any():
        raise ValueError("Invalid outcome labels")
    return frame.loc[:, STRENGTH_NAMES], y.to_numpy(dtype=int)


def fit_models(frame):
    X, y = xy(frame)
    models = {
        "Strength Logistic": logistic(),
        "Draw-aware Logistic": DrawAwareClassifier(),
        "Strength XGBoost": Pipeline([("imputer", SimpleImputer(strategy="median")),
            ("model", XGBClassifier(n_estimators=200, max_depth=3, learning_rate=.045,
                subsample=.85, colsample_bytree=.85, objective="multi:softprob", eval_metric="mlogloss", random_state=42, n_jobs=2))]),
        "Strength HistGradient": HistGradientBoostingClassifier(max_iter=130, max_leaf_nodes=15,
            learning_rate=.06, l2_regularization=4, min_samples_leaf=40, early_stopping=False, random_state=42),
    }
    with threadpool_limits(limits=2):
        for name, model in models.items():
            model.fit(X, y)
    return models


def paired_logloss_interval(y, baseline, challenger, dates, n_bootstrap=1000):
    """Resample entire match dates, preserving within-day dependence."""
    index = np.arange(len(y))
    differences = -np.log(np.clip(challenger[index, y], 1e-12, 1)) + np.log(np.clip(baseline[index, y], 1e-12, 1))
    frame = pd.DataFrame({"date": np.asarray(dates), "difference": differences})
    clusters = frame.groupby("date").difference.agg(["sum", "count"]).to_numpy()
    rng = np.random.default_rng(42)
    sample = clusters[rng.integers(0, len(clusters), size=(n_bootstrap, len(clusters)))].sum(axis=1)
    low, high = np.quantile(sample[:, 0] / sample[:, 1], [.025, .975])
    return {"challenger_minus_baseline": float(differences.mean()), "ci95": [float(low), float(high)], "date_clusters": len(clusters)}


def main(rebuild=True):
    source = source_master()
    if not rebuild:
        manifest = json.loads(FEATURE_MANIFEST.read_text(encoding="utf-8"))
        if manifest != {"source_sha256": file_digest(source), "feature_sha256": file_digest(PHASE3_FEATURES), "feature_names": list(STRENGTH_NAMES)}:
            raise ValueError("Cached feature data is stale or incompatible; rebuild Phase 3 features")
    frame = build_features() if rebuild else pd.read_csv(PHASE3_FEATURES)
    frame["date"] = pd.to_datetime(frame.date)
    # Preserve exactly the old evaluation boundaries, including a separate 2025/26+ window.
    train_end = pd.Timestamp(CONFIG["splits"]["train_end"])
    val_end = pd.Timestamp(CONFIG["splits"]["validation_end"])
    train = frame[frame.date < train_end]
    validation = frame[(frame.date >= train_end) & (frame.date < val_end)]
    test = frame[(frame.date >= val_end) & (frame.date < FRESH_START)]
    fresh = frame[frame.date >= FRESH_START]
    boundaries = [train_end - pd.DateOffset(years=i) for i in (3, 2, 1, 0)]
    all_parts, targets, folds = {}, [], []
    for earlier, future in expanding_folds(train, boundaries):
        models = fit_models(earlier)
        X, y = xy(future)
        parts = strength_components(models, X)
        for name, p in parts.items():
            all_parts.setdefault(name, []).append(p)
        targets.append(y)
        folds.append({"train": period(earlier), "evaluation": period(future),
                      "metrics": {name: metrics(y, p) for name, p in parts.items()}})
        print(f"Phase 3 walk-forward: {len(earlier):,} train -> {len(future):,} held-out", flush=True)
    oof = {name: np.concatenate(parts) for name, parts in all_parts.items()}
    y_oof = np.concatenate(targets)
    weights, temperature = fit_calibration(oof, y_oof)
    oof_blend = blend(np.stack(list(oof.values())), list(weights.values()), temperature)
    draw_multiplier = select_draw_multiplier(y_oof, oof_blend)
    ensemble = StrengthEnsemble(fit_models(train), weights, temperature)
    baseline = joblib.load(BACKTEST_ARTIFACTS / "calibrated_ensemble_model.joblib")

    def evaluate(part):
        X, y = xy(part)
        parts = strength_components(ensemble.models, X)
        parts[BASELINE] = baseline.predict_proba(X.loc[:, FEATURE_NAMES])
        parts[CHALLENGER] = ensemble.predict_proba(X)
        result = {name: detailed_metrics(y, p) for name, p in parts.items()}
        comparison = paired_logloss_interval(y, parts[BASELINE], parts[CHALLENGER], part.date)
        policy = {"argmax": decision_metrics(y, parts[CHALLENGER].argmax(axis=1)),
                  "draw_weighted": decision_metrics(y, draw_adjusted_decisions(parts[CHALLENGER], draw_multiplier))}
        leagues = {league: {"rows": int(mask.sum()), "models": {name: metrics(y[mask], parts[name][mask])
                       for name in (BASELINE, CHALLENGER)}} for league in sorted(part.league.unique())
                   for mask in [part.league.to_numpy() == league]}
        return {"period": period(part), "models": result, "paired_logloss": comparison,
                "decision_policy": policy, "by_league": leagues}

    evaluation = {name: evaluate(part) for name, part in (("validation", validation), ("historical_test", test))}
    if not fresh.empty:
        evaluation["fresh_seasons"] = evaluate(fresh)
    val = evaluation["validation"]["models"]
    recommended = CHALLENGER if val[CHALLENGER]["log_loss"] < val[BASELINE]["log_loss"] else BASELINE
    report = {"schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
              "feature_names": list(STRENGTH_NAMES), "baseline_feature_count": len(FEATURE_NAMES),
              "feature_count": len(STRENGTH_NAMES), "source_dataset": str(source.name),
              "source_sha256": file_digest(source), "dataset_period": period(frame),
              "feature_sha256": file_digest(PHASE3_FEATURES), "train": period(train), "folds": folds,
              "calibration": {"weights": weights, "temperature": temperature, "oof_rows": len(y_oof), "draw_multiplier": draw_multiplier},
              "evaluation": evaluation, "recommended_by_validation_log_loss": recommended,
              "fresh_season_status": "evaluated" if not fresh.empty else "unavailable: no 2025/26 or later matches in local dataset",
              "protocol": "All model fitting/calibration uses pre-August 2022 data; model comparison is selected using 2022/23 validation log loss. Historical test was previously evaluated. Later seasons, if supplied, are evaluated separately with frozen models."}
    PHASE3_ARTIFACTS.mkdir(parents=True, exist_ok=True)
    joblib.dump(ensemble, PHASE3_ARTIFACTS / "strength_ensemble_model.joblib", compress=3)
    (PHASE3_ARTIFACTS / "strength_report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    for name, block in evaluation.items():
        print(name, flush=True)
        for model in (BASELINE, CHALLENGER):
            m = block["models"][model]
            print(f"  {model}: accuracy {m['accuracy']:.2%}, log loss {m['log_loss']:.5f}, draw recall {m['outcomes']['Draw']['recall']:.2%}", flush=True)
    print(f"Selected by validation log loss: {recommended}\n{report['fresh_season_status']}", flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse-features", action="store_true", help="Reuse already generated feature CSV")
    args = parser.parse_args()
    main(rebuild=not args.reuse_features)
