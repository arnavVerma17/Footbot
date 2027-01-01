import asyncio
import json
from itertools import permutations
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
            assert len(json.loads(body)["checks"])==7
            assert b"frame-ancestors 'none'" in headers[b"content-security-policy"]
            for path,name in public_guard.ASSET_PATHS.items():
                code,headers,body=await request(app,path)
                assert code==200 and body==state.assets[name]
                assert headers[b"x-content-type-options"]==b"nosniff" and headers[b"cache-control"]==b"no-store"
            assert {route.path for route in app.app.routes}==public_guard.GET_PATHS
        assert (await request(app,"/readyz"))[0]==503
    asyncio.run(run())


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
