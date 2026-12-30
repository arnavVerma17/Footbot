"""Statistical matchup analysis; independent of the training and ledger contracts."""
import math

import numpy as np

from src.features.poisson import poisson_pmf
from src.prediction.match_predictor import MatchPredictor, history
from src.evaluation.team_profile import team_matches
from src.ucl.model import resources as ucl_resources
from src.ucl.tournament import score_distributions
from src.settings import PHASE4_ARTIFACTS
import json

UCL = "Champions_League"
SCENARIOS = (
    ("baseline", "Baseline", 1., 1.),
    ("home_up", "Home scoring +20%", 1.2, 1.),
    ("away_up", "Away scoring +20%", 1., 1.2),
    ("open", "Both scoring +20%", 1.2, 1.2),
    ("tight", "Both scoring -20%", .8, .8),
)


def _goal_matrix(home, away, max_goals=8):
    # Same Dixon-Coles correction and score support as the production Poisson estimate.
    grid = np.outer([poisson_pmf(i, home) for i in range(max_goals + 1)],
                    [poisson_pmf(i, away) for i in range(max_goals + 1)])
    rho = -.05
    grid[0, 0] *= 1 - home * away * rho
    grid[1, 0] *= 1 + away * rho
    grid[0, 1] *= 1 + home * rho
    grid[1, 1] *= 1 - rho
    return grid / grid.sum()


def _summary(grid):
    h, a = np.indices(grid.shape)
    # A rectangular, complete score grid; all probability is retained.
    scores = np.argsort(-grid.ravel(), kind="stable")[:5]
    top = [{"score": f"{i // grid.shape[1]}-{i % grid.shape[1]}",
            "probability": float(grid.ravel()[i])} for i in scores]
    result = {"home_win": float(grid[h > a].sum()), "draw": float(grid[h == a].sum()),
              "away_win": float(grid[h < a].sum())}
    return {"matrix": grid.tolist(), "probabilities": result,
            "mean_home_goals": float((grid * h).sum()), "mean_away_goals": float((grid * a).sum()),
            "both_score": float(grid[(h > 0) & (a > 0)].sum()),
            "three_plus": float(grid[h + a >= 3].sum()),
            "top_scores": top, "home_clean_sheet": float(grid[:, 0].sum()),
            "away_clean_sheet": float(grid[0, :].sum())}


def _selected_model():
    report = json.loads((PHASE4_ARTIFACTS / "benchmark_report.json").read_text(encoding="utf-8"))
    return report["recommended_model_id"], report["recommended_model"]


def options():
    data, _ = history()
    competitions = []
    for league, matches in data.groupby("league"):
        matches = matches.sort_values("date")
        latest = matches[matches.season == matches.iloc[-1].season]
        names = sorted(set(matches.home_team) | set(matches.away_team))
        active = set(latest.home_team) | set(latest.away_team)
        competitions.append({"id": league, "label": league.replace("_", " "),
                             "clubs": [{"name": n, "latest_season": n in active} for n in names],
                             "data_as_of": str(matches.date.max().date())})
    rows, _, codes, _, _, _ = ucl_resources()
    active = {m[k] for m in rows if m["season"] == rows[-1]["season"] for k in ("home", "away")}
    competitions.append({"id": UCL, "label": "Champions League",
                         "clubs": [{"name": n, "latest_season": n in active} for n in sorted(codes)],
                         "data_as_of": rows[-1]["date"]})
    return {"competitions": competitions}


def _domestic_team(matches, state, league, name, venue):
    all_matches = team_matches(matches, name)
    recent = all_matches.tail(10)
    n = len(recent)
    key = (league, name)
    strength = state.strengths(key, venue, state.league_rates(league))
    shots = {}
    for metric in ("shots", "shots_on_target"):
        valid = recent[metric].dropna()
        shots[metric] = {"average": float(valid.mean()) if len(valid) else None,
                         "matches": len(valid)}
    latest = matches[matches.season == matches.iloc[-1].season]
    return {"name": name, "elo": float(state.ratings[key]),
            "attack_index": math.exp(strength["attack_strength"]),
            "defence_index": math.exp(-strength["defence_strength"]),
            "gf_per_match": float(recent.gf.mean()), "ga_per_match": float(recent.ga.mean()),
            "points_per_match": float((3 * (recent.outcome == "W").sum() +
                                       (recent.outcome == "D").sum()) / n),
            "recent_matches": n, "form": recent.outcome.tolist(),
            "shots": shots, "last_played": str(all_matches.date.max().date()),
            "latest_season": bool(name in set(latest.home_team) | set(latest.away_team)),
            "venue_gf": strength["venue_goals_for"], "venue_ga": strength["venue_goals_against"]}


def _probability_note(model_probs, goal_probs):
    labels = {"home_win": "home win", "draw": "draw", "away_win": "away win"}
    top = max(model_probs, key=model_probs.get)
    goal_top = max(goal_probs, key=goal_probs.get)
    gap = sorted(model_probs.values(), reverse=True)
    return {
        "model_favourite": top, "model_margin": gap[0] - gap[1],
        "models_agree": top == goal_top,
        "text": (f"The outcome model favours a {labels[top]} ({model_probs[top]:.1%}). "
                 f"The score model {'also favours' if top == goal_top else 'instead favours'} "
                 f"a {labels[goal_top]} ({goal_probs[goal_top]:.1%}). "
                 f"The outcome model's top-two gap is {100*(gap[0]-gap[1]):.1f} percentage points.")
    }


