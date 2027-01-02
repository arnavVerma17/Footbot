import asyncio
import hashlib
import json
import re
import shutil
import subprocess
from itertools import permutations
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import pytest

from src import public_api, public_guard, public_fixtures
from src.public_insights import explanation, meetings
from src.ucl.public_prediction import features, forecast, predict_probabilities, winner_only


@pytest.fixture(scope="module")
def state():
    return public_api.load_resources()


def service(state=None, config=None):
    app = public_api.create_app(config or public_api.launch_config(env={}))
    app.app.state.resources = state
    return app


async def request(app, path, *, params=None, query=None, method="GET", headers=(), peer="127.0.0.1", host=b"127.0.0.1:8014"):
    messages = []
    body = [{"type":"http.request", "body":b"", "more_body":False}]
    async def receive():
        return body.pop(0) if body else {"type":"http.disconnect"}
    async def send(message):
        messages.append(message)
    if not any(k==b"host" for k,_ in headers):
        headers = [(b"host",host),*headers]
    await app({"type":"http","asgi":{"version":"3.0"},"http_version":"1.1","method":method,
               "scheme":"http","path":path,"raw_path":path.encode(),"root_path":"",
               "query_string":query if query is not None else urlencode(params or {}).encode(),
               "headers":list(headers),"client":(peer,12345),"server":("127.0.0.1",8014)}, receive, send)
    return messages[0]["status"],dict(messages[0]["headers"]),b"".join(m.get("body",b"") for m in messages[1:])


def test_public_launch_is_explicit_and_rejects_private_settings():
    local = public_api.launch_config(env={"PORT":"9000", "FOOTBOT_HOST":"0.0.0.0"})
    assert (local.host,local.port,local.hosted)==("127.0.0.1",8014,False)
    preview=public_api.launch_config(env={},local_port=8015)
    assert preview.host=="127.0.0.1" and preview.hosts=={b"127.0.0.1:8015",b"localhost:8015"}
    with pytest.raises(ValueError): public_api.launch_config(env={},local_port=0)
    env = {"RENDER":"true","PORT":"10000","RENDER_EXTERNAL_HOSTNAME":"footbot-test.onrender.com"}
    hosted=public_api.launch_config(True,env)
    assert hosted.host=="0.0.0.0" and hosted.port==10000 and hosted.hosted
    assert hosted.origins=={b"https://footbot-test.onrender.com"}
    for bad in ({}, {**env,"RENDER":"false"},{**env,"PORT":"18012"},{**env,"PORT":"0"},
                {**env,"RENDER_EXTERNAL_HOSTNAME":"evil.com"},{**env,"RENDER_EXTERNAL_HOSTNAME":"https://footbot-test.onrender.com"}):
        with pytest.raises(ValueError):
            public_api.launch_config(True,bad)
    for secret in ({"FOOTBALL_DATA_TOKEN":"synthetic-secret"},{"FOOTBOT_PIPELINE_ENABLED":"true"}):
        with pytest.raises(ValueError,match="Historical service"):
            public_api.launch_config(env=secret)


def test_readiness_lifespan_and_public_asset_allowlist(state,monkeypatch):
    app=service()
    monkeypatch.setattr(public_api,"load_resources",lambda:state)
    async def run():
        assert (await request(app,"/healthz"))[0]==200
        assert (await request(app,"/readyz"))[0]==503
        assert (await request(app,"/"))[0]==503
        async with app.app.router.lifespan_context(app.app):
            code,headers,body=await request(app,"/readyz")
            assert code==200 and json.loads(body)["ready"] and not json.loads(body)["live"]
            assert len(json.loads(body)["checks"])==11
            assert b"frame-ancestors 'none'" in headers[b"content-security-policy"]
            for path,name in public_guard.ASSET_PATHS.items():
                code,headers,body=await request(app,path)
                assert code==200 and body==state.assets[name]
                assert headers[b"x-content-type-options"]==b"nosniff" and headers[b"cache-control"]==b"no-store"
            assert {route.path for route in app.app.routes}==public_guard.GET_PATHS
        assert (await request(app,"/readyz"))[0]==503
    asyncio.run(run())


def test_server_shell_and_archive_cannot_run_local_inference(state):
    html=state.assets["index.html"].decode()
    assert 'data-inference="server"' in html and "connect-src 'self'" in html
    assert 'src="/server-prediction.js"' in html and "Server-side prediction" in html
    data=json.loads(state.assets["archive.js"][len(b"window.FOOTBOT_ARCHIVE="):-2])
    for model in [data["prediction"],*(item["model"] for item in data["domestic_predictions"].values())]:
        assert not {"weights","columns","head_to_head"} & set(model)
        assert all(value is None for value in model["teams"].values())
    assert 'id="pred-model"' in state.assets["predict.html"].decode()
    assert 'id="model-lab"' in state.assets["models.html"].decode()
    for file,ident in (("tactics.html","score-lab"),("tournaments.html","tournament-lab"),("monitoring.html","monitor-lab")):
        assert f'id="{ident}"' in state.assets[file].decode()
        assert 'src="/scenario-labs.js"' in state.assets[file].decode()
    assert "scenario-labs.js" in state.assets
    assert set(data["scenario_lab"])=={"intensities","trials","league_seasons","goal_reports","tournament_defaults","tournament_clubs"}
    assert set(data["model_lab"])==set(state.models)
    for lab in data["model_lab"].values():
        assert set(lab["models"])=={"logistic","boosted","ensemble"}
        for model in lab["models"].values():
            assert not {"weights","columns","boost","boost_weight","head_to_head"}&set(model)
            assert all(v is None for v in model["teams"].values())
    manifest=json.loads(state.assets["build-manifest.json"])
    assert manifest["inference"]=="server" and manifest["api_version"]==public_api.API_VERSION
    assert set(manifest["files"])==set(state.assets)-{"build-manifest.json"}
    for name,entry in manifest["files"].items():
        assert entry=={"bytes":len(state.assets[name]),"sha256":hashlib.sha256(state.assets[name]).hexdigest()}


