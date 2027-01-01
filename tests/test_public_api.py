import asyncio
import hashlib
import json
import shutil
import subprocess
from itertools import permutations
from pathlib import Path
from urllib.parse import urlencode

import pytest

from src import public_api, public_guard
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
            assert len(json.loads(body)["checks"])==8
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
    assert 'src="server-prediction.js"' in html and "Server-side prediction" in html
    data=json.loads(state.assets["archive.js"][len(b"window.FOOTBOT_ARCHIVE="):-2])
    for model in [data["prediction"],*(item["model"] for item in data["domestic_predictions"].values())]:
        assert not {"weights","columns","head_to_head"} & set(model)
        assert all(value is None for value in model["teams"].values())
    manifest=json.loads(state.assets["build-manifest.json"])
    assert manifest["inference"]=="server" and manifest["api_version"]==public_api.API_VERSION
    assert set(manifest["files"])==set(state.assets)-{"build-manifest.json"}
    for name,entry in manifest["files"].items():
        assert entry=={"bytes":len(state.assets[name]),"sha256":hashlib.sha256(state.assets[name]).hexdigest()}


def test_browser_adapter_accepts_real_server_payloads_and_rejects_invalid_ones(state):
    node=shutil.which("node")
    if not node:
        pytest.skip("Node.js required for server/browser contract")
    app=service(state)
    async def cases():
        items=[]
        for code,item in state.models.items():
            model=item["model"]
            home,away=list(model["teams"])[-2:]
            for neutral in (False,True):
                for mode in ("standard","decisive"):
                    selection={"competition":code,"home":home,"away":away,"neutral":neutral,"mode":mode}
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
$('pred-mode').value='standard';$('pred-neutral').checked=false;$('pred-explain-outcome').value='favorite';
const requests=[];
global.window={FOOTBOT_ARCHIVE:catalog,FOOTBOT_PREDICT:{wholePercent:engine.wholePercent},FOOTBOT_SERVER:{predict(selection,model,signal){return new Promise((resolve,reject)=>requests.push({selection,model,signal,resolve,reject}));}}};
const flush=()=>new Promise(resolve=>setImmediate(resolve));
const finish=index=>{const r=requests[index];r.resolve(adapter.validate(responses[r.selection.competition],r.selection,r.model));};
(async()=>{
  require(root+'/app.js');
  assert.equal(requests.length,1); assert.equal($('pred-result').hidden,true);
  assert.match($('pred-source').textContent,/calculating/);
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
