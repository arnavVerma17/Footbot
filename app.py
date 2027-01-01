import json
import sqlite3
from contextlib import asynccontextmanager
import pandas as pd
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from typing import Annotated, Optional

from src.prediction.match_predictor import MatchPredictor, history
from src.prediction import tactical
from src.evaluation.team_profile import team_profile
from src.evaluation.backtest import file_digest
from src.fixtures import service as fixture_service
from src.ucl import service as ucl_service
from src.ucl import tournament as ucl_tournament
from src.ucl import league_stage as ucl_league_stage
from src.live import service as live_service
from src.live.readiness import audit as readiness_audit
from src.live.pipeline import Pipeline, Settings as PipelineSettings, Worker as PipelineWorker, Busy as PipelineBusy
from src.deployment import DemoGuard, mode_from_env, launch_config, request_mode
from src.fixtures.store import FixtureStore, CSV_FIELDS, SOURCE_CSV, SOURCE_PROVIDER
from src.settings import MASTER, PHASE3_MASTER, ARTIFACTS, BACKTEST_ARTIFACTS, PHASE3_ARTIFACTS, PHASE4_ARTIFACTS, PHASE5_ARTIFACTS, PHASE6_ARTIFACTS

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_PATH = MASTER
METRICS_PATH = ARTIFACTS / "model_metrics.json"
WEB_DIR = PROJECT_ROOT / "web"

def make_pipeline():
    try:
        return Pipeline(),None
    except ValueError as exc:
        # Invalid scheduling settings must not prevent historical features from loading.
        return Pipeline(PipelineSettings()),str(exc)


@asynccontextmanager
async def lifespan(application):
    from src.release_check import check_artifacts
    mode=mode_from_env()
    application.state.deployment_mode=mode
    # A demo never instantiates a live store or starts the provider worker,
    # even if the process environment contains provider/scheduler settings.
    pipeline,error=make_pipeline() if mode=="local" else (None,None)
    worker=PipelineWorker(pipeline) if pipeline is not None else None
    application.state.pipeline=pipeline
    application.state.pipeline_configuration_error=error
    application.state.pipeline_worker=worker
    application.state.release_readiness=check_artifacts()
    if worker:
        worker.start()
    try:
        yield
    finally:
        if worker:
            worker.stop()
        application.state.deployment_mode=None
        application.state.pipeline=None
        application.state.pipeline_worker=None
        application.state.release_readiness=None


app = FastAPI(
    title="Football Match Prediction API",
    description="Historical-data machine learning and statistical goal-estimation engine",
    version="1.19.3",
    docs_url=None, redoc_url=None,  # local-only OpenAPI JSON; no external Swagger scripts
    lifespan=lifespan
)

# All browser operations are same-origin. Do not grant cross-origin access to
# private fixture data or expose public demo mutation routes.
app.add_middleware(DemoGuard)


@app.get("/healthz")
def liveness(request: Request):
    return {"status":"ok","mode":request_mode(request.scope),"version":app.version}


@app.get("/readyz")
def deployment_readiness(request: Request):
    report=getattr(request.app.state,"release_readiness",None)
    ready=bool(report and report["ready"])
    return JSONResponse({"ready":ready,"mode":request_mode(request.scope),"version":app.version,
                         "checks":report["checks"] if report else [],
                         "scope":"Prepared historical resources; not live provider readiness."},
                        status_code=200 if ready else 503)

# Load data on startup
def get_data():
    if not DATA_PATH.exists():
        raise HTTPException(status_code=503, detail="Historical data unavailable; run the pipeline")
    return history()[0]

@app.get("/api/health")
def health():
    try:
        get_phase5()
        phase5_ready = True
    except (HTTPException, OSError, ValueError, KeyError):
        phase5_ready = False
    try:
        get_phase6()
        phase6_ready = True
    except (HTTPException, OSError, ValueError, KeyError):
        phase6_ready = False
    return {"ready": DATA_PATH.exists() and (ARTIFACTS / "manifest.json").exists(),
            "backtest_ready": all((BACKTEST_ARTIFACTS / name).exists() for name in
                                  ("backtest_report.json", "calibrated_ensemble_model.joblib")),
            "phase3_ready": all((PHASE3_ARTIFACTS / name).exists() for name in
                                ("strength_report.json", "strength_ensemble_model.joblib")),
            "phase4_ready": all((PHASE4_ARTIFACTS / name).exists() for name in
                                ("benchmark_report.json", "league_ensemble_model.joblib")),
            "phase5_ready": phase5_ready,"phase6_ready":phase6_ready}