def test_distinct_workspace_pages_and_navigation(state):
    from html.parser import HTMLParser
    from src.public_views import NAV, LEAGUES

    class View(HTMLParser):
        def __init__(self, html):
            super().__init__(); self.ids=[]; self.links=[]; self.active=[]; self.scripts=[]; self.page={}
            self.feed(html)
        def handle_starttag(self, tag, attrs):
            attrs=dict(attrs)
            if "id" in attrs: self.ids.append(attrs["id"])
            if tag=="html": self.page=attrs
            if tag=="a" and attrs.get("href", "").startswith("/"):
                self.links.append(attrs["href"])
                if attrs.get("aria-current")=="page": self.active.append(attrs["href"])
            if tag=="script": self.scripts.append(attrs.get("src"))

    panels={"/predict":{"predict"},"/models":{"model-lab","performance"},"/teams":{"team-intelligence"},
            "/tactics":{"score-lab"},"/tournaments":{"tournament-lab"},"/monitoring":{"monitor-lab"},
            "/fixtures":{"fixtures"},"/champions-league":{"season","results","compare","champions"},
            **{f"/leagues/{code}":{"leagues"} for code in LEAGUES},"/":set(),"/leagues":set()}
    all_panels=set.union(*panels.values())
    assert set(panels)==set(public_guard.PAGE_PATHS)
    app=service(state)
    async def run():
        for path,name in public_guard.PAGE_PATHS.items():
            status,headers,body=await request(app,path)
            assert status==200 and headers[b"content-type"].startswith(b"text/html")
            view=View(body.decode())
            assert len(view.ids)==len(set(view.ids))
            assert set(view.ids)&all_panels==panels[path]
            assert view.page["data-inference"]=="server" and view.page["data-workspace"]
            assert view.active==["/leagues" if path.startswith("/leagues/") else path]
            assert set(NAV)<=set(view.links)<=set(public_guard.PAGE_PATHS)
            assert all(s in public_guard.ASSET_PATHS for s in view.scripts)
            assert ("/scenario-labs.js" in view.scripts)==(path in ("/tactics","/tournaments","/monitoring"))
            if path in ("/","/leagues"):
                assert {f"/leagues/{code}" for code in LEAGUES}<=set(view.links)
            if path.startswith("/leagues/"):
                assert view.page["data-league"]==path.rsplit("/",1)[-1]
            assert (await request(app,path,method="HEAD"))[0]==200
        for path in ("/leagues/unknown","/leagues/en/","/predict.html","/admin","/api/live","/src/public_views.py"):
            assert (await request(app,path))[0]==403
    asyncio.run(run())


def test_competition_team_intelligence_api_and_browser_contract(state):
    app=service(state)
    async def run():
        cases=[]
        for code,item in state.models.items():
            model=item["model"]; home,away=list(model["teams"])[:2]
            selection={"competition":code,"home":home,"away":away}
            status,_,body=await request(app,"/api/public/team-intelligence",params=selection)
            assert status==200
            result=json.loads(body)
            assert result["home_context"]==model["teams"][home] and result["away_context"]==model["teams"][away]
            assert result["head_to_head"]==meetings(model,home,away)
            assert set(r["club"] for r in result["ratings"])==set(model["teams"])
            assert all(set(r)=={"club","elo","games","last_seen"} for r in result["ratings"])
            assert [r["elo"] for r in result["ratings"]]==sorted((r["elo"] for r in result["ratings"]),reverse=True)
            assert (await request(app,"/api/public/team-intelligence",params={**selection,"away":home}))[0]==422
            assert (await request(app,"/api/public/team-intelligence",params={**selection,"away":"Unknown synthetic club"}))[0]==422
            cases.append({"selection":selection,"body":result,"model":{"teams":dict.fromkeys(model["teams"]),"snapshot_sha256":model["snapshot_sha256"],"data_as_of":model["data_as_of"]}})
        assert (await request(app,"/api/public/team-intelligence",params=cases[0]["selection"],method="POST"))[0]==403
        assert (await request(app,"/api/public/team-intelligence",params=cases[0]["selection"],headers=[(b"origin",b"https://evil.test")]))[0]==403
        return cases
    cases=asyncio.run(run())
    node=shutil.which("node")
    if not node: pytest.skip("Node.js required for team intelligence browser contract")
    script=r'''
const assert=require('node:assert/strict');
const client=require(process.argv[1]);
const cases=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
(async()=>{for(const {selection,body,model} of cases){
  const actual=await client.teamIntelligence(selection,model,new AbortController().signal,async(url,options)=>{
    const path=new URL(url,'https://test.invalid');assert.equal(path.pathname,'/api/public/team-intelligence');
    for(const [k,v] of Object.entries(selection))assert.equal(path.searchParams.get(k),v);
    assert.equal(options.credentials,'omit');assert.equal(options.redirect,'error');
    return {ok:true,headers:{get:()=> 'application/json'},json:async()=>body};
  });assert.deepEqual(actual,body);
  assert.throws(()=>client.validateTeamIntelligence({...body,snapshot_sha256:'wrong'},selection,model));
  assert.throws(()=>client.validateTeamIntelligence({...body,ratings:body.ratings.slice(1)},selection,model));
  assert.throws(()=>client.validateTeamIntelligence({...body,ratings:[...body.ratings.slice(1),body.ratings[1]]},selection,model));
}})().catch(e=>{console.error(e);process.exitCode=1});
'''
    adapter=Path(__file__).resolve().parents[1]/"web/showcase/server-prediction.js"
    subprocess.run([node,"-e",script,str(adapter)],input=json.dumps(cases),encoding="utf-8",check=True,timeout=30)


