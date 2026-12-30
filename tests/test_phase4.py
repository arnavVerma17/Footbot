import json
import numpy as np
import pandas as pd
import pytest

from src.evaluation.backtest import file_digest
from src.evaluation.phase4 import GLOBAL, LEAGUE, MODEL_IDS
from src.models.league_ensemble import fit_league_adjustments, apply_league_adjustments
from src.settings import PHASE4_ARTIFACTS
from src.prediction.match_predictor import MatchPredictor


def test_league_calibration_shrinkage_and_fallback():
    rng = np.random.default_rng(7)
    p = np.tile([.2,.3,.5], (303,1))
    leagues = np.array(["A"]*150+["B"]*150+["sparse"]*3)
    y = np.r_[rng.choice(3, 150, p=[.55,.25,.2]), rng.choice(3, 150, p=[.1,.25,.65]), [0,1,2]]
    corrections = fit_league_adjustments(p,y,leagues)
    assert set(corrections) == {"A", "B"}
    result = apply_league_adjustments(p,leagues,corrections)
    np.testing.assert_allclose(result.sum(axis=1),1)
    assert result[:150,0].mean() > .2
    assert result[150:300,2].mean() > .5
    np.testing.assert_allclose(result[-3:],p[-3:])
    np.testing.assert_allclose(apply_league_adjustments(p[:2], ["unknown"]*2, corrections), p[:2])
    assert (result>0).all() and np.isfinite(result).all()


def test_phase4_benchmark_integrity():
    report_path = PHASE4_ARTIFACTS / "benchmark_report.json"
    if not report_path.exists():
        pytest.skip("Run Phase 4 first")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    validation = report["evaluation"]["validation"]["models"]
    selected = min(validation,key=lambda name: validation[name]["log_loss"])
    assert report["recommended_model"] == selected
    assert report["recommended_model_id"] == MODEL_IDS[selected]
    assert report["calibration"]["oof_rows"] == sum(f["evaluation"]["rows"] for f in report["folds"])
    assert sum(report["calibration"]["weights"].values()) == pytest.approx(1)
    for fold in report["folds"]:
        assert fold["train"]["end"] < fold["evaluation"]["start"]
    assert file_digest(PHASE4_ARTIFACTS / "league_ensemble_model.joblib") == report["fingerprints"]["model_sha256"]
    forecast_path = PHASE4_ARTIFACTS / "benchmark_predictions.csv"
    assert file_digest(forecast_path) == report["fingerprints"]["predictions_sha256"]
    rows = pd.read_csv(forecast_path)
    np.testing.assert_allclose(rows[["away_probability","draw_probability","home_probability"]].sum(axis=1),1)
    assert not rows.duplicated(["period","model","date","league","home_team","away_team"]).any()
    for period, block in report["evaluation"].items():
        assert len(rows[rows.period==period]) == len(block["models"])*block["period"]["rows"]
    assert GLOBAL in validation and LEAGUE in validation


def test_phase4_model_inference_and_overview():
    import app
    if not app.health()["phase4_ready"]:
        pytest.skip("Run Phase 4 first")
    overview = app.overview()
    assert overview["recommended_model"] in [m["id"] for m in overview["models"]]
    assert overview["matches"] >= 18011
    for key in ("phase4_global","league_ensemble"):
        result = MatchPredictor(key).predict_match("Arsenal","Chelsea")
        assert sum(result["probabilities"].values()) == pytest.approx(1)
        assert result["model"] == key
    assert app.get_phase4()["recommended_model_id"] == overview["recommended_model"]
    assert all(match["league"] == "Premier_League" for match in app.get_h2h("Arsenal","Chelsea","Premier_League")["history"])
