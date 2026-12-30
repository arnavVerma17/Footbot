"""Archived UCL league-phase schedule scenarios with frozen preseason ratings."""
import math
from collections import Counter

import numpy as np

from src.ucl.model import resources, replay
from src.ucl.tournament import score_distributions


def _schedule(rows, season):
    fixtures = [{k: m[k] for k in ("home", "away", "date", "neutral")}
                for m in rows if m["season"] == season and m["stage"] == "League stage"]
    clubs = sorted({m[k] for m in fixtures for k in ("home", "away")})
    home, away = Counter(m["home"] for m in fixtures), Counter(m["away"] for m in fixtures)
    pairs = {frozenset((m["home"], m["away"])) for m in fixtures}
    if (len(clubs) != 36 or len(fixtures) != 144 or len(pairs) != 144
            or any(len(pair) != 2 for pair in pairs)
            or any(home[c] != 4 or away[c] != 4 for c in clubs)):
        raise ValueError("A complete 36-club league-stage schedule is required")
    return clubs, fixtures


def options():
    rows, _, _, _, report, _ = resources()
    seasons = []
    for season in sorted({m["season"] for m in rows if m["stage"] == "League stage"}, reverse=True):
        if season <= report["validation_season"]:
            continue
        clubs, fixtures = _schedule(rows, season)
        seasons.append({"season": season, "clubs": clubs, "fixtures": len(fixtures),
                        "rating_cutoff": max(m["date"] for m in rows if m["season"] < season),
                        "schedule_start": min(m["date"] for m in fixtures),
                        "schedule_end": max(m["date"] for m in fixtures)})
    if not seasons:
        raise ValueError("No eligible archived league-stage schedule")
    return {"seasons": seasons, "default_season": seasons[0]["season"],
            "default_trials": 10000, "min_trials": 1000, "max_trials": 20000,
            "model": report["recommended_label"]}


def _rank_table(rng, points, gd, gf, away_gf, wins, away_wins, opponents):
    # UEFA sporting tie-breaks through opponents' combined goals scored.
    # Disciplinary points and UEFA coefficients are absent; random residual ties.
    opp_pts, opp_gd, opp_gf = (v @ opponents.T for v in (points, gd, gf))
    return np.lexsort((rng.random(points.shape), -opp_gf, -opp_gd, -opp_pts,
                       -away_wins, -wins, -away_gf, -gf, -gd, -points), axis=1)


def _zone(rank):
    return "direct" if rank <= 8 else "playoff" if rank <= 24 else "eliminated"


