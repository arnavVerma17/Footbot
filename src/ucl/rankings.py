"""Presentation-only historical and combined UCL club rankings.

These are explicitly not UEFA coefficients or features of the prediction model.
"""
from collections import defaultdict

STAGE_POINTS = {"Group stage": 0, "League stage": 0, "Knockout play-offs": 0,
                "Round of 16": 1, "Quarterfinals": 3, "Semifinals": 5, "Final": 8}
CHAMPION_POINTS = 12
DEFAULT_STRENGTH_WEIGHT = 60


def _historical(rows, summaries, clubs):
    stats = {c["name"]: {**c, "seasons": 0, "titles": 0, "finals": 0,
            "semifinals_or_better": 0, "quarterfinals_or_better": 0,
            "round_of_16_or_better": 0, "legacy_points": 0,
            "matches": 0, "wins": 0, "draws": 0, "losses": 0} for c in clubs}
    deepest = defaultdict(int)
    champions = {s["season"]:s["champion"] for s in summaries}
    for m in rows:
        if m["stage"] not in STAGE_POINTS:
            raise ValueError(f"Unknown UCL stage for ranking: {m['stage']}")
        for side,other in (("home","away"),("away","home")):
            name = m[side]
            key = (m["season"],name)
            deepest[key] = max(deepest[key],STAGE_POINTS[m["stage"]])
            s = stats[name]
            gf,ga = m[side+"_goals"],m[other+"_goals"]
            s["matches"] += 1
            s["wins"] += int(gf>ga)
            s["draws"] += int(gf==ga)
            s["losses"] += int(gf<ga)
    # Only the deepest finish per season scores: do not count each leg or stage twice.
    for (season,name),finish in deepest.items():
        s = stats[name]
        champion = champions[season]==name
        s["seasons"] += 1
        s["titles"] += int(champion)
        s["finals"] += int(finish>=8)
        s["semifinals_or_better"] += int(finish>=5)
        s["quarterfinals_or_better"] += int(finish>=3)
        s["round_of_16_or_better"] += int(finish>=1)
        s["legacy_points"] += CHAMPION_POINTS if champion else finish
    for s in stats.values():
        s["win_rate"] = s["wins"]/s["matches"] if s["matches"] else 0.0
    ordered = sorted(stats.values(),key=lambda s:(-s["legacy_points"],-s["titles"],-s["finals"],
                     -s["semifinals_or_better"],-s["wins"],s["name"]))
    for i,s in enumerate(ordered,1):
        s["historical_rank"] = i
    return ordered


def build_rankings(rows, summaries, clubs):
    historical = _historical(rows,summaries,clubs)
    current = sorted([s for s in historical if s["latest_season"]],key=lambda s:(-s["elo"],s["name"]))
    if not current:
        raise ValueError("No clubs in latest imported UCL season")
    elo_min,elo_max = min(s["elo"] for s in current),max(s["elo"] for s in current)
    max_legacy = max(s["legacy_points"] for s in historical)
    for i,s in enumerate(current,1):
        s["strength_rank"] = i
        s["strength_score"] = 100*(s["elo"]-elo_min)/(elo_max-elo_min) if elo_max>elo_min else 50.0
    # Historical index is relative to the strongest legacy across the entire archive.
    for s in historical:
        s["historical_score"] = 100*s["legacy_points"]/max_legacy if max_legacy else 0.0
    w=DEFAULT_STRENGTH_WEIGHT/100
    overall = [{**s,"overall_score":w*s["strength_score"]+(1-w)*s["historical_score"]} for s in current]
    overall.sort(key=lambda s:(-s["overall_score"],-s["strength_score"],s["name"]))
    for i,s in enumerate(overall,1):
        s["overall_rank"] = i
    return {"current":current,"historical":historical,"overall":overall,
            "method":{"strength_weight":DEFAULT_STRENGTH_WEIGHT,"historical_weight":100-DEFAULT_STRENGTH_WEIGHT,
                "stage_points":{"Champion":CHAMPION_POINTS,"Runner-up":STAGE_POINTS["Final"],
                    "Semi-finalist":STAGE_POINTS["Semifinals"],"Quarter-finalist":STAGE_POINTS["Quarterfinals"],
                    "Round of 16":STAGE_POINTS["Round of 16"],"Earlier exit":0},
                "elo_min":elo_min,"elo_max":elo_max,"max_legacy_points":max_legacy,
                "scope":"Current and overall: clubs in the latest imported season. Historical: all clubs in the imported archive.",
                "note":"Unofficial descriptive indices, not probabilities or UEFA coefficients. Historical performance does not change the prediction model."}}
