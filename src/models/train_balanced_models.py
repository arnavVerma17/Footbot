import pandas as pd
import numpy as np

from pathlib import Path

from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    log_loss,
    confusion_matrix,
    classification_report
)

from xgboost import XGBClassifier


DATA_DIR = Path("data/features/splits")


def load_data():

    train = pd.read_csv(DATA_DIR / "train.csv")
    validation = pd.read_csv(DATA_DIR / "validation.csv")

    drop_columns = [
        "date",
        "league",
        "home_team",
        "away_team",
        "result"
    ]

    X_train = train.drop(
        columns=drop_columns,
        errors="ignore"
    )

    X_validation = validation.drop(
        columns=drop_columns,
        errors="ignore"
    )

    X_train = X_train.select_dtypes(
        include=np.number
    )

    X_validation = X_validation[
        X_train.columns
    ]

    y_train = train["result"].map({
        "A": 0,
        "D": 1,
        "H": 2
    })

    y_validation = validation["result"].map({
        "A": 0,
        "D": 1,
        "H": 2
    })

    return (
        X_train,
        X_validation,
        y_train,
        y_validation
    )


def evaluate_model(
    name,
    model,
    X_validation,
    y_validation
):

    predictions = model.predict(
        X_validation
    )

    probabilities = model.predict_proba(
        X_validation
    )

    accuracy = accuracy_score(
        y_validation,
        predictions
    )

    precision = precision_score(
        y_validation,
        predictions,
        average="weighted",
        zero_division=0
    )

    recall = recall_score(
        y_validation,
        predictions,
        average="weighted",
        zero_division=0
    )

    f1 = f1_score(
        y_validation,
        predictions,
        average="weighted",
        zero_division=0
    )

    logloss = log_loss(
        y_validation,
        probabilities,
        labels=[0, 1, 2]
    )

    print("\n" + "=" * 70)
    print(name)
    print("=" * 70)

    print(f"Accuracy : {accuracy:.4f}")
    print(f"Precision: {precision:.4f}")
    print(f"Recall   : {recall:.4f}")
    print(f"F1 Score : {f1:.4f}")
    print(f"Log Loss : {logloss:.4f}")

    print("\nClassification Report:")

    print(
        classification_report(
            y_validation,
            predictions,
            target_names=[
                "Away",
                "Draw",
                "Home"
            ],
            digits=4,
            zero_division=0
        )
    )

    print("Confusion Matrix:")

    print(
        confusion_matrix(
            y_validation,
            predictions
        )
    )


def main():

    print("=" * 70)
    print("CLASS-WEIGHTED FOOTBALL MODELS")
    print("=" * 70)

    (
        X_train,
        X_validation,
        y_train,
        y_validation
    ) = load_data()

    # ---------------------------------------------------------
    # CLASS DISTRIBUTION
    # ---------------------------------------------------------

    print("\nTraining class distribution:")

    print(
        y_train.value_counts()
        .sort_index()
    )

    # ---------------------------------------------------------
    # MODELS
    # ---------------------------------------------------------

    models = {

        "Balanced Logistic Regression": Pipeline([
            (
                "scaler",
                StandardScaler()
            ),
            (
                "model",
                LogisticRegression(
                    max_iter=2000,
                    solver="lbfgs",
                    class_weight="balanced"
                )
            )
        ]),

        "Balanced Random Forest": RandomForestClassifier(
            n_estimators=500,
            min_samples_split=5,
            min_samples_leaf=2,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1
        ),

        "Balanced XGBoost": XGBClassifier(
            n_estimators=400,
            max_depth=5,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            objective="multi:softprob",
            eval_metric="mlogloss",
            random_state=42,
            n_jobs=-1
        )
    }

    # ---------------------------------------------------------
    # TRAIN
    # ---------------------------------------------------------

    for name, model in models.items():

        print(
            f"\nTraining {name}..."
        )

        model.fit(
            X_train,
            y_train
        )

        evaluate_model(
            name,
            model,
            X_validation,
            y_validation
        )


if __name__ == "__main__":
    main()