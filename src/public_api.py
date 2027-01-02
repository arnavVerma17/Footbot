"""Stateless historical-only FastAPI service, independent of the private app.

Local:  python -m src.public_api
Hosted: python -m src.public_api --hosted   (explicit Render mode only)
No database, .env loading, joblib or private artifacts. Optional domain-gated fixture worker.
"""
import argparse
import asyncio
import json
import math
import os
import re
from copy import deepcopy
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from urllib.parse import parse_qsl

from fastapi import FastAPI, HTTPException, Request
from starlette.responses import JSONResponse, Response

from src.public_guard import ASSET_PATHS, PAGE_PATHS, PublicGuard
from src.public_views import render_pages
from src.public_fixtures import DOMAIN, FixtureFeed
from src.public_insights import explanation, meetings, fixture_link
from src.public_model_lab import variants, public_metadata
from src.public_scenarios import (INTENSITIES, TRIALS, bracket, league_options, league_simulation,
    monitoring, prepare_goals, score_scenario)
from src.public_domestic import load_league
from src.ucl.data import load_snapshot
from src.public_showcase import OUTPUT_FILES, TEMPLATE, _expected_bundle, archive_script, digest

API_VERSION = "1.6.0"
SCOPE = "Archived model inputs only; not current team form, live scores, or qualification forecasts."
MEDIA = {"index.html":"text/html", "style.css":"text/css", "app.js":"text/javascript",
         "prediction.js":"text/javascript", "archive.js":"text/javascript", "server-prediction.js":"text/javascript",
         "scenario-labs.js":"text/javascript", "build-manifest.json":"application/json",
         **{name:"text/html" for name in PAGE_PATHS.values()}}


@dataclass(frozen=True)
class Launch:
    host: str
    port: int
    hosts: frozenset[bytes]
    origins: frozenset[bytes]
    hosted: bool
    fixture_token: str | None = field(default=None, repr=False)


