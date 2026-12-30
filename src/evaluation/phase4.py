"""Phase 4: reproducible hybrid/league-calibrated benchmark on frozen temporal windows."""
import json
import platform
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
import sklearn
from threadpoolctl import threadpool_limits

from src.evaluation.backtest import detailed_metrics, expanding_folds, file_digest, period
from src.evaluation.phase3 import (BASELINE, CHALLENGER, FRESH_START, FEATURE_MANIFEST, build_features,
    fit_models, paired_logloss_interval, source_master, xy)
from src.features.prematch import FEATURE_NAMES
from src.features.strength import STRENGTH_NAMES
from src.models.calibrated_ensemble import blend, fit_calibration
from src.models.league_ensemble import (LeagueEnsemble, hybrid_components, fit_league_adjustments,
    apply_league_adjustments)
from src.models.train_advanced_models import build_models, metrics
from src.settings import CONFIG, MASTER, PHASE3_FEATURES, BACKTEST_ARTIFACTS, PHASE3_ARTIFACTS, PHASE4_ARTIFACTS

GLOBAL = "Phase 4 Global Hybrid"
LEAGUE = "Phase 4 League Calibrated"
MODEL_IDS = {BASELINE: "calibrated_ensemble", CHALLENGER: "strength_ensemble", GLOBAL: "phase4_global", LEAGUE: "league_ensemble"}


def load_features():
    expected = {"source_sha256": file_digest(source_master()), "feature_names": list(STRENGTH_NAMES)}
    if PHASE3_FEATURES.exists() and FEATURE_MANIFEST.exists():
        manifest = json.loads(FEATURE_MANIFEST.read_text(encoding="utf-8"))
        if manifest == {**expected, "feature_sha256": file_digest(PHASE3_FEATURES)}:
            return pd.read_csv(PHASE3_FEATURES, parse_dates=["date"])
    return build_features()


def fit_base(frame):
    X, y = xy(frame)
    models = build_models()
    with threadpool_limits(limits=2):
        for model in models.values():
            model.fit(X.loc[:, FEATURE_NAMES], y)
    return models


