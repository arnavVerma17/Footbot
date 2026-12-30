import json
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest

from src.data import refresh_phase3
from src.evaluation.backtest import file_digest
from src.evaluation.phase3 import BASELINE, CHALLENGER, paired_logloss_interval, source_master
from src.features.prematch import FEATURE_NAMES, replay
from src.features.strength import STRENGTH_NAMES, StrengthState, shrink
from src.models.strength_ensemble import DrawAwareClassifier
from src.prediction.match_predictor import MatchPredictor
from src.settings import PHASE3_ARTIFACTS, PHASE3_FEATURES, FEATURES


def matches():
    return pd.DataFrame([
        dict(date="2024-01-01", league="L", home_team="A", away_team="B", home_goals=2, away_goals=0, result="H", home_shots_on_target=5, away_shots_on_target=2),
        dict(date="2024-01-08", league="L", home_team="B", away_team="A", home_goals=1, away_goals=1, result="D", home_shots_on_target=3, away_shots_on_target=3),
        dict(date="2024-01-15", league="L", home_team="A", away_team="B", home_goals=0, away_goals=1, result="A", home_shots_on_target=2, away_shots_on_target=4),
    ])


def test_strength_schema_and_prior():
    assert len(STRENGTH_NAMES) == len(set(STRENGTH_NAMES)) == 104
    assert set(FEATURE_NAMES) < set(STRENGTH_NAMES)
    assert shrink([], 1.5) == 1.5
    assert 1.5 < shrink([3], 1.5) < 3
    state = StrengthState()
    row = state.snapshot("L", "A", "B", "2024-01-01")
    assert row["strength_home_goals"] == pytest.approx(1.5)
    assert row["strength_away_goals"] == pytest.approx(1.14)
    assert sum(row[f"strength_poisson_{o}"] for o in ("home", "draw", "away")) == pytest.approx(1)


def test_strength_current_result_leakage_and_inference_parity():
    frame = matches()
    first, _ = replay(frame, state_class=StrengthState)
    frame.loc[2, ["home_goals", "away_goals", "result", "home_shots_on_target"]] = [9, 0, "H", 99]
    second, _ = replay(frame, state_class=StrengthState)
    pd.testing.assert_series_equal(first.loc[2, list(STRENGTH_NAMES)], second.loc[2, list(STRENGTH_NAMES)])
    _, state = replay(frame.iloc[:2], build_features=False, state_class=StrengthState)
    direct = state.snapshot("L", "A", "B", "2024-01-15")
    pd.testing.assert_series_equal(first.loc[2, list(STRENGTH_NAMES)].astype(float), pd.Series(direct).astype(float), check_names=False)
    assert direct["home_attack_strength"] > direct["away_attack_strength"]


def test_same_day_league_priors_not_contaminated():
    frame = matches()
    frame.loc[1, "date"] = frame.loc[0, "date"]
    rows, _ = replay(frame, state_class=StrengthState)
    assert rows.loc[1, "home_history_count"] == 0
    assert rows.loc[1, "league_home_goals"] == pytest.approx(1.5)
    assert rows.loc[1, "strength_home_goals"] == pytest.approx(1.5)


def test_base_feature_parity():
    rows, _ = replay(matches(), state_class=StrengthState)
    base, _ = replay(matches())
    pd.testing.assert_frame_equal(rows[list(FEATURE_NAMES)], base[list(FEATURE_NAMES)])


def test_draw_aware_classifier_probabilities():
    X = pd.DataFrame({"strength": [-3, -2, -1, 0, 1, 2, 3, 1, -1]})
    y = np.array([0, 0, 1, 1, 1, 2, 2, 2, 0])
    model = DrawAwareClassifier().fit(X, y)
    p = model.predict_proba(X)
    assert p.shape == (9, 3)
    assert np.isfinite(p).all() and (p >= 0).all()
    np.testing.assert_allclose(p.sum(axis=1), 1)
    np.testing.assert_array_equal(model.classes_, [0, 1, 2])


def test_paired_interval_sign():
    y = np.array([0, 1, 2])
    prior = np.full((3, 3), 1/3)
    stronger = np.eye(3)[y]*.7 + .1
    diff = paired_logloss_interval(y, prior, stronger, ["a", "b", "c"], n_bootstrap=100)
    assert diff["challenger_minus_baseline"] < 0 and diff["ci95"][1] < 0


def test_refresh_archive_validation_and_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(refresh_phase3, "EXPECTED_COMPLETE", {code: 1 for code in refresh_phase3.LEAGUES})
    master = tmp_path / "master.csv"
    matches().assign(season="2324").to_csv(master, index=False)
    original = master.read_bytes()
    archive = tmp_path / "season.zip"
    with ZipFile(archive, "w") as out:
        for code in refresh_phase3.LEAGUES:
            out.writestr(f"{code}.csv", "Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR\n01/08/2025,Alpha,Beta,2,0,H\n")
        out.writestr("../unrelated.txt", "not extracted")
    output = tmp_path / "new.csv"
    combined = refresh_phase3.refresh(["2526"], local_only=True, raw_dir=tmp_path / "raw", master=master, output=output, archives={"2526": archive})
    assert len(combined) == 8 and master.read_bytes() == original and output.exists()
    assert not (tmp_path / "unrelated.txt").exists()
    old_output = output.read_bytes()
    with pytest.raises(ValueError):
        refresh_phase3.refresh(["2627"], local_only=True, raw_dir=tmp_path / "raw", master=master, output=output)
    assert output.read_bytes() == old_output


def test_phase3_report_and_prediction():
    path = PHASE3_ARTIFACTS / "strength_report.json"
    if not path.exists():
        pytest.skip("Run --phase3 first")
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["source_sha256"] == file_digest(source_master())
    assert report["feature_sha256"] == file_digest(PHASE3_FEATURES)
    assert report["feature_names"] == list(STRENGTH_NAMES)
    assert sum(report["calibration"]["weights"].values()) == pytest.approx(1)
    assert report["recommended_by_validation_log_loss"] in [BASELINE, CHALLENGER]
    assert report["evaluation"]["historical_test"]["period"]["rows"] == 3504
    # Original Phase 2 features on the same historical matches must be unchanged.
    columns = ["date", "league", "home_team", "away_team", "result", *FEATURE_NAMES]
    old = pd.read_csv(FEATURES, usecols=columns)[columns]
    new = pd.read_csv(PHASE3_FEATURES, usecols=columns)[columns].iloc[:len(old)]
    pd.testing.assert_frame_equal(old, new, check_exact=False, rtol=1e-12, atol=1e-12)
    response = MatchPredictor("strength_ensemble").predict_match("Arsenal", "Chelsea")
    assert response["model"] == "strength_ensemble"
    assert sum(response["probabilities"].values()) == pytest.approx(1)
    assert response["expected_goals"]["home_xg"] > 0


def test_phase3_api():
    import app
    if not app.health()["phase3_ready"]:
        pytest.skip("Phase 3 models not generated")
    assert app.get_phase3()["feature_count"] == 104
    response = app.predict(app.PredictionRequest(home_team="Arsenal", away_team="Chelsea", model_type="strength_ensemble"))
    assert response["model"] == "strength_ensemble"
