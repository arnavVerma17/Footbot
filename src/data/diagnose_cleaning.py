import pandas as pd
from pathlib import Path


RAW_DIR = Path("data/raw")

LEAGUES = ["E0", "SP1", "I1", "D1", "F1"]

required_columns = [
    "Date",
    "HomeTeam",
    "AwayTeam",
    "FTHG",
    "FTAG",
    "FTR"
]


print("=" * 70)
print("DIAGNOSING REMOVED MATCHES")
print("=" * 70)

total_rows = 0
total_bad = 0

for league in LEAGUES:

    for file in sorted(RAW_DIR.glob(f"{league}_*.csv")):

        df = pd.read_csv(file)

        total_rows += len(df)

        print(f"\n{file.name}")

        for column in required_columns:

            missing = df[column].isna().sum()

            if missing > 0:
                print(
                    f"  {column}: {missing} missing"
                )

        # Check rows that would be removed
        bad_rows = df[
            df[required_columns].isna().any(axis=1)
        ]

        if len(bad_rows) > 0:

            total_bad += len(bad_rows)

            print(
                f"  >>> Rows that would be removed: "
                f"{len(bad_rows)}"
            )

print("\n" + "=" * 70)
print("SUMMARY")
print("=" * 70)

print(f"Total raw rows: {total_rows}")
print(f"Total rows with missing required data: {total_bad}")