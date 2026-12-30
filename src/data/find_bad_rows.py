import pandas as pd
from pathlib import Path


RAW_DIR = Path("data/raw")

LEAGUES = ["E0", "SP1", "I1", "D1", "F1"]

required = [
    "Date",
    "HomeTeam",
    "AwayTeam",
    "FTHG",
    "FTAG",
    "FTR"
]

total_bad = 0

print("=" * 70)
print("FINDING BAD ROWS")
print("=" * 70)

for league in LEAGUES:

    for file in sorted(RAW_DIR.glob(f"{league}_*.csv")):

        df = pd.read_csv(file)

        # Exactly reproduce the important conversions
        df["date_test"] = pd.to_datetime(
            df["Date"],
            dayfirst=True,
            errors="coerce"
        )

        numeric_columns = [
            "FTHG",
            "FTAG"
        ]

        for column in numeric_columns:
            df[column + "_test"] = pd.to_numeric(
                df[column],
                errors="coerce"
            )

        bad_date = df["date_test"].isna()
        bad_home_goals = df["FTHG_test"].isna()
        bad_away_goals = df["FTAG_test"].isna()

        bad = (
            bad_date |
            bad_home_goals |
            bad_away_goals |
            df["HomeTeam"].isna() |
            df["AwayTeam"].isna() |
            df["FTR"].isna()
        )

        if bad.sum() > 0:

            print(f"\n{file.name}")

            print(
                f"Bad rows: {bad.sum()}"
            )

            print(
                "\nProblem columns:"
            )

            print(
                f"Date:       {bad_date.sum()}"
            )

            print(
                f"Home goals: {bad_home_goals.sum()}"
            )

            print(
                f"Away goals: {bad_away_goals.sum()}"
            )

            print(
                f"Home team:  {df['HomeTeam'].isna().sum()}"
            )

            print(
                f"Away team:  {df['AwayTeam'].isna().sum()}"
            )

            print(
                f"Result:     {df['FTR'].isna().sum()}"
            )

            print("\nActual problematic rows:")

            print(
                df.loc[
                    bad,
                    [
                        "Date",
                        "HomeTeam",
                        "AwayTeam",
                        "FTHG",
                        "FTAG",
                        "FTR"
                    ]
                ].to_string(index=False)
            )

            total_bad += bad.sum()


print("\n" + "=" * 70)
print("TOTAL")
print("=" * 70)

print(
    f"Total problematic rows: {total_bad}"
)