def test_model_lab_advanced_inference_and_validation_selection(state):
    app=service(state)
    async def run():
        for code,lab in state.model_lab.items():
            models=lab["models"]
            assert lab["recommended"]==min(models,key=lambda k:models[k]["report"]["validation"]["log_loss"])
            assert models["boosted"]["boost"]["stumps"]
            assert models["ensemble"]["boost_weight"] in (.25,.5,.75)
            status,_,body=await request(app,"/api/public/model-lab",params={"competition":code})
            assert status==200 and json.loads(body)["recommended"]==lab["recommended"]
            home,away=list(models["logistic"]["teams"])[-2:]
            for neutral in ("false","true"):
                for mode in ("standard","decisive"):
                    predictions={}
                    for key,model in models.items():
                        args={"competition":code,"home":home,"away":away,"model":key,"neutral":neutral,"mode":mode}
                        status,_,body=await request(app,"/api/public/predict",params=args)
                        assert status==200
                        p=json.loads(body);probs=p["probabilities"]
                        assert p["model"]==key and p["model_version"]==model["version"] and p["snapshot_sha256"]==model["snapshot_sha256"]
                        assert sum(probs)==pytest.approx(1) and all(0<=v<=1 for v in probs)
                        assert all(probs[k]==pytest.approx(p["reference"][k]+sum(v["values"][k] for v in p["contributions"])) for k in range(3))
                        if mode=="decisive":
                            assert probs[1]==0
                        predictions[key]=probs
                        if neutral=="true":
                            status,_,body=await request(app,"/api/public/predict",params={**args,"home":away,"away":home})
                            assert status==200 and json.loads(body)["probabilities"]==pytest.approx(probs[::-1])
                    assert predictions["boosted"]!=pytest.approx(predictions["logistic"])
                    if mode=="standard":
                        w=models["ensemble"]["boost_weight"]
                        assert predictions["ensemble"]==pytest.approx([(1-w)*a+w*b for a,b in zip(predictions["logistic"],predictions["boosted"])])
            assert (await request(app,"/api/public/predict",params={"competition":code,"home":home,"away":away,"model":"private-xgboost"}))[0]==422
    asyncio.run(run())


def test_scenario_routes_and_snapshot_budgets(state):
    app=service(state)
    async def run():
        for code,item in state.models.items():
            model=item["model"];h,a=list(model["teams"])[:2]
            params={"competition":code,"home":h,"away":a,"neutral":"true","home_intensity":"120","away_intensity":"80"}
            status,_,body=await request(app,"/api/public/score-scenario",params=params)
            assert status==200
            p=json.loads(body);assert p["home"]==h and p["snapshot_sha256"]==model["snapshot_sha256"]
            assert sum(p["probabilities"])==pytest.approx(1) and p["evaluation"]["matches"]==model["report"]["test"]["matches"]
            assert sum(v["probability"] for v in p["top_scorelines"])+p["other_score_probability"]==pytest.approx(1)
            status,_,body=await request(app,"/api/public/score-scenario",params={**params,"home":a,"away":h,"home_intensity":"80","away_intensity":"120"})
            assert status==200 and json.loads(body)["probabilities"]==pytest.approx(p["probabilities"][::-1])
            for bad in ({"home_intensity":"-20"},{"away_intensity":"1000"},{"away":h},{"home":"unknown"},{"neutral":"yes"}):
                assert (await request(app,"/api/public/score-scenario",params={**params,**bad}))[0]==422
            status,_,body=await request(app,"/api/public/monitoring",params={"competition":code})
            report=json.loads(body);assert status==200 and report["training_matches"]==model["report"]["train_matches"]
            assert sum(v["matches"] for v in report["seasons"])==model["report"]["test"]["matches"]
            assert all(0<=f["total_variation"]<=1 for v in report["seasons"] for f in v["feature_shift"])
        model=state.models["ucl"]["model"];snapshot=model["snapshot_sha256"]
        args={"clubs":"0,1,2,3","snapshot":snapshot,"trials":"250","seed":"0"}
        status,_,body=await request(app,"/api/public/knockout",params=args)
        assert status==200 and sum(r["champion"] for r in json.loads(body)["results"])==pytest.approx(1)
        assert (await request(app,"/api/public/knockout",params=args))[2]==body
        for bad in ({"clubs":"0,1,1,3"},{"clubs":"0,1,2,999"},{"trials":"100000"},{"seed":"4294967296"},{"snapshot":"old"}):
            assert (await request(app,"/api/public/knockout",params={**args,**bad}))[0]==422
        season=next(iter(state.league_schedules));args={"season":season,"snapshot":snapshot,"trials":"250","seed":"42"}
        status,_,body=await request(app,"/api/public/league-simulation",params=args)
        result=json.loads(body);assert status==200 and len(result["results"])==36 and result["fixtures"]==144
        assert sum(v["top8"] for v in result["results"])==pytest.approx(8)
        assert sum(v["playoff"] for v in result["results"])==pytest.approx(16)
        assert all(v["top8"]+v["playoff"]+v["eliminated"]==pytest.approx(1) for v in result["results"])
        assert (await request(app,"/api/public/league-simulation",params={**args,"season":"2023-24"}))[0]==422
        assert (await request(app,"/api/public/league-simulation",params={**args,"trials":"1001"}))[0]==422
        # Valid and invalid simulations share the dedicated 12/minute peer budget.
        for _ in range(2): assert (await request(app,"/api/public/league-simulation",params=args))[0]==200
        assert (await request(app,"/api/public/league-simulation",params=args))[0]==429
        assert (await request(app,"/readyz"))[0]==200
    asyncio.run(run())


