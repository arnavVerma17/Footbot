"""Real loopback HTTP smoke test of every historical demo workspace.

Starts a temporary historical-only server on an OS-assigned port, never
contacts the live provider, and never creates private forecast records.
"""
import json
import math
import os
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler


def run_smoke():
    import uvicorn
    from app import app

    original_mode=os.environ.get("FOOTBOT_MODE")
    os.environ["FOOTBOT_MODE"]="demo"
    shutdown=None
    thread=None
    checks=[]
    try:
        shutdown=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=0,ws="none",proxy_headers=False,log_level="warning"))
        thread=threading.Thread(target=shutdown.run,daemon=True)
        thread.start()
        deadline=time.monotonic()+60
        while not shutdown.started and thread.is_alive() and time.monotonic()<deadline:
            time.sleep(.1)
        if not shutdown.started:
            return {"ready":False,"checks":[{"name":"temporary demo startup","ready":False}],"scope":"Historical-only real HTTP smoke test"}
        port=shutdown.servers[0].sockets[0].getsockname()[1]
        opener=build_opener(ProxyHandler({}))

        def call(name,path,*,body=None,params=None,expected=200,validate=None,raw=False,extra_headers=None):
            query="?"+urlencode(params) if params else ""
            data=json.dumps(body).encode() if body is not None else None
            headers={"Content-Type":"application/json"} if data else {}
            headers.update(extra_headers or {})
            request=Request(f"http://127.0.0.1:{port}{path}{query}",data=data,headers=headers)
            status=None
            try:
                try:
                    with opener.open(request,timeout=20) as response:
                        status,payload=response.status,response.read()
                except HTTPError as error:
                    status,payload=error.code,error.read()
                result=payload if raw else json.loads(payload)
                ready=status==expected and (validate is None or bool(validate(result)))
            except (OSError,URLError,ValueError,TypeError,KeyError,IndexError):
                result,ready=None,False
            checks.append({"name":name,"ready":ready,"http_status":status})
            return result if ready else None

        def probabilities(p):
            vals=list(p.values())
            return len(vals)==3 and all(isinstance(v,(int,float)) and math.isfinite(v) and 0<=v<=1 for v in vals) and math.isclose(sum(vals),1,abs_tol=1e-6)

        if not call("liveness","/healthz",validate=lambda d:d["mode"]=="demo" and d["status"]=="ok"):
            return {"ready":False,"checks":checks,"scope":"Historical-only real HTTP smoke test"}
        call("artifact readiness","/readyz",validate=lambda d:d["ready"] and d["mode"]=="demo")
        html=call("demo homepage","/",raw=True,validate=lambda d:b'data-mode="demo"' in d and b"Historical demo" in d)
        if html:
            assets=sorted(set(re.findall(rb'(?:src|href)="(/static/[^"?]+)',html)))
            for asset in assets:
                call("asset "+asset.decode().rsplit("/",1)[-1],asset.decode(),raw=True,validate=lambda b:len(b)>0)
        overview=call("dashboard overview","/api/overview",validate=lambda d:d["matches"]>0 and len(d["leagues"])==5)
        call("health metadata","/api/health",validate=lambda d:bool(d["ready"]))
        call("league selector","/api/leagues",validate=lambda d:len(d["leagues"])==5)
        for league in overview["leagues"] if overview else []:
            teams=call(league+" team list","/api/teams",params={"league":league},validate=lambda d:len(d["teams"])>=2)
            if teams:
                home,away=teams["teams"][:2]
                call(league+" match forecast","/api/predict",body={"league":league,"home_team":home,"away_team":away,"model_type":overview["recommended_model"]},validate=lambda d:probabilities(d["probabilities"]))
        call("historical Elo table","/api/elo-rankings",params={"league":"Premier_League"},validate=lambda d:len(d["rankings"])>0)
        call("team profile","/api/team-profile",params={"league":"Premier_League","team":"Arsenal"},validate=lambda d:isinstance(d,dict) and len(d)>0)
        call("head-to-head","/api/h2h",params={"league":"Premier_League","home_team":"Arsenal","away_team":"Chelsea"},validate=lambda d:d["total_meetings"]>0)
        for name in ("metrics","backtest","phase3","phase4","phase5","phase6","monitoring"):
            call("model lab "+name,"/api/"+name,validate=bool)
        ucl=call("Champions League historical overview","/api/champions-league",validate=lambda d:d["matches"]>0 and not d["fixtures"] and not d["provider_configured"])
        if ucl:
            call("Champions League standings/results","/api/champions-league/season",params={"season":ucl["latest_season"]},validate=lambda d:len(d["matches"])>0 and len(d["performance"])>0)
        call("Champions League forecast","/api/champions-league/predict",body={"home_team":"Real Madrid","away_team":"Barcelona"},validate=lambda d:probabilities(d["probabilities"]))
        knockout=call("knockout options","/api/champions-league/tournament/options",validate=lambda d:len(d["defaults"]["4"])==4)
        if knockout:
            call("knockout simulation","/api/champions-league/tournament",body={"clubs":knockout["defaults"]["4"],"trials":1000,"seed":42},validate=lambda d:d["trials"]==1000 and math.isclose(sum(c["champion"] for c in d["probabilities"]),1,abs_tol=1e-6))
        stage=call("league-stage options","/api/champions-league/league-stage/options",validate=lambda d:len(d["seasons"])>0)
        if stage:
            call("league-stage simulation","/api/champions-league/league-stage",body={"season":stage["default_season"],"trials":1000,"seed":42},validate=lambda d:d["trials"]==1000 and d["mode"]=="archived_preseason_league_stage")
        call("tactical competitions","/api/tactical/options",validate=lambda d:len(d["competitions"])==6)
        for league,home,away in (("Premier_League","Arsenal","Chelsea"),("Champions_League","Real Madrid","Barcelona")):
            call(league+" tactical analysis","/api/tactical/analyze",body={"competition":league,"home":home,"away":away},validate=lambda d:probabilities(d["outcome_probabilities"]))
        for path in ("/api/live","/api/fixtures","/api/pipeline","/api/live/ledger/export","/api/pipeline/readiness/export"):
            call("private read denied "+path,path,expected=403)
        for path in ("/api/live/sync","/api/live/predict","/api/fixtures/import"):
            call("private write denied "+path,path,body={},expected=403)
        call("unlisted admin denied","/admin",expected=403)
        call("unlisted static denied","/static/.env.local",expected=403)
        call("cross-site API denied","/api/overview",extra_headers={"Sec-Fetch-Site":"cross-site"},expected=403)
        call("unsupported body format denied","/api/predict",body={},extra_headers={"Content-Type":"text/plain"},expected=415)
        call("oversized advertised body denied","/api/predict",body={},extra_headers={"Content-Length":"17000"},expected=413)
        call("oversized query denied","/api/teams",params={"league":"x"*2_100},expected=414)
        call("unexpected request property denied","/api/predict",body={"home_team":"Arsenal","away_team":"Chelsea","is_admin":True},expected=422)
    finally:
        if shutdown is not None:
            shutdown.should_exit=True
        if thread is not None:
            thread.join(timeout=5)
        if original_mode is None:
            os.environ.pop("FOOTBOT_MODE",None)
        else:
            os.environ["FOOTBOT_MODE"]=original_mode
    return {"ready":bool(checks) and all(c["ready"] for c in checks),"checks":checks,
            "scope":"Historical-only real HTTP smoke test; not live synchronization, browser rendering or container validation."}


if __name__=="__main__":
    report=run_smoke()
    print(json.dumps(report,indent=2,allow_nan=False))
    raise SystemExit(0 if report["ready"] else 1)
