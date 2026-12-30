import pytest
import pandas as pd
import numpy as np
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.features.elo import expected_score, calculate_elo
from src.features.poisson import calculate_poisson_probabilities, poisson_pmf
from src.prediction.match_predictor import MatchPredictor


def test_expected_score():
    # Equal ELO ratings should give 0.5 expected score
    assert abs(expected_score(1500, 1500) - 0.5) < 1e-4
    # Higher rating should have higher expected score
    assert expected_score(1700, 1500) > 0.5
    assert expected_score(1300, 1500) < 0.5


def test_poisson_pmf():
    # Sum of Poisson probabilities over 0..20 should equal ~1.0
    probs = [poisson_pmf(k, 1.5) for k in range(20)]
    assert abs(sum(probs) - 1.0) < 1e-3


def test_poisson_probabilities():
    res = calculate_poisson_probabilities(1.5, 1.2)
    p_sum = res["poisson_home_prob"] + res["poisson_draw_prob"] + res["poisson_away_prob"]
    assert abs(p_sum - 1.0) < 1e-2
    assert "most_likely_score" in res
    assert isinstance(res["most_likely_score"], str)


def test_calculate_elo_dataframe():
    sample_df = pd.DataFrame([
        {"date": "2024-01-01", "league": "Premier_League", "home_team": "Arsenal", "away_team": "Chelsea", "result": "H"},
        {"date": "2024-01-08", "league": "Premier_League", "home_team": "Chelsea", "away_team": "Arsenal", "result": "A"},
    ])
    result_df = calculate_elo(sample_df)
    assert "home_elo" in result_df.columns
    assert "away_elo" in result_df.columns
    assert "elo_difference" in result_df.columns
    assert len(result_df) == 2


def test_match_predictor_structure():
    predictor = MatchPredictor(model_type="xgboost")
    res = predictor.predict_match("Arsenal", "Chelsea", "Premier_League")

    assert "predicted_outcome" in res
    assert "confidence" in res
    assert "probabilities" in res
    assert "fair_odds" in res
    assert "expected_goals" in res

    probs = res["probabilities"]
    prob_sum = probs["home_win"] + probs["draw"] + probs["away_win"]
    assert abs(prob_sum - 1.0) < 1e-2


from src.features.prematch import FEATURE_NAMES, replay
from src.settings import MASTER, FEATURES, SPLITS, ARTIFACTS

def sample_matches():
    return pd.DataFrame([
        {"date":"2024-01-01","league":"L","home_team":"A","away_team":"B","home_goals":2,"away_goals":0,"result":"H","home_shots":11,"away_shots":4},
        {"date":"2024-01-08","league":"L","home_team":"B","away_team":"A","home_goals":1,"away_goals":1,"result":"D","home_shots":2,"away_shots":15},
        {"date":"2024-01-15","league":"L","home_team":"A","away_team":"B","home_goals":0,"away_goals":1,"result":"A","home_shots":7,"away_shots":5},
    ])

def test_current_result_does_not_change_features():
    matches=sample_matches()
    first,_=replay(matches)
    matches.loc[2,["home_goals","away_goals","result","home_shots"]]=[5,0,"H",99]
    second,_=replay(matches)
    pd.testing.assert_series_equal(first.loc[2,list(FEATURE_NAMES)],second.loc[2,list(FEATURE_NAMES)])

def test_same_day_information_is_not_used():
    matches=sample_matches()
    matches.loc[1,"date"]=matches.loc[0,"date"]
    features,_=replay(matches)
    assert features.loc[1,"home_history_matches"] == 0
    assert features.loc[1,"away_history_matches"] == 0

def test_training_inference_parity_and_team_perspective():
    matches=sample_matches()
    features,_=replay(matches)
    _,state=replay(matches.iloc[:2],build_features=False)
    row=state.snapshot("L","A","B","2024-01-15")
    pd.testing.assert_series_equal(features.loc[2,list(FEATURE_NAMES)].astype(float),pd.Series(row).astype(float),check_names=False)
    assert row["home_avg_shots"] == 13
    assert row["h2h_home_win_rate"] == .5
    assert row["home_elo"] > row["away_elo"]

def test_schema_whitelist():
    assert len(set(FEATURE_NAMES))==len(FEATURE_NAMES)
    assert not {"HTHG","HTAG","B365H","home_goals","away_goals","result"} & set(FEATURE_NAMES)
    df=pd.read_csv(FEATURES)
    assert set(df.columns)==set(FEATURE_NAMES)|{"date","league","home_team","away_team","result"}

def test_dataset_integrity_and_splits():
    master=pd.read_csv(MASTER)
    assert len(master)==18011
    assert not master.duplicated(["date","league","home_team","away_team"]).any()
    assert master.result.isin(["H","D","A"]).all()
    train,val,test=[pd.read_csv(SPLITS/f"{n}.csv") for n in ("train","validation","test")]
    assert train.date.max()<val.date.min() and val.date.max()<test.date.min()
    assert len(train)+len(val)+len(test)==len(master)

def test_invalid_fixtures():
    p=MatchPredictor()
    with pytest.raises(ValueError):
        p.predict_match("Arsenal","Arsenal","Premier_League")
    with pytest.raises(ValueError):
        p.predict_match("Nobody","Chelsea","Premier_League")

def test_api_handlers():
    import app
    assert app.health()["ready"]
    assert "Arsenal" in app.get_teams("Premier_League")["teams"]
    assert app.get_elo_rankings("Premier_League")["rankings"]
    assert app.get_h2h("Arsenal","Chelsea")["history"]
    assert len(app.get_metrics())==3
    request=app.PredictionRequest(home_team="Arsenal",away_team="Chelsea")
    from src.settings import PHASE3_MASTER
    source = PHASE3_MASTER if PHASE3_MASTER.exists() else MASTER
    assert app.predict(request)["data_as_of"]==pd.read_csv(source).date.max()
    with pytest.raises(app.HTTPException) as error:
        app.predict(app.PredictionRequest(home_team="Arsenal",away_team="Arsenal"))
    assert error.value.status_code==422
