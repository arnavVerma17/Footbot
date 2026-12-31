from datetime import datetime,timedelta,timezone
import asyncio
import json
import math
from threading import Event

import pytest

from src.fixtures.store import iso,timestamp
from src.live import service,monitor,readiness
from src.live.pipeline import Settings,Registry,Pipeline,Worker,Busy,LEASE,PROVIDER_GAP
from src.live.store import LiveStore

NOW=datetime(2025,9,10,12,tzinfo=timezone.utc)
LEAGUE="Premier_League"


def test_settings_are_opt_in_and_validated():
    cfg=Settings.from_env({})
    assert not cfg.enabled and not cfg.auto_forecast and cfg.interval_minutes==60
    assert len(cfg.competitions)==6
    cfg=Settings.from_env({"FOOTBOT_PIPELINE_ENABLED":"yes","FOOTBOT_PIPELINE_COMPETITIONS":"La_Liga,Premier_League,La_Liga",
                           "FOOTBOT_PIPELINE_AUTO_FORECAST":"true","FOOTBOT_PIPELINE_FORECAST_HOURS":"12"})
    assert cfg.enabled and cfg.auto_forecast and cfg.forecast_hours==12
    assert cfg.competitions==("La_Liga","Premier_League")
    for env in ({"FOOTBOT_PIPELINE_ENABLED":"onward"},{"FOOTBOT_PIPELINE_INTERVAL_MINUTES":"5"},
                {"FOOTBOT_PIPELINE_COMPETITIONS":"Unknown"},{"FOOTBOT_PIPELINE_FORECAST_HOURS":"55"}):
        with pytest.raises(ValueError):
            Settings.from_env(env)


def test_global_lock_pacing_recovery_and_persisted_due(tmp_path):
    path=tmp_path/"live.sqlite"
    a,b=Registry(LiveStore(path)),Registry(LiveStore(path))
    cfg=Settings(True,60,(LEAGUE,"La_Liga"))
    assert set(a.due(cfg,NOW))==set(cfg.competitions)
    run=a.claim(LEAGUE,"scheduled",NOW)
    with pytest.raises(Busy,match="in progress"):
        b.claim("La_Liga","manual",NOW)
    assert b.due(cfg,NOW)==[]
    a.renew(run,NOW+timedelta(minutes=1))
    recovered=NOW+LEASE+timedelta(minutes=2)
    assert set(b.due(cfg,recovered))==set(cfg.competitions)
    written=b.claim(LEAGUE,"scheduled",recovered)
    with pytest.raises(Busy,match="expired"):
        a.finish(run,"success",{},recovered,recovered+timedelta(hours=1))
    b.finish(written,"success",{},recovered,recovered+timedelta(hours=1))
    assert a.due(cfg,recovered)==[]
    assert a.due(cfg,recovered+PROVIDER_GAP)==["La_Liga"]
    with pytest.raises(Busy,match="not due"):
        a.claim(LEAGUE,"scheduled",recovered+PROVIDER_GAP)
    recent,latest,_,_=a.overview(recovered)
    assert recent[-1]["status"]=="interrupted" and latest[LEAGUE]["status"]=="success"


def test_rate_limit_delays_other_competitions_and_survives_restart(tmp_path,monkeypatch):
    monkeypatch.setenv("FOOTBALL_DATA_TOKEN","test-token")
    store=LiveStore(tmp_path/"live.sqlite")
    cfg=Settings(True,60,(LEAGUE,"La_Liga"))
    def fail(*args,**kwargs):
        raise service.ProviderError("Provider HTTP 429; retry later",429,1800)
    monkeypatch.setattr(service,"sync",fail)
    p=Pipeline(cfg,store,clock=lambda:NOW)
    with pytest.raises(ValueError,match="429"):
        p.run(LEAGUE,"scheduled")
    # A fresh process/registry observes the same provider-wide cooldown.
    p2=Pipeline(cfg,LiveStore(store.path),clock=lambda:NOW+timedelta(minutes=1))
    d=p2.status()
    assert timestamp(d["provider_backoff_until"])==NOW+timedelta(minutes=30)
    assert d["recent_runs"][0]["status"]=="failed"
    assert d["recent_runs"][0]["details"]["provider_status"]==429
    assert d["evaluation"]==[]
    with pytest.raises(Busy,match="backoff"):
        p2.run("La_Liga")
    assert p2.registry.due(cfg,NOW+timedelta(minutes=29))==[]
    assert p2.registry.due(cfg,NOW+timedelta(minutes=30))