@app.get("/api/overview")
def overview():
    data = get_data()
    status = health()
    models = [{"id": "xgboost", "label": "XGBoost"}, {"id": "random_forest", "label": "Random Forest"},
              {"id": "logistic_regression", "label": "Logistic Regression"}]
    recommended = "xgboost"
    if status["backtest_ready"]:
        models.append({"id": "calibrated_ensemble", "label": "Calibrated Ensemble · P2"})
        recommended = "calibrated_ensemble"
    if status["phase3_ready"]:
        models.append({"id": "strength_ensemble", "label": "Strength Ensemble · P3"})
    if status["phase4_ready"]:
        models.extend([{"id": "phase4_global", "label": "Global Hybrid · P4"}, {"id": "league_ensemble", "label": "League Calibrated · P4"}])
        recommended = get_phase4()["recommended_model_id"]
    if recommended not in {model["id"] for model in models}:
        recommended = "calibrated_ensemble" if status["backtest_ready"] else "xgboost"
    return {"matches": len(data), "leagues": sorted(data.league.unique()), "start": str(data.date.min().date()),
            "data_as_of": str(data.date.max().date()), "models": models, "recommended_model": recommended, "status": status}

class APIRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


ClubName = Annotated[str, Field(min_length=1, max_length=150)]
CompetitionName = Annotated[str, Field(min_length=1, max_length=60)]


class PredictionRequest(APIRequest):
    home_team: ClubName
    away_team: ClubName
    league: CompetitionName = "Premier_League"
    model_type: str = Field(default="xgboost", min_length=1, max_length=40)
    draw_sensitive: bool = False

@app.get("/api/leagues")
def get_leagues():
    df = get_data()
    if df is None:
        return {"leagues": ["Premier_League", "La_Liga", "Serie_A", "Bundesliga", "Ligue_1"]}
    leagues = df["league"].unique().tolist()
    return {"leagues": leagues}

@app.get("/api/teams")
def get_teams(league: Optional[str] = None):
    df = get_data()
    if df is None:
        return {"teams": []}
    if league:
        filtered = df[df["league"] == league]
    else:
        filtered = df
    teams = sorted(list(set(filtered["home_team"].unique()).union(set(filtered["away_team"].unique()))))
    return {"league": league, "teams": teams}

@app.post("/api/predict")
def predict(req: PredictionRequest):
    try:
        predictor = MatchPredictor(model_type=req.model_type)
        res = predictor.predict_match(req.home_team, req.away_team, req.league)
        if req.draw_sensitive:
            report = get_phase5()
            if req.model_type != report["model_id"]:
                raise ValueError("Draw-sensitive policy is available only for the validation-selected model")
            scores = res["probabilities"].copy()
            scores["draw"] *= report["policy"]["multiplier"]
            chosen = max(scores, key=scores.get)
            res["decision_policy"] = {"outcome": {"away_win":"Away Win", "draw":"Draw", "home_win":"Home Win"}[chosen],
                                      "draw_multiplier": report["policy"]["multiplier"], "probabilities_unchanged": True}
        return res
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except (FileNotFoundError, RuntimeError) as e:
        raise HTTPException(status_code=503, detail="Prediction resources unavailable; run the pipeline")

@app.get("/api/elo-rankings")
def get_elo_rankings(league: str = "Premier_League"):
    _, state = history()
    rankings = [{"team": team, "elo": round(elo, 1)} for (lg, team), elo in state.ratings.items() if lg == league]
    return {"league": league, "data_as_of": str(state.last_date.date()), "rankings": sorted(rankings, key=lambda x: x["elo"], reverse=True)}

@app.get("/api/team-profile")
def get_team_profile(league: str, team: str, window: int = Query(10, ge=3, le=20)):
    data, state = history()
    try:
        return team_profile(data, state.ratings, league, team, window)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

