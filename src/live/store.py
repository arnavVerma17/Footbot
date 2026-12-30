"""Validated provider-season snapshots and a separate write-once live forecast ledger."""
import json
import math
import sqlite3
from contextlib import contextmanager

from src.settings import ROOT
from src.fixtures.store import canonical_json, digest, iso, timestamp, utcnow, PROB_KEYS

DB_PATH=ROOT/"data/live/live.sqlite3"
SCHEMA="""
CREATE TABLE IF NOT EXISTS season_snapshots (
  id INTEGER PRIMARY KEY, competition TEXT NOT NULL, season INTEGER NOT NULL,
  observed_at TEXT NOT NULL, payload TEXT NOT NULL, sha256 TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS latest_seasons ON season_snapshots(competition,season,id);
CREATE TABLE IF NOT EXISTS live_predictions (
  competition TEXT NOT NULL, fixture_id TEXT NOT NULL, created_at TEXT NOT NULL,
  payload TEXT NOT NULL, sha256 TEXT NOT NULL, PRIMARY KEY(competition,fixture_id)
);
CREATE TRIGGER IF NOT EXISTS live_snapshot_no_update BEFORE UPDATE ON season_snapshots
BEGIN SELECT RAISE(ABORT,'Season snapshots are immutable'); END;
CREATE TRIGGER IF NOT EXISTS live_snapshot_no_delete BEFORE DELETE ON season_snapshots
BEGIN SELECT RAISE(ABORT,'Season snapshots are immutable'); END;
CREATE TRIGGER IF NOT EXISTS live_prediction_no_update BEFORE UPDATE ON live_predictions
BEGIN SELECT RAISE(ABORT,'Live predictions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS live_prediction_no_delete BEFORE DELETE ON live_predictions
BEGIN SELECT RAISE(ABORT,'Live predictions are immutable'); END;
"""


def _checked(row):
    payload=json.loads(row["payload"])
    if digest(payload)!=row["sha256"]:
        raise RuntimeError("Live data integrity check failed")
    return payload


