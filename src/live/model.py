"""Frozen score-only domestic model for provider data without shot statistics."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.settings import MASTER, ROOT
from src.ucl.model import replay, predict_candidate, metrics

ARTIFACTS = ROOT / "models/live"
MODEL = ARTIFACTS / "score_model.joblib"
REPORT = ARTIFACTS / "report.json"
VERSION = "live-score-v1"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def archive_rows():
    data = pd.read_csv(MASTER, dtype={"season": str})
    result = {}
    for league, group in data.groupby("league"):
        rows = []
        for m in group.sort_values(["date","home_team","away_team"]).itertuples():
            year = int(m.date[:4]) - (int(m.date[5:7]) < 7)
            rows.append({"date": m.date[:10], "season": f"{year}-{str(year+1)[-2:]}",
                         "home":m.home_team,"away":m.away_team,"neutral":False,
                         "home_goals":int(m.home_goals),"away_goals":int(m.away_goals),
                         "result":{"A":0,"D":1,"H":2}[m.result]})
        result[league]=rows
    return result


def code_hash():
    return hashlib.sha256((sha(__file__)+sha(ROOT/"src/ucl/model.py")).encode()).hexdigest()


def train():
    parts, labels, years = [], [], []
    for rows in archive_rows().values():
        features,_ = replay(rows)
        parts.append(features)
        labels.extend(m["result"] for m in rows)
        years.extend(int(m["season"][:4]) for m in rows)
    x, y, years = np.vstack(parts), np.array(labels), np.array(years)
    train_mask, val_mask, test_mask = years<=2021, years==2022, years>=2023
    candidates = [{"id":"class_prior","label":"Training outcome frequencies",
                   "prior":np.bincount(y[train_mask],minlength=3)/train_mask.sum()}]
    for name, label, columns in [
        ("elo","Live Elo logistic",[0,2]),
        ("elo_form","Live Elo + form logistic",[0,2,3,4,5,6,7,8])
    ]:
        estimator = make_pipeline(StandardScaler(),LogisticRegression(max_iter=1000,C=1.0))
        estimator.fit(x[train_mask][:,columns],y[train_mask])
        candidates.append({"id":name,"label":label,"columns":columns,"estimator":estimator})
    scores=[]
    for c in candidates:
        scores.append({"id":c["id"],"label":c["label"],
                       "validation":metrics(y[val_mask],predict_candidate(c,x[val_mask])),
                       "test":metrics(y[test_mask],predict_candidate(c,x[test_mask]))})
    chosen=min(scores,key=lambda c:c["validation"]["log_loss"])
    ARTIFACTS.mkdir(parents=True,exist_ok=True)
    joblib.dump(next(c for c in candidates if c["id"]==chosen["id"]),MODEL)
    report={"version":VERSION,"source_sha256":sha(MASTER),"code_sha256":code_hash(),
            "model_sha256":sha(MODEL),"recommended_model":chosen["id"],
            "recommended_label":chosen["label"],"training_matches":int(train_mask.sum()),
            "validation_matches":int(val_mask.sum()),"test_matches":int(test_mask.sum()),
            "training_seasons":"2015/16-2021/22","validation_season":"2022/23",
            "test_seasons":"2023/24-2024/25","models":scores}
    REPORT.write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report


@lru_cache(maxsize=2)
def _resources(source, code, model_sha, report_sha):
    r=json.loads(REPORT.read_text(encoding="utf-8"))
    if (r["source_sha256"],r["code_sha256"],r["model_sha256"])!=(source,code,model_sha):
        raise ValueError("Live domestic model is stale; rebuild with python -m src.live.model")
    model=joblib.load(MODEL)
    if model["id"]!=r["recommended_model"]:
        raise ValueError("Live model and benchmark do not match")
    return archive_rows(),model,r


def resources():
    return _resources(sha(MASTER),code_hash(),sha(MODEL),sha(REPORT))


if __name__=="__main__":
    print(json.dumps(train(),indent=2))
