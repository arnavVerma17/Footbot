"""Verified, normalized CC0-only domestic league snapshots and models."""
import copy
import hashlib
import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path

from src.ucl.public_prediction import train_model

ROOT = Path(__file__).resolve().parents[1] / "data" / "public_domestic"
SOURCE = "openfootball/football.json"
REVISION = "d2e7f3a19cc33c927bc094a6206e6251475cfa20"
VERSION = "domestic-public-logistic-v1"
# These are hashes of the normalized local extracts, not upstream blob hashes.
LEAGUES = {
    "en": ("Premier League", "a48c926f4cfd556e4a74664be4fee76ea7763fcf80f81ce67dae9068f17acb0c"),
    "es": ("La Liga", "3d9b94e9be260d25891804c6dff436325c29ff7176ad7c78fddcbde7a506e60d"),
    "de": ("Bundesliga", "b305e3d1ed352e0398af6aa941d814888e93f02bbfee53db5f0b6b781c772672"),
    "it": ("Serie A", "4234d916a1a38ce699bde116fdf18ea7fc7b80591d8f3c53ca3233cc53ec46f6"),
    "fr": ("Ligue 1", "e2fb27a2091a0de698ed7af376b281ab593301f149f4473bb79e0af310a3b55a"),
}
# Explicitly reviewed name transitions across the French source seasons.
FRENCH_ALIASES = {
    "AS Monaco": "AS Monaco FC",
    "Olympique Marseille": "Olympique de Marseille",
    "Paris Saint-Germain": "Paris Saint-Germain FC",
    "RC Strasbourg": "RC Strasbourg Alsace",
    "RC Lens": "Racing Club de Lens",
    "Stade Rennais": "Stade Rennais FC 1901",
}


def parse_snapshot(code, raw):
    label, digest = LEAGUES[code]
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Domestic snapshot checksum mismatch")
    data = json.loads(raw)
    if (data["source"], data["license"], data["revision"]) != (SOURCE, "CC0-1.0", REVISION):
        raise ValueError("Unapproved domestic source")
    aliases = FRENCH_ALIASES if code == "fr" else {}
    expected_years = list(range(2020, 2024 if code == "it" else 2025))
    rows, dates, clubs, years = [], set(), set(), []
    for entry in data["seasons"]:
        meta = entry["source_file"]
        year = int(meta["path"][:4])
        season = f"{year}-{(year+1)%100:02d}"
        years.append(year)
        if meta["path"] != f"{season}/{code}.1.json" or not re.fullmatch("[0-9a-f]{40}", meta["blob_sha1"]):
            raise ValueError("Unexpected source file identity")
        team_count = 18 if code == "de" or (code == "fr" and year >= 2023) else 20
        if meta["team_count"] != team_count or meta["count"] != team_count * (team_count-1):
            raise ValueError("Unexpected league season size")
        teams, pairs = set(), set()
        for record in entry["matches"]:
            stamp, home, away, hg, ag = record
            day = date.fromisoformat(stamp)
            home, away = aliases.get(home, home), aliases.get(away, away)
            if (day.isoformat() != stamp or not date(year, 7, 1) <= day < date(year+1, 7, 1)
                    or not home or not away or home == away
                    or any(type(g) is not int or not 0 <= g <= 30 for g in (hg, ag))
                    or (home, away) in pairs or (stamp, home) in dates or (stamp, away) in dates):
                raise ValueError("Invalid or duplicate domestic result")
            dates.update(((stamp, home), (stamp, away)))
            teams.update((home, away))
            pairs.add((home, away))
            rows.append({"season": season, "date": stamp, "home": home, "away": away,
                         "home_goals": hg, "away_goals": ag, "neutral": False,
                         "result": 2 if hg > ag else 1 if hg == ag else 0})
        if len(teams) != team_count or len(pairs) != team_count * (team_count-1):
            raise ValueError("Incomplete domestic round robin")
        clubs.update(teams)
    if years != expected_years:
        raise ValueError("Unexpected season coverage")
    return sorted(rows, key=lambda r: (r["date"], r["home"], r["away"])), clubs, label


def load_league(code):
    raw = (ROOT / f"{code}.json").read_bytes()
    return parse_snapshot(code, raw)


@lru_cache(maxsize=5)
def _fit_league(code, digest):
    rows, clubs, label = load_league(code)
    validation = "2022-23" if code == "it" else "2023-24"
    model = train_model(rows, clubs, digest, validation, VERSION)
    return {"label": label, "source": SOURCE, "license": "CC0-1.0",
            "revision": REVISION, "matches": len(rows), "model": model}


def domestic_models():
    # Revalidate file bytes on every call, even when fitted weights are cached.
    result = {}
    for code, (_, digest) in LEAGUES.items():
        load_league(code)
        result[code] = copy.deepcopy(_fit_league(code, digest))
    return result


def league_history():
    """Descriptive, season-scoped standings from verified completed results.

    Computed points, not official tables: disciplinary deductions and league-
    specific tie-breakers are not available in the source snapshots.
    """
    def counters():
        return dict(played=0, wins=0, draws=0, losses=0, gf=0, ga=0, points=0)

    def record(stats, gf, ga):
        result = "W" if gf > ga else "D" if gf == ga else "L"
        stats["played"] += 1
        stats[{"W":"wins", "D":"draws", "L":"losses"}[result]] += 1
        stats["gf"] += gf
        stats["ga"] += ga
        stats["points"] += {"W":3, "D":1, "L":0}[result]
        return result

    history = {}
    for code, (label, digest) in LEAGUES.items():
        rows, _, _ = load_league(code)
        seasons = []
        for name in sorted({r["season"] for r in rows}, reverse=True):
            games = [r for r in rows if r["season"] == name]
            clubs = {club: {"club":club, **counters(), "home":counters(), "away":counters(), "recent":[]}
                     for club in sorted({r[key] for r in games for key in ("home", "away")})}
            for game in games:
                for side, other in (("home", "away"), ("away", "home")):
                    club = clubs[game[side]]
                    gf, ga = game[side+"_goals"], game[other+"_goals"]
                    outcome = record(club, gf, ga)
                    record(club[side], gf, ga)
                    club["recent"] = (club["recent"] + [{"date":game["date"], "opponent":game[other],
                        "venue":side, "gf":gf, "ga":ga, "result":outcome}])[-5:]
            for club in clubs.values():
                club["gd"] = club["gf"] - club["ga"]
            table = sorted(clubs.values(), key=lambda c:(-c["points"], -c["gd"], -c["gf"], c["club"]))
            previous = None
            for position, club in enumerate(table, 1):
                key = (club["points"], club["gd"], club["gf"])
                club["rank"] = position if key != previous else last_rank
                previous, last_rank = key, club["rank"]
            seasons.append({"season":name, "start":games[0]["date"], "end":games[-1]["date"],
                            "matches":len(games), "goals":sum(g["home_goals"]+g["away_goals"] for g in games),
                            "home_wins":sum(g["result"]==2 for g in games), "draws":sum(g["result"]==1 for g in games),
                            "away_wins":sum(g["result"]==0 for g in games), "standings":table})
        history[code] = {"label":label, "source":SOURCE, "license":"CC0-1.0", "snapshot_sha256":digest,
                         "seasons":seasons}
    return history
