"""Descriptive team analytics from completed fixtures, without simulated current form."""
import numpy as np
import pandas as pd


def summarize(matches):
    n = len(matches)
    wins, draws, losses = (int((matches.outcome == x).sum()) for x in ("W", "D", "L"))
    gf, ga = int(matches.gf.sum()), int(matches.ga.sum())
    points = wins * 3 + draws
    return {"matches": n, "wins": wins, "draws": draws, "losses": losses, "points": points,
            "points_per_match": round(points/n, 2) if n else None,
            "goals_for": gf, "goals_against": ga, "goal_difference": gf-ga,
            "goals_for_per_match": round(gf/n, 2) if n else None,
            "goals_against_per_match": round(ga/n, 2) if n else None,
            "clean_sheets": int((matches.ga == 0).sum()), "win_rate": wins/n if n else None}


def team_matches(league_matches, team):
    rows = league_matches[(league_matches.home_team == team) | (league_matches.away_team == team)].copy()
    home = rows.home_team == team
    rows["venue"] = np.where(home, "Home", "Away")
    rows["opponent"] = np.where(home, rows.away_team, rows.home_team)
    rows["gf"] = np.where(home, rows.home_goals, rows.away_goals)
    rows["ga"] = np.where(home, rows.away_goals, rows.home_goals)
    rows["outcome"] = np.where(rows.gf > rows.ga, "W", np.where(rows.gf < rows.ga, "L", "D"))
    for metric in ("shots", "shots_on_target"):
        h = rows.get("home_" + metric, pd.Series(np.nan, index=rows.index))
        a = rows.get("away_" + metric, pd.Series(np.nan, index=rows.index))
        rows[metric] = np.where(home, h, a)
    return rows.sort_values(["date", "opponent"])


def team_profile(data, ratings, league, team, window=10):
    if not 3 <= window <= 20:
        raise ValueError("Window must be between 3 and 20 matches")
    league_data = data[data.league == league].sort_values("date")
    if league_data.empty:
        raise ValueError("Unknown competition")
    matches = team_matches(league_data, team)
    if matches.empty:
        raise ValueError(f"Unknown team in {league}: {team}")
    latest_season = str(league_data.iloc[-1].season)
    team_season = str(matches.iloc[-1].season)
    season = matches[matches.season.astype(str) == team_season]
    latest = league_data[league_data.season.astype(str) == latest_season]
    active = sorted(set(latest.home_team) | set(latest.away_team))
    leaderboard = sorted([(t, ratings.get((league,t))) for t in active if (league,t) in ratings], key=lambda item: (-item[1], item[0]))
    rank = next((i+1 for i,(name,_) in enumerate(leaderboard) if name == team), None)
    recent = matches.tail(window)
    previous = matches.iloc[max(0,len(matches)-2*window):max(0,len(matches)-window)]
    shots = {}
    for metric in ("shots", "shots_on_target"):
        valid = recent[metric].dropna()
        shots[metric] = {"average": round(float(valid.mean()),2) if len(valid) else None, "matches_with_data": len(valid)}
    fixtures = [{"date": str(m.date.date()), "opponent": str(m.opponent), "venue": str(m.venue),
                 "goals_for": int(m.gf), "goals_against": int(m.ga), "outcome": str(m.outcome),
                 "points": {"W": 3, "D": 1, "L": 0}[m.outcome]} for m in recent.itertuples()]
    return {"league": league, "team": team, "data_as_of": str(league_data.date.max().date()),
            "last_played": str(matches.date.max().date()), "latest_league_season": latest_season, "team_season": team_season,
            "active_in_latest_season": team in active, "elo": round(float(ratings[(league,team)]),1) if (league,team) in ratings else None,
            "elo_rank": rank, "ranked_teams": len(leaderboard), "recent": summarize(recent), "previous": summarize(previous),
            "season": summarize(season), "home": summarize(season[season.venue == "Home"]),
            "away": summarize(season[season.venue == "Away"]), "recent_shots": shots, "fixtures": fixtures}