def _domestic_analysis(league, home, away):
    data, state = history(strength=True)
    if any((league, team) not in state.ratings for team in (home, away)):
        raise ValueError("Choose two clubs with history in the selected competition")
    matches = data[data.league == league].sort_values("date")
    model_id, model_label = _selected_model()
    model = MatchPredictor(model_id)
    prediction = model.predict_match(home, away, league)
    h, a = _domestic_team(matches, state, league, home, "home"), _domestic_team(matches, state, league, away, "away")
    home_rate, away_rate = state.goal_rates(league, home, away)
    home_mu, away_mu, _ = state.league_rates(league)
    factors = [
        {"team": home, "league_rate": home_mu, "attack_multiplier": h["attack_index"],
         "opponent_concession_multiplier": 1/a["defence_index"], "rate": home_rate},
        {"team": away, "league_rate": away_mu, "attack_multiplier": a["attack_index"],
         "opponent_concession_multiplier": 1/h["defence_index"], "rate": away_rate},
    ]
    scenarios = []
    for key, title, hm, am in SCENARIOS:
        hg, ag = float(np.clip(home_rate * hm, .15, 5.5)), float(np.clip(away_rate * am, .15, 5.5))
        scenarios.append({"id": key, "label": title, "goal_inputs": [hg, ag],
                          **_summary(_goal_matrix(hg, ag))})
    base = scenarios[0]
    p = prediction["probabilities"]
    return {"competition": league, "data_as_of": str(matches.date.max().date()),
            "model_data_as_of": prediction["data_as_of"], "model": model_label,
            "mode": "historical_domestic", "home": h, "away": a, "neutral": False,
            "outcome_probabilities": p, "scenarios": scenarios, "factors": factors,
            "score_model": "Venue-adjusted Dixon-Coles Poisson",
            "strength_note": "Attack and defence indices are learned goal-strength multipliers; 1.00 is neutral, higher is stronger. Recent form covers up to 10 matches.",
            "explanation": _probability_note(p, base["probabilities"]),
            "method": "Expected goals are statistical scoring estimates from historical goals, not shot-based xG. Scorelines use a 0-8 goal grid, normalized to 100%. Scenarios scale scoring rates only; the ML outcome model is unchanged. Rates are clipped to 0.15-5.5. Analysis is descriptive, not causal or calibrated for tactical interventions."}


def _ucl_team(rows, state, name, mean_goals, latest):
    x = state.context(name)
    recent = []
    for m in rows:
        if name == m["home"]:
            recent.append((m["home_goals"], m["away_goals"]))
        elif name == m["away"]:
            recent.append((m["away_goals"], m["home_goals"]))
    recent = recent[-8:]
    return {"name": name, "elo": x["elo"], "attack_index": x["gf"] / mean_goals,
            "defence_index": mean_goals / x["ga"],
            "gf_per_match": sum(g for g, a in recent)/len(recent),
            "ga_per_match": sum(a for g, a in recent)/len(recent),
            "points_per_match": sum(3*(g>a)+(g==a) for g,a in recent)/len(recent),
            "recent_matches": len(recent), "form": ["W" if g>a else "D" if g==a else "L" for g,a in recent],
            "shots": {}, "last_played": x["last_seen"], "latest_season": name in latest,
            "venue_gf": None, "venue_ga": None}


def _ucl_analysis(home, away, neutral):
    rows, _, codes, model, report, state = ucl_resources()
    if home not in codes or away not in codes:
        raise ValueError("Choose two clubs with Champions League history")
    scores, normal, neutral_dist = score_distributions(rows, report, model, state, [home, away])
    dist = (neutral_dist if neutral else normal)[0, 1]
    n = int(scores.max()) + 1
    grid = np.zeros((n, n))
    grid[scores[:, 0], scores[:, 1]] = dist
    base = {"id": "baseline", "label": "Baseline", "goal_inputs": None, **_summary(grid)}
    latest = {m[k] for m in rows if m["season"] == rows[-1]["season"] for k in ("home", "away")}
    mean_goals = sum(m["home_goals"] + m["away_goals"] for m in rows)/(2*len(rows))
    h, a = (_ucl_team(rows, state, team, mean_goals, latest) for team in (home, away))
    p = base["probabilities"]
    top = max(p, key=p.get)
    labels = {"home_win":"home win", "draw":"draw", "away_win":"away win"}
    gaps = sorted(p.values(), reverse=True)
    return {"competition": UCL, "data_as_of": rows[-1]["date"], "model_data_as_of": rows[-1]["date"],
            "model": report["recommended_label"], "mode": "historical_ucl", "neutral": neutral,
            "home": h, "away": a, "outcome_probabilities": p, "scenarios": [base], "factors": [],
            "score_model": "UCL outcome-conditioned empirical scorelines",
            "strength_note": "UCL indices compare smoothed recent scoring and concession rates with the historical archive mean; 1.00 is neutral, higher is stronger. Up to eight recent UCL matches; not domestic-model strength.",
            "explanation": {"model_favourite": top, "model_margin": gaps[0]-gaps[1],
                            "models_agree": None,
                            "text": f"The UCL score model favours a {labels[top]} ({p[top]:.1%}). The top-two gap is {100*(gaps[0]-gaps[1]):.1f} percentage points. The score grid preserves these outcome probabilities; it is not an independent model."},
            "method": "Expected goals are the means of the outcome-conditioned historical score distribution, not shot-based xG. Score frequencies come from training seasons only. Neutral fixtures symmetrize both orientations. UCL shot data and calibrated tactical interventions are unavailable; no scoring stress test is shown."}


def analyze(competition, home, away, neutral=False):
    if home == away:
        raise ValueError("Choose two different clubs")
    if competition == UCL:
        return _ucl_analysis(home, away, neutral)
    if neutral:
        raise ValueError("Neutral venues are supported only for Champions League analysis")
    return _domestic_analysis(competition, home, away)
