"""Historical tournament views; no domestic model or official ranking claim."""
from collections import defaultdict
from src.ucl.data import load_snapshot
from src.ucl.model import resources, forecast
from src.ucl.rankings import build_rankings
from src.fixtures.store import FixtureStore
from src.fixtures.service import provider_configured

UCL_NAME="Champions_League"


def season_summary(matches):
    final=next(m for m in matches if m["stage"]=="Final")
    decisive=final["penalties"] or final["final_score"]
    if decisive[0]==decisive[1]:
        raise ValueError("Imported final has no decisive result")
    champion=final["home"] if decisive[0]>decisive[1] else final["away"]
    return {"season":matches[0]["season"],"matches":len(matches),
            "clubs":len({m[k] for m in matches for k in ("home","away")}),
            "champion":champion,"final":final,"start":matches[0]["date"],"end":matches[-1]["date"]}


def overview(store=None, *, historical_only=False):
    rows,manifest,codes,model,report,state=resources()
    seasons=defaultdict(list)
    for m in rows:
        seasons[m["season"]].append(m)
    latest=list(seasons)[-1]
    latest_clubs={m[k] for m in seasons[latest] for k in ("home","away")}
    clubs=[{"name":name,"country":country,"last_seen":state.last_seen[name],
            "latest_season":name in latest_clubs,"elo":round(state.elo[name],1)}
           for name,country in sorted(codes.items())]
    ranked=sorted([c for c in clubs if c["latest_season"]],key=lambda c:(-c["elo"],c["name"]))
    summaries=[season_summary(lst) for lst in reversed(list(seasons.values()))]
    ranking_views=build_rankings(rows,summaries,clubs)
    # A hosted historical demo must not touch the private fixture ledger or
    # disclose whether the local provider is configured.
    fixtures=[] if historical_only else [f for f in (store or FixtureStore()).fixtures() if f["league"]==UCL_NAME]
    return {"matches":len(rows),"clubs":clubs,"seasons":summaries,
            "latest_season":latest,"data_as_of":rows[-1]["date"],"rankings":ranked,"ranking_views":ranking_views,"report":report,
            "fixtures":fixtures,"provider_configured":False if historical_only else provider_configured(),
            "source":{"name":manifest["source"],"license":manifest["license"],"scope":manifest["scope"],
                      "url":"https://github.com/openfootball/champions-league"}}


def season_view(season):
    # Historical standings and results come entirely from the verified archive.
    # Loading prediction artifacts here makes a read-only season view needlessly
    # depend on trained models and their benchmark fingerprints.
    rows,_,_,codes=load_snapshot()
    matches=[m for m in rows if m["season"]==season]
    if not matches:
        raise ValueError("Unknown Champions League season")
    stage="League stage" if any(m["stage"]=="League stage" for m in matches) else "Group stage"
    pool=[m for m in matches if m["stage"]==stage]
    grouped=stage=="Group stage" and all(m["group"] for m in pool)
    stats={}
    for m in pool:
        for side,other in (("home","away"),("away","home")):
            team=m[side]
            key=(m["group"] if grouped else "",team)
            if key not in stats:
                stats[key]={"club":team,"country":codes[team],"group":key[0],"played":0,
                            "wins":0,"draws":0,"losses":0,"gf":0,"ga":0,"gd":0,"points":0}
            s=stats[key]
            gf,ga=m[side+"_goals"],m[other+"_goals"]
            s["played"]+=1
            s["wins"]+=int(gf>ga)
            s["draws"]+=int(gf==ga)
            s["losses"]+=int(gf<ga)
            s["gf"]+=gf
            s["ga"]+=ga
            s["gd"]=s["gf"]-s["ga"]
            s["points"]=3*s["wins"]+s["draws"]
    performance=sorted(stats.values(),key=lambda s:(s["group"],-s["points"],-s["gd"],-s["gf"],s["club"]))
    positions=defaultdict(int)
    for s in performance:
        positions[s["group"]]+=1
        s["rank"]=positions[s["group"]]
    return {"summary":season_summary(matches),"matches":list(reversed(matches)),"stage":stage,
            "stages":list(dict.fromkeys(m["stage"] for m in matches)),
            "club_names":sorted({m[k] for m in matches for k in ("home","away")}),
            "performance":performance,"grouped":grouped,
            "note":"Computed from 90-minute results; ordered by points, goal difference and goals scored, not official UEFA tie-breakers."
                   + (" Group identities were not supplied for this season; global group-stage performance comparison only." if stage=="Group stage" and not grouped else "")}