def main():
    frame = load_features()
    frame["date"] = pd.to_datetime(frame.date)
    train_end, val_end = map(pd.Timestamp, (CONFIG["splits"]["train_end"], CONFIG["splits"]["validation_end"]))
    train = frame[frame.date < train_end]
    validation = frame[(frame.date >= train_end) & (frame.date < val_end)]
    test = frame[(frame.date >= val_end) & (frame.date < FRESH_START)]
    fresh = frame[frame.date >= FRESH_START]
    boundaries = [train_end - pd.DateOffset(years=i) for i in (3, 2, 1, 0)]
    chunks, targets, leagues, folds = {}, [], [], []
    for earlier, future in expanding_folds(train, boundaries):
        X, y = xy(future)
        components = hybrid_components(fit_base(earlier), fit_models(earlier), X)
        for name, p in components.items():
            chunks.setdefault(name, []).append(p)
        targets.append(y)
        leagues.append(future.league.to_numpy())
        folds.append({"train": period(earlier), "evaluation": period(future)})
        print(f"Phase 4 expanding fold: {len(earlier):,} train -> {len(future):,} held-out", flush=True)
    oof = {name: np.concatenate(parts) for name, parts in chunks.items()}
    y, league_names = np.concatenate(targets), np.concatenate(leagues)
    weights, temp = fit_calibration(oof, y)
    p_global = blend(np.stack(list(oof.values())), list(weights.values()), temp)
    corrections = fit_league_adjustments(p_global, y, league_names)
    p_league = apply_league_adjustments(p_global, league_names, corrections)
    print(f"Calibrated {len(corrections)} leagues on {len(y):,} OOF rows", flush=True)
    model = LeagueEnsemble(fit_base(train), fit_models(train), weights, temp, corrections)
    # The existing Phase 2/3 artifacts are fixed reference models, not fitted on validation/test.
    phase2_path = BACKTEST_ARTIFACTS / "calibrated_ensemble_model.joblib"
    phase3_path = PHASE3_ARTIFACTS / "strength_ensemble_model.joblib"
    phase2_report = json.loads((BACKTEST_ARTIFACTS / "backtest_report.json").read_text())
    phase3_report = json.loads((PHASE3_ARTIFACTS / "strength_report.json").read_text())
    if phase2_report["periods"]["train"] != period(train) or phase3_report["train"] != period(train):
        raise ValueError("Baseline artifacts use different training periods; rebuild Phase 2 and 3 first")
    base = joblib.load(phase2_path)
    strength = joblib.load(phase3_path)
    evaluations, prediction_rows = {}, []
    for name, part in (("validation", validation), ("historical_test", test), ("fresh_seasons", fresh)):
        if part.empty:
            continue
        X, target = xy(part)
        global_p = model.global_probabilities(X)
        preds = {BASELINE: base.predict_proba(X.loc[:, FEATURE_NAMES]), CHALLENGER: strength.predict_proba(X),
                 GLOBAL: global_p, LEAGUE: apply_league_adjustments(global_p, part.league, corrections)}
        per_league = {lg: {"rows": int(mask.sum()), "models": {key: metrics(target[mask], p[mask]) for key, p in preds.items()}}
                      for lg in sorted(part.league.unique()) for mask in [part.league.to_numpy() == lg]}
        evaluations[name] = {"period": period(part), "models": {key: detailed_metrics(target, p) for key, p in preds.items()},
                             "by_league": per_league, "paired_logloss_vs_phase2": {key: paired_logloss_interval(target, preds[BASELINE], p, part.date) for key,p in preds.items() if key != BASELINE}}
        for key,p in preds.items():
            rows = part.loc[:, ["date", "league", "home_team", "away_team", "result"]].copy()
            rows = rows.assign(period=name, model=key, away_probability=p[:, 0], draw_probability=p[:, 1], home_probability=p[:, 2])
            prediction_rows.append(rows)
    val = evaluations["validation"]["models"]
    selected = min(val, key=lambda key: val[key]["log_loss"])
    PHASE4_ARTIFACTS.mkdir(parents=True, exist_ok=True)
    forecast_path = PHASE4_ARTIFACTS / "benchmark_predictions.csv"
    pd.concat(prediction_rows, ignore_index=True).to_csv(forecast_path, index=False)
    model_path = PHASE4_ARTIFACTS / "league_ensemble_model.joblib"
    joblib.dump(model, model_path, compress=3)
    report = {"schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
              "feature_names": list(STRENGTH_NAMES), "dataset_period": period(frame), "train": period(train),
              "folds": folds, "fresh_season_status": "evaluated" if not fresh.empty else "not available locally",
              "protocol": "All hybrid and league calibration fitting uses strictly earlier OOF matches. Recommendation uses validation log loss only; 2023–2025 is a previously evaluated historical test. New seasons remain separate.",
              "calibration": {"oof_rows": len(y), "weights": weights, "global_temperature": temp, "league_adjustments": corrections,
                  "fitted_oof_global_log_loss": metrics(y,p_global)["log_loss"], "fitted_oof_league_log_loss": metrics(y,p_league)["log_loss"]},
              "evaluation": evaluations, "recommended_model": selected, "recommended_model_id": MODEL_IDS[selected],
              "fingerprints": {"source_sha256": file_digest(source_master()), "historical_master_sha256": file_digest(MASTER), "features_sha256": file_digest(PHASE3_FEATURES),
                  "phase2_sha256": file_digest(phase2_path), "phase3_sha256": file_digest(phase3_path),
                  "model_sha256": file_digest(model_path), "predictions_sha256": file_digest(forecast_path)},
              "runtime": {"python": platform.python_version(), "scikit_learn": sklearn.__version__, "numpy": np.__version__, "pandas": pd.__version__}}
    (PHASE4_ARTIFACTS / "benchmark_report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    for name, block in evaluations.items():
        print(name, flush=True)
        for key,m in block["models"].items():
            print(f"  {key}: {m['accuracy']:.2%} accuracy, {m['log_loss']:.5f} log loss", flush=True)
    print(f"Recommended by validation only: {selected}", flush=True)
    return report


if __name__ == "__main__":
    main()
