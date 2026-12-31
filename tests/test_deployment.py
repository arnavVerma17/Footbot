import asyncio
import json

import pytest

from src import deployment
from src.release_check import check_artifacts


def test_launch_profiles_fail_closed():
    assert deployment.launch_config({}) == ("local", "127.0.0.1", 8000)
    assert deployment.launch_config({"FOOTBOT_MODE":"demo", "FOOTBOT_HOST":"0.0.0.0", "PORT":"9000"}) == ("demo", "0.0.0.0", 9000)
    for env in ({"FOOTBOT_MODE":"unknown"}, {"FOOTBOT_HOST":"0.0.0.0"},
                {"FOOTBOT_PORT":"9000"}, {"FOOTBOT_MODE":"demo", "FOOTBOT_PORT":"invalid"},
                {"FOOTBOT_MODE":"demo", "FOOTBOT_PORT":"65536"}):
        with pytest.raises(ValueError):
            deployment.launch_config(env)


async def request(application, path, method="GET", body=b"", headers=(), client=("127.0.0.1",12345), query=b"", chunks=None):
    messages=[]
    queue=list(chunks if chunks is not None else [{"type":"http.request","body":body,"more_body":False}])
    async def receive():
        return queue.pop(0) if queue else {"type":"http.disconnect"}
    async def send(message):
        messages.append(message)
    headers=list(headers)
    if not any(k.lower()==b"host" for k,_ in headers):
        headers.append((b"host",b"127.0.0.1:8000"))
    await application({"type":"http","asgi":{"version":"3.0"},"http_version":"1.1","method":method,
                       "scheme":"http","path":path,"raw_path":path.encode(),"query_string":query,"root_path":"",
                       "headers":list(headers),"client":client,"server":("127.0.0.1",8000)},receive,send)
    return messages[0]["status"],dict(messages[0]["headers"]),b"".join(m.get("body",b"") for m in messages[1:])


def test_real_prepared_artifacts_pass_offline():
    report=check_artifacts()
    assert report["ready"] and len(report["checks"])==13
    assert all(c["ready"] for c in report["checks"])


def test_demo_blocks_all_private_surfaces_and_never_starts_worker(monkeypatch):
    import app as server
    monkeypatch.setenv("FOOTBOT_MODE","demo")
    monkeypatch.setenv("FOOTBALL_DATA_TOKEN","synthetic-secret")
    monkeypatch.setenv("FOOTBOT_PIPELINE_ENABLED","true")
    monkeypatch.setenv("FOOTBOT_PIPELINE_AUTO_FORECAST","true")
    monkeypatch.setattr(server,"make_pipeline",lambda:pytest.fail("Demo must not construct live pipeline"))
    monkeypatch.setattr(server.ucl_service,"FixtureStore",lambda:pytest.fail("Demo must not read the private UCL fixture database"))
    monkeypatch.setattr(server.ucl_service,"provider_configured",lambda:pytest.fail("Demo must not inspect provider configuration"))

    async def run():
        async with server.lifespan(server.app):
            assert server.app.state.pipeline_worker is None and server.app.state.pipeline is None
            for path in ("/api/pipeline", "/api/pipeline/export", "/api/pipeline/readiness", "/api/pipeline/readiness/export",
                         "/api/fixtures", "/api/fixtures/ledger/export", "/api/fixtures/template", "/api/live",
                         "/api/live/ledger/export", "/docs", "/openapi.json"):
                code,headers,body=await request(server.app,path,client=("198.51.100.3",12345))
                assert code==403 and b"synthetic-secret" not in body
                assert headers[b"x-content-type-options"]==b"nosniff"
            for path in ("/api/live/sync", "/api/live/predict", "/api/fixtures/sync", "/api/fixtures/predict", "/api/fixtures/import", "/api/new-write-route"):
                assert (await request(server.app,path,"POST",b"{}"))[0]==403
            code,headers,body=await request(server.app,"/")
            assert code==200 and b'data-mode="demo"' in body and b"Historical demo" in body
            assert b"synthetic-secret" not in body and b"frame-ancestors 'none'" in headers[b"content-security-policy"]
            assert (await request(server.app,"/static/app.js"))[0]==200
            code,_,body=await request(server.app,"/healthz")
            assert code==200 and json.loads(body)["mode"]=="demo"
            code,_,body=await request(server.app,"/readyz")
            assert code==200 and json.loads(body)["ready"]
            assert (await request(server.app,"/api/overview"))[0]==200
            code,_,body=await request(server.app,"/api/champions-league")
            d=json.loads(body)
            assert code==200 and d["matches"]==1497 and d["fixtures"]==[] and not d["provider_configured"]
            body=json.dumps({"home_team":"Arsenal","away_team":"Chelsea"}).encode()
            code,_,payload=await request(server.app,"/api/predict","POST",body,[(b"content-type",b"application/json")])
            assert code==200 and len(json.loads(payload)["probabilities"])==3
    asyncio.run(run())


