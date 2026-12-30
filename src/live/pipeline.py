"""Opt-in backend scheduling, persistent run tracking, and feed health."""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
import json
import logging
import os
import sqlite3
from threading import Event, Thread

from src.fixtures.store import iso, timestamp, utcnow
from src.live import service, monitor
from src.live.store import LiveStore

LOG=logging.getLogger(__name__)
LEASE=timedelta(minutes=15)
PROVIDER_GAP=timedelta(seconds=60)
POLL_SECONDS=15
MAX_AUTO_FORECASTS=20
SCHEMA="""
CREATE TABLE IF NOT EXISTS pipeline_runs (
  id INTEGER PRIMARY KEY, competition TEXT NOT NULL, trigger TEXT NOT NULL,
  started_at TEXT NOT NULL, lease_until TEXT NOT NULL, finished_at TEXT,
  status TEXT NOT NULL, next_due_at TEXT, provider_block_until TEXT,
  details TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS pipeline_competition_runs ON pipeline_runs(competition,id DESC);
CREATE INDEX IF NOT EXISTS pipeline_active_runs ON pipeline_runs(status,lease_until);
"""


@dataclass(frozen=True)
class Settings:
    enabled: bool=False
    interval_minutes: int=60
    competitions: tuple=tuple(service.CODES)
    auto_forecast: bool=False
    forecast_hours: int=24

    @classmethod
    def from_env(cls,env=None):
        env=os.environ if env is None else env
        def flag(key,default):
            raw=str(env.get(key,default)).strip().lower()
            if raw in ("1","true","yes","on"):
                return True
            if raw in ("0","false","no","off"):
                return False
            raise ValueError(f"{key} must be true or false")
        def number(key,default,low,high):
            try:
                v=int(env.get(key,default))
            except (TypeError,ValueError):
                raise ValueError(f"{key} must be an integer from {low} to {high}") from None
            if not low<=v<=high:
                raise ValueError(f"{key} must be an integer from {low} to {high}")
            return v
        leagues=tuple(dict.fromkeys(s.strip() for s in str(env.get("FOOTBOT_PIPELINE_COMPETITIONS",",".join(service.CODES))).split(",") if s.strip()))
        if not leagues or any(c not in service.CODES for c in leagues):
            raise ValueError("FOOTBOT_PIPELINE_COMPETITIONS must contain supported competition IDs")
        return cls(flag("FOOTBOT_PIPELINE_ENABLED","false"),number("FOOTBOT_PIPELINE_INTERVAL_MINUTES",60,30,1440),leagues,
                   flag("FOOTBOT_PIPELINE_AUTO_FORECAST","false"),number("FOOTBOT_PIPELINE_FORECAST_HOURS",24,1,48))


class Busy(ValueError):
    pass


def _row(r):
    if r is None:
        return None
    value=dict(r);value["details"]=json.loads(value["details"])
    return value


def _ledger_counts(ledger):
    # Counts may span versions; performance must use the grouped evaluation.
    return {k:ledger["summary"][k] for k in ("recorded","settled","pending","excluded")}


