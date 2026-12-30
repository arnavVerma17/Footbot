"""Phase 3 pre-match strength: venue shrinkage, opponent-adjusted form and goal model.

All statistics are updated only after the day's pre-match snapshots are created.
The Phase 1/2 feature contract is deliberately kept intact.
"""
from collections import defaultdict, deque
import math
import numpy as np
import pandas as pd

from src.features.prematch import FeatureState, FEATURE_NAMES, INITIAL, ADVANTAGE, mean
from src.features.elo import expected_score
from src.features.poisson import calculate_poisson_probabilities

TEAM_STRENGTH = ("long_goal_diff", "long_points", "long_sot_diff", "weighted_goal_diff",
                 "opponent_elo", "elo_performance", "venue_goals_for", "venue_goals_against",
                 "venue_points", "venue_draw_rate", "attack_strength", "defence_strength",
                 "fast_elo", "recent_draw_rate", "history_count")
MATCH_STRENGTH = ("league_home_goals", "league_away_goals", "league_draw_rate",
                  "strength_goal_diff", "strength_points_diff", "strength_fast_elo_diff",
                  "strength_abs_fast_elo_diff", "strength_elo_surprise_diff", "strength_goal_total",
                  "strength_home_goals", "strength_away_goals", "strength_poisson_away",
                  "strength_poisson_draw", "strength_poisson_home", "strength_goal_gap",
                  "strength_league_home_advantage")
STRENGTH_NAMES = FEATURE_NAMES + tuple(f"{side}_{k}" for side in ("home", "away") for k in TEAM_STRENGTH) + MATCH_STRENGTH


def shrink(values, prior, weight=8):
    vals = [float(v) for v in values if v is not None and pd.notna(v)]
    return (sum(vals) + prior * weight) / (len(vals) + weight)


def weighted_mean(values, default=0.0, decay=.94):
    items = [(v, decay ** (len(values) - i - 1)) for i, v in enumerate(values) if v is not None and pd.notna(v)]
    return sum(v * w for v, w in items) / sum(w for _, w in items) if items else default


