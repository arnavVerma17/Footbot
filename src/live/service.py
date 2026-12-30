"""Complete-season provider sync, checked score-only replay, and prospective predictions."""
from collections import Counter
from datetime import timedelta
import os

import numpy as np
import requests

from src.fixtures.store import LEAGUES, STATUSES, resolve_team, name_key, timestamp, iso, utcnow
from src.live.model import resources as domestic_resources, sha
from src.live.store import LiveStore
from src.ucl.model import resources as ucl_resources, replay, predict_candidate, NAMES

UCL="Champions_League"
CODES={name:code for code,name in LEAGUES.items()}
DOMESTIC_COUNTS={"Premier_League":20,"La_Liga":20,"Serie_A":20,"Bundesliga":18,"Ligue_1":18}
LEAGUE_STAGES={"LEAGUE_STAGE","GROUP_STAGE","REGULAR_SEASON"}
KNOCKOUT={"PLAYOFFS","PLAYOFF_ROUND_1","PLAYOFF_ROUND_2","KNOCKOUT_ROUND_PLAY_OFFS","KNOCKOUT_PLAY_OFFS",
          "LAST_16","ROUND_OF_16","QUARTER_FINALS","SEMI_FINALS","FINAL"}
QUALIFIERS={"PRELIMINARY_ROUND","QUALIFICATION","QUALIFICATION_ROUND_1","QUALIFICATION_ROUND_2",
            "QUALIFICATION_ROUND_3","QUALIFICATION_PLAYOFFS"}
MAX_SYNC_AGE=timedelta(hours=48)

# Reviewed against the user's complete 2025/26 and 2026/27 provider schedules
# and competition-specific frozen archive catalogs. Exact ID, provider name,
# and first observed season are required. New archive identities enter replay
# with neutral Elo and earn history only through observed completed games.
REVIEWED_IDENTITIES={
    "Premier_League":{
        322:("Hull City AFC","Hull",2026,True),
        1076:("Coventry City FC","Coventry City",2026,False),
    },
    "La_Liga":{
        559:("Sevilla FC","Sevilla",2025,True),
        1048:("Real Oviedo","Real Oviedo",2025,False),
        84:("Málaga CF","Malaga",2026,True),
        560:("RC Deportivo La Coruña","La Coruna",2026,True),
        5335:("Real Racing Club de Santander","Racing Santander",2026,False),
    },
    "Serie_A":{
        7397:("Como 1907","Como",2025,True),
        487:("AC Pisa 1909","Pisa",2025,False),
        454:("Venezia FC","Venezia",2026,True),
    },
    "Bundesliga":{
        1:("1. FC Köln","FC Koln",2025,True),
        7:("Hamburger SV","Hamburg",2025,True),
        20:("FC St. Pauli 1910","St Pauli",2025,True),
        6:("FC Schalke 04","Schalke 04",2026,True),
        29:("SC Paderborn 07","Paderborn",2026,True),
        719:("SV 07 Elversberg","Elversberg",2026,False),
    },
    "Ligue_1":{
        532:("Angers SCO","Angers",2025,True),
        1045:("Paris FC","Paris FC",2025,False),
        545:("FC Metz","Metz",2025,True),
        535:("Le Mans FC","Le Mans",2026,False),
    },
    UCL:{
        7397:("Como 1907","Como 1907",2026,False),
        613:("Fenerbahçe SK","Fenerbahçe SK",2026,False),
        2016:("LASK Linz","LASK Linz",2026,False),
        1899:("PAE AEK","AEK Athen",2026,True),
        90:("Real Betis Balompié","Real Betis",2026,False),
        10233:("Sabah FK","Sabah FK",2026,False),
        5720:("Viking FK","Viking FK",2026,False),
    },
}


def _resolve_identity(competition,year,ident,names,catalog):
    if type(ident) is not int or ident<=0:
        return None
    reviewed=REVIEWED_IDENTITIES.get(competition,{})
    for expected_id,(provider_name,canonical,first_year,historical) in reviewed.items():
        if ident==expected_id or name_key(names[0])==name_key(provider_name):
            if ident!=expected_id or name_key(names[0])!=name_key(provider_name) or year<first_year:
                return None
            known=resolve_team(competition,[canonical],catalog)
            existing=resolve_team(competition,names,catalog)
            if (historical and known!=canonical) or (known is not None and known!=canonical):
                return None
            if existing and existing!=canonical:
                return None
            return canonical
    return resolve_team(competition,names,catalog)


