"""Monitor frozen football forecasts against a fixed validation reference; never fit models."""
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from src.data.clean_data import KEY
from src.evaluation.backtest import detailed_metrics, file_digest, period
from src.evaluation.phase3 import FEATURE_MANIFEST, source_master
from src.evaluation.phase5 import PROB_COLS, TARGET, frozen_resources
from src.features.prematch import replay
from src.features.strength import STRENGTH_NAMES, StrengthState
from src.settings import PHASE3_FEATURES, PHASE4_ARTIFACTS, PHASE5_ARTIFACTS, PHASE6_ARTIFACTS

MIN_ROWS = 200
THRESHOLDS = {"psi_watch": .10, "psi_high": .25, "log_loss_increase": .05,
              "brier_increase": .03, "accuracy_drop": .05, "ece_increase": .05,
              "outcome_shift": .05, "missing_rate_increase": .05}
MONITORED_FEATURES = ("elo_difference", "form_points_difference", "goal_difference_strength",
    "home_rest_days", "away_rest_days", "home_avg_shots_on_target", "away_avg_shots_on_target",
    "strength_goal_diff", "strength_goal_total", "strength_home_goals", "strength_away_goals", "league_draw_rate")
OUTCOME_NAMES = ("away", "draw", "home")
PROB_EDGES = np.r_[-np.inf, np.arange(.1,1,.1), np.inf]


def _counts(values, edges, constant=None):
    values = np.asarray(values, dtype=float)
    present = values[np.isfinite(values)]
    if constant is None:
        counts = np.histogram(present, bins=edges)[0]
    else:
        close = np.isclose(present, constant, rtol=1e-9, atol=1e-9)
        counts = np.array([(present[~close] < constant).sum(), close.sum(), (present[~close] > constant).sum()])
    return np.r_[counts, len(values)-len(present)]


def stability(reference, current, edges=None):
    """Smoothed population stability index; missingness has its own bucket.

    Feature bins are fitted on reference quantiles only. Forecast probabilities
    use fixed deciles; constant references retain below/equal/above buckets.
    """
    ref, cur = np.asarray(reference,float), np.asarray(current,float)
    valid = ref[np.isfinite(ref)]
    constant = None
    if edges is None:
        if not len(valid):
            edges = np.array([-np.inf,np.inf])
        elif np.allclose(valid, valid[0], rtol=1e-9, atol=1e-9):
            constant = valid[0]
        else:
            edges = np.r_[-np.inf,np.unique(np.quantile(valid,np.arange(.1,1,.1))),np.inf]
    r, c = _counts(ref,edges,constant), _counts(cur,edges,constant)
    # Half-count smoothing ensures feature bins unseen in one period remain finite.
    pr, pc = (r+.5)/(r.sum()+.5*len(r)), (c+.5)/(c.sum()+.5*len(c))
    return {"psi": float(np.sum((pc-pr)*np.log(pc/pr))),
            "reference_missing_rate": float((~np.isfinite(ref)).mean()),
            "current_missing_rate": float((~np.isfinite(cur)).mean()),
            "reference_mean": float(valid.mean()) if len(valid) else None,
            "current_mean": float(cur[np.isfinite(cur)].mean()) if np.isfinite(cur).any() else None}


def summary(frame):
    y, p = frame.result.map(TARGET).to_numpy(int), frame[PROB_COLS].to_numpy(float)
    metrics = detailed_metrics(y,p)
    observed = np.bincount(y,minlength=3)/len(y)
    return {"period":period(frame), **{key:metrics[key] for key in ("accuracy","log_loss","brier_score","ece")},
            "mean_probabilities":dict(zip(OUTCOME_NAMES,p.mean(axis=0).tolist())),
            "observed_rates":dict(zip(OUTCOME_NAMES,observed.tolist())),
            "reliability":metrics["reliability"]}


