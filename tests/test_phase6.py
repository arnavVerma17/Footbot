import json
import numpy as np
import pandas as pd
import pytest

from src.evaluation.phase6 import compare, stability, validated_forecasts, MONITORED_FEATURES
from src.evaluation.phase5 import PROB_COLS
from src.evaluation.backtest import file_digest
from src.features.poisson import calculate_poisson_probabilities
from src.settings import PHASE5_ARTIFACTS,PHASE6_ARTIFACTS


def sample(n=250, change=False):
    rows=pd.DataFrame({"date":pd.date_range("2023-08-01",periods=n),"league":"League","home_team":"A","away_team":"B",
                       "result":np.tile(["A","D","H"],n//3+1)[:n],"period":"historical_test","model":"M"})
    rows[PROB_COLS]=np.tile([.3,.3,.4] if not change else [.8,.1,.1],(n,1))
    rows["feature"]=np.arange(n,dtype=float)+(1000 if change else 0)
    return rows


def test_distribution_stability_and_constant_reference():
    a=np.linspace(0,1,300)
    assert stability(a,a)["psi"]==pytest.approx(0)
    assert stability(a,a+10)["psi"]>.25
    assert stability(np.ones(300),np.ones(300)*2)["psi"]>.25
    assert stability(a,np.full(300,np.nan))["current_missing_rate"]==1
    assert np.isfinite(stability(a,np.full(300,np.nan))["psi"])


def test_review_is_sample_gated_and_reference_fixed():
    a=sample();b=sample(change=True)
    report=compare(a,b,["feature"])
    assert report["status"]=="review" and report["alerts"]
    assert report["delta"]["log_loss"]>0
    assert report["input_drift"]["feature"]["psi"]>.25
    assert compare(a,b.head(80),["feature"])["status"]=="insufficient sample"
    assert compare(a,b.head(80),["feature"])["alerts"]==[]
    assert compare(a,a,["feature"])["status"]=="within thresholds"


def test_forecast_validation_rejects_bad_probability_or_duplicates():
    frame=sample();assert len(validated_forecasts(frame,"M"))==len(frame)
    with pytest.raises(ValueError):validated_forecasts(pd.concat([frame,frame.head(1)]),"M")
    frame.loc[0,"home_probability"]=1
    with pytest.raises(ValueError):validated_forecasts(frame,"M")


def test_score_distribution_is_separate_normalized():
    plain=calculate_poisson_probabilities(1.4,.9)
    detailed=calculate_poisson_probabilities(1.4,.9,include_details=True)
    assert all(detailed[k]==v for k,v in plain.items())
    assert len(detailed["scorelines"])==5
    assert detailed["scorelines"][0]["score"]==detailed["most_likely_score"]
    assert sum(r["probability"] for r in detailed["scorelines"])+detailed["remaining_probability"]==pytest.approx(1)
    assert 0<=detailed["both_teams_score"]<=1 and 0<=detailed["three_plus_goals"]<=1


def test_phase6_artifact_integrity_and_api():
    import app
    path=PHASE6_ARTIFACTS/"monitoring_report.json"
    if not path.exists():pytest.skip("Run Phase 6 first")
    report=json.loads(path.read_text(encoding="utf-8"))
    assert file_digest(PHASE5_ARTIFACTS/"prospective_report.json")==report["fingerprints"]["phase5_report_sha256"]
    assert file_digest(PHASE5_ARTIFACTS/"frozen_forecasts.csv")==report["fingerprints"]["frozen_forecasts_sha256"]
    assert report["monitored_features"]==list(MONITORED_FEATURES)
    assert report["model_id"]==app.get_phase5()["model_id"]
    assert report["reference"]["period"]["rows"]==1826
    assert report["comparisons"]["historical_test"]["current"]["period"]["rows"]==3504
    assert sum(x["matches"] for x in report["timeline"] if x["period"]=="historical_test")==3504
    assert bool(report["comparisons"].get("fresh_seasons"))==bool(app.get_phase5()["fresh_rows"])
    assert app.health()["phase6_ready"] and app.get_phase6()==report
    result=app.predict(app.PredictionRequest(home_team="Arsenal",away_team="Chelsea",model_type=report["model_id"]))
    p=sorted(result["probabilities"].values(),reverse=True)
    assert result["diagnostics"]["probability_margin"]==pytest.approx(p[0]-p[1])
    assert 0<=result["diagnostics"]["normalized_entropy"]<=1
    assert sum(v["probability"] for v in result["score_distribution"]["scorelines"])+result["score_distribution"]["remaining_probability"]==pytest.approx(1)