def test_missing_token_does_not_make_a_fake_run(tmp_path,monkeypatch):
    monkeypatch.delenv("FOOTBALL_DATA_TOKEN",raising=False)
    p=Pipeline(Settings(enabled=True),LiveStore(tmp_path/"live.sqlite"),clock=lambda:NOW)
    assert p.tick() is None
    with pytest.raises(ValueError,match="token missing"):
        p.run(LEAGUE)
    d=p.status()
    assert not d["provider_configured"] and not d["recent_runs"] and not d["evaluation"]
    assert all(c["feed_status"]=="never_synced" for c in d["competitions"])


def _match(fid,home,away,kickoff,status,goals=None):
    ids={"Arsenal":1,"Chelsea":2}
    return {"id":fid,"season":{"startDate":"2025-08-01"},"competition":{"code":"PL"},"stage":"REGULAR_SEASON",
            "utcDate":iso(kickoff),"status":status,"homeTeam":{"id":ids[home],"name":home},"awayTeam":{"id":ids[away],"name":away},
            "score":{"duration":"REGULAR","fullTime":{"home":goals[0],"away":goals[1]}} if goals else {}}


@pytest.fixture
def synthetic_provider(monkeypatch):
    monkeypatch.setenv("FOOTBALL_DATA_TOKEN","unit-test-token")
    monkeypatch.setitem(service.DOMESTIC_COUNTS,LEAGUE,2)
    clock=[NOW]
    fixtures=[_match(101,"Arsenal","Chelsea",NOW-timedelta(days=1),"FINISHED",(2,0)),
              _match(102,"Chelsea","Arsenal",NOW+timedelta(hours=8),"TIMED")]
    original_sync,original_dashboard,original_predict=service.sync,service.dashboard,service.predict
    monkeypatch.setattr(service,"sync",lambda c,s:original_sync(c,s,now=clock[0],fetch=lambda year:{
        "filters":{"season":str(year)},"competition":{"code":"PL"},"resultSet":{"count":len(fixtures)},"matches":fixtures}))
    monkeypatch.setattr(service,"dashboard",lambda c,s:original_dashboard(c,s,now=clock[0]))
    monkeypatch.setattr(service,"predict",lambda c,f,s,**kw:original_predict(c,f,s,now=clock[0],**kw))
    return clock,fixtures


def test_scheduled_capture_and_settlement_use_real_frozen_model(tmp_path,synthetic_provider):
    clock,fixtures=synthetic_provider
    store=LiveStore(tmp_path/"live.sqlite")
    p=Pipeline(Settings(True,60,(LEAGUE,),True,24),store,clock=lambda:clock[0])
    r=p.tick()
    assert r["pipeline_run"]["status"]=="success"
    assert r["pipeline_run"]["details"]["forecasts_recorded"]==1
    assert p.tick() is None
    entry=store.ledger(LEAGUE)["entries"][0]
    assert entry["forecast"]["capture_policy"]=="scheduled"
    assert entry["forecast"]["capture_horizon_hours"]==24 and entry["settlement"]=="pending"
    assert p.status()["evaluation"][0]["metrics"]["accuracy"] is None
    clock[0]=NOW+timedelta(hours=2)
    assert p.tick()["pipeline_run"]["details"]["forecasts_recorded"]==0
    clock[0]=NOW+timedelta(days=2)
    fixtures[1]=_match(102,"Chelsea","Arsenal",NOW+timedelta(hours=8),"FINISHED",(1,1))
    r=p.tick()
    assert r["pipeline_run"]["details"]["ledger_summary"]["settled"]==1
    assert "accuracy" not in r["pipeline_run"]["details"]["ledger_summary"]
    d=p.status();g=d["evaluation"][0]
    assert g["metrics"]["settled"]==1 and g["metrics"]["sample_status"]=="Limited sample"
    assert g["metrics"]["log_loss"]==pytest.approx(-math.log(entry["forecast"]["probabilities"]["draw"]))
    assert g["metrics"]["always_home_accuracy"]==0 and g["metrics"]["uniform_log_loss"]==pytest.approx(math.log(3))
    assert store.ledger(LEAGUE)["entries"][0]["record_sha256"]==entry["record_sha256"]