def compare(reference, current, feature_columns=()):
    r, c = summary(reference), summary(current)
    delta = {k:c[k]-r[k] for k in ("accuracy","log_loss","brier_score","ece")}
    rate_shift = .5*sum(abs(c["observed_rates"][name]-r["observed_rates"][name]) for name in OUTCOME_NAMES)
    output_drift = {name:stability(reference[col],current[col],PROB_EDGES) for name,col in zip(OUTCOME_NAMES,PROB_COLS)}
    inputs = {name:stability(reference[name],current[name]) for name in feature_columns}
    alerts = []
    eligible = len(reference)>=MIN_ROWS and len(current)>=MIN_ROWS
    if eligible:
        for key, value, threshold, unit in (("Log loss increased",delta["log_loss"],"log_loss_increase","absolute"),
            ("Brier score increased",delta["brier_score"],"brier_increase","absolute"),
            ("Accuracy decreased",-delta["accuracy"],"accuracy_drop","rate"),
            ("Calibration error increased",delta["ece"],"ece_increase","rate"),
            ("Observed outcome shift",rate_shift,"outcome_shift","rate")):
            if value>=THRESHOLDS[threshold]:alerts.append({"signal":key,"level":"watch","value":value,"threshold":THRESHOLDS[threshold],"unit":unit})
        for kind, drift in (("Forecast",output_drift),("Input",inputs)):
            for name, item in drift.items():
                psi=item["psi"]
                if psi>=THRESHOLDS["psi_watch"]:
                    high=psi>=THRESHOLDS["psi_high"]
                    alerts.append({"signal":f"{kind} distribution: {name}","level":"high" if high else "watch",
                        "value":psi,"threshold":THRESHOLDS["psi_high" if high else "psi_watch"],"unit":"PSI"})
                increase=item["current_missing_rate"]-item["reference_missing_rate"]
                if increase>=THRESHOLDS["missing_rate_increase"]:
                    alerts.append({"signal":f"Missingness increased: {name}","level":"watch","value":increase,"threshold":THRESHOLDS["missing_rate_increase"],"unit":"rate"})
    alerts.sort(key=lambda item:(item["level"]!="high",-item["value"]/item["threshold"]))
    return {"reference":r,"current":c,"delta":delta,"outcome_total_variation":rate_shift,"output_drift":output_drift,
            "input_drift":inputs,"alerts":alerts,"status":"insufficient sample" if not eligible else "review" if alerts else "within thresholds"}


def validated_forecasts(frame, model):
    selected=frame[frame.model==model].copy()
    if selected.empty or selected.duplicated(KEY).any() or not selected.result.isin(TARGET).all():
        raise ValueError("Invalid, missing or duplicate frozen forecasts")
    p=selected[PROB_COLS].to_numpy(float)
    if not np.isfinite(p).all() or (p<0).any() or (p>1).any() or not np.allclose(p.sum(axis=1),1,atol=1e-8):
        raise ValueError("Invalid frozen probability distributions")
    return selected


def load_monitor_features(source, source_hash):
    """Reuse only an authenticated feature cache; otherwise replay from completed history."""
    if PHASE3_FEATURES.exists() and FEATURE_MANIFEST.exists():
        manifest=json.loads(FEATURE_MANIFEST.read_text(encoding="utf-8"))
        if manifest=={"source_sha256":source_hash,"feature_names":list(STRENGTH_NAMES),"feature_sha256":file_digest(PHASE3_FEATURES)}:
            return pd.read_csv(PHASE3_FEATURES,parse_dates=["date"],usecols=[*KEY,"result",*MONITORED_FEATURES]), "verified feature cache"
    features,_=replay(pd.read_csv(source,parse_dates=["date"]),state_class=StrengthState)
    return features[[*KEY,"result",*MONITORED_FEATURES]], "chronological replay"