@app.get("/api/h2h")
def get_h2h(home_team: str, away_team: str, league: Optional[str] = None):
    df = get_data()
    if df is None:
        return {"matches": []}

    if league:
        df = df[df.league == league]
    matches = df[
        ((df["home_team"] == home_team) & (df["away_team"] == away_team)) |
        ((df["home_team"] == away_team) & (df["away_team"] == home_team))
    ].sort_values("date", ascending=False).head(10)

    h2h_list = []
    for _, m in matches.iterrows():
        h2h_list.append({
            "date": str(m["date"].date()),
            "league": m["league"],
            "home_team": m["home_team"],
            "away_team": m["away_team"],
            "score": f"{int(m['home_goals'])}-{int(m['away_goals'])}",
            "result": m["result"]
        })

    return {"home_team": home_team, "away_team": away_team, "total_meetings": len(h2h_list), "history": h2h_list}

@app.get("/api/metrics")
def get_metrics():
    if METRICS_PATH.exists():
        with open(METRICS_PATH, "r") as f:
            return json.load(f)
    return []

@app.get("/api/backtest")
def get_backtest():
    path = BACKTEST_ARTIFACTS / "backtest_report.json"
    if not path.exists():
        raise HTTPException(status_code=503, detail="Backtest unavailable; run python run_pipeline.py --backtest")
    return json.loads(path.read_text(encoding="utf-8"))

@app.get("/api/phase3")
def get_phase3():
    path = PHASE3_ARTIFACTS / "strength_report.json"
    if not path.exists():
        raise HTTPException(status_code=503, detail="Phase 3 unavailable; run python run_pipeline.py --phase3")
    return json.loads(path.read_text(encoding="utf-8"))

@app.get("/api/phase4")
def get_phase4():
    path = PHASE4_ARTIFACTS / "benchmark_report.json"
    if not path.exists():
        raise HTTPException(status_code=503, detail="Phase 4 unavailable; run python run_pipeline.py --phase4")
    return json.loads(path.read_text(encoding="utf-8"))

@app.get("/api/phase5")
def get_phase5():
    path = PHASE5_ARTIFACTS / "prospective_report.json"
    if not path.exists():
        raise HTTPException(status_code=503, detail="Phase 5 unavailable; run python run_pipeline.py --phase5")
    report = json.loads(path.read_text(encoding="utf-8"))
    phase4_path = PHASE4_ARTIFACTS / "benchmark_report.json"
    if not phase4_path.exists() or file_digest(phase4_path) != report["fingerprints"]["phase4_report_sha256"]:
        raise HTTPException(status_code=503, detail="Phase 5 report is stale; run python run_pipeline.py --phase5")
    source = PHASE3_MASTER if PHASE3_MASTER.exists() else MASTER
    if file_digest(source) != report["fingerprints"]["evaluation_source_sha256"]:
        raise HTTPException(status_code=503, detail="Dataset changed; run python run_pipeline.py --phase5 to evaluate the frozen models")
    return report

@app.get("/api/phase6")
@app.get("/api/monitoring")
def get_phase6():
    path=PHASE6_ARTIFACTS/"monitoring_report.json"
    if not path.exists():
        raise HTTPException(status_code=503,detail="Monitoring unavailable; run python run_pipeline.py --phase6")
    report=json.loads(path.read_text(encoding="utf-8"))
    paths={"phase5_report_sha256":PHASE5_ARTIFACTS/"prospective_report.json",
           "phase4_report_sha256":PHASE4_ARTIFACTS/"benchmark_report.json",
           "frozen_forecasts_sha256":PHASE5_ARTIFACTS/"frozen_forecasts.csv",
           "phase2_sha256":BACKTEST_ARTIFACTS/"calibrated_ensemble_model.joblib",
           "phase3_sha256":PHASE3_ARTIFACTS/"strength_ensemble_model.joblib",
           "model_sha256":PHASE4_ARTIFACTS/"league_ensemble_model.joblib",
           "predictions_sha256":PHASE4_ARTIFACTS/"benchmark_predictions.csv",
           "source_sha256":PHASE3_MASTER if PHASE3_MASTER.exists() else MASTER}
    if any(not p.exists() or file_digest(p)!=report["fingerprints"].get(key) for key,p in paths.items()):
        raise HTTPException(status_code=503,detail="Monitoring report is stale; run Phase 5 then Phase 6")
    return report