def test_local_blocks_off_machine_and_untrusted_hosts(monkeypatch):
    import app as server
    monkeypatch.setenv("FOOTBOT_MODE","local")
    async def run():
        for path in ("/api/live", "/api/pipeline", "/api/fixtures", "/api/champions-league", "/openapi.json", "/", "/static/app.js"):
            assert (await request(server.app,path,client=("198.51.100.3",12345)))[0]==403
            assert (await request(server.app,path,headers=[(b"host",b"evil.example")]))[0]==403
            if path.startswith("/api/"):
                assert (await request(server.app,path,headers=[(b"origin",b"https://evil.example")]))[0]==403
        code,headers,body=await request(server.app,"/")
        assert code==200 and b'data-mode="local"' in body
        assert b"frame-ancestors 'none'" in headers[b"content-security-policy"]
        assert headers[b"cache-control"]==b"no-store"
    asyncio.run(run())


def test_demo_rejects_oversized_request_content_and_stream(monkeypatch):
    monkeypatch.setenv("FOOTBOT_MODE","demo")
    async def downstream(scope, receive, send):
        pytest.fail("Oversized request reached endpoint")
    guard=deployment.DemoGuard(downstream)
    async def run():
        over=str(deployment.MAX_BODY_BYTES+1).encode()
        assert (await request(guard,"/api/predict","POST",b"{}",[(b"content-length",over)]))[0]==413
        chunks=[{"type":"http.request","body":b"x"*deployment.MAX_BODY_BYTES,"more_body":True},
                {"type":"http.request","body":b"x","more_body":False}]
        assert (await request(guard,"/api/predict","POST",headers=[(b"content-type",b"application/json")],chunks=chunks))[0]==413
        assert (await request(guard,"/api/teams",query=b"x"*(deployment.MAX_QUERY_BYTES+1)))[0]==414
        assert guard.active==0
    asyncio.run(run())


def test_demo_rate_limit_resets_and_health_is_excluded(monkeypatch):
    monkeypatch.setenv("FOOTBOT_MODE","demo")
    monkeypatch.setattr(deployment,"DEMO_REQUESTS_PER_MINUTE",1)
    from starlette.responses import JSONResponse
    async def downstream(scope,receive,send):
        await JSONResponse({"ok":True})(scope,receive,send)
    guard=deployment.DemoGuard(downstream)
    async def run():
        assert (await request(guard,"/api/teams"))[0]==200
        code,headers,_=await request(guard,"/api/teams")
        assert code==429 and headers[b"retry-after"]==b"60"
        assert (await request(guard,"/healthz"))[0]==200
        guard.window_start-=61
        assert (await request(guard,"/api/teams"))[0]==200
    asyncio.run(run())


def test_demo_concurrency_limit_is_bounded(monkeypatch):
    monkeypatch.setenv("FOOTBOT_MODE","demo")
    monkeypatch.setattr(deployment,"DEMO_CONCURRENT",1)
    from starlette.responses import JSONResponse
    async def run():
        started,finish=asyncio.Event(),asyncio.Event()
        async def downstream(scope,receive,send):
            started.set()
            await finish.wait()
            await JSONResponse({"ok":True})(scope,receive,send)
        guard=deployment.DemoGuard(downstream)
        task=asyncio.create_task(request(guard,"/api/teams"))
        await started.wait()
        code,headers,_=await request(guard,"/api/teams")
        assert code==503 and headers[b"retry-after"]==b"5"
        finish.set()
        assert (await task)[0]==200 and guard.active==0
    asyncio.run(run())


