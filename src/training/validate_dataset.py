import pandas as pd
from pathlib import Path

FEATURE_FILE = Path("data/features/final_features.csv")


def main():

    print("=" * 70)
    print("FINAL DATASET VALIDATION")
    print("=" * 70)

    df = pd.read_csv(FEATURE_FILE)

    print(f"\nRows: {len(df):,}")
    print(f"Columns: {len(df.columns)}")

    # ---------------------------------------------------------
    # BASIC INFORMATION
    # ---------------------------------------------------------

    print("\nDate range:")
    print(f"First: {df['date'].min()}")
    print(f"Last:  {df['date'].max()}")

    print("\nLeagues:")
    print(df["league"].value_counts().sort_index())

    # ---------------------------------------------------------
    # TARGET
    # ---------------------------------------------------------

    print("\nTarget distribution:")

    target_counts = df["result"].value_counts()

    print(target_counts)

    print("\nTarget percentages:")

    print(
        (df["result"].value_counts(normalize=True) * 100)
        .round(2)
    )

    # ---------------------------------------------------------
    # MISSING VALUES
    # ---------------------------------------------------------

    print("\nMissing values:")

    missing = df.isna().sum()

    missing = missing[missing > 0].sort_values(
        ascending=False
    )

    if len(missing) == 0:
        print("No missing values.")
    else:
        print(missing)

    # ---------------------------------------------------------
    # DUPLICATES
    # ---------------------------------------------------------

    print("\nDuplicate rows:")

    duplicates = df.duplicated().sum()

    print(duplicates)

    # ---------------------------------------------------------
    # DATA TYPES
    # ---------------------------------------------------------

    print("\nData types:")

    print(df.dtypes)

    # ---------------------------------------------------------
    # NUMERIC FEATURES
    # ---------------------------------------------------------

    numeric_features = df.select_dtypes(
        include="number"
    ).columns

    print("\nNumeric features:")
    print(f"Count: {len(numeric_features)}")

    # ---------------------------------------------------------
    # CONSTANT FEATURES
    # ---------------------------------------------------------

    print("\nConstant features:")

    constant_features = []

    for column in df.columns:

        if df[column].nunique(dropna=False) <= 1:
            constant_features.append(column)

    if constant_features:
        print(constant_features)
    else:
        print("None")

    # ---------------------------------------------------------
    # INFINITE VALUES
    # ---------------------------------------------------------

    print("\nInfinite values:")

    numeric_df = df.select_dtypes(include="number")

    infinite_count = (
        numeric_df
        .isin([float("inf"), float("-inf")])
        .sum()
        .sum()
    )

    print(infinite_count)

    # ---------------------------------------------------------
    # FEATURE SUMMARY
    # ---------------------------------------------------------

    print("\nFeature summary:")

    print(
        df[numeric_features]
        .describe()
        .T
        .round(3)
    )

    print("\n" + "=" * 70)
    print("VALIDATION COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()