def review_cached_identities(competition,store=None,*,apply=False,now=None):
    """Preview or append reviewed identity corrections; never refresh feed age."""
    rows,_,_,_=_archive(competition)
    catalog={competition:{m[k] for m in rows for k in ("home","away")}}

    def reviewed_only(year,ident,name):
        # Do not use generic aliases or fuzzy matching to repair cached records.
        if type(ident) is not int or ident not in REVIEWED_IDENTITIES.get(competition,{}):
            return None
        return _resolve_identity(competition,year,ident,[name,""],catalog)

    return (store or LiveStore()).review_identities(competition,reviewed_only,
                rule_sha256=sha(__file__),apply=apply,now=now)


class ProviderError(ValueError):
    """Only sanitized provider status and a bounded retry hint are exposed."""
    def __init__(self, message, status=None, retry_after=None):
        super().__init__(message)
        self.status=status
        self.retry_after=retry_after


def configured():
    return bool(os.environ.get("FOOTBALL_DATA_TOKEN","").strip())


def season_year(date):
    return date.year-(date.month<7)


def _archive(competition):
    if competition not in CODES:
        raise ValueError("Unknown competition")
    if competition==UCL:
        rows,_,_,model,report,_=ucl_resources()
        return rows,model,report,{"model_sha256":report["model_sha256"],"archive_sha256":report["data_sha256"],
                                  "model_code_sha256":report["code_sha256"]}
    archives,model,report=domestic_resources()
    return archives[competition],model,report,{"model_sha256":report["model_sha256"],
            "archive_sha256":report["source_sha256"],"model_code_sha256":report["code_sha256"]}


def _years(rows,now):
    start=int(rows[-1]["season"][:4])+1
    current=season_year(now.date())
    if current<start:
        return []
    if current-start>3:
        raise ValueError("Archive is more than four seasons behind; refresh the historical dataset first")
    return list(range(start,current+1))


def _score(match):
    if match["status"]!="FINISHED":
        return None,None
    score=match.get("score") or {}
    duration=score.get("duration")
    # FullTime may include extra time and penalties. Only regulation can settle this model.
    part=score.get("regularTime") or (score.get("fullTime") if duration=="REGULAR" else None)
    if not part:
        return None,None
    home=part.get("home",part.get("homeTeam"))
    away=part.get("away",part.get("awayTeam"))
    if type(home) is not int or type(away) is not int or not (0<=home<=99 and 0<=away<=99):
        return None,None
    return home,away