def build_report(frame, model, model_id, feature_columns=MONITORED_FEATURES):
    reference=frame[frame.period=="validation"]
    if len(reference)<MIN_ROWS:raise ValueError("Validation reference is too small")
    comparisons={}; league_reports={}; seasons={}; timeline=[]
    for key in ("historical_test","fresh_seasons"):
        current=frame[frame.period==key]
        if current.empty:continue
        comparisons[key]=compare(reference,current,feature_columns)
        league_reports[key]={lg:compare(reference[reference.league==lg],part,feature_columns)
                            for lg,part in current.groupby("league") if (reference.league==lg).any()}
        season_year=current.date.dt.year-(current.date.dt.month<7).astype(int)
        seasons[key]={f"{year}/{str(year+1)[-2:]}":compare(reference,part,feature_columns) for year,part in current.groupby(season_year)}
        for month,part in current.groupby(current.date.dt.to_period("M")):
            block=compare(reference,part)
            timeline.append({"month":str(month),"period":key,"matches":len(part),"accuracy":block["current"]["accuracy"],
                             "log_loss":block["current"]["log_loss"],"ece":block["current"]["ece"],"status":block["status"]})
    return {"schema_version":1,"generated_at":datetime.now(timezone.utc).isoformat(),"model":model,"model_id":model_id,
            "reference":summary(reference),"comparisons":comparisons,"by_league":league_reports,"by_season":seasons,"timeline":timeline,
            "monitored_features":list(feature_columns),"thresholds":THRESHOLDS,"minimum_rows":MIN_ROWS,
            "fresh_status":"evaluated frozen forecasts" if "fresh_seasons" in comparisons else "awaiting newer seasons",
            "protocol":"Validation is a fixed retrospective reference. Compare each historical or fresh window without refitting. PSI and metric thresholds are heuristic triage signals, not statistical significance or automatic retraining triggers. Monthly windows below 200 matches are descriptive only."}


def main():
    p5_path=PHASE5_ARTIFACTS/"prospective_report.json"
    p4_path=PHASE4_ARTIFACTS/"benchmark_report.json"
    forecasts_path=PHASE5_ARTIFACTS/"frozen_forecasts.csv"
    p5=json.loads(p5_path.read_text(encoding="utf-8")); p4=json.loads(p4_path.read_text(encoding="utf-8"))
    frozen_paths=frozen_resources(p4)
    source=source_master(); hashes={"phase5_report_sha256":file_digest(p5_path),"phase4_report_sha256":file_digest(p4_path),
                                    "frozen_forecasts_sha256":file_digest(forecasts_path),"source_sha256":file_digest(source)}
    if any(p5["fingerprints"][key]!=hashes[key] for key in ("phase4_report_sha256","frozen_forecasts_sha256")) or p5["fingerprints"]["evaluation_source_sha256"]!=hashes["source_sha256"]:
        raise ValueError("Phase 5 is stale or mismatched; regenerate frozen evaluation first")
    hashes.update({key:p4["fingerprints"][key] for key in frozen_paths})
    forecasts=validated_forecasts(pd.read_csv(forecasts_path,parse_dates=["date"]),p5["model"])
    features,mode=load_monitor_features(source,hashes["source_sha256"])
    joined=forecasts.merge(features,on=[*KEY,"result"],how="left",validate="one_to_one",indicator=True)
    if not joined._merge.eq("both").all():raise ValueError("Forecasts do not align with completed pre-match feature rows")
    report=build_report(joined,p5["model"],p5["model_id"])
    report.update(fingerprints=hashes,feature_source=mode)
    PHASE6_ARTIFACTS.mkdir(parents=True,exist_ok=True)
    path=PHASE6_ARTIFACTS/"monitoring_report.json"; temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(report,indent=2,allow_nan=False),encoding="utf-8");temp.replace(path)
    for key,block in report["comparisons"].items():
        print(f"{key}: {block['current']['period']['rows']:,} matches, log loss {block['current']['log_loss']:.5f}, {len(block['alerts'])} monitoring signals, {block['status']}",flush=True)
    print(f"Fresh-season status: {report['fresh_status']}; {len(report['timeline'])} monthly windows; inputs: {mode}",flush=True)
    return report


if __name__ == "__main__":
    main()
