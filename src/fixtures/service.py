"""Fixture ingestion and guarded prospective forecasts using the frozen hybrid."""
import json
import os
from collections import defaultdict
from datetime import timedelta

import requests

from src.evaluation.backtest import file_digest
from src.evaluation.phase5 import frozen_resources
from src.prediction.match_predictor import MatchPredictor, history
from src.settings import ROOT, MASTER, PHASE3_MASTER, PHASE4_ARTIFACTS
from src.fixtures.store import (FixtureStore, LEAGUES, SOURCE_CSV, SOURCE_PROVIDER, clean_fixture,
    parse_csv, schedule_block, timestamp, utcnow)

LEAGUE_MAX_AGE = 14
TEAM_MAX_AGE = 30


def provider_configured():
    return bool(os.environ.get("FOOTBALL_DATA_TOKEN", "").strip())


def team_catalog(data):
    catalog = defaultdict(set)
    for lg, group in data.groupby("league"):
        catalog[lg].update(group.home_team)
        catalog[lg].update(group.away_team)
    # Fixture display can resolve UCL club identities, but does not route these
    # fixtures through the domestic model or its prospective ledger.
    from src.ucl.data import load_snapshot
    try:
        catalog["Champions_League"].update(load_snapshot()[3])
    except (OSError,ValueError,KeyError):
        pass
    return catalog


def history_dates(data):
    league_dates, team_dates = {}, {}
    for league, group in data.groupby("league"):
        league_dates[league] = group.date.max().date()
        for side in ("home_team", "away_team"):
            for team, date in group.groupby(side).date.max().items():
                key = (league,team)
                team_dates[key] = max(date.date(),team_dates.get(key,date.date()))
    return league_dates,team_dates


def freshness_block(fixture, latest, league_dates, team_dates, now):
    cutoff = now.date()
    # The source is day-level, not kickoff-level. Never consume same-day records.
    if latest>=cutoff:
        return "History includes today's or future dates; day-level data must end before today"
    league = fixture["league"]
    last = league_dates.get(league)
    if last is None or (cutoff-last).days>LEAGUE_MAX_AGE:
        return f"League history is stale (maximum {LEAGUE_MAX_AGE} days); import recent completed matches"
    for side in ("home","away"):
        name = fixture[f"{side}_canonical"]
        date = team_dates.get((league,name))
        if date is None or (cutoff-date).days>TEAM_MAX_AGE:
            return f"{name or fixture[f'{side}_team']} has stale or missing match history (maximum {TEAM_MAX_AGE} days)"
    return None


def eligibility(fixture, data, dates, now):
    if fixture["league"]=="Champions_League":
        return "UCL model is a separate historical simulation; prospective UCL recording is not enabled"
    reason = schedule_block(fixture, now)
    return reason or freshness_block(fixture, data.date.max().date(), *dates, now)


def import_csv(content, store=None):
    store = store or FixtureStore()
    data,_ = history()
    now = utcnow()
    return store.import_records(parse_csv(content, team_catalog(data), now), SOURCE_CSV, now)


def _provider_payload(response, catalog, now):
    if not isinstance(response,dict) or not isinstance(response.get("matches"),list):
        raise ValueError("Provider returned an unexpected match response")
    records = []
    for match in response["matches"]:
        code = match["competition"]["code"]
        if code not in LEAGUES:
            continue
        home,away = match["homeTeam"],match["awayTeam"]
        status = match["status"]
        score = match.get("score",{}).get("fullTime",{}) if status=="FINISHED" else {}
        row = {"fixture_id":match["id"],"league":LEAGUES[code],"home_team":home["name"],
              "away_team":away["name"],"kickoff_utc":match["utcDate"],"status":status,
              "home_goals":score.get("home"),"away_goals":score.get("away")}
        records.append(clean_fixture(row,SOURCE_PROVIDER,catalog,now,
             home_names=[home["name"],home.get("shortName",""),home.get("tla","")],
             away_names=[away["name"],away.get("shortName",""),away.get("tla","")]))
    return records


