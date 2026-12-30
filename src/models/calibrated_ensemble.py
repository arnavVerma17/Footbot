"""Serializable probability ensemble with a strictly ordered A/D/H contract."""
import numpy as np
from scipy.optimize import minimize
from scipy.special import softmax
from sklearn.metrics import log_loss

CLASSES = np.array([0, 1, 2])
POISSON_COLUMNS = ["poisson_away_prob", "poisson_draw_prob", "poisson_home_prob"]


def normalize(probabilities):
    p = np.asarray(probabilities, dtype=float)
    if p.ndim != 2 or p.shape[1] != 3 or not np.isfinite(p).all() or (p < 0).any():
        raise ValueError("Expected finite non-negative A/D/H probabilities")
    p = np.clip(p, 1e-12, None)
    return p / p.sum(axis=1, keepdims=True)


def component_probabilities(models, X):
    result = {}
    for name, model in models.items():
        if set(model.classes_) != set(CLASSES):
            raise ValueError(f"{name}: missing outcome class")
        order = [list(model.classes_).index(c) for c in CLASSES]
        result[name] = normalize(model.predict_proba(X)[:, order])
    result["Poisson"] = normalize(X[POISSON_COLUMNS].to_numpy())
    return result


def blend(stack, weights, temperature):
    mixture = normalize(np.einsum("m,mnc->nc", weights, stack))
    return softmax(np.log(mixture) / temperature, axis=1)


def fit_calibration(components, y):
    """Fit nonnegative simplex weights and temperature on OOF predictions only."""
    stack = np.stack(list(components.values()))
    n = len(stack)
    initial = np.r_[np.full(n, 1 / n), 1.0]

    def objective(params):
        return log_loss(y, blend(stack, params[:-1], params[-1]), labels=CLASSES)

    result = minimize(objective, initial, method="SLSQP",
                      bounds=[(0, 1)] * n + [(0.5, 3.0)],
                      constraints=[{"type": "eq", "fun": lambda p: p[:-1].sum() - 1}],
                      options={"maxiter": 200, "ftol": 1e-10})
    if not result.success:
        raise RuntimeError(f"Ensemble calibration failed: {result.message}")
    weights = np.clip(result.x[:-1], 0, 1)
    weights /= weights.sum()
    return dict(zip(components, map(float, weights))), float(result.x[-1])


class CalibratedEnsemble:
    classes_ = CLASSES

    def __init__(self, models, weights, temperature):
        self.models = models
        self.weights = weights
        self.temperature = temperature

    def predict_proba(self, X):
        components = component_probabilities(self.models, X)
        stack = np.stack([components[name] for name in self.weights])
        return blend(stack, list(self.weights.values()), self.temperature)

    def predict(self, X):
        return self.classes_[self.predict_proba(X).argmax(axis=1)]