def launch_config(hosted=False, env=None, local_port=8014):
    env = os.environ if env is None else env
    # Refuse a mistaken provider credential injection or configured private worker.
    # Do not print the input, and never load an ignored .env file.
    if env.get("FOOTBALL_DATA_TOKEN", "").strip() or env.get("FOOTBOT_PIPELINE_ENABLED", "").strip().lower() not in ("", "false", "0"):
        raise ValueError("Historical service does not accept provider tokens or live pipeline settings.")
    enabled = env.get("FOOTBOT_PUBLIC_FIXTURES_ENABLED", "false").lower()
    token = env.get("FOOTBOT_PUBLIC_FIXTURES_TOKEN", "")
    if enabled not in ("true", "false") or bool(token) != (enabled == "true"):
        raise ValueError("Fixture feed requires an explicit opt-in and dedicated credential.")
    if not hosted:
        if enabled == "true":
            raise ValueError("Fixture feed is available only on the authorized hosted domain.")
        if type(local_port) is not int or not 1024 <= local_port <= 65535 or local_port in (18012,18013,19099):
            raise ValueError("Invalid loopback port.")
        hosts = frozenset(f"{host}:{local_port}".encode("ascii") for host in ("127.0.0.1", "localhost"))
        return Launch("127.0.0.1", local_port, hosts, frozenset(b"http://"+host for host in hosts), False)
    if local_port != 8014:
        raise ValueError("Hosted mode uses the Render PORT setting.")
    hostname = env.get("RENDER_EXTERNAL_HOSTNAME", "")
    if env.get("RENDER") != "true" or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.onrender\.com", hostname):
        raise ValueError("Hosted mode requires the exact Render external hostname.")
    raw_port = env.get("PORT", "")
    if not re.fullmatch(r"[0-9]{1,5}", raw_port) or not 1024 <= int(raw_port) <= 65535 or int(raw_port) in (18012,18013,19099):
        raise ValueError("Hosted mode requires a valid non-reserved PORT.")
    if enabled == "true" and (hostname != DOMAIN or not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", token)):
        raise ValueError("Invalid authorized fixture configuration.")
    return Launch("0.0.0.0", int(raw_port), frozenset({hostname.encode("ascii")}),
                  frozenset({("https://"+hostname).encode("ascii")}), True, token or None)


@dataclass(frozen=True)
class Resources:
    assets: dict
    models: dict
    seasons: dict
    domestic_history: dict
    archive_summary: dict
    checks: tuple[str, ...]
    model_lab: dict
    scenarios: dict
    league_schedules: dict


def server_bundle(assets, data, model_lab, scenarios, schedules):
    """Same-origin UI with no client-side fitted weights or team feature state."""
    hosted = dict(assets)
    html = hosted["index.html"]
    for old, new in (
        (b'<html lang="en">', b'<html lang="en" data-inference="server">'),
        (b"connect-src 'none'", b"connect-src 'self'"),
        (b'<script src="app.js" defer></script>', b'<script src="server-prediction.js" defer></script>\n  <script src="app.js" defer></script>'),
        (b"Browser-only prediction, no live scores or provider data", b"Server-side prediction from historical models; optional upcoming fixtures. No live scores."),
        ("Browser-only inference · historical snapshot".encode(), "Historical API · awaiting prediction".encode()),
        (b"Enable JavaScript to explore the static archive. No external connection is required.", b"Enable JavaScript to explore the archive and request historical predictions."),
    ):
        if html.count(old) != 1:
            raise ValueError("Unexpected public HTML template")
        html = html.replace(old, new)
    hosted["index.html"] = html
    # The public showcase remains unchanged on Pages. Only the hosted shell
    # receives the desktop workstation layout and model-selection controls.
    for old, new in (
        (b'<small>European archive</small>', b'<small>Football analytics</small>'),
        (b'<h1>Match intelligence.</h1>', b'<h1>Match lab</h1>'),
        (b'<a href="#performance">Performance</a>', b'<a href="#model-lab">Model lab</a><a href="#performance">Performance</a>'),
        (b'<a href="#leagues">Leagues</a>', b'<a href="#score-lab">Tactics &amp; scores</a><a href="#tournament-lab">Tournament lab</a><a href="#monitor-lab">Monitoring</a><a href="#leagues">Leagues</a>'),
        (b'<script src="app.js" defer></script>', b'<script src="app.js" defer></script>\n  <script src="scenario-labs.js" defer></script>'),
        (b'Out-of-sample historical tests across six competitions.', b'Original logistic-model historical tests across six competitions. For other models, see Model lab.'),
        (b'Current schedule with optional archived-model predictions for linked clubs.', b'Current schedule with optional archived logistic-model estimates for linked clubs.'),
        (b'<div class="prediction-controls">', b'<div class="field model-picker"><label for="pred-model">Prediction model</label><select id="pred-model"></select></div><div class="prediction-controls">'),
        (b'<section id="performance"', (TEMPLATE / "model-lab.html").read_bytes()+b'<section id="performance"'),
        (b'<section id="leagues"', (TEMPLATE / "scenario-labs.html").read_bytes()+b'<section id="leagues"'),
    ):
        if html.count(old) != 1:
            raise ValueError("Unexpected workstation template")
        html = html.replace(old,new)
    hosted["index.html"] = html
    hosted["style.css"] += b"\n"+(TEMPLATE/"workstation.css").read_bytes()
    catalog = deepcopy(data)
    for model in [catalog["prediction"], *(item["model"] for item in catalog["domestic_predictions"].values())]:
        for key in ("weights", "columns", "head_to_head"):
            del model[key]
        model["teams"] = dict.fromkeys(model["teams"])
    catalog["model_lab"] = {code:public_metadata(lab) for code,lab in model_lab.items()}
    # UI receives only descriptive catalog metadata. Actual goal states and
    # preseason schedules are retained server-side.
    catalog["scenario_lab"] = {"intensities":list(INTENSITIES),"trials":list(TRIALS),
        "league_seasons":[{"season":season,"rating_cutoff":option["rating_cutoff"],"fixtures":len(option["fixtures"])} for season,option in schedules.items()],
        "goal_reports":{code:item["report"] for code,item in scenarios.items()},
        "tournament_defaults":scenarios["ucl"]["defaults"],"tournament_clubs":sorted(data["prediction"]["teams"])}
    hosted["archive.js"] = archive_script(catalog)
    hosted["server-prediction.js"] = (TEMPLATE / "server-prediction.js").read_bytes()
    hosted["scenario-labs.js"] = (TEMPLATE / "scenario-labs.js").read_bytes()
    hosted.update(render_pages(html, data))
    manifest = json.loads(hosted.pop("build-manifest.json"))
    manifest.update(scope="Historical CC0 archive and server-only predictions; optional domain-gated fixture feed; no private data",
                    inference="server", api_version=API_VERSION,
                    files={name:{"bytes":len(blob),"sha256":digest(blob)} for name,blob in sorted(hosted.items())})
    hosted["build-manifest.json"] = (json.dumps(manifest, indent=2)+"\n").encode("utf-8")
    if set(hosted) != set(MEDIA) or set(hosted) != set(ASSET_PATHS.values()):
        raise ValueError("Unexpected server bundle assets")
    return hosted


def load_resources():
    """Train only from hash-verified public data, once before serving traffic."""
    assets, _ = _expected_bundle()
    prefix = b"window.FOOTBOT_ARCHIVE="
    raw = assets["archive.js"]
    if set(assets) != OUTPUT_FILES or not raw.startswith(prefix) or not raw.endswith(b";\n"):
        raise ValueError("Invalid public bundle")
    data = json.loads(raw[len(prefix):-2])
    if data["schema"] != 3 or data["license"] != "CC0-1.0":
        raise ValueError("Invalid public archive scope")
    models = {"ucl":{"label":"Champions League", "source":data["source"], "license":data["license"],
                      "matches":data["match_count"], "model":data["prediction"]}, **data["domestic_predictions"]}
    if set(models) != {"ucl","en","es","de","it","fr"}:
        raise ValueError("Expected six competitions")
    model_lab = {};scenarios={};schedules={}
    for code,item in models.items():
        rows = load_snapshot()[0] if code=="ucl" else load_league(code)[0]
        model_lab[code] = variants(rows,item["model"])
        state,report=prepare_goals(rows,item["model"]["report"]["test_seasons"])
        if set(state.form)!=set(item["model"]["teams"]) or report["matches"]!=item["model"]["report"]["test"]["matches"]:
            raise ValueError("Goal model/archive disagreement")
        scenarios[code]={"state":state,"report":report,"monitor":monitoring(rows,model_lab[code])}
        if code=="ucl":
            schedules=league_options(rows,item["model"]["report"]["validation_season"])
            current={m[k] for m in rows if m["season"]==rows[-1]["season"] for k in ("home","away")}
            ranked=sorted(current,key=lambda club:(-item["model"]["teams"][club]["elo"],club))
            scenarios[code]["defaults"]={str(n):ranked[:n] for n in (4,8,16)}
    assets = server_bundle(assets, data, model_lab, scenarios, schedules)
    checks = ["verified CC0 archive and distinct, allowlisted public workspaces"]
    domestic = data["domestic_history"]
    if set(domestic) != set(models)-{"ucl"} or any(
        item["license"] != "CC0-1.0" or item["snapshot_sha256"] != models[code]["model"]["snapshot_sha256"]
        or sum(s["matches"] for s in item["seasons"]) != models[code]["matches"] for code,item in domestic.items()):
        raise ValueError("Domestic history and model snapshots differ")
    checks.append("verified five domestic league archives")
    for code, item in models.items():
        if item["license"] != "CC0-1.0":
            raise ValueError("Unapproved model license")
        model = item["model"]
        home, away = list(model["teams"])[:2]
        for neutral in (False,True):
            for decisive in (False,True):
                result = explanation(model, home, away, neutral, decisive)
                p = result["probabilities"]
                if len(p)!=3 or any(not math.isfinite(v) or not 0<=v<=1 for v in p) or not math.isclose(sum(p),1,abs_tol=1e-12):
                    raise ValueError("Invalid public inference result")
                for k in range(3):
                    reconstructed = result["reference"][k]+sum(i["values"][k] for i in result["contributions"])
                    if not math.isclose(reconstructed,p[k],abs_tol=1e-12):
                        raise ValueError("Public explanation failed additive check")
        checks.append(f"{code}: three-way and conditional inference plus explanation")
    for code,lab in model_lab.items():
        for key,model in lab["models"].items():
            if key == "logistic":
                continue
            home,away=list(model["teams"])[:2]
            for neutral in (False,True):
                for decisive in (False,True):
                    result=explanation(model,home,away,neutral,decisive)
                    p=result["probabilities"]
                    if (not math.isclose(sum(p),1,abs_tol=1e-12) or any(not math.isfinite(v) or not 0<=v<=1 for v in p)
                            or any(not math.isclose(p[k],result["reference"][k]+sum(c["values"][k] for c in result["contributions"]),abs_tol=1e-12) for k in range(3))):
                        raise ValueError("Model lab inference failed")
    checks.append("six boosted models and six validated ensembles; normalized probabilities and additive explanations")
    for code,item in scenarios.items():
        home,away=list(item["state"].form)[:2]
        sample=score_scenario(item["state"],home,away,True,110,90)
        if not math.isclose(sum(sample["probabilities"]),1,abs_tol=1e-12) or not math.isclose(sum(r["probability"] for r in sample["top_scorelines"])+sample["other_score_probability"],1,abs_tol=1e-12):
            raise ValueError("Invalid score scenario")
        if sum(r["matches"] for r in item["monitor"]["seasons"])!=item["report"]["matches"]:
            raise ValueError("Invalid retrospective monitoring slice")
    checks.append("six chronological scoreline evaluations and retrospective monitoring reports")
    trial=bracket(scenarios["ucl"]["state"],scenarios["ucl"]["defaults"]["4"],250,42)
    league_trial=league_simulation(next(iter(schedules.values())),250,42)
    if not math.isclose(sum(r["champion"] for r in trial["results"]),1) or not math.isclose(sum(r["top8"] for r in league_trial["results"]),8) or not math.isclose(sum(r["playoff"] for r in league_trial["results"]),16):
        raise ValueError("Invalid tournament simulations")
    checks.append("bounded UCL knockout and historical 36-club league-stage simulations")
    return Resources(assets, models, {s["season"]:s for s in data["seasons"]}, domestic,
                     {"seasons":len(data["seasons"]), "matches":data["match_count"], "clubs":len(data["clubs"]),
                      "data_as_of":data["data_as_of"], "titles":data["titles"]}, tuple(checks), model_lab, scenarios, schedules)


def query(request, required=(), optional=()):
    """Reject repeated, unexpected or malformed query fields, never echo values."""
    try:
        raw = request.scope.get("query_string", b"").decode("ascii")
        if re.search(r"%(?![0-9a-fA-F]{2})", raw):
            raise ValueError("Invalid escape")
        pairs = parse_qsl(raw, keep_blank_values=True, strict_parsing=True, encoding="utf-8", errors="strict", max_num_fields=6)
        result = dict(pairs)
        if len(result)!=len(pairs) or not set(required)<=set(result)<=set(required)|set(optional):
            raise ValueError("Invalid keys")
        if any(not v or len(v)>128 or any(ord(ch)<32 or ord(ch)==127 for ch in v) for v in result.values()):
            raise ValueError("Invalid values")
        return result
    except (ValueError, UnicodeError):
        raise HTTPException(422, "Invalid or unexpected query parameters.") from None


def create_app(config=None):
    config = launch_config() if config is None else config

    @asynccontextmanager
    async def lifespan(app):
        app.state.resources = load_resources()
        worker = asyncio.create_task(app.state.fixtures.run()) if app.state.fixtures.enabled else None
        try:
            yield
        finally:
            if worker:
                worker.cancel()
                with suppress(asyncio.CancelledError):
                    await worker
            app.state.resources = None

    app = FastAPI(title="Footbot historical public API", version=API_VERSION, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None, debug=False, redirect_slashes=False)
    app.state.resources = None
    app.state.fixtures = FixtureFeed(config.fixture_token)

    def resources():
        if app.state.resources is None:
            raise HTTPException(503, "Historical resources are not ready.")
        return app.state.resources

    def get_model(code):
        item = resources().models.get(code)
        if item is None:
            raise HTTPException(422, "Unknown competition.")
        return item

    def team(model, name):
        result = model["teams"].get(name)
        if result is None:
            raise HTTPException(422, "Unknown archived club for this competition.")
        return result

    def prediction(code, model, home, away, neutral, mode):
        h, a = team(model,home), team(model,away)
        result = explanation(model,home,away,neutral,mode=="decisive")
        return {"competition":code, "home":home, "away":away, "neutral":neutral, "mode":mode,
                "model":model.get("kind","logistic"), "model_version":model["version"], "data_as_of":model["data_as_of"], "snapshot_sha256":model["snapshot_sha256"],
                "classes":model["classes"], **result, "home_context":h, "away_context":a, "head_to_head":meetings(model,home,away),
                "scope":SCOPE, "conditional_note":"Conditional on a decisive 90-minute result, not extra time or penalties." if mode=="decisive" else None}

    @app.api_route("/healthz", methods=["GET","HEAD"])
    async def health():
        return {"healthy":True, "service":"footbot-public", "version":API_VERSION}

    @app.api_route("/readyz", methods=["GET","HEAD"])
    async def ready():
        state = app.state.resources
        if state is None:
            return JSONResponse({"ready":False}, status_code=503)
        return {"ready":True, "version":API_VERSION, "mode":"historical", "checks":list(state.checks), "live":False,
                "fixtures_enabled":app.state.fixtures.enabled}

    @app.get("/api/public/status")
    async def status(request: Request):
        query(request)
        return {"version":API_VERSION, "ready":True, "mode":"historical", "live":False,
                "live_reason":"Model inputs are historical; upcoming fixture feed is separate.", "scope":SCOPE,
                "fixtures_enabled":app.state.fixtures.enabled,
                "archive":resources().archive_summary}

    @app.get("/api/public/competitions")
    async def competitions(request: Request):
        query(request)
        return {"competitions":[{"code":code, "label":item["label"], "source":item["source"], "license":item["license"],
                                  "matches":item["matches"], "data_as_of":item["model"]["data_as_of"],
                                  "clubs":list(item["model"]["teams"])} for code,item in resources().models.items()]}

    @app.get("/api/public/model")
    async def model_report(request: Request):
        params = query(request, required=("competition",))
        item = get_model(params["competition"])
        model = item["model"]
        return {"competition":params["competition"], "label":item["label"], "model":model["label"], "version":model["version"],
                "snapshot_sha256":model["snapshot_sha256"], "data_as_of":model["data_as_of"], "report":model["report"], "scope":SCOPE}

    @app.get("/api/public/model-lab")
    async def model_lab(request: Request):
        p=query(request,required=("competition",))
        get_model(p["competition"])
        return {"competition":p["competition"],**public_metadata(resources().model_lab[p["competition"]]),"scope":SCOPE}

    @app.get("/api/public/score-scenario")
    async def score_lab(request: Request):
        p=query(request,required=("competition","home","away"),optional=("neutral","home_intensity","away_intensity"))
        code=p["competition"];model=get_model(code)["model"];item=resources().scenarios[code]
        h,a=p["home"],p["away"];neutral=p.get("neutral","false");hi=p.get("home_intensity","100");ai=p.get("away_intensity","100")
        if neutral not in ("true","false") or hi not in map(str,INTENSITIES) or ai not in map(str,INTENSITIES):
            raise HTTPException(422,"Invalid scenario settings.")
        try: result=score_scenario(item["state"],h,a,neutral=="true",int(hi),int(ai))
        except ValueError: raise HTTPException(422,"Choose distinct archived clubs and bounded scenario settings.") from None
        return {"competition":code,"home":h,"away":a,"neutral":neutral=="true","home_intensity":int(hi),"away_intensity":int(ai),
                "snapshot_sha256":model["snapshot_sha256"],"data_as_of":model["data_as_of"],"evaluation":item["report"],**result}

    def simulation_settings(p):
        trials,seed=p.get("trials","500"),p.get("seed","42")
        if trials not in map(str,TRIALS) or not re.fullmatch(r"0|[1-9][0-9]{0,9}",seed) or int(seed)>2**32-1:
            raise HTTPException(422,"Invalid simulation budget or seed.")
        return int(trials),int(seed)

    @app.get("/api/public/knockout")
    async def knockout_lab(request: Request):
        p=query(request,required=("clubs","snapshot"),optional=("trials","seed"))
        model=get_model("ucl")["model"];snapshot=model["snapshot_sha256"];names=sorted(model["teams"])
        if p["snapshot"]!=snapshot or not re.fullmatch(r"(?:0|[1-9][0-9]{0,2})(?:,(?:0|[1-9][0-9]{0,2})){3,15}",p["clubs"]):
            raise HTTPException(422,"Invalid bracket selection or snapshot.")
        ids=[int(i) for i in p["clubs"].split(",")];trials,seed=simulation_settings(p)
        if len(ids) not in (4,8,16) or len(set(ids))!=len(ids) or any(i>=len(names) for i in ids):
            raise HTTPException(422,"Choose 4, 8 or 16 distinct archived clubs.")
        return {"snapshot_sha256":snapshot,"data_as_of":model["data_as_of"],**bracket(resources().scenarios["ucl"]["state"],[names[i] for i in ids],trials,seed)}

    @app.get("/api/public/league-simulation")
    async def league_sim_lab(request: Request):
        p=query(request,required=("season","snapshot"),optional=("trials","seed"));trials,seed=simulation_settings(p)
        model=get_model("ucl")["model"];option=resources().league_schedules.get(p["season"])
        if not option or p["snapshot"]!=model["snapshot_sha256"]:
            raise HTTPException(422,"Unknown historical league-stage schedule or snapshot.")
        return {"season":p["season"],"snapshot_sha256":model["snapshot_sha256"],**league_simulation(option,trials,seed)}

    @app.get("/api/public/monitoring")
    async def monitor_lab(request: Request):
        p=query(request,required=("competition",));code=p["competition"];model=get_model(code)["model"]
        return {"competition":code,"data_as_of":model["data_as_of"],"snapshot_sha256":model["snapshot_sha256"],**resources().scenarios[code]["monitor"]}

    @app.get("/api/public/team")
    async def team_profile(request: Request):
        p = query(request, required=("competition","club"))
        item = get_model(p["competition"])
        model = item["model"]
        return {"competition":p["competition"],"club":p["club"],"data_as_of":model["data_as_of"],"context":team(model,p["club"]),"scope":SCOPE}

    @app.get("/api/public/team-intelligence")
    async def team_intelligence(request: Request):
        p = query(request, required=("competition","home","away"))
        model = get_model(p["competition"])["model"]
        home, away = p["home"], p["away"]
        h, a = team(model, home), team(model, away)
        if home == away:
            raise HTTPException(422, "Choose two distinct archived clubs.")
        ranked = sorted(model["teams"].items(), key=lambda pair: (-pair[1]["elo"], pair[0]))
        ratings = [{"club":name,"elo":record["elo"],"games":record["games"],"last_seen":record["last_seen"]}
                   for name,record in ranked]
        return {"competition":p["competition"],"home":home,"away":away,"data_as_of":model["data_as_of"],
                "snapshot_sha256":model["snapshot_sha256"],"home_context":h,"away_context":a,
                "head_to_head":meetings(model,home,away),"ratings":ratings,"scope":SCOPE}

    @app.get("/api/public/predict")
    async def match(request: Request):
        p = query(request, required=("competition","home","away"),optional=("neutral","mode","model"))
        item = get_model(p["competition"])
        model_key=p.get("model","logistic")
        lab=resources().model_lab[p["competition"]]
        if model_key not in lab["models"]:
            raise HTTPException(422,"Unknown historical model.")
        model=lab["models"][model_key]
        home, away, venue, mode = p["home"], p["away"], p.get("neutral","false"), p.get("mode","standard")
        if home == away or venue not in ("true","false") or mode not in ("standard","decisive"):
            raise HTTPException(422, "Choose distinct archived clubs and a valid venue and prediction mode.")
        return prediction(p["competition"],model,home,away,venue=="true",mode)

    @app.get("/api/public/season")
    async def season(request: Request):
        p = query(request, required=("season",))
        result = resources().seasons.get(p["season"])
        if result is None:
            raise HTTPException(422, "Unknown archived Champions League season.")
        return result

    @app.get("/api/public/league-season")
    async def league_season(request: Request):
        p = query(request, required=("competition", "season"))
        league = resources().domestic_history.get(p["competition"])
        result = next((s for s in league["seasons"] if s["season"] == p["season"]), None) if league else None
        if result is None:
            raise HTTPException(422, "Unknown archived domestic league season.")
        return {"competition":p["competition"], "label":league["label"], "source":league["source"],
                "license":league["license"], "snapshot_sha256":league["snapshot_sha256"], **result,
                "scope":"Computed completed-season results; no points deductions or official tie-breakers."}

    @app.get("/api/public/fixtures")
    async def fixtures(request: Request):
        query(request)
        models = resources().models
        view = app.state.fixtures.view()
        for code, group in view["competitions"].items():
            group["matches"] = [{**m,"archive_link":fixture_link(code,models[code]["model"],m)} for m in group["matches"]]
        return view

    @app.get("/api/public/fixture-predict")
    async def fixture_prediction(request: Request):
        p = query(request, required=("competition","fixture_id","observed_at"), optional=("mode",))
        code, raw_id, mode = p["competition"], p["fixture_id"], p.get("mode","standard")
        model = get_model(code)["model"]
        if (not re.fullmatch(r"[1-9][0-9]{0,15}",raw_id) or int(raw_id)>2**53-1
                or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",p["observed_at"])
                or mode not in ("standard","decisive")):
            raise HTTPException(422,"Invalid fixture identity or prediction mode.")
        # Same instantaneous in-memory view for freshness, identity and cutoff.
        # A stale/replaced observation cannot be silently used as a new forecast.
        group = app.state.fixtures.view()["competitions"][code]
        if group["state"]!="fresh" or group["observed_at"]!=p["observed_at"]:
            raise HTTPException(409,"Fixture snapshot unavailable or changed. Check the cached schedule again.")
        match = next((m for m in group["matches"] if m["id"]==int(raw_id)),None)
        if match is None:
            raise HTTPException(404,"Upcoming fixture not found in the current snapshot.")
        link = fixture_link(code,model,match)
        if link is None:
            raise HTTPException(422,"Both listed clubs must link to distinct archived club names.")
        return {**prediction(code,model,link["home"],link["away"],False,mode),
                "fixture":{**match,"archive_link":link},"observed_at":group["observed_at"],
                "venue_assumption":"Listed home advantage assumed; actual venue not verified.",
                "forecast_type":"fixture-linked historical scenario"}

    # Only the exact generated files; no StaticFiles directory or arbitrary path.
    def asset_endpoint(name):
        async def asset():
            return Response(resources().assets[name], media_type=MEDIA[name])
        return asset

    for path, name in ASSET_PATHS.items():
        app.add_api_route(path, asset_endpoint(name), methods=["GET","HEAD"], include_in_schema=False)
    return PublicGuard(app, hosts=config.hosts, origins=config.origins, hosted=config.hosted)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hosted", action="store_true", help="Explicit historical-only Render listener.")
    parser.add_argument("--check", action="store_true", help="Build and check public resources without listening.")
    parser.add_argument("--local-port", type=int, default=8014, help="Optional loopback preview port (never changes hosted binding).")
    args = parser.parse_args()
    try:
        # Build-time historical verification never activates a provider client,
        # even if Render injects runtime variables into its build environment.
        preflight_env = {k:v for k,v in os.environ.items() if k not in ("FOOTBOT_PUBLIC_FIXTURES_ENABLED", "FOOTBOT_PUBLIC_FIXTURES_TOKEN")}
        config = launch_config(args.hosted, env=preflight_env if args.check else None, local_port=args.local_port)
        if args.check:
            state = load_resources()
            print(json.dumps({"ready":True,"service":"footbot-public","version":API_VERSION,"mode":"historical","live":False,
                              "checks":list(state.checks),"files":len(state.assets),"bytes":sum(map(len,state.assets.values()))},indent=2))
            return
    except (ValueError, OSError, KeyError, RuntimeError):
        parser.exit(1, "Public service preflight failed. Review configuration and verified public inputs.\n")
    import uvicorn
    uvicorn.run(create_app(config), host=config.host, port=config.port, workers=1, proxy_headers=False,
                access_log=False, server_header=False, ws="none", limit_concurrency=16, timeout_keep_alive=5)


if __name__ == "__main__":
    main()
