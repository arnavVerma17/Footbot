import json
import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException

from src.evaluation.backtest import decision_metrics, draw_adjusted_decisions, file_digest
from src.evaluation.phase5 import select_policy, validate_history, evaluate_fresh, PROB_COLS, TARGET
from src.evaluation.team_profile import team_profile
from src.settings import PHASE5_ARTIFACTS, PHASE4_ARTIFACTS


def fixture(date, home, away, hg, ag, season="2425"):
    return dict(date=pd.Timestamp(date), league="League", home_team=home, away_team=away, home_goals=hg,
                away_goals=ag, result="H" if hg>ag else "A" if hg<ag else "D", season=season)


def test_policy_accuracy_budget_and_probabilities_unchanged():
    p = np.tile([[.24,.32,.44], [.44,.32,.24], [.34,.32,.34]], (100,1))
    y = np.tile([2,0,1],100)
    original=p.copy()
    selected = select_policy(y,p)
    decision = draw_adjusted_decisions(p,selected["multiplier"])
    assert decision_metrics(y,decision)["accuracy"] >= selected["default"]["accuracy"] - .02
    np.testing.assert_array_equal(p,original)
    assert selected["draw_sensitive"]["macro_f1"] >= selected["default"]["macro_f1"]


def test_fresh_data_requires_unchanged_prefix_and_rejects_duplicates():
    base=pd.DataFrame([fixture("2025-05-01","A","B",1,0)])
    new=pd.DataFrame([fixture("2025-08-01","A","C",2,2,"2526")])
    augmented=pd.concat([base,new],ignore_index=True)
    assert len(validate_history(base,augmented)) == 1
    corrupted=augmented.copy();corrupted.loc[0,"home_goals"]=3
    with pytest.raises(AssertionError):validate_history(base,corrupted)
    with pytest.raises(ValueError):validate_history(base,pd.concat([augmented,new]))


def test_frozen_evaluator_scores_only_new_seasons(monkeypatch):
    from src.evaluation import phase5
    class Frozen:
        def predict_proba(self, X, leagues=None):
            return np.tile([.25,.30,.45], (len(X),1))
        global_probabilities=predict_proba
        def fit(self,*args):raise AssertionError("Fresh evaluator must never fit")
    monkeypatch.setattr(phase5.joblib,"load",lambda path:Frozen())
    data=pd.DataFrame([fixture("2025-05-01","A","B",1,0),fixture("2025-08-01","A","B",1,1,"2526"),
                       fixture("2025-08-02","B","A",2,0,"2526"),fixture("2025-08-03","A","B",0,2,"2526")])
    paths={key:key for key in ("phase2_sha256","phase3_sha256","model_sha256")}
    rows, metrics=evaluate_fresh(data,paths)
    assert len(rows)==12 and metrics["period"]["rows"]==3
    assert (rows.date>=pd.Timestamp("2025-07-01")).all()
    assert rows.model.nunique()==4 and rows.period.unique().tolist()==["fresh_seasons"]
    assert metrics["by_season"]["2025/26"]["period"]["rows"]==3
    np.testing.assert_allclose(rows[PROB_COLS].sum(axis=1),1)


def test_team_profile_home_away_and_inactive_team():
    rows=[fixture("2024-08-01","A","B",2,0),fixture("2024-08-10","B","A",1,1),
          fixture("2024-08-20","C","A",2,0),fixture("2025-08-01","B","C",0,0,"2526")]
    data=pd.DataFrame(rows)
    d=team_profile(data,{("League","A"):1500,("League","B"):1502,("League","C"):1498},"League","A",3)
    assert d["season"]["points"] == 4 and d["season"]["goal_difference"] == 0
    assert d["home"]["matches"]==1 and d["away"]["matches"]==2
    assert d["elo_rank"] is None and not d["active_in_latest_season"]
    assert d["last_played"]=="2024-08-20" and d["data_as_of"]=="2025-08-01"
    assert d["recent_shots"]["shots"]["matches_with_data"]==0
    assert d["recent_shots"]["shots"]["average"] is None
    assert [m["outcome"] for m in d["fixtures"]]==["W","D","L"]


def test_phase5_report_integrity():
    path=PHASE5_ARTIFACTS / "prospective_report.json"
    if not path.exists():pytest.skip("Run Phase 5 first")
    report=json.loads(path.read_text())
    forecasts_path=PHASE5_ARTIFACTS / "frozen_forecasts.csv"
    assert file_digest(forecasts_path)==report["fingerprints"]["frozen_forecasts_sha256"]
    assert file_digest(PHASE4_ARTIFACTS / "benchmark_report.json")==report["fingerprints"]["phase4_report_sha256"]
    forecasts=pd.read_csv(forecasts_path);np.testing.assert_allclose(forecasts[PROB_COLS].sum(axis=1),1.)
    val=forecasts[(forecasts.period=="validation") & (forecasts.model==report["model"])]
    chosen=select_policy(val.result.map(TARGET).to_numpy(),val[PROB_COLS].to_numpy())
    assert chosen["multiplier"]==report["policy"]["multiplier"]
    assert report["decisions"]["validation"]["draw_sensitive"]["accuracy"] >= report["decisions"]["validation"]["default"]["accuracy"]-.02
    assert bool(report["fresh_rows"])==bool(report["fresh_evaluation"])


def test_phase5_api_end_to_end():
    import app
    if not app.health()["phase5_ready"]:pytest.skip("Run Phase 5 first")
    report=app.get_phase5()
    model=report["model_id"]
    payload={"home_team":"Arsenal","away_team":"Chelsea","league":"Premier_League","model_type":model}
    default=app.predict(app.PredictionRequest(**payload)); alternative=app.predict(app.PredictionRequest(**payload, draw_sensitive=True))
    assert default["probabilities"]==pytest.approx(alternative["probabilities"], abs=1e-10, rel=1e-10)
    assert default["predicted_outcome"]==alternative["predicted_outcome"]
    assert alternative["decision_policy"]["probabilities_unchanged"]
    with pytest.raises(HTTPException) as exc:
        app.predict(app.PredictionRequest(**{**payload,"model_type":"xgboost"},draw_sensitive=True))
    assert exc.value.status_code==422
    profile=app.get_team_profile("Premier_League","Arsenal",5)
    assert len(profile["fixtures"])==5
    with pytest.raises(HTTPException) as exc:app.get_team_profile("Premier_League","unknown",10)
    assert exc.value.status_code==404
    assert 'Team profile' in (app.WEB_DIR / 'index.html').read_text(encoding='utf-8')
    assert (app.WEB_DIR / 'phase5.js').exists()
