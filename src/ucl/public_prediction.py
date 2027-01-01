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
                "last_seen": self.last_seen.get(team),
                "recent_form": ["W" if g > a else "D" if g == a else "L" for g, a in recent]}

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


def winner_only(p):
    """Condition on a decisive regulation result, not on winning a shootout."""
    if len(p) != 3 or any(not math.isfinite(v) or not 0 <= v <= 1 for v in p):
        raise ValueError("Invalid three-outcome probabilities")
    total = p[0] + p[2]
    if total <= 0:
        raise ValueError("No decisive outcome has positive probability")
    return [p[0] / total, 0.0, p[2] / total]


def decisive_metrics(examples, predict):
    return metrics([item for item in examples if item[2] != 1], lambda x: winner_only(predict(x)))


RELIABILITY_EDGES = (0.0, .4, .5, .6, .7, .8, .9, 1.0)


def reliability(examples, predict):
    """Top-label reliability on the untouched chronological test partition.

    Empty bins report null means rather than fictitious accuracy. The last
    interval includes exactly 1.0; other intervals exclude their right edge.
    """
    bins = [{"low": low, "high": high, "matches": 0, "correct": 0,
             "sum_probability": 0.0} for low, high in zip(RELIABILITY_EDGES[:-1], RELIABILITY_EDGES[1:])]
    for _, x, y in examples:
        p = predict(x)
        choice = max(range(3), key=p.__getitem__)
        confidence = p[choice]
        bucket = next(b for b in bins if b["low"] <= confidence < b["high"] or b["high"] == confidence == 1.0)
        bucket["matches"] += 1
        bucket["correct"] += int(choice == y)
        bucket["sum_probability"] += confidence
    for bucket in bins:
        count = bucket["matches"]
        total = bucket.pop("sum_probability")
        bucket["mean_probability"] = total / count if count else None
        bucket["accuracy"] = bucket["correct"] / count if count else None
    return bins


def head_to_head(rows):
    """Compact regulation-time records, keyed by sorted club names.

    Descriptive only: these aggregates are never fed into the classifier.
    """
    pairs = {}
    for m in rows:
        a, b = sorted((m["home"], m["away"]))
        gf, ga = (m["home_goals"], m["away_goals"]) if m["home"] == a else (m["away_goals"], m["home_goals"])
        pair = pairs.setdefault(a, {}).setdefault(b, {"a_wins": 0, "draws": 0, "b_wins": 0,
                                                    "a_goals": 0, "b_goals": 0, "last_seen": m["date"]})
        pair["a_wins" if gf > ga else "b_wins" if gf < ga else "draws"] += 1
        pair["a_goals"] += gf
        pair["b_goals"] += ga
        pair["last_seen"] = max(pair["last_seen"], m["date"])
    return pairs


def forecast(model, home, away, neutral=False):
    teams = model["teams"]
    if home == away or home not in teams or away not in teams or type(neutral) is not bool:
        raise ValueError("Choose two different archived clubs and a valid venue")
    x = features(teams[home], teams[away], neutral)
    return predict_probabilities(model["weights"], model["columns"], x)


def train_model(rows, clubs, snapshot_sha, validation_season, version):
    """Fit and evaluate on chronological splits of one verified competition."""
    examples, state = replay(rows)
    train = [item for item in examples if item[0] < validation_season]
    val = [item for item in examples if item[0] == validation_season]
    test = [item for item in examples if item[0] > validation_season]
    if not train or not val or not test:
        raise ValueError("Nonempty chronological training, validation and test splits required")
    prior = [sum(y == k for _, _, y in train) / len(train) for k in range(3)]
    fitted = []
    for label, columns in (("Elo logistic", (0, 1, 2)), ("Elo + form logistic", tuple(range(len(FEATURES))))):
        weights = fit(train, columns)
        predictor = lambda x: predict_probabilities(weights, columns, x)
        fitted.append((metrics(val, predictor), label, columns, weights))
    validation, label, columns, weights = min(fitted, key=lambda item: item[0]["log_loss"])
    # Evaluate only after the fixed validation-based selection; no refit on test outcomes.
    selected = lambda x: predict_probabilities(weights, columns, x)
    report = {"train_matches": len(train), "training_seasons": [train[0][0], train[-1][0]],
              "validation_season": validation_season, "test_seasons": sorted({s for s, _, _ in test}),
              "validation": validation, "test": metrics(test, selected),
              "baseline_test": metrics(test, lambda _: prior),
              "decisive_test": decisive_metrics(test, selected),
              "decisive_baseline_test": decisive_metrics(test, lambda _: prior),
              "reliability": reliability(test, selected),
              "decisive_reliability": reliability([item for item in test if item[2] != 1], lambda x: winner_only(selected(x))),
              "candidate_validation": [{"label": name, **score} for score, name, _, _ in fitted]}
    return {"version": version, "label": label, "snapshot_sha256": snapshot_sha,
            "data_as_of": rows[-1]["date"], "classes": list(CLASSES), "features": list(FEATURES),
            "columns": list(columns), "weights": weights, "report": report,
            "teams": {name: state.context(name) for name in sorted(clubs)},
            "head_to_head": head_to_head(rows)}


@lru_cache(maxsize=2)
def _train(snapshot_sha):
    rows, manifest, actual_sha, club_codes = load_snapshot()
    if (actual_sha != snapshot_sha or manifest.get("source") != "openfootball/champions-league"
            or manifest.get("license") != "CC0-1.0"):
        raise ValueError("Only the verified CC0 UCL snapshot is permitted")
    return train_model(rows, club_codes, snapshot_sha, "2023-24", VERSION)


def public_model():
    # Copy to keep callers from altering cached training output or subsequent builds.
    import copy
    _, _, digest, _ = load_snapshot()
    return copy.deepcopy(_train(digest))