class FixtureImportRequest(APIRequest):
    csv: str = Field(max_length=2_000_000)


class FixtureForecastRequest(APIRequest):
    source: str = Field(min_length=1,max_length=32)
    fixture_id: str = Field(min_length=1, max_length=100)


def local_write(request):
    # The local dashboard is not an authenticated public write API.
    origin = request.headers.get("origin")
    peer=request.client.host if request.client else None
    if request_mode(request.scope)!="local" or peer not in {"127.0.0.1","::1"} or (origin and origin not in {"http://127.0.0.1:8000","http://localhost:8000"}):
        raise HTTPException(status_code=403, detail="Fixture writes are restricted to the local dashboard")


def fixture_action(action):
    try:
        return action()
    except ValueError as exc:
        raise HTTPException(status_code=422,detail=str(exc)) from exc
    except (OSError, RuntimeError, KeyError, sqlite3.Error) as exc:
        raise HTTPException(status_code=503,detail="Fixture resources unavailable or inconsistent; inspect local data and model artifacts") from exc


@app.get("/api/fixtures")
def get_fixtures():
    return fixture_action(fixture_service.fixture_dashboard)


class UCLPredictionRequest(APIRequest):
    home_team: str = Field(min_length=1,max_length=150)
    away_team: str = Field(min_length=1,max_length=150)
    neutral: bool = False


@app.get("/api/champions-league")
def get_ucl(request: Request = None):
    mode=request_mode(request.scope) if request is not None else mode_from_env()
    return fixture_action(lambda:ucl_service.overview(historical_only=mode=="demo"))


@app.get("/api/champions-league/season")
def get_ucl_season(season: str):
    return fixture_action(lambda: ucl_service.season_view(season))


@app.post("/api/champions-league/predict")
def predict_ucl(req: UCLPredictionRequest):
    return fixture_action(lambda: ucl_service.forecast(req.home_team,req.away_team,req.neutral))


class UCLTournamentRequest(APIRequest):
    clubs: list[ClubName] = Field(min_length=4,max_length=16)
    trials: int = Field(default=10000,ge=1000,le=20000,strict=True)
    seed: int = Field(default=42,ge=0,le=4294967295,strict=True)


@app.get("/api/champions-league/tournament/options")
def tournament_options():
    return fixture_action(ucl_tournament.options)


@app.post("/api/champions-league/tournament")
def tournament_simulate(req: UCLTournamentRequest):
    return fixture_action(lambda: ucl_tournament.simulate(req.clubs,req.trials,req.seed))


class UCLLeagueStageRequest(APIRequest):
    season: str = Field(min_length=7, max_length=7)
    trials: int = Field(default=10000, ge=1000, le=20000, strict=True)
    seed: int = Field(default=42, ge=0, le=4294967295, strict=True)


@app.get("/api/champions-league/league-stage/options")
def league_stage_options():
    return fixture_action(ucl_league_stage.options)


@app.post("/api/champions-league/league-stage")
def league_stage_simulate(req: UCLLeagueStageRequest):
    return fixture_action(lambda: ucl_league_stage.simulate(req.season, req.trials, req.seed))


class TacticalRequest(APIRequest):
    competition: str = Field(min_length=1, max_length=60)
    home: str = Field(min_length=1, max_length=150)
    away: str = Field(min_length=1, max_length=150)
    neutral: bool = False


@app.get("/api/tactical/options")
def tactical_options():
    return fixture_action(tactical.options)


@app.post("/api/tactical/analyze")
def tactical_analyze(req: TacticalRequest):
    return fixture_action(lambda: tactical.analyze(req.competition, req.home, req.away, req.neutral))


class LiveSyncRequest(APIRequest):
    competition: str = Field(min_length=1,max_length=60)


class LiveForecastRequest(LiveSyncRequest):
    fixture_id: str = Field(min_length=1,max_length=100)


@app.get("/api/live")
def live_dashboard(competition: str = "Premier_League"):
    return fixture_action(lambda: live_service.dashboard(competition))


