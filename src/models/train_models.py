import pandas as pd
import numpy as np
from pathlib import Path

from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    log_loss,
    brier_score_loss,
    confusion_matrix
)


DATA_DIR = Path("data/features/splits")


def load_data():

    train = pd.read_csv(DATA_DIR / "train.csv")
    validation = pd.read_csv(DATA_DIR / "validation.csv")
    test = pd.read_csv(DATA_DIR / "test.csv")

    return train, validation, test


def prepare_features(train, validation, test):

    # Columns that must NOT be used as model features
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

    X_test = test.drop(
        columns=drop_columns,
        errors="ignore"
    )

    # Keep only numeric features
    X_train = X_train.select_dtypes(include=np.number)
    X_validation = X_validation[X_train.columns]
    X_test = X_test[X_train.columns]

    # Encode target
    encoder = LabelEncoder()

    y_train = encoder.fit_transform(train["result"])
    y_validation = encoder.transform(validation["result"])
    y_test = encoder.transform(test["result"])

    print("\nTarget mapping:")
    for value, encoded in zip(
        encoder.classes_,
        encoder.transform(encoder.classes_)
    ):
        print(f"{value} -> {encoded}")

    return (
        X_train,
        X_validation,
        X_test,
        y_train,
        y_validation,
        y_test,
        encoder
    )


def evaluate_model(
    name,
    model,
    X,
    y,
    encoder
):

    predictions = model.predict(X)
    probabilities = model.predict_proba(X)

    accuracy = accuracy_score(
        y,
        predictions
    )

    precision = precision_score(
        y,
        predictions,
        average="weighted",
        zero_division=0
    )

    recall = recall_score(
        y,
        predictions,
        average="weighted",
        zero_division=0
    )

    f1 = f1_score(
        y,
        predictions,
        average="weighted",
        zero_division=0
    )

    logloss = log_loss(
        y,
        probabilities,
        labels=np.arange(len(encoder.classes_))
    )

    # Multiclass Brier score
    y_onehot = np.eye(
        len(encoder.classes_)
    )[y]

    brier = np.mean(
        np.sum(
            (probabilities - y_onehot) ** 2,
            axis=1
        )
    )

    matrix = confusion_matrix(
        y,
        predictions
    )

    print("\n" + "=" * 70)
    print(name)
    print("=" * 70)

    print(f"Accuracy : {accuracy:.4f}")
    print(f"Precision: {precision:.4f}")
    print(f"Recall   : {recall:.4f}")
    print(f"F1 Score : {f1:.4f}")
    print(f"Log Loss : {logloss:.4f}")
    print(f"Brier    : {brier:.4f}")

    print("\nConfusion Matrix:")
    print(matrix)

    return {
        "model": name,
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "log_loss": logloss,
        "brier_score": brier
    }


def main():

    print("=" * 70)
    print("FOOTBALL MATCH PREDICTION - MODEL TRAINING")
    print("=" * 70)

    # ---------------------------------------------------------
    # LOAD DATA
    # ---------------------------------------------------------

    train, validation, test = load_data()

    print("\nDataset sizes:")
    print(f"Train      : {len(train):,}")
    print(f"Validation : {len(validation):,}")
    print(f"Test       : {len(test):,}")

    # ---------------------------------------------------------
    # PREPARE FEATURES
    # ---------------------------------------------------------

    (
        X_train,
        X_validation,
        X_test,
        y_train,
        y_validation,
        y_test,
        encoder
    ) = prepare_features(
        train,
        validation,
        test
    )

    print(f"\nNumber of features: {X_train.shape[1]}")

    # ---------------------------------------------------------
    # MODELS
    # ---------------------------------------------------------

    models = {

        "Logistic Regression": Pipeline([
            (
                "scaler",
                StandardScaler()
            ),
            (
                "model",
                LogisticRegression(
                max_iter=2000,
                solver="lbfgs"
                )
            )
        ]),

        "Random Forest": RandomForestClassifier(
            n_estimators=400,
            max_depth=None,
            min_samples_split=5,
            min_samples_leaf=2,
            random_state=42,
            n_jobs=-1
        ),

        "XGBoost": XGBClassifier(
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

    results = []

    # ---------------------------------------------------------
    # TRAIN + VALIDATION
    # ---------------------------------------------------------

    print("\n\nVALIDATION RESULTS")

    for name, model in models.items():

        print(f"\nTraining {name}...")

        model.fit(
            X_train,
            y_train
        )

        result = evaluate_model(
            name,
            model,
            X_validation,
            y_validation,
            encoder
        )

        results.append(result)

    # ---------------------------------------------------------
    # COMPARISON
    # ---------------------------------------------------------

    results_df = pd.DataFrame(results)

    print("\n\n" + "=" * 70)
    print("MODEL COMPARISON")
    print("=" * 70)

    print(
        results_df
        .sort_values(
            "log_loss"
        )
        .to_string(index=False)
    )

    # ---------------------------------------------------------
    # SAVE RESULTS
    # ---------------------------------------------------------

    output_dir = Path("models")

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    results_df.to_csv(
        output_dir / "validation_results.csv",
        index=False
    )

    print(
        f"\nResults saved to: "
        f"{output_dir / 'validation_results.csv'}"
    )


if __name__ == "__main__":
    main()