def normalize(payload,competition,year,catalog,now):
    if not isinstance(payload,dict) or not isinstance(payload.get("matches"),list):
        raise ValueError("Invalid provider season response")
    matches=payload["matches"]
    if any(not isinstance(payload.get(k),dict) for k in ("filters","competition","resultSet")) or any(not isinstance(m,dict) for m in matches):
        raise ValueError("Provider season response schema is incomplete")
    if (str(payload["filters"].get("season"))!=str(year)
        or payload["competition"].get("code")!=CODES[competition]
        or payload["resultSet"].get("count")!=len(matches)):
        raise ValueError("Provider season, competition or result count did not match the request")
    fixtures=[]; excluded=0; seen=set()
    try:
        league_dates=[timestamp(m["utcDate"]) for m in matches if m.get("stage") in LEAGUE_STAGES]
    except (KeyError,TypeError,AttributeError) as exc:
        raise ValueError("Provider match schema is incomplete") from exc
    league_start=min(league_dates) if league_dates else None
    for m in matches:
        try:
            stage=m["stage"]
            if int(m["season"]["startDate"][:4])!=year or m["competition"]["code"]!=CODES[competition]:
                raise ValueError("Match does not belong to the requested season")
            if competition==UCL and (stage in QUALIFIERS or
                (stage in {"PLAYOFFS","PLAYOFF_ROUND_1","PLAYOFF_ROUND_2"} and league_start and timestamp(m["utcDate"])<league_start)):
                excluded+=1
                continue
            if (competition==UCL and stage not in LEAGUE_STAGES|KNOCKOUT) or (competition!=UCL and stage!="REGULAR_SEASON"):
                raise ValueError("Unrecognized competition stage: "+str(stage))
            fid=str(m["id"]); kickoff=timestamp(m["utcDate"]); status=m["status"]
            if not fid.isdigit() or fid in seen or status not in STATUSES or (status=="FINISHED" and kickoff>=now):
                raise ValueError("Duplicate fixture or invalid status/kickoff")
            seen.add(fid)
            h,a=m.get("homeTeam") or {},m.get("awayTeam") or {}
            hg,ag=_score(m)
            def club(x):
                name=x.get("name") or "TBD"
                ident=x.get("id")
                canonical=_resolve_identity(competition,year,ident,[name,x.get("shortName") or ""],catalog)
                return ident,name,canonical
            hi,hn,hc=club(h);ai,an,ac=club(a)
            if (hi is not None and ai is not None and hi==ai) or (hc and ac and hc==ac):
                raise ValueError("Match has duplicate club identities")
            fixtures.append({"id":fid,"season":year,"stage":stage,"kickoff_utc":iso(kickoff),
                "status":status,"home_id":hi,"away_id":ai,"home":hn,"away":an,
                "home_canonical":hc,"away_canonical":ac,"home_goals":hg,"away_goals":ag,
                "neutral":competition==UCL and stage=="FINAL"})
        except (KeyError,TypeError,AttributeError) as exc:
            raise ValueError("Provider match schema is incomplete") from exc
    return {"competition":competition,"season":year,"provider_count":len(matches),
            "qualifiers_excluded":excluded,"fixtures":sorted(fixtures,key=lambda m:(m["kickoff_utc"],m["id"]))}


def _schedule_complete(snapshot):
    comp=snapshot["competition"]
    fixtures=snapshot["fixtures"]
    pool=[m for m in fixtures if comp!=UCL or m["stage"] in LEAGUE_STAGES]
    ids={m[k] for m in pool for k in ("home_id","away_id")}
    if None in ids:
        return False
    if comp==UCL:
        h,a=Counter(m["home_id"] for m in pool),Counter(m["away_id"] for m in pool)
        pairs={frozenset((m["home_id"],m["away_id"])) for m in pool}
        return len(ids)==36 and len(pool)==144 and len(pairs)==144 and all(h[i]==a[i]==4 for i in ids)
    n=DOMESTIC_COUNTS[comp]
    pairs={(m["home_id"],m["away_id"]) for m in pool}
    return len(ids)==n and len(pool)==n*(n-1) and len(pairs)==n*(n-1)


def sync(competition,store=None,*,now=None,fetch=None):
    token=os.environ.get("FOOTBALL_DATA_TOKEN","").strip()
    if not token and fetch is None:
        raise ValueError("Provider token missing: set FOOTBALL_DATA_TOKEN in the server environment")
    store=store or LiveStore();now=timestamp(now or utcnow())
    rows,_,_,_=_archive(competition)
    years=_years(rows,now)
    if not years:
        raise ValueError("No post-archive season to synchronize")
    catalog={competition:{m[k] for m in rows for k in ("home","away")}}
    def request(year):
        try:
            response=requests.get("https://api.football-data.org/v4/competitions/"+CODES[competition]+"/matches",
              params={"season":year},headers={"X-Auth-Token":token,"Accept":"application/json"},
              timeout=(5,10),allow_redirects=False)
            if response.status_code!=200:
                retry=None
                if response.status_code==429:
                    value=response.headers.get("Retry-After","")
                    if value.isdigit() and len(value)<=6:
                        retry=min(int(value),86400)
                raise ProviderError(f"Provider HTTP {response.status_code}; check season access and rate limits. Existing cache preserved.",response.status_code,retry)
            return response.json()
        except requests.RequestException:
            raise ProviderError("Provider unavailable; existing cache preserved") from None
    snapshots=[normalize((fetch or request)(year),competition,year,catalog,now) for year in years]
    return store.import_snapshots(competition,snapshots,now)


