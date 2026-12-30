import pandas as pd
import numpy as np

from pathlib import Path

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    log_loss,
    confusion_matrix
)


DATA_DIR = Path("data/features/splits")


def evaluate(name, y_true, y_pred, probabilities):

    accuracy = accuracy_score(
        y_true,
        y_pred
    )

    precision = precision_score(
        y_true,
        y_pred,
        average="weighted",
        zero_division=0
    )

    recall = recall_score(
        y_true,
        y_pred,
        average="weighted",
        zero_division=0
    )

    f1 = f1_score(
        y_true,
        y_pred,
        average="weighted",
        zero_division=0
    )

    logloss = log_loss(
        y_true,
        probabilities,
        labels=[0, 1, 2]
    )

    print("\n" + "=" * 60)
    print(name)
    print("=" * 60)

    print(f"Accuracy : {accuracy:.4f}")
    print(f"Precision: {precision:.4f}")
    print(f"Recall   : {recall:.4f}")
    print(f"F1       : {f1:.4f}")
    print(f"Log Loss : {logloss:.4f}")

    print("\nConfusion Matrix:")
    print(
        confusion_matrix(
            y_true,
            y_pred
        )
    )

    return {
        "model": name,
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "log_loss": logloss
    }


def main():

    train = pd.read_csv(
        DATA_DIR / "train.csv"
    )

    validation = pd.read_csv(
        DATA_DIR / "validation.csv"
    )

    # A = 0
    # D = 1
    # H = 2

    y_train = train["result"].map({
        "A": 0,
        "D": 1,
        "H": 2
    }).values

    y_validation = validation["result"].map({
        "A": 0,
        "D": 1,
        "H": 2
    }).values

    results = []

    # ---------------------------------------------------------
    # BASELINE 1: ALWAYS HOME
    # ---------------------------------------------------------

    home_pred = np.full(
        len(y_validation),
        2
    )

    home_prob = np.zeros(
        (len(y_validation), 3)
    )

    home_prob[:, 2] = 1.0

    results.append(
        evaluate(
            "Always Predict Home",
            y_validation,
            home_pred,
            home_prob
        )
    )

    # ---------------------------------------------------------
    # BASELINE 2: ALWAYS AWAY
    # ---------------------------------------------------------

    away_pred = np.full(
        len(y_validation),
        0
    )

    away_prob = np.zeros(
        (len(y_validation), 3)
    )

    away_prob[:, 0] = 1.0

    results.append(
        evaluate(
            "Always Predict Away",
            y_validation,
            away_pred,
            away_prob
        )
    )

    # ---------------------------------------------------------
    # BASELINE 3: ALWAYS DRAW
    # ---------------------------------------------------------

    draw_pred = np.full(
        len(y_validation),
        1
    )

    draw_prob = np.zeros(
        (len(y_validation), 3)
    )

    draw_prob[:, 1] = 1.0

    results.append(
        evaluate(
            "Always Predict Draw",
            y_validation,
            draw_pred,
            draw_prob
        )
    )

    # ---------------------------------------------------------
    # BASELINE 4: TRAIN DISTRIBUTION
    # ---------------------------------------------------------

    train_prob = (
        train["result"]
        .map({
            "A": 0,
            "D": 1,
            "H": 2
        })
        .value_counts(normalize=True)
        .reindex([0, 1, 2])
        .values
    )

    distribution_pred = np.full(
        len(y_validation),
        np.argmax(train_prob)
    )

    distribution_prob = np.tile(
        train_prob,
        (len(y_validation), 1)
    )

    results.append(
        evaluate(
            "Training Distribution",
            y_validation,
            distribution_pred,
            distribution_prob
        )
    )

    # ---------------------------------------------------------
    # BASELINE 5: RANDOM
    # ---------------------------------------------------------

    rng = np.random.default_rng(42)

    random_prob = rng.dirichlet(
        np.ones(3),
        size=len(y_validation)
    )

    random_pred = np.argmax(
        random_prob,
        axis=1
    )

    results.append(
        evaluate(
            "Random Baseline",
            y_validation,
            random_pred,
            random_prob
        )
    )

    # ---------------------------------------------------------
    # RESULTS
    # ---------------------------------------------------------

    results_df = pd.DataFrame(
        results
    )

    print("\n\n" + "=" * 60)
    print("BASELINE COMPARISON")
    print("=" * 60)

    print(
        results_df.to_string(
            index=False
        )
    )


if __name__ == "__main__":
    main()