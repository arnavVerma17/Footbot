import pandas as pd
import numpy as np
from pathlib import Path
import joblib

from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.metrics import accuracy_score, log_loss, f1_score, classification_report


class LogisticMatchPredictor:
    """Logistic Regression wrapper with standard scaling and model persistence."""

    def __init__(self, C=1.0, max_iter=2000, class_weight=None, solver="lbfgs"):
        self.C = C
        self.max_iter = max_iter
        self.class_weight = class_weight
        self.solver = solver
        self.pipeline = Pipeline([
            ("scaler", StandardScaler()),
            ("model", LogisticRegression(
                C=self.C,
                max_iter=self.max_iter,
                class_weight=self.class_weight,
                solver=self.solver,
                random_state=42
            ))
        ])
        self.feature_names = None

    def fit(self, X_train, y_train):
        if isinstance(X_train, pd.DataFrame):
            self.feature_names = X_train.columns.tolist()
        self.pipeline.fit(X_train, y_train)
        return self

    def predict(self, X):
        return self.pipeline.predict(X)

    def predict_proba(self, X):
        return self.pipeline.predict_proba(X)

    def evaluate(self, X, y):
        preds = self.predict(X)
        probs = self.predict_proba(X)
        
        acc = accuracy_score(y, preds)
        loss = log_loss(y, probs, labels=[0, 1, 2])
        f1 = f1_score(y, preds, average="weighted", zero_division=0)
        
        return {
            "accuracy": float(acc),
            "log_loss": float(loss),
            "f1_score": float(f1)
        }

    def save(self, filepath):
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump({
            "pipeline": self.pipeline,
            "feature_names": self.feature_names
        }, filepath)
        print(f"Logistic model saved to {filepath}")

    @classmethod
    def load(cls, filepath):
        data = joblib.load(filepath)
        instance = cls()
        instance.pipeline = data["pipeline"]
        instance.feature_names = data.get("feature_names")
        return instance
