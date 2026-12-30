import pandas as pd
import numpy as np

from pathlib import Path

from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier


DATA_DIR = Path("data/features/splits")


def load_data():

    train = pd.read_csv(DATA_DIR / "train.csv")

    validation = pd.read_csv(
        DATA_DIR / "validation.csv"
    )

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


def analyze_random_forest(
    X_train,
    y_train
):

    print("\n" + "=" * 70)
    print("RANDOM FOREST FEATURE IMPORTANCE")
    print("=" * 70)

    model = RandomForestClassifier(
        n_estimators=500,
        min_samples_split=5,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=-1
    )

    model.fit(
        X_train,
        y_train
    )

    importance = pd.DataFrame({
        "feature": X_train.columns,
        "importance": model.feature_importances_
    })

    importance = importance.sort_values(
        "importance",
        ascending=False
    )

    print("\nTop 20 features:\n")

    print(
        importance.head(20).to_string(
            index=False
        )
    )

    return importance


def analyze_xgboost(
    X_train,
    y_train
):

    print("\n" + "=" * 70)
    print("XGBOOST FEATURE IMPORTANCE")
    print("=" * 70)

    model = XGBClassifier(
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

    model.fit(
        X_train,
        y_train
    )

    importance = pd.DataFrame({
        "feature": X_train.columns,
        "importance": model.feature_importances_
    })

    importance = importance.sort_values(
        "importance",
        ascending=False
    )

    print("\nTop 20 features:\n")

    print(
        importance.head(20).to_string(
            index=False
        )
    )

    return importance


def main():

    print("=" * 70)
    print("FOOTBALL FEATURE ANALYSIS")
    print("=" * 70)

    (
        X_train,
        X_validation,
        y_train,
        y_validation
    ) = load_data()

    print(
        f"\nTraining rows: {len(X_train):,}"
    )

    print(
        f"Number of features: {X_train.shape[1]}"
    )

    rf_importance = analyze_random_forest(
        X_train,
        y_train
    )

    xgb_importance = analyze_xgboost(
        X_train,
        y_train
    )

    # ---------------------------------------------------------
    # SAVE RESULTS
    # ---------------------------------------------------------

    output_dir = Path("models")

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    rf_importance.to_csv(
        output_dir /
        "random_forest_feature_importance.csv",
        index=False
    )

    xgb_importance.to_csv(
        output_dir /
        "xgboost_feature_importance.csv",
        index=False
    )

    print("\nFeature importance files saved.")


if __name__ == "__main__":
    main()