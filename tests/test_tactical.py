import numpy as np
import pytest
from fastapi import HTTPException

from app import TacticalRequest, tactical_analyze, tactical_options
from src.features.poisson import calculate_poisson_probabilities
from src.prediction.tactical import _goal_matrix, _summary, analyze
from src.ucl.model import forecast


@pytest.mark.parametrize("home,away",[(.15,.15),(1.4,1.1),(5.5,5.5),(1.8,2.5)])
def test_goal_grid_matches_production_poisson(home,away):
    grid=_goal_matrix(home,away)
    s=_summary(grid)
    p=calculate_poisson_probabilities(home,away,include_details=True)
    assert grid.shape==(9,9) and np.all(grid>=0)
    assert grid.sum()==pytest.approx(1)
    for label in ("home","draw","away"):
        key="draw" if label=="draw" else label+"_win"
        assert s["probabilities"][key]==pytest.approx(p["poisson_"+label+"_prob"])
    assert s["both_score"]==pytest.approx(p["both_teams_score"])
    assert s["three_plus"]==pytest.approx(p["three_plus_goals"])
    assert s["top_scores"][0]["score"]==p["most_likely_score"]


def check_summary(s):
    grid=np.array(s["matrix"])
    assert np.all(np.isfinite(grid)) and np.all(grid>=0)
    assert grid.sum()==pytest.approx(1)
    assert sum(s["probabilities"].values())==pytest.approx(1)
    assert all(0<=s[k]<=1 for k in ("both_score","three_plus","home_clean_sheet","away_clean_sheet"))
    h,a=np.indices(grid.shape)
    assert s["mean_home_goals"]==pytest.approx((h*grid).sum())
    assert s["mean_away_goals"]==pytest.approx((a*grid).sum())
    assert all(s["top_scores"][i]["probability"]>=s["top_scores"][i+1]["probability"] for i in range(4))


def test_domestic_explanation_and_stress_test():
    r=analyze("La_Liga","Real Madrid","Barcelona")
    assert r["mode"]=="historical_domestic"
    assert sum(r["outcome_probabilities"].values())==pytest.approx(1)
    assert len(r["scenarios"])==5
    for f in r["factors"]:
        assert f["rate"]==pytest.approx(np.clip(f["league_rate"]*f["attack_multiplier"]*f["opponent_concession_multiplier"],.15,5.5))
    scenarios={s["id"]:s for s in r["scenarios"]}
    for s in scenarios.values():
        check_summary(s)
    base=scenarios["baseline"]
    assert scenarios["home_up"]["goal_inputs"][0]>base["goal_inputs"][0]
    assert scenarios["home_up"]["probabilities"]["home_win"]>base["probabilities"]["home_win"]
    assert scenarios["away_up"]["probabilities"]["away_win"]>base["probabilities"]["away_win"]
    assert scenarios["open"]["three_plus"]>base["three_plus"]
    assert scenarios["tight"]["three_plus"]<base["three_plus"]
    for team in (r["home"],r["away"]):
        assert len(team["form"])==team["recent_matches"]<=10
        assert team["attack_index"]>0 and team["defence_index"]>0
        assert 0<=team["shots"]["shots"]["matches"]<=team["recent_matches"]


def test_ucl_score_distribution_and_neutral_symmetry():
    r=analyze("Champions_League","Real Madrid","Barcelona")
    assert r["mode"]=="historical_ucl" and r["factors"]==[] and len(r["scenarios"])==1
    s=r["scenarios"][0]
    check_summary(s)
    original=forecast("Real Madrid","Barcelona")
    for key,p in original["probabilities"].items():
        assert s["probabilities"][key]==pytest.approx(p)
    neutral=analyze("Champions_League","Real Madrid","Barcelona",True)
    reverse=analyze("Champions_League","Barcelona","Real Madrid",True)
    check_summary(neutral["scenarios"][0])
    assert np.allclose(neutral["scenarios"][0]["matrix"],np.array(reverse["scenarios"][0]["matrix"]).T)
    assert neutral["explanation"]["models_agree"] is None


def test_tactical_options_and_validation():
    options=tactical_options()["competitions"]
    assert {x["id"] for x in options}=={"Premier_League","La_Liga","Bundesliga","Serie_A","Ligue_1","Champions_League"}
    assert len(next(c for c in options if c["id"]=="Champions_League")["clubs"])==100
    for data in (
        {"competition":"La_Liga","home":"Barcelona","away":"Barcelona"},
        {"competition":"La_Liga","home":"Unknown","away":"Barcelona"},
        {"competition":"La_Liga","home":"Barcelona","away":"Real Madrid","neutral":True},
        {"competition":"Champions_League","home":"Unknown","away":"Real Madrid"},
    ):
        with pytest.raises(HTTPException) as exc:
            tactical_analyze(TacticalRequest(**data))
        assert exc.value.status_code==422
    result=tactical_analyze(TacticalRequest(competition="Champions_League",home="Real Madrid",away="Barcelona"))
    assert result["mode"]=="historical_ucl"
