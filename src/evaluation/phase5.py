"""Frozen-model prospective evaluation and an optional draw-sensitive decision policy."""
import json
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd

from src.data.clean_data import KEY
from src.evaluation.backtest import decision_metrics, detailed_metrics, draw_adjusted_decisions, file_digest, period
from src.evaluation.phase3 import FRESH_START, source_master, xy, paired_logloss_interval
from src.evaluation.phase4 import GLOBAL, LEAGUE, BASELINE, CHALLENGER, MODEL_IDS
from src.features.prematch import FEATURE_NAMES
from src.features.strength import STRENGTH_NAMES, StrengthState
from src.features.prematch import replay
from src.settings import MASTER, PHASE4_ARTIFACTS, PHASE5_ARTIFACTS, BACKTEST_ARTIFACTS, PHASE3_ARTIFACTS

PROB_COLS = ["away_probability", "draw_probability", "home_probability"]
TARGET = {"A": 0, "D": 1, "H": 2}
MAX_VALIDATION_ACCURACY_LOSS = .02


def select_policy(y, p, budget=MAX_VALIDATION_ACCURACY_LOSS):
    """Maximize macro F1 over a predeclared grid, keeping validation accuracy within budget."""
    baseline = decision_metrics(y, p.argmax(axis=1))
    candidates = []
    for multiplier in np.linspace(1, 2.5, 61):
        metrics = decision_metrics(y, draw_adjusted_decisions(p, multiplier))
        if metrics["accuracy"] >= baseline["accuracy"] - budget - 1e-12:
            candidates.append((float(multiplier), metrics))
    multiplier, chosen = max(candidates, key=lambda item: (item[1]["macro_f1"], item[1]["accuracy"], -item[0]))
    return {"multiplier": multiplier, "validation_accuracy_budget": budget, "default": baseline,
            "draw_sensitive": chosen, "candidates_within_budget": len(candidates)}


def score_decisions(frame, multiplier):
    p = frame[PROB_COLS].to_numpy(float)
    y = frame.result.map(TARGET).to_numpy(int)
    return {"period": period(frame), "default": decision_metrics(y, p.argmax(axis=1)),
            "draw_sensitive": decision_metrics(y, draw_adjusted_decisions(p, multiplier)),
            "draw_probability_brier": float(np.mean((p[:, 1] - (y == 1)) ** 2)),
            "actual_draw_rate": float((y == 1).mean()), "mean_draw_probability": float(p[:, 1].mean())}


def frozen_resources(report):
    paths = {"phase2_sha256": BACKTEST_ARTIFACTS / "calibrated_ensemble_model.joblib",
             "phase3_sha256": PHASE3_ARTIFACTS / "strength_ensemble_model.joblib",
             "model_sha256": PHASE4_ARTIFACTS / "league_ensemble_model.joblib",
             "predictions_sha256": PHASE4_ARTIFACTS / "benchmark_predictions.csv"}
    for key, path in paths.items():
        if file_digest(path) != report["fingerprints"][key]:
            raise ValueError(f"Frozen resource changed: {path.name}; regenerate an aligned Phase 4 benchmark")
    return paths


def validate_history(base, augmented):
    """Require an unchanged historical prefix and unique, completed matches."""
    old = augmented[augmented.date < FRESH_START]
    cols = list(base.columns)
    if not set(cols).issubset(augmented.columns) or augmented.duplicated(KEY).any():
        raise ValueError("Augmented dataset schema or fixture uniqueness is invalid")
    pd.testing.assert_frame_equal(base.sort_values(KEY).reset_index(drop=True),
                                  old[cols].sort_values(KEY).reset_index(drop=True), check_dtype=False,
                                  check_exact=False, rtol=1e-10, atol=1e-10)
    fresh = augmented[augmented.date >= FRESH_START]
    if not fresh.empty:
        expected = np.where(fresh.home_goals > fresh.away_goals, "H", np.where(fresh.home_goals < fresh.away_goals, "A", "D"))
        if fresh[["home_goals", "away_goals"]].isna().any().any() or (fresh[["home_goals", "away_goals"]] < 0).any().any() or not np.array_equal(expected, fresh.result):
            raise ValueError("Fresh dataset contains invalid completed-match outcomes")
    return fresh


