"""Verified historical views independent of prediction and fixture storage."""
from collections import defaultdict

from src.ucl.data import load_snapshot


def season_summary(matches):
    final=next(m for m in matches if m["stage"]=="Final")
    decisive=final["penalties"] or final["final_score"]
    if decisive[0]==decisive[1]:
        raise ValueError("Imported final has no decisive result")
    champion=final["home"] if decisive[0]>decisive[1] else final["away"]
    return {"season":matches[0]["season"],"matches":len(matches),
            "clubs":len({m[k] for m in matches for k in ("home","away")}),
            "champion":champion,"final":final,"start":matches[0]["date"],"end":matches[-1]["date"]}


def season_view(season):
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