class LiveStore:
    def __init__(self,path=DB_PATH):
        from pathlib import Path
        self.path=Path(path)

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(self.path,timeout=20)
        db.row_factory=sqlite3.Row
        try:
            db.executescript(SCHEMA)
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _latest(db,competition):
        return db.execute("""SELECT s.* FROM season_snapshots s JOIN
             (SELECT season,MAX(id) AS latest FROM season_snapshots WHERE competition=? GROUP BY season) v
             ON s.id=v.latest ORDER BY s.season""",(competition,)).fetchall()

    def snapshots(self,competition):
        with self.connection() as db:
            return [{**_checked(r),"snapshot_id":r["id"],"sha256":r["sha256"],
                     "observed_at":r["observed_at"]} for r in self._latest(db,competition)]

    def import_snapshots(self,competition,snapshots,now=None):
        when=iso(now or utcnow())
        if not snapshots or len({x["season"] for x in snapshots})!=len(snapshots):
            raise ValueError("Expected distinct season snapshots")
        if any(x["competition"]!=competition for x in snapshots):
            raise ValueError("Competition mismatch")
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            existing={r["season"]:r for r in self._latest(db,competition)}
            for s in snapshots:
                old=existing.get(s["season"])
                if old and when<old["observed_at"]:
                    raise ValueError("Older sync cannot replace newer season coverage")
                # Do not silently lose a previously observed fixture or regress a final result.
                if old:
                    old_rows={m["id"]:m for m in _checked(old)["fixtures"]}
                    new_rows={m["id"]:m for m in s["fixtures"]}
                    if not old_rows.keys()<=new_rows.keys():
                        raise ValueError("Provider response omitted previously observed fixtures; cached snapshot retained")
                    for fid,m in old_rows.items():
                        current=new_rows[fid]
                        if m["status"]=="FINISHED" and current["status"]!="FINISHED":
                            raise ValueError("Provider response regressed a finished fixture; cached snapshot retained")
                        for key in ("home_id","away_id"):
                            if m[key] is not None and current[key]!=m[key]:
                                raise ValueError("Provider fixture identity changed; cached snapshot retained")
                db.execute("INSERT INTO season_snapshots(competition,season,observed_at,payload,sha256) VALUES(?,?,?,?,?)",
                           (competition,s["season"],when,canonical_json(s),digest(s)))
        return {"competition":competition,"seasons":[s["season"] for s in snapshots],
                "fixtures":sum(len(s["fixtures"]) for s in snapshots),"observed_at":when}

    def review_identities(self,competition,resolve,*,rule_sha256,apply=False,now=None):
        """Only fill previously missing canonical names in immutable revisions.

        The transaction checks identity consistency across every latest season.
        Provider fields, source observation times and old rows never change.
        No provider access, final-score inference or forecast writes occur.
        """
        reviewed_at=iso(now or utcnow())
        revisions=[]; identities=set(); by_id={}; by_name={}
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE" if apply else "BEGIN")
            for row in self._latest(db,competition):
                payload=_checked(row)
                count=0
                for f in payload["fixtures"]:
                    for side in ("home","away"):
                        ident=f[side+"_id"]; key=side+"_canonical"
                        candidate=resolve(payload["season"],ident,f[side])
                        if candidate is not None:
                            if f[key] is not None and f[key]!=candidate:
                                raise ValueError("Reviewed identity conflicts with existing canonical mapping")
                            if f[key] is None:
                                f[key]=candidate; count+=1
                                identities.add((ident,candidate))
                        canonical=f[key]
                        if ident is not None and canonical:
                            if (ident in by_id and by_id[ident]!=canonical) or (canonical in by_name and by_name[canonical]!=ident):
                                raise ValueError("Reviewed identity conflicts across provider fixtures")
                            by_id[ident]=canonical; by_name[canonical]=ident
                    if f["home_canonical"] and f["home_canonical"]==f["away_canonical"]:
                        raise ValueError("Reviewed identity would duplicate opponents")
                if count:
                    payload["identity_revision"]={"parent_sha256":row["sha256"],"reviewed_at":reviewed_at,
                        "rule_sha256":rule_sha256,"canonical_fields_filled":count}
                    revisions.append((row,payload,count))
            if apply:
                for row,payload,_ in revisions:
                    db.execute("INSERT INTO season_snapshots(competition,season,observed_at,payload,sha256) VALUES(?,?,?,?,?)",
                        (competition,row["season"],row["observed_at"],canonical_json(payload),digest(payload)))
        return {"competition":competition,"applied":bool(apply),"seasons_revised":[row["season"] for row,_,_ in revisions],
                "canonical_fields_filled":sum(count for _,_,count in revisions),"distinct_identities":len(identities),
                "provider_request_performed":False,"observation_times_preserved":True,
                "note":"Canonical-name additions only; run doctor for current admission status. No forecasts recorded."}

    def record(self,competition,fixture,forecast,snapshot_ids,*,now=None):
        supplied=now
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            current=self._latest(db,competition)
            if [r["id"] for r in current]!=snapshot_ids:
                raise ValueError("Season snapshots changed during prediction; refresh and retry")
            actual=next((m for r in current for m in _checked(r)["fixtures"] if m["id"]==fixture["id"]),None)
            if actual!=fixture or fixture["status"]!="TIMED":
                raise ValueError("Forecast fixture does not match the confirmed provider snapshot")
            now=timestamp(supplied or utcnow())
            from datetime import timedelta
            kickoff=timestamp(fixture["kickoff_utc"])
            if not now<kickoff<=now+timedelta(days=7):
                raise ValueError("Forecast cannot be committed outside the pre-kickoff window")
            if forecast.get("capture_policy")=="scheduled":
                horizon=forecast.get("capture_horizon_hours")
                if type(horizon) is not int or not 1<=horizon<=48 or not timedelta(minutes=15)<=kickoff-now<=timedelta(hours=horizon):
                    raise ValueError("Scheduled forecast outside the configured capture window")
            probs=forecast["probabilities"]
            if any(not math.isfinite(probs[k]) or not 0<=probs[k]<=1 for k in PROB_KEYS) or abs(sum(probs.values())-1)>1e-6:
                raise ValueError("Invalid probability vector")
            if any(not 0<= (now-timestamp(r["observed_at"])).total_seconds()<=48*3600 for r in current):
                # Prior seasons need not stay fresh for ratings, but are refreshed atomically with current season.
                raise ValueError("Provider snapshots are stale; synchronize before forecasting")
            if db.execute("SELECT 1 FROM live_predictions WHERE competition=? AND fixture_id=?",(competition,fixture["id"])).fetchone():
                raise ValueError("A live forecast already exists for this fixture")
            entry={"competition":competition,"fixture":fixture,"forecast":forecast,
                   "created_at":iso(now),"snapshot_hashes":[r["sha256"] for r in current],
                   "decision":max(PROB_KEYS,key=lambda k:probs[k])}
            checksum=digest(entry)
            db.execute("INSERT INTO live_predictions VALUES(?,?,?,?,?)",
                       (competition,fixture["id"],iso(now),canonical_json(entry),checksum))
        return {**entry,"record_sha256":checksum}

    def ledger(self,competition,snapshots=None):
        from datetime import timedelta
        snapshots=self.snapshots(competition) if snapshots is None else snapshots
        fixtures={m["id"]:m for s in snapshots for m in s["fixtures"]}
        with self.connection() as db:
            rows=db.execute("SELECT * FROM live_predictions WHERE competition=? ORDER BY created_at DESC",(competition,)).fetchall()
        entries=[]
        for r in rows:
            e=_checked(r); f=fixtures.get(e["fixture"]["id"])
            e.update(record_sha256=r["sha256"],current_fixture=f,settlement="pending",actual=None,correct=None)
            if (not f or f["status"] in ("CANCELLED","AWARDED") or
                timestamp(f["kickoff_utc"])<=timestamp(e["created_at"]) or
                abs(timestamp(f["kickoff_utc"])-timestamp(e["fixture"]["kickoff_utc"]))>timedelta(hours=24) or
                any(f[k]!=e["fixture"][k] for k in ("home_id","away_id","home_canonical","away_canonical"))):
                e["settlement"]="excluded"
            elif f["status"]=="FINISHED":
                if f["home_goals"] is None or f["away_goals"] is None:
                    e["settlement"]="excluded"
                else:
                    actual="home_win" if f["home_goals"]>f["away_goals"] else "away_win" if f["home_goals"]<f["away_goals"] else "draw"
                    e.update(settlement="settled",actual=actual,correct=actual==e["decision"])
            entries.append(e)
        settled=[e for e in entries if e["settlement"]=="settled"]
        n=len(settled)
        return {"entries":entries,"summary":{"recorded":len(entries),"settled":n,
                "pending":sum(e["settlement"]=="pending" for e in entries),
                "excluded":sum(e["settlement"]=="excluded" for e in entries),
                "accuracy":sum(e["correct"] for e in settled)/n if n else None,
                "log_loss":-sum(math.log(max(e["forecast"]["probabilities"][e["actual"]],1e-15)) for e in settled)/n if n else None,
                "brier_score":sum(sum((e["forecast"]["probabilities"][k]-(k==e["actual"]))**2 for k in PROB_KEYS) for e in settled)/n if n else None}}
