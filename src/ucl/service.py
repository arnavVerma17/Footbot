"""Historical tournament views; no domestic model or official ranking claim."""
from collections import defaultdict
from src.ucl.history import season_summary, season_view
from src.ucl.model import resources, forecast
from src.ucl.rankings import build_rankings
from src.fixtures.store import FixtureStore
from src.fixtures.service import provider_configured

UCL_NAME="Champions_League"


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