class Registry:
    def __init__(self,store=None):
        self.store=store or LiveStore()

    @contextmanager
    def connection(self):
        with self.store.connection() as db:
            db.executescript(SCHEMA)
            yield db

    @staticmethod
    def _expire(db,now):
        # Recover a dead process without pretending its attempt completed.
        db.execute("""UPDATE pipeline_runs SET status='interrupted',finished_at=?,next_due_at=?,details=?
                      WHERE status='running' AND lease_until<=?""",
                   (iso(now),iso(now),json.dumps({"message":"Previous run did not finish before its lease expired"}),iso(now)))

    @staticmethod
    def _latest(db,competition):
        return db.execute("SELECT * FROM pipeline_runs WHERE competition=? ORDER BY id DESC LIMIT 1",(competition,)).fetchone()

    @staticmethod
    def _block(db):
        return db.execute("SELECT MAX(provider_block_until) FROM pipeline_runs").fetchone()[0]

    def claim(self,competition,trigger,now):
        if competition not in service.CODES or trigger not in ("manual","scheduled","cli"):
            raise ValueError("Unsupported pipeline competition or trigger")
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._expire(db,now)
            if db.execute("SELECT 1 FROM pipeline_runs WHERE status='running'").fetchone():
                raise Busy("Another pipeline run is in progress; retry when it finishes")
            block=self._block(db)
            if block and timestamp(block)>now:
                raise Busy(f"Provider rate-limit backoff until {block}")
            latest=self._latest(db,competition)
            if trigger=="scheduled":
                if latest and latest["next_due_at"] and timestamp(latest["next_due_at"])>now:
                    raise Busy("Competition is not due yet")
                last=db.execute("SELECT MAX(finished_at) FROM pipeline_runs WHERE status!='interrupted'").fetchone()[0]
                if last and timestamp(last)+PROVIDER_GAP>now:
                    raise Busy("Provider pacing interval has not elapsed")
            cur=db.execute("""INSERT INTO pipeline_runs(competition,trigger,started_at,lease_until,status,details)
                              VALUES(?,?,?,?,'running','{}')""",(competition,trigger,iso(now),iso(now+LEASE)))
            return cur.lastrowid

    def renew(self,run_id,now):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._expire(db,now)
            if db.execute("UPDATE pipeline_runs SET lease_until=? WHERE id=? AND status='running'",(iso(now+LEASE),run_id)).rowcount!=1:
                raise Busy("Pipeline ownership expired; stop this attempt")

    def finish(self,run_id,status,details,now,next_due,block=None):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._expire(db,now)
            cur=db.execute("""UPDATE pipeline_runs SET status=?,finished_at=?,next_due_at=?,provider_block_until=?,details=?
                              WHERE id=? AND status='running'""",
                           (status,iso(now),iso(next_due),iso(block) if block else None,json.dumps(details,allow_nan=False),run_id))
            if cur.rowcount!=1:
                raise Busy("Pipeline ownership expired; attempt could not be finalized")
            return _row(db.execute("SELECT * FROM pipeline_runs WHERE id=?",(run_id,)).fetchone())

    def previous_failures(self,competition):
        with self.connection() as db:
            rows=db.execute("SELECT status FROM pipeline_runs WHERE competition=? AND status!='running' ORDER BY id DESC LIMIT 12",(competition,)).fetchall()
        n=0
        for r in rows:
            if r["status"]!="failed":
                break
            n+=1
        return n

    def due(self,settings,now):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self._expire(db,now)
            if db.execute("SELECT 1 FROM pipeline_runs WHERE status='running'").fetchone():
                return []
            block=self._block(db)
            if block and timestamp(block)>now:
                return []
            last=db.execute("SELECT MAX(finished_at) FROM pipeline_runs WHERE status!='interrupted'").fetchone()[0]
            if last and timestamp(last)+PROVIDER_GAP>now:
                return []
            candidates=[]
            for c in settings.competitions:
                r=self._latest(db,c)
                if not r or not r["next_due_at"] or timestamp(r["next_due_at"])<=now:
                    candidates.append((r["next_due_at"] if r and r["next_due_at"] else "",c))
            return [c for _,c in sorted(candidates)]

    def overview(self,now):
        # Read-only status: an expired job is displayed as interrupted until the next scheduler claim reconciles it.
        with self.connection() as db:
            recent=[_row(r) for r in db.execute("SELECT * FROM pipeline_runs ORDER BY id DESC LIMIT 40")]
            latest={c:_row(self._latest(db,c)) for c in service.CODES}
            success={c:_row(db.execute("SELECT * FROM pipeline_runs WHERE competition=? AND status IN ('success','degraded') ORDER BY id DESC LIMIT 1",(c,)).fetchone()) for c in service.CODES}
            block=self._block(db)
        for r in recent+list(latest.values()):
            if r and r["status"]=="running" and timestamp(r["lease_until"])<=now:
                r["status"]="interrupted"
        return recent,latest,success,block if block and timestamp(block)>now else None