def test_scenario_browser_controls_and_connection_failure(state):
    """Drive actual controls against real ASGI payloads, without an HTTP listener."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js required for scenario browser contract")
    catalog = json.loads(state.assets["archive.js"][len(b"window.FOOTBOT_ARCHIVE="):-2])
    meta = catalog["scenario_lab"]
    html = "\n".join(state.assets[name].decode() for name in ("tactics.html","tournaments.html","monitoring.html"))
    tags = dict((ident, tag) for tag, ident in re.findall(r'<(\w+)\b[^>]*\bid="([^"]+)"', html))
    app = service(state)

    async def cases():
        payloads = []
        async def collect(path, params):
            status, _, body = await request(app, path, params=params)
            assert status == 200, (path, status)
            payloads.append({"path":path,"params":params,"body":json.loads(body)})
        for code, item in state.models.items():
            names = list(item["model"]["teams"])
            home, away = {"ucl":("Real Madrid","Liverpool"),"en":("Arsenal FC","Liverpool FC")}.get(code,names[:2])
            for intensity in ([100,120] if code=="ucl" else [100]):
                await collect("/api/public/score-scenario",{"competition":code,"home":home,"away":away,"neutral":"false","home_intensity":str(intensity),"away_intensity":"100"})
            await collect("/api/public/monitoring",{"competition":code})
        snapshot = catalog["prediction"]["snapshot_sha256"]
        for size in (4,8,16):
            ids = ",".join(str(meta["tournament_clubs"].index(c)) for c in meta["tournament_defaults"][str(size)])
            await collect("/api/public/knockout",{"clubs":ids,"snapshot":snapshot,"trials":"1000","seed":"42"})
        for option in meta["league_seasons"]:
            await collect("/api/public/league-simulation",{"season":option["season"],"snapshot":snapshot,"trials":"1000","seed":"42"})
        return payloads

    script = r'''
const assert=require('node:assert/strict');const root=process.argv[1];
const {catalog,tags,payloads}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const ids=new Map();
class Element {
  constructor(tag){this.tag=tag;this.value='';this.children=[];this.hidden=false;this.disabled=false;this.checked=false;this.listeners={};}
  set id(value){ids.set(value,this);this._id=value;} get id(){return this._id;}
  replaceChildren(...children){this.children=[];this.value='';this.append(...children);}
  append(...children){this.children.push(...children);if(this.tag==='select'&&!this.value&&children[0]?.tag==='option')this.value=children[0].value;}
  addEventListener(name,fn){this.listeners[name]=fn;}
  setAttribute(){}
  trigger(name){assert.equal(typeof this.listeners[name],'function',`${this.id} ${name}`);this.listeners[name]();}
}
for(const [id,tag] of Object.entries(tags)){const item=new Element(tag);item.id=id;}
const $=id=>{assert(ids.has(id),`Missing HTML element ${id}`);return ids.get(id);};
$('tournament-format').value='knockout';$('tournament-size').value='8';$('tournament-seed').value='42';
global.document={documentElement:{dataset:{inference:'server'}},getElementById:$,createElement:tag=>new Element(tag)};
global.window={FOOTBOT_ARCHIVE:catalog,AbortController,FOOTBOT_SERVER:require(root+'/server-prediction.js')};
const key=(path,params)=>path+'?'+JSON.stringify(Object.entries(params).sort());
const lookup=new Map(payloads.map(p=>[key(p.path,p.params),p.body]));
let next='good',held=null;
const response=body=>({ok:true,headers:{get:()=> 'application/json'},json:async()=>body});
global.fetch=async(path,options)=>{
  assert(path.startsWith('/api/public/'));assert.equal(options.credentials,'omit');assert.equal(options.redirect,'error');assert.equal(options.cache,'no-store');
  if(next==='offline'){next='good';throw new TypeError('Failed to fetch');}
  const u=new URL(path,'http://127.0.0.1');const body=lookup.get(key(u.pathname,Object.fromEntries(u.searchParams)));
  assert(body,`Unexpected request ${path}`);
  if(next==='hold'){next='good';return new Promise(resolve=>{held={resolve:()=>resolve(response(body)),signal:options.signal};});}
  if(next==='wrong'){next='good';return response({...body,snapshot_sha256:'wrong'});}
  return response(body);
};
const flush=()=>new Promise(resolve=>setImmediate(resolve));
const select=(id,value,event='change')=>{$(id).value=String(value);$(id).trigger(event);};
async function run(prefix){$(prefix+'-run').trigger('click');await flush();assert.equal($(prefix+'-output').hidden,false,$(prefix+'-status').textContent);assert.match($(prefix+'-status').textContent,/Scenario ready/);}
(async()=>{
  require(root+'/scenario-labs.js');
  next='offline';$('score-run').trigger('click');await flush();assert.equal($('score-output').hidden,true);assert.match($('score-status').textContent,/keep its terminal running/);assert.equal($('score-run').disabled,false);
  await run('score');assert.equal($('score-lines').children.length,9);
  next='hold';$('score-run').trigger('click');assert.equal($('score-run').disabled,true);select('score-home-intensity',120);assert(held.signal.aborted);held.resolve();await flush();assert.equal($('score-output').hidden,true);
  next='wrong';$('score-run').trigger('click');await flush();assert.equal($('score-output').hidden,true);assert.match($('score-status').textContent,/did not match/);
  await run('score');select('score-home-intensity',100);
  for(const code of Object.keys(catalog.domestic_predictions)){select('score-competition',code);await run('score');}
  select('tournament-trials',1000,'input');
  for(const size of [4,8,16]){select('tournament-size',size);await run('tournament');assert.equal($('tournament-body').children.length,size);assert.equal($('sample-bracket').hidden,false);}
  select('tournament-format','league');
  for(const option of catalog.scenario_lab.league_seasons){select('tournament-season',option.season);await run('tournament');assert.equal($('tournament-body').children.length,36);assert.equal($('sample-bracket').hidden,true);}
  for(const code of ['ucl',...Object.keys(catalog.domestic_predictions)]){select('monitor-competition',code);await run('monitor');assert.equal($('monitor-models').children.length,3);assert.equal($('monitor-drift').children.length,5);}
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
    root = Path(__file__).resolve().parents[1]/"web/showcase"
    subprocess.run([node,"-e",script,str(root)], input=json.dumps({"catalog":catalog,"tags":tags,"payloads":asyncio.run(cases())}), encoding="utf-8", check=True, timeout=30)


def test_browser_adapter_accepts_real_server_payloads_and_rejects_invalid_ones(state):
    node=shutil.which("node")
    if not node:
        pytest.skip("Node.js required for server/browser contract")
    app=service(state)
    async def cases():
        items=[]
        for code,lab in state.model_lab.items():
            for key,model in lab["models"].items():
                home,away=list(model["teams"])[-2:]
                for neutral in (False,True):
                    for mode in ("standard","decisive"):
                        selection={"competition":code,"home":home,"away":away,"neutral":neutral,"mode":mode}
                        if key!="logistic": selection["model"]=key
                        status,_,body=await request(app,"/api/public/predict",params={**selection,"neutral":str(neutral).lower()})
                        assert status==200
                        items.append({"selection":selection,"model":{key:model[key] for key in ("version","snapshot_sha256","data_as_of","classes","features","report")},"body":json.loads(body)})
        return items
    script=r'''
const assert=require('node:assert/strict');
const client=require(process.argv[1]);
const cases=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
(async()=>{
  for (const {selection,model,body} of cases) {
    const controller=new AbortController();
    const result=await client.predict(selection,model,controller.signal,async(url,options)=>{
      const request=new URL(url,'https://test.invalid');
      assert.equal(request.pathname,'/api/public/predict');
      for (const [k,v] of Object.entries(selection)) assert.equal(request.searchParams.get(k),String(v));
      assert.equal(options.credentials,'omit'); assert.equal(options.redirect,'error'); assert.equal(options.signal,controller.signal);
      return {ok:true,headers:{get:()=> 'application/json'},json:async()=>body};
    });
    assert.deepEqual(result.probabilities,body.probabilities);
    assert.deepEqual(result.explanation.contributions,body.contributions);
    assert.deepEqual(result.contexts[selection.home],body.home_context);
    assert.equal(result.meetings.homeWins,body.head_to_head.home_wins);
    assert.throws(()=>client.validate({...body,home:'Wrong club'},selection,model));
    assert.throws(()=>client.validate({...body,snapshot_sha256:'wrong'},selection,model));
    assert.throws(()=>client.validate({...body,model:'wrong-model'},selection,model));
    assert.throws(()=>client.validate({...body,model:undefined},selection,model));
    assert.throws(()=>client.validate({...body,probabilities:[1,1,0]},selection,model));
    assert.throws(()=>client.validate({...body,contributions:[]},selection,model));
    assert.throws(()=>client.validate({...body,head_to_head:null},selection,model));
    await assert.rejects(client.predict(selection,model,controller.signal,async()=>({ok:false,status:429})),/limit/);
    await assert.rejects(client.predict(selection,model,controller.signal,async()=>({ok:true,headers:{get:()=> 'text/html'}})),/Unexpected/);
  }
})().catch(e=>{console.error(e);process.exitCode=1});
'''
    adapter=Path(__file__).resolve().parents[1]/"web/showcase/server-prediction.js"
    subprocess.run([node,"-e",script,str(adapter)],input=json.dumps(asyncio.run(cases())),encoding="utf-8",check=True,timeout=30)


def test_hosted_ui_aborts_stale_predictions_and_never_falls_back(state):
    node=shutil.which("node")
    if not node:
        pytest.skip("Node.js required for hosted UI lifecycle test")
    catalog=json.loads(state.assets["archive.js"][len(b"window.FOOTBOT_ARCHIVE="):-2])
    offline_models={code:item["model"] for code,item in state.models.items()}
    app=service(state)
    async def responses():
        output={}
        for code,home,away in [("ucl","Real Madrid","Liverpool"),("en","Arsenal FC","Liverpool FC")]:
            status,_,body=await request(app,"/api/public/predict",params={"competition":code,"home":home,"away":away})
            assert status==200
            output[code]=json.loads(body)
        return output
    script=r'''
const assert=require('node:assert/strict');
const {catalog,responses,offline_models}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
const root=process.argv[1];
const engine=require(root+'/prediction.js');
const adapter=require(root+'/server-prediction.js');
const elements=new Map();
class Element {
  constructor(tag='div') {this.tag=tag;this.hidden=true;this.value='';this.children=[];this.listeners={};this.classList={toggle(){}};}
  replaceChildren(...children){this.children=children;if(children[0]?.tag==='option')this.value=children[0].value;}
  append(...children){this.children.push(...children);}
  addEventListener(name,fn){this.listeners[name]=fn;}
  setAttribute(){}
  querySelector(){return new Element('option');}
  trigger(event){this.listeners[event]();}
}
const $=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id);};
global.document={documentElement:{dataset:{inference:'server'}},getElementById:$,createElement:tag=>new Element(tag)};
$('pred-mode').value='standard';$('pred-neutral').checked=false;$('pred-explain-outcome').value='favorite';$('fixtures-mode').value='standard';$('performance-mode').value='standard';
const requests=[];
const fixtureRequests=[], stamp=t=>new Date(t).toISOString().replace(/\.\d+Z$/,'Z'), initialTime=Date.now();
const observed=stamp(initialTime), future=stamp(initialTime+86400000);
const linked={id:123,home:'Real Madrid CF',away:'Liverpool FC',status:'TIMED',kickoff_utc:future,archive_link:{home:'Real Madrid',away:'Liverpool',data_as_of:catalog.prediction.data_as_of}};
const unknown={...linked,id:124,home:'Unknown Club',archive_link:null};
const schedule={enabled:true,source:'football-data.org',attribution:'Football data provided by the Football-Data.org API',window_days:7,refresh_minutes:15,competitions:Object.fromEntries(['ucl','en','es','de','it','fr'].map(code=>[code,{state:'fresh',observed_at:observed,matches:code==='ucl'?[linked,unknown]:[]}]))};
let ageTick;global.setInterval=fn=>{ageTick=fn;return 1;};
global.window={FOOTBOT_ARCHIVE:catalog,FOOTBOT_PREDICT:{wholePercent:engine.wholePercent},FOOTBOT_SERVER:{predict(selection,model,signal){return new Promise((resolve,reject)=>requests.push({selection,model,signal,resolve,reject}));},fixtures(){return Promise.resolve(schedule);},fixturePrediction(code,match,observedAt,mode,model,signal){return new Promise((resolve,reject)=>fixtureRequests.push({code,match,observedAt,mode,model,signal,resolve,reject}));}}};
const flush=()=>new Promise(resolve=>setImmediate(resolve));
const finish=index=>{const r=requests[index];r.resolve(adapter.validate(responses[r.selection.competition],r.selection,r.model));};
(async()=>{
  require(root+'/app.js');
  assert.equal(requests.length,1); assert.equal($('pred-result').hidden,true);
  assert.match($('pred-source').textContent,/calculating/);
  await flush();
  assert.equal($('performance-body').children.length,6);
  assert.equal($('performance-body').children[0].children[2].textContent,String(catalog.prediction.report.test.matches));
  $('performance-mode').value='decisive';$('performance-mode').trigger('change');
  assert.equal($('performance-body').children[0].children[2].textContent,String(catalog.prediction.report.decisive_test.matches));
  assert.match($('performance-scope').textContent,/non-draw/);
  const first=$('fixtures-list').children[0], missing=$('fixtures-list').children[1];
  assert.match(missing.children[4].children[0].textContent,/schedule only/);
  first.children[4].children[0].trigger('click');
  assert.equal(fixtureRequests.length,1);assert.equal(fixtureRequests[0].match.id,123);
  assert.equal(first.children[5].hidden,false);
  $('fixtures-mode').value='decisive';$('fixtures-mode').trigger('change');
  assert.equal(fixtureRequests[0].signal.aborted,true);assert.equal(first.children[5].hidden,true);
  fixtureRequests[0].resolve(adapter.validate(responses.ucl,{competition:'ucl',home:'Real Madrid',away:'Liverpool',neutral:false,mode:'standard'},catalog.prediction));await flush();assert.equal(first.children[5].hidden,true);
  $('fixtures-mode').value='standard';$('fixtures-mode').trigger('change');
  const refreshed=$('fixtures-list').children[0];refreshed.children[4].children[0].trigger('click');
  fixtureRequests[1].resolve(adapter.validate(responses.ucl,{competition:'ucl',home:'Real Madrid',away:'Liverpool',neutral:false,mode:'standard'},catalog.prediction));await flush();
  assert.match(refreshed.children[5].children[0].textContent,/Historical-model estimate/);
  assert.equal(refreshed.children[5].children[1].children.length,3);
  assert.match(refreshed.children[5].children[2].textContent,/days old/);
  const normalNow=Date.now;Date.now=()=>initialTime+16*60000;ageTick();Date.now=normalNow;
  assert.equal(refreshed.children[5].hidden,true);
  assert.match($('fixtures-list').children[0].children[4].children[0].textContent,/Refresh schedule/);
  $('pred-competition').value='en';$('pred-competition').trigger('change');
  assert.equal(requests.length,2);assert.equal(requests[0].signal.aborted,true);
  finish(1);await flush();assert.equal($('pred-result').hidden,false);
  assert.match($('pred-home-label').textContent,/Arsenal/); assert.match($('pred-source').textContent,/FastAPI/);
  finish(0);await flush();assert.match($('pred-home-label').textContent,/Arsenal/);
  $('pred-explain-outcome').value='2';$('pred-explain-outcome').trigger('change'); assert.equal(requests.length,2);
  $('pred-competition').value='ucl';$('pred-competition').trigger('change');
  requests[2].reject(new Error('Synthetic API failure'));await flush();
  assert.equal($('pred-result').hidden,true);assert.equal($('pred-retry').hidden,false);assert.match($('pred-error').textContent,/Synthetic API failure/);
  $('pred-retry').trigger('click');assert.equal(requests.length,4);finish(3);await flush();
  assert.equal($('pred-result').hidden,false);assert.equal($('pred-retry').hidden,true);assert.match($('pred-home-label').textContent,/Real Madrid/);
  $('pred-away').value=$('pred-home').value;$('pred-away').trigger('change');
  assert.equal(requests.length,4); assert.equal($('pred-result').hidden,true);assert.match($('pred-error').textContent,/different clubs/);
  // Reload the same UI in Pages mode: no server client, original fitted weights.
  elements.clear();document.documentElement.dataset={};$('pred-mode').value='standard';$('pred-explain-outcome').value='favorite';$('pred-neutral').checked=false;
  catalog.prediction=offline_models.ucl;
  for (const [code,item] of Object.entries(catalog.domestic_predictions)) item.model=offline_models[code];
  global.window={FOOTBOT_ARCHIVE:catalog,FOOTBOT_PREDICT:engine};
  delete require.cache[require.resolve(root+'/app.js')];require(root+'/app.js');
  assert.equal($('pred-result').hidden,false);assert.match($('pred-source').textContent,/Browser-only/);
  $('pred-mode').value='decisive';$('pred-mode').trigger('change');
  assert.equal($('pred-draw-card').hidden,true);assert.equal(Number.parseInt($('pred-home-p').textContent)+Number.parseInt($('pred-away-p').textContent),100);
  assert.equal(requests.length,4);
})().catch(e=>{console.error(e);process.exitCode=1});
'''
    root=Path(__file__).resolve().parents[1]/"web/showcase"
    subprocess.run([node,"-e",script,str(root)],input=json.dumps({"catalog":catalog,"responses":asyncio.run(responses()),"offline_models":offline_models}),encoding="utf-8",check=True,timeout=30)


def test_read_only_routes_and_all_six_server_predictions(state):
    app=service(state)
    async def run():
        code,_,body=await request(app,"/api/public/competitions")
        competitions=json.loads(body)["competitions"]
        assert code==200 and {c["code"] for c in competitions}=={"ucl","en","es","de","it","fr"}
        assert all(c["license"]=="CC0-1.0" for c in competitions)
        code,_,body=await request(app,"/api/public/status")
        assert code==200 and json.loads(body)["live"] is False
        for c in competitions:
            comp=c["code"]
            model=state.models[comp]["model"]
            # Pick an actual pair to test orientation of the historical aggregate.
            home,group=next(iter(model["head_to_head"].items()))
            away=next(iter(group))
            for neutral in (False,True):
                for mode in ("standard","decisive"):
                    code,_,body=await request(app,"/api/public/predict",params={"competition":comp,"home":home,"away":away,"neutral":str(neutral).lower(),"mode":mode})
                    assert code==200
                    result=json.loads(body)
                    expected=forecast(model,home,away,neutral)
                    assert result["standard_probabilities"]==pytest.approx(expected)
                    assert result["probabilities"]==pytest.approx(winner_only(expected) if mode=="decisive" else expected)
                    assert result["head_to_head"]==meetings(model,home,away)
                    assert result["home_context"]==model["teams"][home]
                    assert len(result["contributions"])==5
                    for k in range(3):
                        assert result["reference"][k]+sum(v["values"][k] for v in result["contributions"])==pytest.approx(result["probabilities"][k],abs=1e-12)
                    if mode=="decisive":
                        assert result["probabilities"][1]==0 and result["conditional_note"]
            code,_,body=await request(app,"/api/public/model",params={"competition":comp})
            assert code==200 and json.loads(body)["report"]==model["report"]
            code,_,body=await request(app,"/api/public/team",params={"competition":comp,"club":home})
            assert code==200 and json.loads(body)["context"]==model["teams"][home]
        code,_,body=await request(app,"/api/public/season",params={"season":"2025-26"})
        assert code==200 and json.loads(body)["summary"]["champion"]=="Paris Saint-Germain"
        code,_,body=await request(app,"/api/public/league-season",params={"competition":"en","season":"2024-25"})
        assert code==200 and json.loads(body)["matches"]==380
        assert json.loads(body)["standings"][0]["club"]=="Liverpool FC"
        assert (await request(app,"/api/public/league-season",params={"competition":"ucl","season":"2024-25"}))[0]==422
        code,_,body=await request(app,"/api/public/fixtures")
        assert code==200 and not json.loads(body)["enabled"]
        assert all(v["state"]=="disabled" and not v["matches"] for v in json.loads(body)["competitions"].values())
        assert (await request(app,"/api/public/fixtures",params={"url":"https://example.invalid"}))[0]==422
    asyncio.run(run())


def test_explanation_neutral_swap_and_conditional_symmetry(state):
    model=state.models["ucl"]["model"]
    for decisive in (False,True):
        a=explanation(model,"Real Madrid","Liverpool",True,decisive)
        b=explanation(model,"Liverpool","Real Madrid",True,decisive)
        assert a["probabilities"]==pytest.approx(list(reversed(b["probabilities"])))
        for left,right in zip(a["contributions"],b["contributions"],strict=True):
            assert left["values"]==pytest.approx(list(reversed(right["values"])),abs=1e-12)
        assert a["contributions"][1]["values"]==pytest.approx([0,0,0],abs=1e-12)
    h=meetings(model,"Real Madrid","Liverpool")
    r=meetings(model,"Liverpool","Real Madrid")
    assert h["home_wins"]==r["away_wins"] and h["away_goals"]==r["home_goals"]
    assert meetings(model,"1. FC Union Berlin","1899 Hoffenheim")["played"]==0


def test_fixture_linked_predictions_bind_fresh_observation_and_archive_models(state, monkeypatch):
    app=service(state)
    now=datetime(2027,1,2,12,tzinfo=timezone.utc)
    clock=[now]
    monkeypatch.setattr(public_fixtures,"utc_now",lambda:clock[0])
    feed=public_fixtures.FixtureFeed("synthetic-provider-test-only")
    app.app.state.fixtures=feed
    observed=public_fixtures.stamp(now)
    inputs={code:list(item["model"]["teams"])[:2] for code,item in state.models.items()}
    inputs["ucl"]=["Real Madrid CF","Liverpool FC"]
    def item(ident, home, away, kickoff=now+timedelta(days=1)):
        return {"id":ident,"home":home,"away":away,"kickoff_utc":public_fixtures.stamp(kickoff),"status":"TIMED"}
    for code,pair in inputs.items():
        rows=[item(1,*pair),item(2,pair[0],"Unseen synthetic club"),item(3,pair[0],pair[1],now-timedelta(minutes=1))]
        if code=="ucl": rows.append(item(4,"Real Madrid CF","Real Madrid"))
        feed._snapshots[code]=(now,rows)
    path="/api/public/fixture-predict"
    async def run():
        status,_,body=await request(app,"/api/public/fixtures")
        schedule=json.loads(body)
        assert status==200 and schedule["enabled"]
        browser_cases=[]
        for code,group in schedule["competitions"].items():
            model=state.models[code]["model"]
            match=group["matches"][0]
            link=match["archive_link"]
            assert group["state"]=="fresh" and group["observed_at"]==observed
            assert link["home"] in model["teams"] and link["away"] in model["teams"] and link["data_as_of"]==model["data_as_of"]
            assert group["matches"][1]["archive_link"] is None
            assert 3 not in [m["id"] for m in group["matches"]]
            if code=="ucl":
                assert (link["home"],link["away"])==("Real Madrid","Liverpool")
                assert group["matches"][2]["archive_link"] is None
            params={"competition":code,"fixture_id":"1","observed_at":observed}
            for mode in ("standard","decisive"):
                status,_,body=await request(app,path,params={**params,"mode":mode})
                result=json.loads(body)
                assert status==200 and result["fixture"]==match and result["observed_at"]==observed and result["neutral"] is False
                ordinary=json.loads((await request(app,"/api/public/predict",params={"competition":code,"home":link["home"],"away":link["away"],"mode":mode}))[2])
                assert result["model"]==ordinary["model"]=="logistic"
                assert all(result[k]==v for k,v in ordinary.items())
                assert result["forecast_type"]=="fixture-linked historical scenario"
                browser_cases.append({"code":code,"match":match,"observed":observed,"mode":mode,"model":model,"body":result})
            assert (await request(app,path,params={**params,"fixture_id":"2"}))[0]==422
            assert (await request(app,path,params={**params,"fixture_id":"3"}))[0]==404
            assert (await request(app,path,params={**params,"fixture_id":"99999"}))[0]==404
        base={"competition":"ucl","fixture_id":"1","observed_at":observed}
        for change in ({"fixture_id":"01"},{"fixture_id":"9007199254740992"},{"fixture_id":"-1"},{"mode":"penalties"},{"competition":"unknown"},{"observed_at":"now"},{"home":"Real Madrid"}):
            assert (await request(app,path,params={**base,**change}))[0]==422
        assert (await request(app,path,params={**base,"fixture_id":"4"}))[0]==422
        assert (await request(app,path,params={**base,"observed_at":"2027-01-02T11:59:59Z"}))[0]==409
        assert (await request(app,path,params=base,method="POST"))[0]==403
        assert (await request(app,path,params=base,headers=[(b"origin",b"https://evil.test")]))[0]==403
        feed._failed.add("ucl")
        assert (await request(app,path,params=base))[0]==409
        feed._failed.clear();clock[0]=now+timedelta(minutes=15)
        assert (await request(app,path,params=base))[0]==409
        clock[0]=now+timedelta(hours=1)
        assert (await request(app,path,params=base))[0]==409
        app.app.state.fixtures=public_fixtures.FixtureFeed()
        assert (await request(app,path,params=base))[0]==409
        return schedule,browser_cases
    schedule,cases=asyncio.run(run())
    node=shutil.which("node")
    if not node:
        return
    script=r'''
const assert=require('node:assert/strict');const c=require(process.argv[1]);
const {schedule,cases}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
assert.equal(c.validateFixtures(schedule).enabled,true);
assert.throws(()=>c.validateFixtures({...schedule,competitions:{...schedule.competitions,ucl:{...schedule.competitions.ucl,matches:[{...schedule.competitions.ucl.matches[0],archive_link:{home:'X',away:'X',data_as_of:'2025-01-01'}}]}}}));
(async()=>{for(const {code,match,observed,mode,model,body} of cases){
  const signal=new AbortController().signal;
  const response=payload=>({ok:true,headers:{get:()=> 'application/json'},json:async()=>payload});
  const result=await c.fixturePrediction(code,match,observed,mode,model,signal,async(url,options)=>{
    const u=new URL(url,'https://example.invalid');assert.equal(u.pathname,'/api/public/fixture-predict');
    assert.deepEqual(Object.fromEntries(u.searchParams),{competition:code,fixture_id:String(match.id),observed_at:observed,mode});
    assert.equal(options.signal,signal);assert.equal(options.credentials,'omit');assert.equal(options.redirect,'error');return response(body);
  });
  assert.deepEqual(result.probabilities,body.probabilities);
  for(const bad of [{...body,observed_at:'wrong'},{...body,fixture:{...body.fixture,id:999}},{...body,fixture:{...body.fixture,kickoff_utc:'wrong'}},{...body,forecast_type:'live'},{...body,snapshot_sha256:'wrong'},{...body,model:'boosted'},{...body,model:undefined}])
    await assert.rejects(c.fixturePrediction(code,match,observed,mode,model,signal,async()=>response(bad)));
  await assert.rejects(c.fixturePrediction(code,match,observed,mode,model,signal,async()=>({ok:false,status:409})),/snapshot changed/);
}})().catch(e=>{console.error(e);process.exitCode=1});
'''
    adapter=Path(__file__).resolve().parents[1]/"web/showcase/server-prediction.js"
    subprocess.run([node,"-e",script,str(adapter)],input=json.dumps({"schedule":schedule,"cases":cases}),encoding="utf-8",check=True,timeout=30)


def test_server_explanation_matches_independent_permutation_oracle(state):
    for item in state.models.values():
        model=item["model"]
        h,a=sorted(model["teams"],key=lambda club:model["teams"][club]["elo"])[-2:]
        x=features(model["teams"][h],model["teams"][a],False)
        for decisive in (False,True):
            def evaluate(v):
                p=predict_probabilities(model["weights"],model["columns"],v)
                return winner_only(p) if decisive else p
            base=evaluate([1.,0.,0.,0.,0.,0.])
            expected=[[0.]*3 for _ in range(5)]
            for order in permutations(range(5)):
                current=[1.,0.,0.,0.,0.,0.]
                prev=base
                for j in order:
                    current[j+1]=x[j+1]
                    after=evaluate(current)
                    for k in range(3):
                        expected[j][k]+=(after[k]-prev[k])/120
                    prev=after
            result=explanation(model,h,a,False,decisive)
            for j,contribution in enumerate(result["contributions"]):
                assert contribution["values"]==pytest.approx(expected[j],abs=1e-12)


def test_public_api_rejects_unknown_routes_methods_origins_and_bodies(state):
    app=service(state)
    async def run():
        for path in ("/admin","/docs","/openapi.json","/.env.local","/static/.env.local","/api/live","/api/live/sync", "/api/fixtures","/api/pipeline","/api/health", "/api/predict", "/data/public_domestic/en.json", "/../src/public_api.py"):
            assert (await request(app,path))[0]==403
        for method in ("POST","PUT","PATCH","DELETE","OPTIONS","HEAD"):
            assert (await request(app,"/api/public/predict",method=method))[0]==403
        assert (await request(app,"/api/public/status",peer="198.51.100.1",headers=[(b"x-forwarded-for",b"127.0.0.1")]))[0]==403
        assert (await request(app,"/",host=b"example.net"))[0]==403
        for headers in ([(b"origin",b"https://evil.test")],[(b"referer",b"https://evil.test/path")],[(b"sec-fetch-site",b"cross-site")]):
            assert (await request(app,"/api/public/status",headers=headers))[0]==403
        for headers in ([(b"content-length",b"1")],[(b"transfer-encoding",b"chunked")],[(b"content-encoding",b"gzip")],[(b"host",b"127.0.0.1:8014"),(b"host",b"evil.test")]):
            assert (await request(app,"/api/public/status",headers=headers))[0]==400
        assert (await request(app,"/api/public/model",query=b"x"*2049))[0]==414
        for q in (b"competition=ucl&competition=en", b"competition=ucl&extra=true", b"competition=%FF",b"competition=%zz",b"competition",b"competition=%00",b"competition=",b"competition=bad"):
            code,headers,body=await request(app,"/api/public/model",query=q)
            assert code==422 and b"access-control-allow-origin" not in headers
        for p in ({"competition":"ucl","home":"Real Madrid","away":"Real Madrid"}, {"competition":"ucl","home":"Arsenal","away":"x"}, {"competition":"en","home":"Arsenal FC","away":"Liverpool FC","neutral":"yes"}, {"competition":"ucl","home":"Real Madrid","away":"Liverpool","mode":"penalties"}):
            assert (await request(app,"/api/public/predict",params=p))[0]==422
        code,_,body=await request(app,"/api/public/team",params={"competition":"ucl","club":"synthetic-<script>"})
        assert code==422 and b"<script>" not in body
    asyncio.run(run())


def test_hosted_mode_host_origin_and_rate_budget(state,monkeypatch):
    env={"RENDER":"true","PORT":"10000","RENDER_EXTERNAL_HOSTNAME":"footbot-test.onrender.com"}
    app=service(state,public_api.launch_config(True,env))
    host=b"footbot-test.onrender.com"
    monkeypatch.setattr(public_guard,"PEER_BUDGET",2)
    async def run():
        code,headers,_=await request(app,"/readyz",host=host,peer="198.51.100.2")
        assert code==200 and headers[b"strict-transport-security"]==b"max-age=31536000"
        assert (await request(app,"/api/public/status",host=host,peer="198.51.100.2",headers=[(b"origin",b"https://footbot-test.onrender.com")]))[0]==200
        code,_,_=await request(app,"/api/public/status",host=host,peer="198.51.100.2")
        assert code==200
        code,headers,_=await request(app,"/api/public/status",host=host,peer="198.51.100.2",headers=[(b"x-forwarded-for",b"1.2.3.4")])
        assert code==429 and headers[b"retry-after"]==b"60"
        assert (await request(app,"/readyz",host=host,peer="198.51.100.2"))[0]==200
        assert (await request(app,"/api/public/status",host=b"other.onrender.com",peer="198.51.100.2"))[0]==403
        app.window -= 61
        assert (await request(app,"/api/public/status",host=host,peer="198.51.100.2"))[0]==200
    asyncio.run(run())
