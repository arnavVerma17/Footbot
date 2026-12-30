"""Separate UCL-only chronological Elo/form probability model and benchmark."""
import hashlib
import json
import math
from collections import defaultdict, deque
from functools import lru_cache
from itertools import groupby
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, log_loss

from src.settings import UCL_ARTIFACTS
from src.ucl.data import load_snapshot

FEATURES = ("elo_difference","neutral_venue","elo_average","form_points_difference",
            "form_goal_difference","form_goals_for_difference","form_goals_against_difference",
            "log_experience_difference","form_sample_difference")
NAMES = ("away_win","draw","home_win")
VERSION = "ucl-v1"


class UCLState:
    def __init__(self):
        self.elo={}
        self.form=defaultdict(lambda:deque(maxlen=8))
        self.games=defaultdict(int)
        self.last_seen={}
        self.season=None

    def begin(self,season):
        if self.season!=season:
            if self.season is not None:
                self.elo={team:1500+.90*(value-1500) for team,value in self.elo.items()}
            self.season=season

    def context(self,team):
        games=list(self.form.get(team,()))
        n=len(games)
        # Three pseudo-matches toward average for low-history clubs.
        return {"elo":float(self.elo.get(team,1500)),"recent_matches":n,
                "recent_points":float(sum(3*(g>a)+(g==a) for g,a in games)),
                "points_per_game":(sum(3*(g>a)+(g==a) for g,a in games)+4.2)/(n+3),
                "gf":(sum(g for g,_ in games)+4.2)/(n+3),
                "ga":(sum(a for _,a in games)+4.2)/(n+3),
                "games":self.games.get(team,0),"last_seen":self.last_seen.get(team)}

    def features(self,home,away,neutral=False):
        h,a=self.context(home),self.context(away)
        return [h["elo"]-a["elo"],float(neutral),(h["elo"]+a["elo"])/2,
                h["points_per_game"]-a["points_per_game"],
                (h["gf"]-h["ga"])-(a["gf"]-a["ga"]),h["gf"]-a["gf"],h["ga"]-a["ga"],
                math.log1p(h["games"])-math.log1p(a["games"]),h["recent_matches"]-a["recent_matches"]]

    def update(self,m):
        h,a=m["home"],m["away"]
        eh,ea=self.elo.get(h,1500),self.elo.get(a,1500)
        advantage=0 if m["neutral"] else 65
        expected=1/(1+10**((ea-eh-advantage)/400))
        actual=(m["result"])/2
        delta=24*(actual-expected)
        self.elo.update({h:eh+delta,a:ea-delta})
        for team,gf,ga in ((h,m["home_goals"],m["away_goals"]),(a,m["away_goals"],m["home_goals"])):
            self.form[team].append((gf,ga))
            self.games[team]+=1
            self.last_seen[team]=m["date"]


def replay(matches):
    state=UCLState()
    features=[]
    for _,group in groupby(matches,key=lambda m:m["date"]):
        day=list(group)
        state.begin(day[0]["season"])
        # All fixtures on a calendar date are evaluated before any updates that day.
        features.extend(state.features(m["home"],m["away"],m["neutral"]) for m in day)
        for m in day:
            state.update(m)
    return np.asarray(features,dtype=float),state


def metrics(y,p):
    return {"matches":len(y),"accuracy":float(accuracy_score(y,p.argmax(axis=1))),
            "log_loss":float(log_loss(y,p,labels=[0,1,2])),
            "brier_score":float(np.mean(np.sum((p-np.eye(3)[y])**2,axis=1)))}


def predict_candidate(candidate,x):
    if candidate["id"]=="class_prior":
        return np.tile(candidate["prior"],(len(x),1))
    return candidate["estimator"].predict_proba(x[:,candidate["columns"]])


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def code_fingerprint():
    return hashlib.sha256(Path(__file__).read_bytes()+Path(__file__).with_name("data.py").read_bytes()).hexdigest()