def test_manual_and_incomplete_runs_never_auto_record(tmp_path,synthetic_provider):
    clock,fixtures=synthetic_provider
    store=LiveStore(tmp_path/"live.sqlite")
    p=Pipeline(Settings(True,60,(LEAGUE,),True,24),store,clock=lambda:clock[0])
    r=p.run(LEAGUE)
    assert r["pipeline_run"]["details"]["forecasts_recorded"]==0
    assert store.ledger(LEAGUE)["summary"]["recorded"]==0
    other=Pipeline(Settings(True,60,(LEAGUE,),True,24),LiveStore(tmp_path/"other.sqlite"),clock=lambda:clock[0])
    fixtures.pop()
    r=other.tick()
    assert r["pipeline_run"]["status"]=="degraded" and r["pipeline_run"]["details"]["forecasts_recorded"]==0
    assert other.status()["competitions"][0]["feed_status"]=="coverage_blocked"


def test_readiness_disconnected_reports_actual_missing_seasons_without_requests(tmp_path,monkeypatch):
    monkeypatch.delenv("FOOTBALL_DATA_TOKEN",raising=False)
    monkeypatch.setattr(service.requests,"get",lambda *a,**kw:pytest.fail("Local audit must not call a provider"))
    p=Pipeline(Settings(),LiveStore(tmp_path/"audit.sqlite"),clock=lambda:NOW)
    report=readiness.audit(p,LEAGUE)
    c=report["competitions"][0]
    assert not report["provider_request_performed"] and not report["provider_configured"]
    assert c["state"]=="token_missing" and not c["coverage_ready"]
    assert c["required_seasons"]==[{"season":2025,"status":"missing","observed_at":None,"fixtures":None,"age_hours":None,"schedule_complete":False}]
    assert all(x["settled"]==0 and x["remaining"]==100 for x in c["progress"])
    assert p.store.ledger(LEAGUE)["entries"]==[]
    assert p.status()["recent_runs"]==[]
    with pytest.raises(ValueError,match="Unknown competition"):
        readiness.audit(p,"invalid")


def test_readiness_tracks_current_policy_and_does_not_pool_horizons(tmp_path,synthetic_provider):
    clock,fixtures=synthetic_provider
    store=LiveStore(tmp_path/"audit.sqlite")
    p=Pipeline(Settings(True,60,(LEAGUE,),True,24),store,clock=lambda:clock[0])
    p.tick()
    c=readiness.audit(p,LEAGUE)["competitions"][0]
    assert c["coverage_ready"] and c["required_seasons"][0]["status"]=="complete"
    assert c["progress"][0]["recorded"]==0 and c["progress"][1]["pending"]==1
    assert c["progress"][1]["settled"]==0 and c["progress"][1]["remaining"]==100
    different=Pipeline(Settings(True,60,(LEAGUE,),True,12),store,clock=lambda:clock[0])
    assert readiness.audit(different,LEAGUE)["competitions"][0]["progress"][1]["recorded"]==0
    clock[0]=NOW+timedelta(days=2)
    fixtures[1]=_match(102,"Chelsea","Arsenal",NOW+timedelta(hours=8),"FINISHED",(1,1))
    p.tick()
    c=readiness.audit(p,LEAGUE)["competitions"][0]
    assert c["progress"][1]["settled"]==1 and c["progress"][1]["remaining"]==99
    assert c["progress"][0]["settled"]==0
    clock[0]+=timedelta(hours=49)
    c=readiness.audit(p,LEAGUE)["competitions"][0]
    assert c["state"]=="sync_required" and c["required_seasons"][0]["status"]=="stale"


def test_readiness_identifies_unmapped_clubs_by_provider_id(tmp_path,synthetic_provider):
    clock,fixtures=synthetic_provider
    # Same provider identity in both fixtures; never silently guess a historical alias.
    fixtures[0]["homeTeam"]["name"]="Unknown test club"
    fixtures[1]["awayTeam"]["name"]="Unknown test club"
    p=Pipeline(Settings(),LiveStore(tmp_path/"audit.sqlite"),clock=lambda:clock[0])
    p.run(LEAGUE)
    c=readiness.audit(p,LEAGUE)["competitions"][0]
    assert c["state"]=="coverage_blocked" and not c["coverage_ready"]
    assert c["required_seasons"][0]["status"]=="complete"
    assert c["identity_review"]==[{"provider_id":"1","provider_name":"Unknown test club","seasons":[2025],"completed_prior_day":1,"other_fixtures":1}]
    assert c["eligible_upcoming"]==0


def test_readiness_unavailable_resources_are_not_credential_or_coverage_success(tmp_path,monkeypatch):
    monkeypatch.setenv("FOOTBALL_DATA_TOKEN","fake-private-token")
    def invalid(*a,**kw):
        raise FileNotFoundError("sensitive local path and fake-private-token")
    monkeypatch.setattr(service,"_prepare",invalid)
    report=readiness.audit(Pipeline(Settings(),LiveStore(tmp_path/"audit.sqlite"),clock=lambda:NOW))
    assert len(report["competitions"])==6 and report["coverage_ready_count"]==0
    assert report["provider_configured"] and not report["provider_request_performed"]
    assert all(c["state"]=="unavailable" and c["progress"]==[] for c in report["competitions"])
    assert "fake-private-token" not in json.dumps(report)