class StrengthState(FeatureState):
    def __init__(self):
        super().__init__()
        self.extended = defaultdict(lambda: deque(maxlen=60))
        self.venue_extended = defaultdict(lambda: deque(maxlen=24))
        self.league_history = defaultdict(lambda: deque(maxlen=380))
        self.attack = defaultdict(float)
        self.defence = defaultdict(float)  # higher means greater concessions
        self.fast_elo = {}

    def league_rates(self, league):
        rows = self.league_history.get(league, ())
        denominator = len(rows) + 30
        return ((sum(r[0] for r in rows) + 45) / denominator,
                (sum(r[1] for r in rows) + 34.2) / denominator,
                (sum(r[0] == r[1] for r in rows) + 7.5) / denominator)

    def strengths(self, key, side, league_rates):
        hist = list(self.extended.get(key, ()))[-30:]
        venue = list(self.venue_extended.get((*key, side), ()))
        home_rate, away_rate, draw_rate = league_rates
        gf_prior, ga_prior = (home_rate, away_rate) if side == "home" else (away_rate, home_rate)
        return {
            "long_goal_diff": shrink([r["gd"] for r in hist], 0.0),
            "long_points": shrink([r["points"] for r in hist], 1.4),
            "long_sot_diff": shrink([r["sot_diff"] for r in hist], 0.0),
            "weighted_goal_diff": weighted_mean([r["gd"] for r in hist]),
            "opponent_elo": shrink([r["opponent_elo"] for r in hist], INITIAL),
            "elo_performance": shrink([r["elo_surprise"] for r in hist], 0.0),
            "venue_goals_for": shrink([r["gf"] for r in venue], gf_prior),
            "venue_goals_against": shrink([r["ga"] for r in venue], ga_prior),
            "venue_points": shrink([r["points"] for r in venue], 1.4),
            "venue_draw_rate": shrink([r["points"] == 1 for r in venue], draw_rate),
            "attack_strength": self.attack.get(key, 0.0),
            "defence_strength": self.defence.get(key, 0.0),
            "fast_elo": self.fast_elo.get(key, INITIAL),
            "recent_draw_rate": shrink([r["points"] == 1 for r in hist], draw_rate),
            "history_count": len(self.extended.get(key, ())),
        }

    def goal_rates(self, league, home, away):
        h, a = (league, home), (league, away)
        home_mu, away_mu, _ = self.league_rates(league)
        # Online, regularized multiplicative attack/defence strengths.
        return (float(np.clip(home_mu * math.exp(self.attack.get(h, 0) + self.defence.get(a, 0)), .15, 5.5)),
                float(np.clip(away_mu * math.exp(self.attack.get(a, 0) + self.defence.get(h, 0)), .15, 5.5)))

    def snapshot(self, league, home, away, date):
        row = super().snapshot(league, home, away, date)
        rates = self.league_rates(league)
        h = self.strengths((league, home), "home", rates)
        a = self.strengths((league, away), "away", rates)
        row.update({f"{side}_{k}": v for side, data in (("home", h), ("away", a)) for k, v in data.items()})
        hg, ag = self.goal_rates(league, home, away)
        p = calculate_poisson_probabilities(hg, ag)
        row.update(league_home_goals=rates[0], league_away_goals=rates[1], league_draw_rate=rates[2],
                   strength_goal_diff=h["long_goal_diff"]-a["long_goal_diff"],
                   strength_points_diff=h["long_points"]-a["long_points"],
                   strength_fast_elo_diff=h["fast_elo"]-a["fast_elo"],
                   strength_abs_fast_elo_diff=abs(h["fast_elo"]-a["fast_elo"]+ADVANTAGE),
                   strength_elo_surprise_diff=h["elo_performance"]-a["elo_performance"],
                   strength_goal_total=hg+ag, strength_home_goals=hg, strength_away_goals=ag,
                   strength_poisson_away=p["poisson_away_prob"], strength_poisson_draw=p["poisson_draw_prob"],
                   strength_poisson_home=p["poisson_home_prob"], strength_goal_gap=abs(hg-ag),
                   strength_league_home_advantage=rates[0]-rates[1])
        return {key: row[key] for key in STRENGTH_NAMES}

    def update(self, match):
        league, home, away = match["league"], match["home_team"], match["away_team"]
        h, a = (league, home), (league, away)
        hg, ag = float(match["home_goals"]), float(match["away_goals"])
        mu_h, mu_a = self.goal_rates(league, home, away)
        elo_h, elo_a = self.ratings.get(h, INITIAL), self.ratings.get(a, INITIAL)
        exp_h = expected_score(elo_h + ADVANTAGE, elo_a)
        score = {"H": 1., "D": .5, "A": 0.}[match["result"]]
        for key, opp, side, gf, ga, s, expected, opp_elo in ((h, a, "home", hg, ag, score, exp_h, elo_a), (a, h, "away", ag, hg, 1-score, 1-exp_h, elo_h)):
            other = "away" if side == "home" else "home"
            shots, opp_shots = match.get(f"{side}_shots_on_target"), match.get(f"{other}_shots_on_target")
            record = {"gf": gf, "ga": ga, "gd": gf-ga, "points": 3 if gf>ga else 1 if gf==ga else 0,
                      "opponent_elo": opp_elo, "elo_surprise": s-expected,
                      "sot_diff": shots-opp_shots if pd.notna(shots) and pd.notna(opp_shots) else None}
            self.extended[key].append(record)
            self.venue_extended[(*key, side)].append(record)
        # Capped gradient and shrinkage keep ratings stable for small samples and promoted teams.
        home_error, away_error = np.clip(hg-mu_h, -3., 3.), np.clip(ag-mu_a, -3., 3.)
        for ratings, key, error in ((self.attack, h, home_error), (self.defence, a, home_error),
                                     (self.attack, a, away_error), (self.defence, h, away_error)):
            ratings[key] = float(np.clip(.996*ratings[key] + .035*error, -1.2, 1.2))
        fast_h, fast_a = self.fast_elo.get(h, INITIAL), self.fast_elo.get(a, INITIAL)
        change = 36 * (score - expected_score(fast_h+ADVANTAGE, fast_a))
        self.fast_elo[h], self.fast_elo[a] = fast_h+change, fast_a-change
        self.league_history[league].append((hg, ag))
        super().update(match)