def train():
    rows,manifest,source_sha,_=load_snapshot()
    x,state=replay(rows)
    y=np.asarray([m["result"] for m in rows],dtype=int)
    seasons=np.asarray([m["season"] for m in rows])
    train_mask=seasons<"2023-24"
    val_mask=seasons=="2023-24"
    test_mask=seasons>"2023-24"
    candidates=[{"id":"class_prior","label":"Training outcome frequencies",
                 "prior":(np.bincount(y[train_mask],minlength=3)/train_mask.sum()).tolist()}]
    for id,label,cols in (("ucl_elo","UCL Elo logistic",[0,1]),("ucl_elo_form","UCL Elo + form logistic",list(range(len(FEATURES))))):
        estimator=make_pipeline(StandardScaler(),LogisticRegression(C=.5,max_iter=1000))
        estimator.fit(x[train_mask][:,cols],y[train_mask])
        candidates.append({"id":id,"label":label,"columns":cols,"estimator":estimator})
    scores=[]
    for candidate in candidates:
        scores.append({"id":candidate["id"],"label":candidate["label"],
                       "validation":metrics(y[val_mask],predict_candidate(candidate,x[val_mask])),
                       "test":metrics(y[test_mask],predict_candidate(candidate,x[test_mask]))})
    recommended=min(scores,key=lambda c:c["validation"]["log_loss"])
    chosen=next(c for c in candidates if c["id"]==recommended["id"])
    UCL_ARTIFACTS.mkdir(parents=True,exist_ok=True)
    model_path=UCL_ARTIFACTS/"model.joblib"
    joblib.dump(chosen,model_path)
    report={"version":VERSION,"data_sha256":source_sha,"code_sha256":code_fingerprint(),
            "model_sha256":sha(model_path),"train_matches":int(train_mask.sum()),
            "training_seasons":[rows[0]["season"],"2022-23"],"validation_season":"2023-24",
            "test_seasons":sorted(set(seasons[test_mask])),"recommended_model":chosen["id"],
            "recommended_label":chosen["label"],"models":scores,
            "test_by_season":{s:metrics(y[seasons==s],predict_candidate(chosen,x[seasons==s])) for s in sorted(set(seasons[test_mask]))},
            "feature_names":list(FEATURES),"target":"90-minute match outcome (not qualification, extra time, or penalties)",
            "note":"Selected by 2023/24 validation log loss; later seasons are chronological retrospective holdouts. Ratings and form update only after completed matches."}
    (UCL_ARTIFACTS/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf8")
    return report


@lru_cache(maxsize=3)
def _resources(source_sha,report_version,model_version,code_sha):
    rows,manifest,actual_sha,codes=load_snapshot()
    report=json.loads((UCL_ARTIFACTS/"report.json").read_text(encoding="utf8"))
    model_path=UCL_ARTIFACTS/"model.joblib"
    if report["data_sha256"]!=source_sha or report["code_sha256"]!=code_sha or report["model_sha256"]!=sha(model_path):
        raise ValueError("UCL benchmark is stale; rebuild the dedicated UCL model")
    model=joblib.load(model_path)
    if model["id"]!=report["recommended_model"] or report["feature_names"]!=list(FEATURES):
        raise ValueError("UCL model and report do not match")
    _,state=replay(rows)
    return rows,manifest,codes,model,report,state


def resources():
    _,_,source_sha,_=load_snapshot()
    report_path=UCL_ARTIFACTS/"report.json"
    model_path=UCL_ARTIFACTS/"model.joblib"
    return _resources(source_sha,report_path.stat().st_mtime_ns,model_path.stat().st_mtime_ns,code_fingerprint())


def forecast(home,away,neutral=False):
    rows,_,codes,model,report,state=resources()
    if home==away or home not in codes or away not in codes:
        raise ValueError("Choose two distinct clubs with UCL history")
    x=np.asarray([state.features(home,away,neutral)])
    prob=predict_candidate(model,x)[0]
    return {"home":home,"away":away,"neutral":neutral,"model":report["recommended_label"],
            "probabilities":dict(zip(NAMES,map(float,prob))),"decision":NAMES[int(prob.argmax())],
            "home_context":state.context(home),"away_context":state.context(away),
            "data_as_of":rows[-1]["date"],"mode":"historical_simulation",
            "note":"UCL-only ratings and form through the last imported 2025/26 result; not a live forecast or qualification prediction."}


if __name__=="__main__":
    print(json.dumps(train(),indent=2,ensure_ascii=False))
