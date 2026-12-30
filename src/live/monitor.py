"""Prospective evaluation only: score settled, immutable forecast records by version."""
from collections import defaultdict
from datetime import timedelta
import math

from src.fixtures.store import PROB_KEYS, digest, timestamp


def _metrics(entries):
    settled=[e for e in entries if e["settlement"]=="settled"]
    n=len(settled)
    lead=[(timestamp(e["fixture"]["kickoff_utc"])-timestamp(e["created_at"])).total_seconds()/3600
          for e in entries]
    result={"recorded":len(entries),"settled":n,
            "pending":sum(e["settlement"]=="pending" for e in entries),
            "excluded":sum(e["settlement"]=="excluded" for e in entries),
            "average_lead_hours":sum(lead)/len(lead) if lead else None,
            "accuracy":None,"log_loss":None,"brier_score":None,"ece":None,
            "always_home_accuracy":None,"uniform_log_loss":None,"uniform_brier_score":None,
            "sample_status":"No settled forecasts" if not n else "Limited sample" if n<100 else "Descriptive evaluation",
            "classes":[],"calibration":[]}
    if not n:
        return result
    result.update(accuracy=sum(e["correct"] for e in settled)/n,
                  log_loss=-sum(math.log(max(e["forecast"]["probabilities"][e["actual"]],1e-15)) for e in settled)/n,
                  brier_score=sum(sum((e["forecast"]["probabilities"][k]-(k==e["actual"]))**2 for k in PROB_KEYS) for e in settled)/n,
                  always_home_accuracy=sum(e["actual"]=="home_win" for e in settled)/n,
                  uniform_log_loss=math.log(3),uniform_brier_score=2/3)
    for key in PROB_KEYS:
        actual=sum(e["actual"]==key for e in settled)
        correct=sum(e["actual"]==key and e["decision"]==key for e in settled)
        result["classes"].append({"outcome":key,"actual":actual,
                                 "predicted":sum(e["decision"]==key for e in settled),
                                 "recall":correct/actual if actual else None})
    buckets=defaultdict(list)
    for e in settled:
        confidence=max(e["forecast"]["probabilities"].values())
        buckets[min(int(confidence*5),4)].append((confidence,e["correct"]))
    ece=0.0
    for i in range(5):
        b=buckets[i]; count=len(b)
        mean=sum(p for p,_ in b)/count if count else None
        accuracy=sum(c for _,c in b)/count if count else None
        if count:
            ece+=count/n*abs(mean-accuracy)
        result["calibration"].append({"lower":i/5,"upper":(i+1)/5,"count":count,
                                      "mean_confidence":mean,"accuracy":accuracy})
    result["ece"]=ece
    return result


def evaluate(competition,ledger,now):
    """Never pool versions or manual/scheduled policies into a model score."""
    groups=defaultdict(list)
    for e in ledger["entries"]:
        f=e["forecast"]
        identity={"competition":competition,"model":f["model"],"fingerprints":f.get("fingerprints",{}),
                  "capture_policy":f.get("capture_policy","manual"),"capture_horizon_hours":f.get("capture_horizon_hours")}
        groups[digest(identity)].append((identity,e))
    reports=[]
    for group_id,items in groups.items():
        ident=items[0][0]; entries=[e for _,e in items]
        dates=[e["created_at"] for e in entries]
        recent=[e for e in entries if now-timedelta(days=30)<=timestamp(e["fixture"]["kickoff_utc"])<=now]
        reports.append({**ident,"group_id":group_id,"first_recorded":min(dates),"last_recorded":max(dates),
                        "metrics":_metrics(entries),"last_30_days":_metrics(recent)})
    return sorted(reports,key=lambda g:g["last_recorded"],reverse=True)
