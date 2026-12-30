from datetime import datetime, timedelta, timezone
import sqlite3

import numpy as np
import pytest

from src.live import service as live
from src.live.model import resources
from src.live.store import LiveStore
from src.fixtures.store import iso

NOW=datetime(2025,9,10,12,tzinfo=timezone.utc)
LEAGUE="Premier_League"


def match(fid,home,away,kickoff,status,goals=None,stage="REGULAR_SEASON",code="PL",year=2025):
    def team(name):
        return {"id":{"Arsenal":1,"Chelsea":2,"Unknown":3,"Real Madrid":4,"Barcelona":5}[name],"name":name}
    score={"duration":"REGULAR","fullTime":{"home":goals[0],"away":goals[1]}} if goals else {}
    return {"id":fid,"season":{"startDate":f"{year}-08-01"},"competition":{"code":code},
            "stage":stage,"utcDate":iso(kickoff),"status":status,
            "homeTeam":team(home),"awayTeam":team(away),"score":score}


def payload(matches,year=2025,code="PL"):
    return {"filters":{"season":str(year)},"competition":{"code":code},"resultSet":{"count":len(matches)},"matches":matches}


def schedules(now=NOW):
    return [match(101,"Arsenal","Chelsea",NOW-timedelta(days=1),"FINISHED",(2,0)),
            match(102,"Chelsea","Arsenal",NOW+timedelta(days=1),"TIMED")]


def test_frozen_live_benchmark():
    archives,model,report=resources()
    assert sum(map(len,archives.values()))==18011
    assert report["training_matches"]+report["validation_matches"]+report["test_matches"]==18011
    assert model["id"]==min(report["models"],key=lambda x:x["validation"]["log_loss"])["id"]
    assert report["test_matches"]==3504


def test_reviewed_provider_identities_are_exact_and_season_scoped():
    catalog={LEAGUE:{"Arsenal","Hull"}}
    resolve=lambda year,ident,name:live._resolve_identity(LEAGUE,year,ident,[name,""],catalog)
    assert resolve(2026,322,"Hull City AFC")=="Hull"
    assert resolve(2026,1076,"Coventry City FC")=="Coventry City"
    assert resolve(2025,1076,"Coventry City FC") is None
    assert resolve(2026,99,"Coventry City FC") is None
    assert resolve(2026,1076,"Arsenal") is None
    assert resolve(2026,322,"Other Club") is None
    assert resolve(2026,True,"Arsenal") is None
    assert live._resolve_identity(LEAGUE,2026,322,["Hull City AFC",""],{LEAGUE:{"Arsenal"}}) is None
    assert resolve(2026,1,"Arsenal")=="Arsenal"


def test_new_reviewed_identity_uses_only_real_prior_day_replay(tmp_path,monkeypatch):
    # A synthetic isolated test with actual frozen model. The new club has no
    # frozen archive games; history begins only at an observed completed match.
    now=datetime(2026,9,10,12,tzinfo=timezone.utc)
    monkeypatch.setitem(live.DOMESTIC_COUNTS,LEAGUE,2)
    store=LiveStore(tmp_path/"reviewed.sqlite")
    previous=[match(101,"Arsenal","Chelsea",datetime(2025,8,10,12,tzinfo=timezone.utc),"FINISHED",(2,0)),
              match(102,"Chelsea","Arsenal",datetime(2026,5,20,12,tzinfo=timezone.utc),"FINISHED",(1,1))]
    completed=match(201,"Arsenal","Chelsea",now-timedelta(days=1),"FINISHED",(0,1),year=2026)
    completed["awayTeam"]={"id":1076,"name":"Coventry City FC"}
    future=match(202,"Chelsea","Arsenal",now+timedelta(days=1),"TIMED",year=2026)
    future["homeTeam"]={"id":1076,"name":"Coventry City FC"}
    live.sync(LEAGUE,store,now=now,fetch=lambda y:payload(previous if y==2025 else [completed,future],year=y))
    dashboard=live.dashboard(LEAGUE,store,now=now)
    assert dashboard["ready"] and dashboard["upcoming"][0]["eligible"]
    club=next(c for c in dashboard["rankings"] if c["club"]=="Coventry City")
    assert club["matches"]==1 and club["last_played"]=="2026-09-09"
    assert live.predict(LEAGUE,"202",store,now=now)["fixture"]["home_canonical"]=="Coventry City"


def test_missing_provider_and_no_fake_forecasts(tmp_path,monkeypatch):
    monkeypatch.delenv("FOOTBALL_DATA_TOKEN",raising=False)
    store=LiveStore(tmp_path/"live.sqlite")
    d=live.dashboard(LEAGUE,store,now=NOW)
    assert not d["ready"] and not d["provider_configured"]
    assert d["upcoming"]==[] and d["recent_results"]==[]
    assert d["ledger"]["summary"]["accuracy"] is None
    assert d["rating_through"]==d["archive_through"]
    with pytest.raises(ValueError,match="token missing"):
        live.sync(LEAGUE,store,now=NOW)