def test_monitoring_does_not_pool_model_versions_and_policies():
    def e(policy,model,settlement,actual=None):
        return {"fixture":{"kickoff_utc":iso(NOW-timedelta(hours=1))},"created_at":iso(NOW-timedelta(hours=6)),
                "forecast":{"model":"Example","fingerprints":{"model_sha256":model},"capture_policy":policy,
                            "capture_horizon_hours":24 if policy=="scheduled" else None,
                            "probabilities":{"home_win":.6,"draw":.3,"away_win":.1}},"decision":"home_win",
                "settlement":settlement,"actual":actual,"correct":actual=="home_win"}
    ledger={"entries":[e("manual","one","settled","home_win"),e("scheduled","one","settled","draw"),
                       e("manual","two","pending"),e("manual","two","excluded")]}
    groups=monitor.evaluate(LEAGUE,ledger,NOW)
    assert len(groups)==3
    manual=next(g for g in groups if g["capture_policy"]=="manual" and g["fingerprints"]["model_sha256"]=="one")
    assert manual["metrics"]["accuracy"]==1 and manual["metrics"]["ece"]==pytest.approx(.4)
    pending=next(g for g in groups if g["fingerprints"]["model_sha256"]=="two")
    assert pending["metrics"]["settled"]==0 and pending["metrics"]["log_loss"] is None


def test_invalid_provider_payload_graceful():
    with pytest.raises(ValueError,match="schema"):
        service.normalize({"matches":[None],"filters":{},"competition":{},"resultSet":{}},LEAGUE,2025,{},NOW)


def test_worker_lifecycle_without_a_browser(tmp_path,monkeypatch):
    p=Pipeline(Settings(enabled=True),LiveStore(tmp_path/"worker.sqlite"),clock=lambda:NOW)
    called=Event()
    monkeypatch.setattr(p,"tick",lambda:called.set())
    w=Worker(p)
    w.start()
    try:
        assert called.wait(3) and w.running and w.last_heartbeat==iso(NOW)
    finally:
        w.stop()
    assert not w.running


def test_api_and_dashboard_in_disconnected_mode(tmp_path,monkeypatch):
    import app as server
    monkeypatch.delenv("FOOTBALL_DATA_TOKEN",raising=False)
    p=Pipeline(Settings(),LiveStore(tmp_path/"api.sqlite"),clock=lambda:NOW)
    monkeypatch.setattr(server,"make_pipeline",lambda:(p,None))

    async def request(path,method="GET",body=b"",headers=()):
        messages=[]
        async def receive():
            return {"type":"http.request","body":body,"more_body":False}
        async def send(message):
            messages.append(message)
        await server.app({"type":"http","asgi":{"version":"3.0"},"http_version":"1.1","method":method,
                          "scheme":"http","path":path,"raw_path":path.encode(),"query_string":b"","root_path":"",
                          "headers":[(b"host",b"127.0.0.1:8000"),*headers],"client":("127.0.0.1",12345),"server":("127.0.0.1",8000)},receive,send)
        return messages[0]["status"],b"".join(m.get("body",b"") for m in messages[1:])

    async def run():
        async with server.lifespan(server.app):
            status,raw=await request("/api/pipeline")
            d=json.loads(raw)
            assert status==200 and not d["provider_configured"] and not d["worker_running"]
            assert len(d["competitions"])==6 and d["evaluation"]==[]
            assert (await request("/api/pipeline/export"))[0]==200
            status,raw=await request("/api/pipeline/readiness")
            assert status==200 and not json.loads(raw)["provider_request_performed"]
            assert (await request("/api/pipeline/readiness/export"))[0]==200
            status,html=await request("/")
            assert status==200 and b"Pipeline monitor" in html and b"readiness.js?v=19.0" in html
            assert (await request("/static/pipeline.js"))[0]==200
            assert (await request("/static/readiness.js"))[0]==200
            raw=json.dumps({"competition":LEAGUE}).encode()
            status,_=await request("/api/live/sync","POST",raw,[(b"content-type",b"application/json")])
            assert status==422
            status,_=await request("/api/live/sync","POST",raw,[(b"content-type",b"application/json"),(b"origin",b"https://example.com")])
            assert status==403
    asyncio.run(run())
