import asyncio
import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.public_api import launch_config
from src.public_domestic import league_history, load_league
from src import public_fixtures as f

NOW = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)
TOKEN = "synthetic-test-value-only"


def payload(code="PL", rows=None):
    rows = rows if rows is not None else [{"id":123, "utcDate":"2027-01-02T15:00:00Z", "status":"TIMED",
             "homeTeam":{"name":"Example Home"}, "awayTeam":{"name":"Example Away"}}]
    return json.dumps({"competition":{"code":code}, "resultSet":{"count":len(rows)}, "matches":rows}).encode()


def test_archive_standings_reconcile_to_all_verified_league_results():
    history = league_history()
    assert set(history) == {"en","es","de","it","fr"}
    assert sum(len(v["seasons"]) for v in history.values()) == 24
    assert sum(s["matches"] for v in history.values() for s in v["seasons"]) == 8602
    for code, league in history.items():
        rows, _, _ = load_league(code)
        for season in league["seasons"]:
            games = [r for r in rows if r["season"] == season["season"]]
            table = season["standings"]
            assert season["matches"] == len(games) == len(table)*(len(table)-1)
            assert season["goals"] == sum(c["gf"] for c in table) == sum(c["ga"] for c in table)
            assert sum(c["wins"] for c in table) == season["home_wins"] + season["away_wins"]
            assert sum(c["draws"] for c in table) == 2*season["draws"]
            assert sum(c["points"] for c in table) == 3*len(games)-season["draws"]
            for c in table:
                club_games = [g for g in games if c["club"] in (g["home"],g["away"])]
                assert c["points"] == c["wins"]*3+c["draws"]
                assert c["played"] == c["wins"]+c["draws"]+c["losses"] == len(club_games)
                for key in ("played","wins","draws","losses","gf","ga","points"):
                    assert c[key] == c["home"][key]+c["away"][key]
                assert [m["date"] for m in c["recent"]] == [g["date"] for g in club_games[-5:]]


def test_token_requires_exact_domain_and_explicit_opt_in():
    host = {"RENDER":"true","RENDER_EXTERNAL_HOSTNAME":f.DOMAIN,"PORT":"10000"}
    opted = {**host,"FOOTBOT_PUBLIC_FIXTURES_ENABLED":"true","FOOTBOT_PUBLIC_FIXTURES_TOKEN":TOKEN}
    config = launch_config(True,opted)
    assert config.fixture_token == TOKEN and TOKEN not in repr(config)
    assert launch_config(True,host).fixture_token is None
    for bad in ({**opted,"RENDER_EXTERNAL_HOSTNAME":"other.onrender.com"},
                {**opted,"FOOTBOT_PUBLIC_FIXTURES_TOKEN":""},
                {**opted,"FOOTBOT_PUBLIC_FIXTURES_ENABLED":"false"},
                {**opted,"FOOTBOT_PUBLIC_FIXTURES_TOKEN":"bad\nvalue"}):
        with pytest.raises(ValueError): launch_config(True,bad)
    with pytest.raises(ValueError): launch_config(False,opted)


def test_fixture_decoder_validates_and_limits_projection():
    row = json.loads(payload())["matches"][0]
    good = f.decode_matches(payload(),"en",NOW)
    assert good == [{"id":123,"kickoff_utc":"2027-01-02T15:00:00Z","home":"Example Home","away":"Example Away","status":"TIMED"}]
    assert f.decode_matches(payload(rows=[{**row,"id":1,"status":"FINISHED"},
           {**row,"id":2,"status":"CANCELLED"},{**row,"id":3,"utcDate":"2026-12-31T15:00:00Z"},
           {**row,"id":4,"utcDate":"2027-01-08T15:00:00Z"},{**row,"id":5,"homeTeam":{"name":None}}]),"en",NOW) == []
    for raw in (payload("BL1"),payload(rows=[row,row]),payload(rows=[{**row,"homeTeam":{"name":"bad\nname"}}]),
                payload(rows=[{**row,"id":i+1} for i in range(100)])):
        with pytest.raises(ValueError): f.decode_matches(raw,"en",NOW)


def test_refresh_is_paced_cached_and_expiring_without_network():
    feed=f.FixtureFeed(TOKEN); calls=[]; waits=[]
    def get(code,token,observed):
        assert token==TOKEN
        calls.append(code)
        if code=="es": raise ValueError("synthetic provider error")
        return f.decode_matches(payload(f.COMPETITIONS[code]),code,observed)
    async def pace(seconds): waits.append(seconds)
    assert feed.view(NOW)["competitions"]["en"]["state"]=="waiting"
    asyncio.run(feed.refresh(get,lambda:NOW,pace))
    assert calls==list(f.COMPETITIONS) and waits==[2]*6
    for _ in range(10): assert feed.view(NOW)["competitions"]["en"]["state"]=="fresh"
    assert len(calls)==6 and feed.view(NOW)["competitions"]["es"]["state"]=="unavailable"
    assert feed.view(NOW+timedelta(minutes=16))["competitions"]["en"]["state"]=="stale"
    expired=feed.view(NOW+timedelta(hours=1))["competitions"]["en"]
    assert expired["state"]=="expired" and expired["matches"]==[]
    def limited(code,*args): calls.append(code);raise f.RateLimited()
    asyncio.run(feed.refresh(limited,lambda:NOW,pace));assert len(calls)==7
    assert feed.view(NOW)["competitions"]["en"]["state"]=="stale"
    assert TOKEN not in json.dumps(feed.view(NOW))
    asyncio.run(f.FixtureFeed().refresh(get,lambda:NOW,pace));assert len(calls)==7


def test_provider_request_has_fixed_origin_and_never_follows_redirect(monkeypatch):
    requests=[]
    class Response:
        status=302
        def getheader(self,*args): return "application/json"
        def read(self,*args): return payload()
    class Connection:
        def __init__(self,host,timeout): assert host==f.PROVIDER and timeout==8
        def request(self,method,path,headers): requests.append((method,path,headers))
        def getresponse(self): return Response()
        def close(self): pass
    monkeypatch.setattr(f.http.client,"HTTPSConnection",Connection)
    with pytest.raises(ValueError): f.fetch_matches("en",TOKEN,NOW)
    assert len(requests)==1 and requests[0][0]=="GET" and requests[0][1].startswith("/v4/competitions/PL/matches?")
    assert requests[0][2]["X-Auth-Token"]==TOKEN
    Response.status=429
    with pytest.raises(f.RateLimited): f.fetch_matches("en",TOKEN,NOW)
    Response.status=200
    assert f.fetch_matches("en",TOKEN,NOW)[0]["home"]=="Example Home"


def test_fixture_browser_contract_rejects_inconsistent_data():
    node=shutil.which("node")
    if not node: pytest.skip("Node.js required")
    client=Path(__file__).resolve().parents[1]/"web/showcase/server-prediction.js"
    script=r'''
const assert=require('node:assert/strict');const client=require(process.argv[1]);
const body=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
assert.equal(client.validateFixtures(body).enabled,false);
assert.throws(()=>client.validateFixtures({...body,enabled:true}));
body.competitions.en.matches=[{id:1,home:'A',away:'B',status:'TIMED',kickoff_utc:'2027-01-02T15:00:00Z'}];
assert.throws(()=>client.validateFixtures(body));
'''
    subprocess.run([node,"-e",script,str(client)],input=json.dumps(f.FixtureFeed().view(NOW)),encoding="utf-8",check=True,timeout=10)