@app.post("/api/live/sync")
def live_sync(req: LiveSyncRequest, request: Request):
    local_write(request)
    pipeline=getattr(request.app.state,"pipeline",None) or make_pipeline()[0]
    try:
        return fixture_action(lambda: pipeline.run(req.competition))
    except HTTPException as exc:
        if isinstance(exc.__cause__,PipelineBusy):
            raise HTTPException(status_code=409,detail=exc.detail) from exc
        raise


@app.post("/api/live/predict")
def live_predict(req: LiveForecastRequest, request: Request):
    local_write(request)
    return fixture_action(lambda: live_service.predict(req.competition,req.fixture_id))


@app.get("/api/live/ledger/export")
def live_export(competition: str = "Premier_League"):
    result = fixture_action(lambda: live_service.dashboard(competition))
    return Response(json.dumps(result["ledger"],ensure_ascii=False,allow_nan=False,indent=2),
                    media_type="application/json",headers={"Content-Disposition":
                    'attachment; filename="footbot_live_ledger.json"'})


@app.get("/api/pipeline")
def pipeline_status(request: Request):
    pipeline=getattr(request.app.state,"pipeline",None)
    error=getattr(request.app.state,"pipeline_configuration_error",None)
    if pipeline is None:
        pipeline,error=make_pipeline()
    worker=getattr(request.app.state,"pipeline_worker",None)
    report=fixture_action(pipeline.status)
    report.update(configuration_error=error,worker_running=bool(worker and worker.running),
                  worker_heartbeat=worker.last_heartbeat if worker else None,worker_error=worker.error if worker else None)
    return report


@app.get("/api/pipeline/export")
def pipeline_export(request: Request):
    return Response(json.dumps(pipeline_status(request),ensure_ascii=False,allow_nan=False,indent=2),
                    media_type="application/json",headers={"Content-Disposition":'attachment; filename="footbot_pipeline_report.json"'})


@app.get("/api/pipeline/readiness")
def pipeline_readiness(request: Request, competition: Optional[str] = None):
    pipeline=getattr(request.app.state,"pipeline",None) or make_pipeline()[0]
    return fixture_action(lambda: readiness_audit(pipeline,competition))


@app.get("/api/pipeline/readiness/export")
def readiness_export(request: Request, competition: Optional[str] = None):
    return Response(json.dumps(pipeline_readiness(request,competition),ensure_ascii=False,allow_nan=False,indent=2),
                    media_type="application/json",headers={"Content-Disposition":'attachment; filename="footbot_readiness_report.json"'})


@app.post("/api/fixtures/import")
def import_fixtures(req: FixtureImportRequest, request: Request):
    local_write(request)
    return fixture_action(lambda: fixture_service.import_csv(req.csv))


@app.post("/api/fixtures/sync")
def sync_fixtures(request: Request):
    local_write(request)
    return fixture_action(fixture_service.sync_provider)


@app.post("/api/fixtures/predict")
def record_fixture_forecast(req: FixtureForecastRequest, request: Request):
    local_write(request)
    if req.source not in {SOURCE_CSV,SOURCE_PROVIDER}:
        raise HTTPException(status_code=422, detail="Unknown fixture source")
    return fixture_action(lambda: fixture_service.predict_fixture(req.source,req.fixture_id))


@app.get("/api/fixtures/template")
def fixture_template():
    return Response(",".join(CSV_FIELDS)+"\r\n",media_type="text/csv",
                    headers={"Content-Disposition":'attachment; filename="footbot_fixtures_template.csv"'})


@app.get("/api/fixtures/ledger/export")
def export_ledger():
    ledger = fixture_action(lambda: FixtureStore().audit_export())
    return Response(json.dumps(ledger,ensure_ascii=False,indent=2,allow_nan=False),media_type="application/json",
                    headers={"Content-Disposition":'attachment; filename="footbot_prediction_ledger.json"'})

# Serve Web Front-End
if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")

    @app.get("/")
    def serve_frontend(request: Request):
        mode=request_mode(request.scope)
        html=(WEB_DIR / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(html.replace("<body>",f'<body data-mode="{mode}">',1),headers={"Cache-Control":"no-store"})

if __name__ == "__main__":
    import uvicorn
    from src.local_config import load_provider_token
    try:
        mode,host,port=launch_config()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    if mode=="local":
        load_provider_token()
    uvicorn.run("app:app", host=host, port=port, ws="none", proxy_headers=False, server_header=False)
