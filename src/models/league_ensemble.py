"""Global hybrid probability blend with regularized, league-specific calibration."""
import numpy as np
from scipy.optimize import minimize
from scipy.special import softmax
from sklearn.metrics import log_loss

from src.features.prematch import FEATURE_NAMES
from src.models.calibrated_ensemble import CLASSES, blend, component_probabilities, normalize
from src.models.strength_ensemble import strength_components


def hybrid_components(base_models, strength_models, X):
    base = component_probabilities(base_models, X.loc[:, FEATURE_NAMES])
    strength = strength_components(strength_models, X)
    return {**{f"Base / {name}": p for name, p in base.items()},
            **{f"Strength / {name}": p for name, p in strength.items() if name != "Poisson"}}


def adjust_probabilities(p, bias, temperature):
    p = normalize(p)
    return softmax(np.log(p) / float(temperature) + np.asarray(bias, dtype=float), axis=1)


def fit_league_adjustments(p, y, leagues, pseudo_matches=180, minimum_rows=100):
    """Fit modest temperature/bias corrections only on training OOF forecasts.

    Shrink each league towards the global probabilities; sparse/unseen groups
    use the unchanged global distribution.
    """
    p, y, leagues = normalize(p), np.asarray(y), np.asarray(leagues)
    if len(p) != len(y) or len(y) != len(leagues):
        raise ValueError("Probability, target and league lengths differ")
    corrections = {}
    for league in sorted(set(leagues)):
        mask = leagues == league
        n = int(mask.sum())
        if n < minimum_rows or len(set(y[mask])) < 3:
            continue
        prior = pseudo_matches / n

        def loss(params):
            bias = params[:3] - params[:3].mean()
            corrected = adjust_probabilities(p[mask], bias, np.exp(params[3]))
            return log_loss(y[mask], corrected, labels=CLASSES) + .5 * prior * (np.dot(bias, bias) + params[3]**2)

        result = minimize(loss, np.zeros(4), method="L-BFGS-B", bounds=[(-.5, .5)]*3+[(-.4,.4)])
        if not result.success:
            raise RuntimeError(f"League calibration failed: {league}: {result.message}")
        bias = result.x[:3] - result.x[:3].mean()
        corrections[str(league)] = {"rows": n, "bias": bias.tolist(), "temperature": float(np.exp(result.x[3]))}
    return corrections


def apply_league_adjustments(p, leagues, adjustments):
    p = normalize(p)
    leagues = np.asarray(leagues)
    if len(p) != len(leagues):
        raise ValueError("One league is required per probability row")
    result = p.copy()
    for league, rule in adjustments.items():
        mask = leagues == league
        if mask.any():
            result[mask] = adjust_probabilities(p[mask], rule["bias"], rule["temperature"])
    return result


class LeagueEnsemble:
    classes_ = CLASSES

    def __init__(self, base_models, strength_models, weights, temperature, adjustments):
        self.base_models = base_models
        self.strength_models = strength_models
        self.weights = weights
        self.temperature = temperature
        self.adjustments = adjustments

    def global_probabilities(self, X):
        parts = hybrid_components(self.base_models, self.strength_models, X)
        return blend(np.stack([parts[name] for name in self.weights]), list(self.weights.values()), self.temperature)

    def predict_proba(self, X, leagues):
        return apply_league_adjustments(self.global_probabilities(X), leagues, self.adjustments)