def _coverage(competition,rows,snapshots,now):
    years=_years(rows,now); selected={s["season"]:s for s in snapshots}
    issues=[]; unmapped=set(); completed=[]; missing_scores=0
    mapped_ids={}; mapped_names={}
    if not years:
        issues.append("No post-archive season available")
    current=years[-1] if years else None
    for year in years:
        s=selected.get(year)
        if s is None:
            issues.append(f"Missing season {year}/{str(year+1)[-2:]}")
            continue
        if not _schedule_complete(s):
            issues.append(f"Incomplete {year}/{str(year+1)[-2:]} schedule")
        if not timedelta(0)<=now-timestamp(s["observed_at"])<=MAX_SYNC_AGE:
            issues.append(f"Season {year}/{str(year+1)[-2:]} snapshot is stale (48h)")
        for m in s["fixtures"]:
            kickoff=timestamp(m["kickoff_utc"])
            for side in ("home","away"):
                ident=m[side+"_id"]; canonical=m[side+"_canonical"]
                if ident is not None and canonical:
                    if (ident in mapped_ids and mapped_ids[ident]!=canonical) or (canonical in mapped_names and mapped_names[canonical]!=ident):
                        issues.append("Provider identity mapping conflict")
                    mapped_ids[ident]=canonical; mapped_names[canonical]=ident
            if kickoff.date()>=now.date():
                if year!=current:
                    issues.append("Earlier season still has an unresolved future fixture")
                continue
            if m["status"]!="FINISHED":
                issues.append(f"Past fixture unresolved: {m['home']} vs {m['away']}")
                continue
            if m["home_goals"] is None or m["away_goals"] is None:
                missing_scores+=1
                continue
            for side in ("home","away"):
                if not m[f"{side}_canonical"]:
                    unmapped.add(m[side])
            if not m["home_canonical"] or not m["away_canonical"]:
                continue
            if kickoff.date().isoformat()<=rows[-1]["date"]:
                issues.append("Provider history overlaps frozen archive")
                continue
            hg,ag=m["home_goals"],m["away_goals"]
            completed.append({"date":kickoff.date().isoformat(),"season":f"{year}-{str(year+1)[-2:]}",
                              "home":m["home_canonical"],"away":m["away_canonical"],"neutral":m["neutral"],
                              "home_goals":hg,"away_goals":ag,"result":2 if hg>ag else 1 if hg==ag else 0})
    if unmapped:
        issues.append(f"{len(unmapped)} unrecognized completed-match club identities")
    if missing_scores:
        issues.append(f"{missing_scores} missing 90-minute final scores")
    keys=[(m["date"],m["home"],m["away"]) for m in completed]
    if len(keys)!=len(set(keys)):
        issues.append("Duplicate completed match identities")
    return years, current, sorted(completed,key=lambda m:(m["date"],m["home"],m["away"])), list(dict.fromkeys(issues)),sorted(unmapped)


def _prepare(competition,store,now):
    rows,model,report,fingerprints=_archive(competition)
    snapshots=store.snapshots(competition)
    years,current,completed,issues,unmapped=_coverage(competition,rows,snapshots,now)
    # Never show partially updated ratings as synchronized. If coverage fails, retain archive state.
    replayed=rows+completed if not issues else rows
    _,state=replay(replayed)
    if not issues and current is not None:
        state.begin(f"{current}-{str(current+1)[-2:]}")
    latest=replayed[-1]["date"]
    if not issues and (now.date()-timestamp(latest+"T00:00:00Z").date()).days>(45 if competition==UCL else 14):
        issues.append("Completed-match history is stale")
        _,state=replay(rows)
        latest=rows[-1]["date"]
    return rows, model, report, fingerprints, snapshots, years,current,completed,issues,unmapped,state,latest


def _eligibility(f,issues,state,now,recorded,competition):
    if recorded:
        return "Forecast already recorded"
    if issues:
        return "Season coverage not ready"
    if f["status"]!="TIMED":
        return "Kickoff not confirmed"
    kickoff=timestamp(f["kickoff_utc"])
    if not now<kickoff<=now+timedelta(days=7):
        return "Outside upcoming 7-day forecast window"
    for side in ("home","away"):
        club=f[side+"_canonical"]
        last=state.last_seen.get(club)
        if last is None:
            return "Club identity or history missing"
        max_age=90 if competition==UCL else 30
        if (now.date()-timestamp(last+"T00:00:00Z").date()).days>max_age:
            return "Recent team history is stale"
    return None


