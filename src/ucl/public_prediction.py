"""Portable, CC0-only three-class logistic model for the static public demo.

No private artifact, provider client, numerical package or serialized executable
model is used. Train from verified regulation-time results at build time, then
export numeric weights and club contexts for browser-only inference.
"""

import math
from collections import defaultdict, deque
from functools import lru_cache
from itertools import groupby

from src.ucl.data import load_snapshot

VERSION = "ucl-public-logistic-v2"
CLASSES = ("home_win", "draw", "away_win")
FEATURES = ("intercept", "elo_difference_scaled", "home_venue", "points_difference_scaled",
            "goal_difference_scaled", "experience_difference_scaled")
EPOCHS = 200
RATE = 0.5
L2 = 0.02


class State:
    def __init__(self):
        self.elo = {}
        self.form = defaultdict(lambda: deque(maxlen=8))
        self.games = defaultdict(int)
        self.last_seen = {}
        self.season = None

    def begin(self, season):
        if self.season is not None and self.season != season:
            self.elo = {team: 1500 + .9 * (value - 1500) for team, value in self.elo.items()}
        self.season = season

    def context(self, team):
        recent = self.form.get(team, ())
        n = len(recent)
        return {"elo": self.elo.get(team, 1500.0), "games": self.games.get(team, 0),
                "recent_matches": n, "points_per_game": (sum(3 * (g > a) + (g == a) for g, a in recent) + 4.2) / (n + 3),
                "goal_difference": sum(g - a for g, a in recent) / (n + 3),
                "last_seen": self.last_seen.get(team)}

    def update(self, m):
        h, a = m["home"], m["away"]
        eh, ea = self.elo.get(h, 1500.0), self.elo.get(a, 1500.0)
        expected = 1 / (1 + 10 ** ((ea - eh - (0 if m["neutral"] else 65)) / 400))
        delta = 24 * (m["result"] / 2 - expected)
        self.elo.update({h: eh + delta, a: ea - delta})
        for team, gf, ga in ((h, m["home_goals"], m["away_goals"]), (a, m["away_goals"], m["home_goals"])):
            self.form[team].append((gf, ga))
            self.games[team] += 1
            self.last_seen[team] = m["date"]


def features(home, away, neutral):
    return (1.0, (home["elo"] - away["elo"]) / 200, float(not neutral),
            (home["points_per_game"] - away["points_per_game"]) / 2,
            (home["goal_difference"] - away["goal_difference"]) / 2,
            (math.log1p(home["games"]) - math.log1p(away["games"])) / 3)


def replay(matches):
    state = State()
    examples = []
    ordered = sorted(matches, key=lambda m: (m["date"], m["home"], m["away"]))
    for _, group in groupby(ordered, key=lambda m: m["date"]):
        day = list(group)
        state.begin(day[0]["season"])
        for m in day:
            x = features(state.context(m["home"]), state.context(m["away"]), m["neutral"])
            examples.append((m["season"], x, 2 - m["result"]))
        # Prevent same-calendar-day outcomes from influencing any features that day.
        for m in day:
            state.update(m)
    return examples, state


def probabilities(weights, x):
    logits = [sum(w * v for w, v in zip(row, x, strict=True)) for row in weights]
    largest = max(logits)
    exps = [math.exp(value - largest) for value in logits]
    total = sum(exps)
    return [value / total for value in exps]


def predict_probabilities(weights, columns, x):
    """At a neutral venue, average both orientations in the same outcome order."""
    p = probabilities(weights, tuple(x[i] for i in columns))
    if x[2] == 0:
        reverse = (x[0], -x[1], x[2], -x[3], -x[4], -x[5])
        q = probabilities(weights, tuple(reverse[i] for i in columns))
        return [(p[i] + q[2 - i]) / 2 for i in range(3)]
    return p


def fit(examples, columns):
    """Fixed-step full-batch multinomial cross-entropy + L2 (not intercept)."""
    samples = [(tuple(x[i] for i in columns), y) for _, x, y in examples]
    if not samples or {y for _, y in samples} != {0, 1, 2}:
        raise ValueError("All three training outcomes are required")
    size = len(columns)
    weights = [[0.0] * size for _ in CLASSES]
    for _ in range(EPOCHS):
        grad = [[0.0] * size for _ in CLASSES]
        for x, y in samples:
            p = probabilities(weights, x)
            for k in range(3):
                error = p[k] - (k == y)
                for j, value in enumerate(x):
                    grad[k][j] += error * value
        for k in range(3):
            for j in range(size):
                weights[k][j] -= RATE * (grad[k][j] / len(samples) + (L2 * weights[k][j] if j else 0))
    return weights


def metrics(examples, predict):
    n = len(examples)
    if not n:
        raise ValueError("Evaluation slice cannot be empty")
    correct = 0
    loss = 0.0
    brier = 0.0
    for _, x, y in examples:
        p = predict(x)
        correct += max(range(3), key=p.__getitem__) == y
        loss -= math.log(max(p[y], 1e-15))
        brier += sum((value - (k == y)) ** 2 for k, value in enumerate(p))
    return {"matches": n, "accuracy": correct / n, "log_loss": loss / n, "brier_score": brier / n}


def forecast(model, home, away, neutral=False):
    teams = model["teams"]
    if home == away or home not in teams or away not in teams or type(neutral) is not bool:
        raise ValueError("Choose two different archived clubs and a valid venue")
    x = features(teams[home], teams[away], neutral)
    return predict_probabilities(model["weights"], model["columns"], x)


@lru_cache(maxsize=2)
def _train(snapshot_sha):
    rows, manifest, actual_sha, club_codes = load_snapshot()
    if (actual_sha != snapshot_sha or manifest.get("source") != "openfootball/champions-league"
            or manifest.get("license") != "CC0-1.0"):
        raise ValueError("Only the verified CC0 UCL snapshot is permitted")
    examples, state = replay(rows)
    train = [item for item in examples if item[0] < "2023-24"]
    val = [item for item in examples if item[0] == "2023-24"]
    test = [item for item in examples if item[0] > "2023-24"]
    prior = [sum(y == k for _, _, y in train) / len(train) for k in range(3)]
    fitted = []
    for label, columns in (("Elo logistic", (0, 1, 2)), ("Elo + form logistic", tuple(range(len(FEATURES))))):
        weights = fit(train, columns)
        predictor = lambda x: predict_probabilities(weights, columns, x)
        fitted.append((metrics(val, predictor), label, columns, weights))
    validation, label, columns, weights = min(fitted, key=lambda item: item[0]["log_loss"])
    # Evaluate only after the fixed validation-based selection; no refit on test outcomes.
    selected = lambda x: predict_probabilities(weights, columns, x)
    report = {"train_matches": len(train), "training_seasons": [rows[0]["season"], "2022-23"],
              "validation_season": "2023-24", "test_seasons": sorted({s for s, _, _ in test}),
              "validation": validation, "test": metrics(test, selected),
              "baseline_test": metrics(test, lambda _: prior),
              "candidate_validation": [{"label": name, **score} for score, name, _, _ in fitted]}
    return {"version": VERSION, "label": label, "snapshot_sha256": actual_sha,
            "data_as_of": rows[-1]["date"], "classes": list(CLASSES), "features": list(FEATURES),
            "columns": list(columns), "weights": weights, "report": report,
            "teams": {name: state.context(name) for name in sorted(club_codes)}}


def public_model():
    # Copy to keep callers from altering cached training output or subsequent builds.
    import copy
    _, _, digest, _ = load_snapshot()
    return copy.deepcopy(_train(digest))