def evaluate_fresh(data, paths):
    """Replay all history once, then predict new fixtures with the frozen artifacts. Never fit."""
    features, _ = replay(data, state_class=StrengthState)
    fresh = features[features.date >= FRESH_START]
    X, y = xy(fresh)
    base, strength, hybrid = (joblib.load(paths[k]) for k in ("phase2_sha256", "phase3_sha256", "model_sha256"))
    forecasts = {BASELINE: base.predict_proba(X.loc[:, FEATURE_NAMES]), CHALLENGER: strength.predict_proba(X),
                 GLOBAL: hybrid.global_probabilities(X), LEAGUE: hybrid.predict_proba(X, fresh.league)}
    rows = []
    for model, p in forecasts.items():
        part = fresh[["date", "league", "home_team", "away_team", "result"]].copy()
        part[PROB_COLS] = p
        rows.append(part.assign(model=model, period="fresh_seasons"))
    metrics = {name: detailed_metrics(y, p) for name, p in forecasts.items()}
    by_league = {lg: {"rows": int(mask.sum()), "models": {name: detailed_metrics(y[mask], p[mask]) for name,p in forecasts.items()}}
                 for lg in sorted(fresh.league.unique()) for mask in [fresh.league.to_numpy() == lg]}
    seasons = (fresh.date.dt.year - (fresh.date.dt.month < 7).astype(int)).to_numpy()
    by_season = {f"{year}/{str(year+1)[-2:]}": {"period": period(fresh[mask]),
                 "models": {name: detailed_metrics(y[mask], p[mask]) for name,p in forecasts.items()}}
                 for year in sorted(set(seasons)) for mask in [seasons == year]}
    paired = {name: paired_logloss_interval(y, forecasts[BASELINE], p, fresh.date) for name,p in forecasts.items() if name != BASELINE}
    return pd.concat(rows, ignore_index=True), {"period": period(fresh), "models": metrics, "by_league": by_league,
                                               "by_season": by_season, "paired_logloss_vs_phase2": paired}


def main():
    phase4 = json.loads((PHASE4_ARTIFACTS / "benchmark_report.json").read_text(encoding="utf-8"))
    paths = frozen_resources(phase4)
    if phase4["feature_names"] != list(STRENGTH_NAMES):
        raise ValueError("Phase 4 feature schema differs from the current inference contract")
    source = source_master()
    base = pd.read_csv(MASTER, parse_dates=["date"], dtype={"season": str})
    data = pd.read_csv(source, parse_dates=["date"], dtype={"season": str})
    fresh = validate_history(base, data)
    # Phase 4 must have been fitted against the historical source or this exact augmented source.
    base_hash, source_hash = file_digest(MASTER), file_digest(source)
    if (phase4["fingerprints"]["source_sha256"] not in {base_hash, source_hash}
            and phase4["fingerprints"].get("historical_master_sha256") != base_hash):
        raise ValueError("Cannot authenticate frozen model's historical data source")
    predictions = pd.read_csv(paths["predictions_sha256"], parse_dates=["date"])
    selected = phase4["recommended_model"]
    val = predictions[(predictions.period == "validation") & (predictions.model == selected)]
    test = predictions[(predictions.period == "historical_test") & (predictions.model == selected)]
    y, p = val.result.map(TARGET).to_numpy(int), val[PROB_COLS].to_numpy(float)
    policy = select_policy(y, p)
    multiplier = policy["multiplier"]
    decision = {"validation": score_decisions(val, multiplier), "historical_test": score_decisions(test, multiplier)}
    fresh_block = None
    PHASE5_ARTIFACTS.mkdir(parents=True, exist_ok=True)
    export = PHASE5_ARTIFACTS / "frozen_forecasts.csv"
    output = [predictions[predictions.period != "fresh_seasons"]]
    if not fresh.empty:
        fresh_rows, fresh_block = evaluate_fresh(data, paths)
        output.append(fresh_rows)
        decision["fresh_seasons"] = score_decisions(fresh_rows[fresh_rows.model == selected], multiplier)
    forecasts = pd.concat(output, ignore_index=True)
    forecasts.to_csv(export, index=False)
    report = {"schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
              "model": selected, "model_id": MODEL_IDS[selected], "data_period": period(data),
              "fresh_start": str(FRESH_START.date()), "fresh_rows": len(fresh),
              "fresh_status": "evaluated frozen models" if len(fresh) else "awaiting imported newer seasons",
              "fresh_evaluation": fresh_block, "policy": {"multiplier": multiplier, "validation_accuracy_budget": policy["validation_accuracy_budget"],
              "candidates_within_budget": policy["candidates_within_budget"], "selection_period": period(val),
              "description": "Validation-selected classification only; original probability forecasts and default argmax remain unchanged."},
              "decisions": decision, "fingerprints": {**phase4["fingerprints"], "phase4_report_sha256": file_digest(PHASE4_ARTIFACTS / "benchmark_report.json"),
                    "evaluation_source_sha256": file_digest(source), "frozen_forecasts_sha256": file_digest(export)},
              "protocol": "Model artifacts verified by hashes. Policy selected on validation only (macro F1 within 2 percentage points accuracy loss). Historical test is retrospective. Fresh forecasts use preceding completed match data, never fresh labels for fitting or selection."}
    (PHASE5_ARTIFACTS / "prospective_report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    for name, block in decision.items():
        for variant in ("default", "draw_sensitive"):
            m = block[variant]
            print(f"{name} / {variant}: accuracy {m['accuracy']:.2%}, macro F1 {m['macro_f1']:.4f}, draw recall {m['draw_recall']:.2%}", flush=True)
    print(f"Fresh-season status: {report['fresh_status']} ({len(fresh)} matches); policy multiplier {multiplier:.3f}", flush=True)
    return report


if __name__ == "__main__":
    main()