def dashboard(competition,store=None,*,now=None):
    store=store or LiveStore(); now=timestamp(now or utcnow())
    rows,_,report,_,snapshots,years,current,completed,issues,unmapped,state,latest=_prepare(competition,store,now)
    ledger=store.ledger(competition,snapshots)
    recorded={e["fixture"]["id"] for e in ledger["entries"]}
    active=next((s for s in snapshots if s["season"]==current),None)
    fixtures=active["fixtures"] if active else []
    upcoming=[]
    for m in fixtures:
        if timestamp(m["kickoff_utc"])>now and m["status"] in ("SCHEDULED","TIMED"):
            reason=_eligibility(m,issues,state,now,m["id"] in recorded,competition)
            upcoming.append({**m,"eligible":reason is None,"reason":reason})
    results=[m for m in fixtures if m["status"]=="FINISHED"][-20:][::-1]
    clubs={m[k] for m in fixtures for k in ("home_canonical","away_canonical") if m[k]}
    if not clubs:
        clubs={m[k] for m in rows if m["season"]==rows[-1]["season"] for k in ("home","away")}
    rankings=[{"club":c,"elo":round(state.context(c)["elo"],1),"last_played":state.context(c)["last_seen"],
               "matches":state.context(c)["games"]} for c in clubs if c in state.elo]
    benchmark=next(m for m in report["models"] if m["id"]==report["recommended_model"])
    return {"competition":competition,"provider_configured":configured(),"now_utc":iso(now),
            "archive_through":rows[-1]["date"],"rating_through":latest,"ready":not issues,
            "coverage_issues":issues[:25],"issue_count":len(issues),"unmapped_clubs":unmapped,
            "required_seasons":years,"snapshots":[{"season":s["season"],"observed_at":s["observed_at"],
                "fixtures":len(s["fixtures"]),"complete_schedule":_schedule_complete(s),"sha256":s["sha256"]}
                for s in snapshots],"imported_completed":len(completed),"ratings_updated":not issues,
            "model":report["recommended_label"],"benchmark":benchmark,
            "upcoming":upcoming[:40],"recent_results":results,
            "rankings":sorted(rankings,key=lambda x:(-x["elo"],x["club"])),"ledger":ledger}


def predict(competition,fixture_id,store=None,*,now=None,capture="manual",horizon_hours=None):
    store=store or LiveStore();provided_now=now;now=timestamp(now or utcnow())
    rows,model,report,fingerprints,snapshots,years,current,completed,issues,unmapped,state,latest=_prepare(competition,store,now)
    active=next((s for s in snapshots if s["season"]==current),None)
    fixture=next((m for m in active["fixtures"] if m["id"]==fixture_id),None) if active else None
    if fixture is None:
        raise ValueError("Fixture not found in current season cache")
    recorded=any(e["fixture"]["id"]==fixture_id for e in store.ledger(competition,snapshots)["entries"])
    reason=_eligibility(fixture,issues,state,now,recorded,competition)
    if reason:
        raise ValueError(reason)
    h,a=fixture["home_canonical"],fixture["away_canonical"]
    x=np.array([state.features(h,a,fixture["neutral"])])
    p=predict_candidate(model,x)[0]
    if fixture["neutral"]:
        reverse=predict_candidate(model,np.array([state.features(a,h,True)]))[0]
        p=(p+reverse[::-1])*.5
    forecast={"model":report["recommended_label"],"probabilities":dict(zip(NAMES,map(float,p))),
              "data_as_of":latest,"fingerprints":{**fingerprints,"replay_code_sha256":sha(__file__)},
              "neutral":fixture["neutral"],"capture_policy":capture,"capture_horizon_hours":horizon_hours,
              "note":"Score-only model; complete prior-day provider history. No future results or same-day scores used."}
    # If inference spans midnight UTC, the frozen prior-day state is no longer current.
    if provided_now is None and utcnow().date()!=now.date():
        raise ValueError("UTC day changed during prediction; refresh and retry")
    if _archive(competition)[3]!=fingerprints:
        raise ValueError("Model resources changed during prediction; retry")
    return store.record(competition,fixture,forecast,[s["snapshot_id"] for s in snapshots],now=provided_now)