def _retry(settings,failures,error,now):
    # A provider-wide 429 pauses other competitions too. Authentication/coverage failures wait longer.
    status=getattr(error,"status",None)
    minutes=min(360,15*2**min(failures,5))
    if status in (401,403):
        minutes=max(minutes,360)
    delay=timedelta(minutes=minutes)
    block=None
    if status==429:
        delay=max(delay,timedelta(seconds=getattr(error,"retry_after",None) or 0))
        block=now+delay
    return now+delay,block


class Pipeline:
    def __init__(self,settings=None,store=None,clock=utcnow):
        self.settings=settings or Settings.from_env()
        self.store=store or LiveStore()
        self.registry=Registry(self.store)
        self.clock=clock

    def run(self,competition,trigger="manual"):
        if not service.configured():
            raise ValueError("Provider token missing: set FOOTBALL_DATA_TOKEN in the server environment")
        if trigger=="scheduled" and (not self.settings.enabled or competition not in self.settings.competitions):
            raise ValueError("Scheduled synchronization is not enabled for this competition")
        run_id=self.registry.claim(competition,trigger,self.clock())
        details={"message":"Synchronization failed; previous cache retained where possible","forecasts_recorded":0}
        sync_result=None
        try:
            sync_result=service.sync(competition,self.store)
            details.update(sync=sync_result)
            self.registry.renew(run_id,self.clock())
            d=service.dashboard(competition,self.store)
            details.update(coverage_ready=d["ready"],coverage_issues=d["coverage_issues"],issue_count=d["issue_count"],
                           imported_completed=d["imported_completed"],unmapped_clubs=d["unmapped_clubs"])
            can_record=trigger=="scheduled" and self.settings.auto_forecast and d["ready"]
            details["auto_forecast_enabled"]=trigger=="scheduled" and self.settings.auto_forecast
            skipped=0
            if can_record:
                now=self.clock()
                eligible=[f for f in d["upcoming"] if f["eligible"] and timedelta(minutes=15)<=timestamp(f["kickoff_utc"])-now<=timedelta(hours=self.settings.forecast_hours)]
                for f in sorted(eligible,key=lambda x:(x["kickoff_utc"],x["id"]))[:MAX_AUTO_FORECASTS]:
                    self.registry.renew(run_id,self.clock())
                    try:
                        service.predict(competition,f["id"],self.store,capture="scheduled",horizon_hours=self.settings.forecast_hours)
                        details["forecasts_recorded"]+=1
                    except ValueError:
                        # Eligibility or snapshot may change between candidate selection and commit.
                        skipped+=1
                details["forecast_candidates"]=len(eligible)
            details["forecasts_skipped"]=skipped
            details["ledger_summary"]=_ledger_counts(self.store.ledger(competition))
            status="success" if d["ready"] and not skipped else "degraded"
            details["message"]="Coverage checks passed" if status=="success" else "Sync completed, but coverage or forecast checks need attention"
            now=self.clock()
            result=self.registry.finish(run_id,status,details,now,now+timedelta(minutes=self.settings.interval_minutes))
            return {**sync_result,"pipeline_run":result}
        except Busy:
            raise
        except Exception as exc:
            # Do not expose upstream response content, requests URLs, tokens or local traceback details.
            if isinstance(exc,service.ProviderError):
                msg=str(exc);details["provider_status"]=exc.status
            elif isinstance(exc,ValueError):
                msg="Validation failed; inspect the provider season coverage and local model artifacts."
                safe_messages=("Provider response omitted previously observed fixtures; cached snapshot retained",
                               "Provider response regressed a finished fixture; cached snapshot retained",
                               "Provider fixture identity changed; cached snapshot retained",
                               "Provider season, competition or result count did not match the request",
                               "Provider season response schema is incomplete","Provider match schema is incomplete",
                               "No post-archive season to synchronize","Invalid provider season response",
                               "Archive is more than four seasons behind; refresh the historical dataset first")
                if str(exc) in safe_messages:
                    msg=str(exc)
            else:
                msg="Pipeline resources unavailable or inconsistent; inspect the local server log and model artifacts."
            details["failure_type"]=type(exc).__name__
            details["message"]=msg
            if sync_result is not None:
                details["message"]+=" A synchronized snapshot was saved before evaluation failed."
            now=self.clock();next_due,block=_retry(self.settings,self.registry.previous_failures(competition),exc,now)
            self.registry.finish(run_id,"failed",details,now,next_due,block)
            LOG.warning("Pipeline %s failed (%s)",competition,type(exc).__name__)
            raise ValueError(details["message"]) from None

    def tick(self):
        if not self.settings.enabled or not service.configured():
            return None
        due=self.registry.due(self.settings,self.clock())
        if not due:
            return None
        try:
            return self.run(due[0],"scheduled")
        except ValueError:
            return None

    def status(self):
        now=self.clock();recent,latest,success,block=self.registry.overview(now)
        competitions=[];groups=[]
        for c in service.CODES:
            row={"competition":c,"scheduled":self.settings.enabled and c in self.settings.competitions,
                 "last_run":latest[c],"last_completed_sync":success[c],"feed_status":"never_synced","snapshots":0,
                 "oldest_snapshot_age_hours":None,"latest_snapshot":None,"coverage_ready_at_last_sync":None,
                 "forecast_summary":None,"evaluation_groups":0}
            try:
                snapshots=self.store.snapshots(c)
                if snapshots:
                    ages=[(now-timestamp(s["observed_at"])).total_seconds()/3600 for s in snapshots]
                    row.update(snapshots=len(snapshots),oldest_snapshot_age_hours=round(max(ages),2),latest_snapshot=max(s["observed_at"] for s in snapshots))
                    checked=success[c]["details"].get("coverage_ready") if success[c] else None
                    row["coverage_ready_at_last_sync"]=checked
                    # An earlier run's coverage decision cannot certify a later independent snapshot.
                    matches_run=bool(success[c] and not any(s.get("identity_revision") for s in snapshots) and
                        success[c]["details"].get("sync",{}).get("observed_at")==row["latest_snapshot"])
                    row["feed_status"]="stale" if min(ages)<0 or max(ages)>48 else "ready_at_last_check" if checked and matches_run else "coverage_blocked" if checked is False and matches_run else "unverified"
                if latest[c] and latest[c]["status"]=="failed":
                    row["feed_status"]="sync_failed" if row["feed_status"]!="stale" else "stale"
                ledger=self.store.ledger(c,snapshots)
                report=monitor.evaluate(c,ledger,now);groups.extend(report)
                row.update(forecast_summary=_ledger_counts(ledger),evaluation_groups=len(report))
            except (OSError,ValueError,KeyError,RuntimeError,sqlite3.Error):
                row["feed_status"]="unavailable"
            competitions.append(row)
        return {"now_utc":iso(now),"provider_configured":service.configured(),"enabled":self.settings.enabled,
                "interval_minutes":self.settings.interval_minutes,"auto_forecast":self.settings.auto_forecast,
                "forecast_hours":self.settings.forecast_hours,"provider_backoff_until":block,
                "competitions":competitions,"recent_runs":recent,"evaluation":sorted(groups,key=lambda g:g["last_recorded"],reverse=True),
                "evaluation_note":"Only settled immutable prospective forecasts are scored, separated by competition, version and capture policy. Fewer than 100 settled matches is a limited sample; no automated retraining."}


class Worker:
    """The server owns the worker; it needs neither an open browser nor an OS task."""
    def __init__(self,pipeline):
        self.pipeline=pipeline;self.stop_event=Event();self.thread=None
        self.last_heartbeat=None;self.error=None

    @property
    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def start(self):
        if self.running or not self.pipeline.settings.enabled:
            return
        self.stop_event.clear();self.thread=Thread(target=self._loop,name="footbot-pipeline",daemon=True);self.thread.start()

    def _loop(self):
        while not self.stop_event.is_set():
            self.last_heartbeat=iso(self.pipeline.clock())
            try:
                self.pipeline.tick();self.error=None
            except Exception as exc:
                self.error="Worker could not inspect pipeline state; check local database and configuration."
                LOG.warning("Pipeline worker error (%s)",type(exc).__name__)
            self.stop_event.wait(POLL_SECONDS)

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=2)