def test_local_boundary_blocks_cross_site_and_undocumented_routes(monkeypatch):
    monkeypatch.setenv("FOOTBOT_MODE","local")
    from starlette.responses import JSONResponse
    async def downstream(scope,receive,send):
        await JSONResponse({"ok":True})(scope,receive,send)
    guard=deployment.DemoGuard(downstream)
    async def run():
        for headers in ([(b"sec-fetch-site",b"cross-site")],[(b"sec-fetch-site",b"same-site")],
                        [(b"referer",b"https://foreign.example/page")],[(b"origin",b"null")],
                        [(b"host",b"rebind.example"),(b"x-forwarded-host",b"localhost:8000")]):
            assert (await request(guard,"/api/champions-league",headers=headers))[0]==403
        assert (await request(guard,"/api/champions-league",client=("198.51.100.6",80),headers=[(b"x-forwarded-for",b"127.0.0.1")]))[0]==403
        for path in ("/admin", "/api/new", "/static/.env", "/static/private.json", "/static/index.html", "/static/../.env.local"):
            assert (await request(guard,path))[0]==403
        assert (await request(guard,"/api/fixtures",headers=[(b"host",b"localhost:8000"),(b"host",b"evil.example")]))[0]==400
        code,headers,_=await request(guard,"/api/champions-league",headers=[(b"origin",b"http://localhost:8000"),(b"sec-fetch-site",b"same-origin")])
        assert code==200 and headers[b"cross-origin-resource-policy"]==b"same-origin" and headers[b"cache-control"]==b"no-store"
    asyncio.run(run())


def test_local_json_body_budget_and_provider_pacing(monkeypatch):
    monkeypatch.setenv("FOOTBOT_MODE","local")
    monkeypatch.setattr(deployment,"MAX_IMPORT_BODY_BYTES",32)
    from starlette.responses import JSONResponse
    async def downstream(scope,receive,send):
        assert (await receive())["body"]==b"{}"
        await JSONResponse({"ok":True})(scope,receive,send)
    guard=deployment.DemoGuard(downstream)
    json_headers=[(b"content-type",b"application/json")]
    async def run():
        assert (await request(guard,"/api/fixtures/import","POST",b"x"*33,json_headers))[0]==413
        assert (await request(guard,"/api/predict","POST",b"{}",[(b"content-type",b"text/plain")]))[0]==415
        assert (await request(guard,"/api/predict","POST",b"{}",json_headers+[(b"content-encoding",b"gzip")]))[0]==415
        assert (await request(guard,"/api/fixtures/import","POST",b"{}",json_headers))[0]==200
        assert (await request(guard,"/api/fixtures/sync","POST",b"{}",json_headers))[0]==200
        code,headers,_=await request(guard,"/api/live/sync","POST",b"{}",json_headers)
        assert code==429 and int(headers[b"retry-after"])>0
        guard.sync_not_before=0
        assert (await request(guard,"/api/live/sync","POST",b"{}",json_headers))[0]==200
        assert guard.active==0 and not guard.sync_active
    asyncio.run(run())


def test_demo_limits_each_client_without_trusting_forwarded_identity(monkeypatch):
    monkeypatch.setenv("FOOTBOT_MODE","demo")
    monkeypatch.setattr(deployment,"DEMO_CLIENT_REQUESTS_PER_MINUTE",2)
    monkeypatch.setattr(deployment,"DEMO_CLIENT_SIMULATIONS_PER_MINUTE",1)
    from starlette.responses import JSONResponse
    async def downstream(scope,receive,send):
        await JSONResponse({"ok":True})(scope,receive,send)
    guard=deployment.DemoGuard(downstream)
    a,b=("198.51.100.1",1),("198.51.100.2",2)
    async def run():
        path="/api/champions-league/tournament"
        headers=[(b"content-type",b"application/json")]
        assert (await request(guard,path,"POST",b"{}",headers,client=a))[0]==200
        assert (await request(guard,path,"POST",b"{}",headers,client=a))[0]==429
        assert (await request(guard,"/api/teams",client=a))[0]==200
        assert (await request(guard,"/api/teams",client=a,headers=[(b"x-forwarded-for",b"198.51.100.2")]))[0]==429
        assert (await request(guard,"/api/teams",client=b))[0]==200
        assert (await request(guard,"/static/private.json",client=b))[0]==403
    asyncio.run(run())


def test_prediction_schema_rejects_extra_properties_and_unbounded_fields():
    from app import PredictionRequest, UCLTournamentRequest
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        PredictionRequest(home_team="Arsenal",away_team="Chelsea",is_admin=True)
    with pytest.raises(ValidationError):
        PredictionRequest(home_team="a"*151,away_team="Chelsea")
    with pytest.raises(ValidationError):
        UCLTournamentRequest(clubs=["a"*151,"B","C","D"])
