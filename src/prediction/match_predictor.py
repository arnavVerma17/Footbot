import json
import math
from datetime import timedelta
from functools import lru_cache
import joblib
import pandas as pd
from src.settings import MASTER, ARTIFACTS, BACKTEST_ARTIFACTS, PHASE3_MASTER, PHASE3_ARTIFACTS, PHASE4_ARTIFACTS
from src.features.prematch import FeatureState, FEATURE_NAMES, replay
from src.features.strength import StrengthState, STRENGTH_NAMES
from src.features.poisson import calculate_poisson_probabilities

@lru_cache(maxsize=4)
def get_history(path,version,strength=False):
    data=pd.read_csv(path,parse_dates=["date"])
    _, state=replay(data,build_features=False,state_class=StrengthState if strength else FeatureState)
    return data,state

def history(strength=False):
    path = PHASE3_MASTER if PHASE3_MASTER.exists() else MASTER
    return get_history(path,path.stat().st_mtime_ns,strength)

@lru_cache(maxsize=6)
def load_model(path,version):
    return joblib.load(path)

class MatchPredictor:
    def __init__(self,model_type="xgboost"):
        if model_type not in {"xgboost","random_forest","logistic_regression","calibrated_ensemble","strength_ensemble","phase4_global","league_ensemble"}:
            raise ValueError("Unknown model")
        self.phase4 = model_type in {"phase4_global", "league_ensemble"}
        self.strength = model_type == "strength_ensemble" or self.phase4
        self.feature_names = STRENGTH_NAMES if self.strength else FEATURE_NAMES
        if self.phase4:
            folder, manifest_name = PHASE4_ARTIFACTS, "benchmark_report.json"
        elif self.strength:
            folder, manifest_name = PHASE3_ARTIFACTS, "strength_report.json"
        elif model_type == "calibrated_ensemble":
            folder, manifest_name = BACKTEST_ARTIFACTS, "backtest_report.json"
        else:
            folder, manifest_name = ARTIFACTS, "manifest.json"
        manifest=json.loads((folder/manifest_name).read_text())
        if manifest["feature_names"]!=list(self.feature_names):
            raise RuntimeError("Feature schema mismatch; retrain models")
        path=folder/('league_ensemble_model.joblib' if self.phase4 else f"{model_type}_model.joblib")
        self.model=load_model(path,path.stat().st_mtime_ns)
        self.data_df,self.state=history(strength=self.strength)
        self.model_type=model_type

    def build_fixture_features(self,home_team,away_team,league="Premier_League",fixture_date=None):
        if home_team==away_team:
            raise ValueError("Choose two different teams")
        for team in (home_team,away_team):
            if (league,team) not in self.state.ratings:
                raise ValueError(f"Unknown team in {league}: {team}")
        # Simulate immediately after latest available dataset date; no live-data claim.
        date=pd.Timestamp(fixture_date).date() if fixture_date is not None else self.state.last_date.date()+timedelta(days=1)
        if date <= self.state.last_date.date():
            raise ValueError("Fixture date must follow the latest completed history date")
        row=self.state.snapshot(league,home_team,away_team,date)
        goals = (row["strength_home_goals"],row["strength_away_goals"]) if self.strength else (row["expected_home_xg"],row["expected_away_xg"])
        return pd.DataFrame([row],columns=self.feature_names),*goals

    def predict_match(self,home_team,away_team,league="Premier_League",fixture_date=None):
        features,h,a=self.build_fixture_features(home_team,away_team,league,fixture_date)
        if self.phase4:
            forecast = self.model.global_probabilities(features) if self.model_type == "phase4_global" else self.model.predict_proba(features, [league])
        else:
            forecast = self.model.predict_proba(features)
        probs=dict(zip(self.model.classes_,forecast[0]))
        keys={0:"away_win",1:"draw",2:"home_win"}
        values={keys[k]:float(v) for k,v in probs.items()}
        winner=max(probs,key=probs.get)
        ordered=sorted(values.values(),reverse=True)
        margin=ordered[0]-ordered[1]
        entropy=-sum(v*math.log(v) for v in ordered if v>0)/math.log(3)
        poisson=calculate_poisson_probabilities(h,a,include_details=True)
        row=features.iloc[0]
        context={"home_elo":round(float(row.home_elo),1),"away_elo":round(float(row.away_elo),1),
                 "home_form_points":int(row.home_form_points),"away_form_points":int(row.away_form_points),
                 "home_form_matches":int(row.home_history_matches),"away_form_matches":int(row.away_history_matches)}
        return {"home_team":home_team,"away_team":away_team,"league":league,"model":self.model_type,
                "data_as_of":str(self.state.last_date.date()),"predicted_outcome":{0:"Away Win",1:"Draw",2:"Home Win"}[winner],
                "confidence":round(float(probs[winner])*100,1),
                "probabilities":values,"fair_odds":{k:round(1/max(v,1e-8),2) for k,v in values.items()},
                "expected_goals":{"home_xg":round(h,2),"away_xg":round(a,2)},
                "poisson_most_likely_score":poisson["most_likely_score"],
                "diagnostics":{"probability_margin":margin,"normalized_entropy":min(1.,max(0.,entropy)),
                    "separation":"Close" if margin<.10 else "Moderate" if margin<.25 else "Wide",
                    "context":context,"note":"Descriptive model inputs and probability spread; not causal feature attribution or a confidence interval."},
                "score_distribution":{"scorelines":poisson["scorelines"],"remaining_probability":poisson["remaining_probability"],
                    "both_teams_score":poisson["both_teams_score"],"three_plus_goals":poisson["three_plus_goals"],
                    "note":"Separate Dixon-Coles-adjusted Poisson estimate, normalized over scores from 0 to 8 goals per side."}}