def sync_provider(store=None):
    """Fetch one bounded window and tracked unsettled fixtures; import atomically."""
    token = os.environ.get("FOOTBALL_DATA_TOKEN","").strip()
    if not token:
        raise ValueError("Football-data.org token is not configured. Set FOOTBALL_DATA_TOKEN in the server environment or import CSV.")
    store = store or FixtureStore()
    data,_ = history()
    catalog = team_catalog(data)
    now = utcnow()
    headers = {"X-Auth-Token":token,"Accept":"application/json"}
    url = "https://api.football-data.org/v4/matches"

    def fetch(params):
        try:
            response = requests.get(url,params=params,headers=headers,timeout=(5,12),allow_redirects=False)
            if response.status_code!=200:
                raise ValueError(f"Provider returned HTTP {response.status_code}; check API access and rate limits")
            return _provider_payload(response.json(),catalog,now)
        except requests.RequestException:
            raise ValueError("Fixture provider could not be reached; existing fixture records were preserved") from None
        except (KeyError,TypeError,AttributeError):
            raise ValueError("Provider response did not match the documented fixture schema") from None

    records = fetch({"competitions":",".join(LEAGUES),"dateFrom":str(now.date()-timedelta(days=30)),
                     "dateTo":str(now.date()+timedelta(days=14))})
    indexed = {r["fixture_id"]:r for r in records}
    # Recover results for old, still unsettled predictions outside the rolling window.
    outstanding = [e["fixture"]["fixture_id"] for e in store.ledger()["entries"]
                   if e["fixture"]["source"]==SOURCE_PROVIDER and e["settlement"]=="pending" and e["fixture"]["fixture_id"] not in indexed]
    if outstanding:
        # Bounded to keep each interactive synchronization within the request budget.
        for record in fetch({"ids":",".join(outstanding[:50])}):
            indexed[record["fixture_id"]]=record
    return store.import_records(list(indexed.values()),SOURCE_PROVIDER,now)


def fixture_dashboard(store=None):
    store = store or FixtureStore()
    data,_ = history()
    dates = history_dates(data)
    now = utcnow()
    ledger = store.ledger()
    recorded = {(e["fixture"]["source"],e["fixture"]["fixture_id"]) for e in ledger["entries"]}
    fixtures = []
    for fixture in store.fixtures():
        existing = (fixture["source"],fixture["fixture_id"]) in recorded
        reason = "Forecast already recorded" if existing else eligibility(fixture,data,dates,now)
        fixtures.append({**fixture,"eligible":reason is None,"reason":reason,"recorded":existing})
    return {"fixtures":fixtures,"ledger":ledger,"provider_configured":provider_configured(),
            "now_utc":now.isoformat(),"data_as_of":str(data.date.max().date()),
            "freshness_policy":{"league_days":LEAGUE_MAX_AGE,"team_days":TEAM_MAX_AGE,"fixture_hours":48,"horizon_days":7}}


def resource_fingerprints():
    report_path = PHASE4_ARTIFACTS/"benchmark_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if report["recommended_model_id"]!="phase4_global":
        raise ValueError("Current frozen ledger requires the validation-selected Phase 4 global model")
    paths = {**frozen_resources(report),"report_sha256":report_path,
             "data_sha256":PHASE3_MASTER if PHASE3_MASTER.exists() else MASTER,
             "config_sha256":ROOT/"config.yaml","predictor_sha256":ROOT/"src/prediction/match_predictor.py",
             "prematch_sha256":ROOT/"src/features/prematch.py","strength_sha256":ROOT/"src/features/strength.py",
             "poisson_sha256":ROOT/"src/features/poisson.py"}
    return {key:file_digest(path) for key,path in paths.items()}


def predict_fixture(source, fixture_id, store=None):
    store = store or FixtureStore()
    fixture = next((f for f in store.fixtures() if (f["source"],f["fixture_id"])==(source,fixture_id)),None)
    if fixture is None:
        raise ValueError("Fixture not found")
    if any((e["fixture"]["source"],e["fixture"]["fixture_id"])==(source,fixture_id) for e in store.ledger()["entries"]):
        raise ValueError("A forecast already exists for this match")
    now = utcnow()
    data,_ = history()
    reason = eligibility(fixture,data,history_dates(data),now)
    if reason:
        raise ValueError(reason)
    # Capture resources before and after inference; reject concurrent artifact changes.
    fingerprints = resource_fingerprints()
    predictor = MatchPredictor("phase4_global")
    forecast = predictor.predict_match(fixture["home_canonical"],fixture["away_canonical"],fixture["league"],
                                       fixture_date=timestamp(fixture["kickoff_utc"]).date())
    if fingerprints!=resource_fingerprints():
        raise ValueError("Model or history changed while predicting; retry after the update")
    completed = utcnow()
    reason = eligibility(fixture,predictor.data_df,history_dates(predictor.data_df),completed)
    if reason:
        raise ValueError(reason)
    return store.record(fixture,forecast,fingerprints)