def test_sync_replay_forecast_and_settlement(tmp_path,monkeypatch):
    # Two-team synthetic schedule uses real frozen model but never enters production cache.
    monkeypatch.setitem(live.DOMESTIC_COUNTS,LEAGUE,2)
    store=LiveStore(tmp_path/"live.sqlite")
    matches=schedules()
    live.sync(LEAGUE,store,now=NOW,fetch=lambda y:payload(matches,y))
    d=live.dashboard(LEAGUE,store,now=NOW)
    assert d["ready"] and d["ratings_updated"]
    assert d["rating_through"]=="2025-09-09"
    assert d["imported_completed"]==1 and d["upcoming"][0]["eligible"]
    assert all(t["club"] in {"Arsenal","Chelsea"} for t in d["rankings"])
    record=live.predict(LEAGUE,"102",store,now=NOW)
    assert sum(record["forecast"]["probabilities"].values())==pytest.approx(1)
    assert len(record["snapshot_hashes"])==1
    with pytest.raises(ValueError,match="already recorded"):
        live.predict(LEAGUE,"102",store,now=NOW)
    with store.connection() as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM live_predictions")
    done=NOW+timedelta(days=2)
    matches[1]=match(102,"Chelsea","Arsenal",NOW+timedelta(days=1),"FINISHED",(1,1))
    live.sync(LEAGUE,store,now=done,fetch=lambda y:payload(matches,y))
    ledger=store.ledger(LEAGUE)
    assert ledger["summary"]["settled"]==1
    assert ledger["entries"][0]["actual"]=="draw"
    assert ledger["entries"][0]["record_sha256"]==record["record_sha256"]
    # A same-day finished result is not eligible for rating replay.
    assert live.dashboard(LEAGUE,store,now=NOW+timedelta(days=1,hours=1))["ready"] is False


def test_partial_and_unmapped_history_block(tmp_path,monkeypatch):
    monkeypatch.setitem(live.DOMESTIC_COUNTS,LEAGUE,2)
    store=LiveStore(tmp_path/"partial.sqlite")
    matches=schedules()[:1]
    live.sync(LEAGUE,store,now=NOW,fetch=lambda y:payload(matches,y))
    d=live.dashboard(LEAGUE,store,now=NOW)
    assert not d["ready"] and "Incomplete" in d["coverage_issues"][0]
    assert d["rating_through"]==d["archive_through"]
    unmapped=LiveStore(tmp_path/"unmapped.sqlite")
    matches=[match(101,"Unknown","Chelsea",NOW-timedelta(days=1),"FINISHED",(1,0)),
             match(102,"Chelsea","Unknown",NOW+timedelta(days=1),"TIMED")]
    live.sync(LEAGUE,unmapped,now=NOW,fetch=lambda y:payload(matches,y))
    d=live.dashboard(LEAGUE,unmapped,now=NOW)
    assert not d["ready"] and d["unmapped_clubs"]==["Unknown"]
    assert not d["upcoming"][0]["eligible"]


def test_coverage_rejects_provider_regression_and_staleness(tmp_path,monkeypatch):
    monkeypatch.setitem(live.DOMESTIC_COUNTS,LEAGUE,2)
    store=LiveStore(tmp_path/"atomic.sqlite")
    matches=schedules()
    live.sync(LEAGUE,store,now=NOW,fetch=lambda y:payload(matches,y))
    original=store.snapshots(LEAGUE)
    with pytest.raises(ValueError,match="omitted"):
        live.sync(LEAGUE,store,now=NOW+timedelta(minutes=1),fetch=lambda y:payload(matches[:1],y))
    assert store.snapshots(LEAGUE)==original
    d=live.dashboard(LEAGUE,store,now=NOW+timedelta(days=3))
    assert not d["ready"] and any("stale" in e for e in d["coverage_issues"])
    invalid=payload(matches);invalid["resultSet"]["count"]=1
    with pytest.raises(ValueError,match="result count"):
        live.normalize(invalid,LEAGUE,2025,{LEAGUE:{"Arsenal","Chelsea"}},NOW)


def test_ucl_regulation_scores_and_qualifier_exclusion():
    final=match(201,"Real Madrid","Barcelona",NOW-timedelta(days=1),"FINISHED",(5,4),stage="FINAL",code="CL")
    final["score"]={"duration":"PENALTY_SHOOTOUT","fullTime":{"home":5,"away":4},"regularTime":{"home":1,"away":1}}
    qualifying=match(202,"Real Madrid","Barcelona",NOW-timedelta(days=5),"FINISHED",(2,0),stage="QUALIFICATION_ROUND_3",code="CL")
    r=live.normalize(payload([final,qualifying],code="CL"),live.UCL,2025,{live.UCL:{"Real Madrid","Barcelona"}},NOW)
    assert r["qualifiers_excluded"]==1
    f=r["fixtures"][0]
    assert f["home_goals"]==f["away_goals"]==1 and f["neutral"]
    del final["score"]["regularTime"]
    assert live.normalize(payload([final],code="CL"),live.UCL,2025,{live.UCL:{"Real Madrid","Barcelona"}},NOW)["fixtures"][0]["home_goals"] is None