def simulate(season, trials=10000, seed=42):
    if type(trials) is not int or not 1000 <= trials <= 20000:
        raise ValueError("Trials must be an integer from 1,000 to 20,000")
    if type(seed) is not int or not 0 <= seed <= 2**32 - 1:
        raise ValueError("Seed must be a 32-bit unsigned integer")
    rows, _, _, model, report, _ = resources()
    if season <= report["validation_season"]:
        raise ValueError("Choose an archived league-phase season after model validation")
    clubs, fixtures = _schedule(rows, season)
    history = [m for m in rows if m["season"] < season]
    cutoff = max(m["date"] for m in history)
    if cutoff >= min(m["date"] for m in fixtures):
        raise ValueError("Historical data overlaps the simulation schedule")
    _, state = replay(history)
    state.begin(season)
    scores, normal, neutral = score_distributions(history, report, model, state, clubs)
    index = {c: i for i, c in enumerate(clubs)}
    rng = np.random.default_rng(seed)
    shape = (trials, len(clubs))
    points, gf, ga, wins, draws, away_gf, away_wins = (
        np.zeros(shape, dtype=np.int16) for _ in range(7))
    opponents = np.zeros((len(clubs), len(clubs)), dtype=np.int16)
    details = {c: [] for c in clubs}
    outcome = np.sign(scores[:, 0] - scores[:, 1])
    for m in fixtures:
        h, a = index[m["home"]], index[m["away"]]
        opponents[h, a] = opponents[a, h] = 1
        dist = (neutral if m["neutral"] else normal)[h, a]
        cdf = np.cumsum(dist)
        cdf[-1] = 1.0
        hg, ag = scores[np.searchsorted(cdf, rng.random(trials), side="right")].T
        home_win, draw, away_win = hg > ag, hg == ag, hg < ag
        points[:, h] += 3 * home_win + draw
        points[:, a] += 3 * away_win + draw
        gf[:, h] += hg
        ga[:, h] += ag
        gf[:, a] += ag
        ga[:, a] += hg
        wins[:, h] += home_win
        wins[:, a] += away_win
        draws[:, h] += draw
        draws[:, a] += draw
        away_gf[:, a] += ag
        away_wins[:, a] += away_win
        p_home, p_draw, p_away = (float(dist[outcome == c].sum()) for c in (1, 0, -1))
        for c, opponent, venue, win, loss, g, other in (
            (m["home"], m["away"], "Home", p_home, p_away, hg[0], ag[0]),
            (m["away"], m["home"], "Away", p_away, p_home, ag[0], hg[0]),
        ):
            details[c].append({"date": m["date"], "opponent": opponent,
                               "venue": "Neutral" if m["neutral"] else venue,
                               "win": win, "draw": p_draw, "loss": loss,
                               "expected_points": 3 * win + p_draw,
                               "sample_score": [int(g), int(other)]})
    gd = gf - ga
    order = _rank_table(rng, points, gd, gf, away_gf, wins, away_wins, opponents)
    ranks = np.empty_like(points)
    np.put_along_axis(ranks, order, np.broadcast_to(np.arange(1, 37), shape), axis=1)
    ratings = np.array([state.context(c)["elo"] for c in clubs])
    difficulty = opponents @ ratings / 8
    results = []
    for i, c in enumerate(clubs):
        rank = ranks[:, i]
        counts = np.bincount(rank, minlength=37)[1:] / trials
        results.append({"club": c, "preseason_elo": float(ratings[i]),
                        "prior_games": state.context(c)["games"],
                        "opponent_elo": float(difficulty[i]),
                        "expected_points": float(points[:, i].mean()),
                        "expected_rank": float(rank.mean()),
                        "expected_gd": float(gd[:, i].mean()),
                        "first": float(counts[0]), "top8": float(counts[:8].sum()),
                        "playoff": float(counts[8:24].sum()),
                        "top24": float(counts[:24].sum()),
                        "eliminated": float(counts[24:].sum()),
                        "rank_distribution": counts.tolist(),
                        "fixtures": details[c]})
    sample = []
    for rank, i in enumerate(order[0], 1):
        sample.append({"rank": rank, "club": clubs[i], "points": int(points[0, i]),
                       "wins": int(wins[0, i]), "draws": int(draws[0, i]),
                       "losses": int(8 - wins[0, i] - draws[0, i]),
                       "gf": int(gf[0, i]), "ga": int(ga[0, i]),
                       "gd": int(gd[0, i]), "zone": _zone(rank)})
    def threshold(rank):
        values = np.take_along_axis(points, order[:, rank - 1:rank], axis=1).ravel()
        return dict(zip(("p10", "median", "p90"),
                        map(int, np.quantile(values, [.1, .5, .9], method="nearest"))))
    return {"mode": "archived_preseason_league_stage", "season": season,
            "model": report["recommended_label"], "rating_cutoff": cutoff,
            "schedule_start": min(m["date"] for m in fixtures),
            "schedule_end": max(m["date"] for m in fixtures),
            "fixture_count": len(fixtures), "trials": trials, "seed": seed,
            "clubs": sorted(results, key=lambda c: (c["expected_rank"], c["club"])),
            "sample_table": sample, "cutoffs": {"top8": threshold(8), "top24": threshold(24)},
            "worst_case_mc_margin_pp": 100 * 1.96 * math.sqrt(.25 / trials),
            "assumptions": [
                "Archived fixture pairings; no target-season results enter ratings or scoreline estimation.",
                "Ratings are frozen before the season; unseen clubs begin at 1500 Elo with no UCL history.",
                "Independent 90-minute scorelines combine the selected UCL model with training-only score frequencies.",
                "Rank by points, GD, GF, away GF, wins, away wins, then opponents' combined points, GD and GF.",
                "Disciplinary points and UEFA club coefficients are unavailable; remaining ties use seeded random order.",
                "Ranks 1-8 enter the round of 16 directly; 9-24 enter playoffs; 25-36 are eliminated.",
                "Playoff entry is not round-of-16 qualification. No playoff or live-season forecast; simulation probabilities are not separately calibrated."
            ]}
