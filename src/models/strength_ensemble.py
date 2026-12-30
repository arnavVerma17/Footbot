"""Draw-aware probability classifier and deployable Phase 3 ensemble."""
import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.models.calibrated_ensemble import CLASSES, blend, component_probabilities, normalize


def logistic():
    return Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler()),
                     ("model", LogisticRegression(C=.1, max_iter=2000, random_state=42))])


class DrawAwareClassifier(ClassifierMixin, BaseEstimator):
    """Estimate P(draw) separately from P(home | decisive), then combine."""
    def fit(self, X, y):
        y = np.asarray(y)
        self.draw_model_ = logistic().fit(X, (y == 1).astype(int))
        decisive = y != 1
        self.winner_model_ = logistic().fit(X.loc[decisive], (y[decisive] == 2).astype(int))
        self.classes_ = CLASSES.copy()
        return self

    def predict_proba(self, X):
        draw = self.draw_model_.predict_proba(X)[:, 1]
        home = self.winner_model_.predict_proba(X)[:, 1]
        return normalize(np.column_stack(((1-draw)*(1-home), draw, (1-draw)*home)))

    def predict(self, X):
        return self.classes_[self.predict_proba(X).argmax(axis=1)]


def strength_components(models, X):
    parts = component_probabilities(models, X)
    parts["Strength Poisson"] = normalize(X[["strength_poisson_away", "strength_poisson_draw", "strength_poisson_home"]].to_numpy())
    return parts


class StrengthEnsemble:
    classes_ = CLASSES

    def __init__(self, models, weights, temperature):
        self.models = models
        self.weights = weights
        self.temperature = temperature

    def predict_proba(self, X):
        parts = strength_components(self.models, X)
        return blend(np.stack([parts[name] for name in self.weights]), list(self.weights.values()), self.temperature)

    def predict(self, X):
        return self.classes_[self.predict_proba(X).argmax(axis=1)]
