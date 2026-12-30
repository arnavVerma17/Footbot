import json

import numpy as np
import pandas as pd
import pytest

from src.evaluation.backtest import (draw_adjusted_decisions, expanding_folds,
    file_digest, reliability, select_draw_multiplier)
from src.models.calibrated_ensemble import blend, component_probabilities, fit_calibration
from src.prediction.match_predictor import MatchPredictor
from src.settings import BACKTEST_ARTIFACTS, SPLITS


def test_expanding_windows_do_not_overlap():
    df = pd.DataFrame({"date": pd.date_range("2020-01-01", "2023-01-01", freq="MS")})
    folds = list(expanding_folds(df, ["2021-01-01", "2022-01-01", "2023-01-01"]))
    assert len(folds) == 2
    for earlier, future in folds:
        assert earlier.date.max() < future.date.min()
    assert folds[0][1].date.max() < folds[1][1].date.min()
    assert len(folds[1][0]) > len(folds[0][0])
    with pytest.raises(ValueError):
        list(expanding_folds(df, ["2022-01-01", "2021-01-01"]))


def test_class_order_and_probability_normalization():
    class ReorderedModel:
        classes_ = np.array([2, 0, 1])

        def predict_proba(self, X):
            return np.tile([.6, .3, .1], (len(X), 1))

    X = pd.DataFrame({"poisson_home_prob": [.6], "poisson_draw_prob": [.2], "poisson_away_prob": [.2]})
    p = component_probabilities({"model": ReorderedModel()}, X)
    np.testing.assert_allclose(p["model"], [[.3, .1, .6]])
    np.testing.assert_allclose(p["Poisson"], [[.2, .2, .6]])


def test_calibration_fits_valid_simplex():
    y = np.array([0, 1, 2, 0, 1, 2])
    good = np.eye(3)[y] * .7 + .1
    bad = np.tile([.4, .2, .4], (len(y), 1))
    parts = {"good": good, "bad": bad}
    weights, temperature = fit_calibration(parts, y)
    assert sum(weights.values()) == pytest.approx(1)
    assert all(w >= 0 for w in weights.values())
    assert .5 <= temperature <= 3
    p = blend(np.stack(list(parts.values())), list(weights.values()), temperature)
    np.testing.assert_allclose(p.sum(axis=1), 1)
    assert (p > 0).all()
    assert weights["good"] > weights["bad"]


def test_reliability_perfect_and_overconfident():
    y = np.array([0, 1, 2])
    assert reliability(y, np.eye(3))[0] == pytest.approx(0)
    wrong = np.eye(3)[[1, 2, 0]]
    error, rows = reliability(y, wrong)
    assert error == pytest.approx(1)
    assert sum(r["count"] for r in rows) == len(y)


def test_draw_policy_changes_decisions_not_probabilities():
    p = np.array([[.30, .34, .36], [.2, .2, .6], [.5, .25, .25]])
    original = p.copy()
    assert draw_adjusted_decisions(p, 1.2).tolist() == [1, 2, 0]
    np.testing.assert_array_equal(p, original)
    assert 1 <= select_draw_multiplier(np.array([1, 2, 0]), p) <= 2.5


def test_saved_phase2_report_and_inference():
    path = BACKTEST_ARTIFACTS / "backtest_report.json"
    if not path.exists():
        pytest.skip("Run --backtest to generate Phase 2 artifacts")
    report = json.loads(path.read_text(encoding="utf-8"))
    for name, digest in report["split_sha256"].items():
        assert file_digest(SPLITS / f"{name}.csv") == digest
    assert report["periods"]["train"]["end"] < report["periods"]["validation"]["start"]
    assert report["periods"]["validation"]["end"] < report["periods"]["test"]["start"]
    assert report["calibration"]["oof_rows"] == sum(f["evaluation"]["rows"] for f in report["folds"])
    assert sum(r["rows"] for r in report["test_by_league"].values()) == report["periods"]["test"]["rows"]
    for row in report["test"].values():
        assert sum(map(sum, row["confusion_matrix"])) == report["periods"]["test"]["rows"]
        assert 0 <= row["ece"] <= 1
    result = MatchPredictor("calibrated_ensemble").predict_match("Arsenal", "Chelsea")
    assert result["model"] == "calibrated_ensemble"
    assert sum(result["probabilities"].values()) == pytest.approx(1)
    assert all(0 <= p <= 1 for p in result["probabilities"].values())


def test_backtest_api_handler():
    import app
    if not app.health()["backtest_ready"]:
        pytest.skip("Run --backtest to generate Phase 2 artifacts")
    assert "Calibrated Ensemble" in app.get_backtest()["test"]
    request = app.PredictionRequest(home_team="Arsenal", away_team="Chelsea", model_type="calibrated_ensemble")
    assert app.predict(request)["model"] == "calibrated_ensemble"
