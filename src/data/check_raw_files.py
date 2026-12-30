import pandas as pd
from pathlib import Path


RAW_DIR = Path("data/raw")

for file in sorted(RAW_DIR.glob("*_*.csv")):

    try:
        df = pd.read_csv(file)

        required = [
            "Date",
            "HomeTeam",
            "AwayTeam",
            "FTHG",
            "FTAG",
            "FTR"
        ]

        missing = [
            col for col in required
            if col not in df.columns
        ]

        print(
            f"{file.name:15} "
            f"rows={len(df):4} "
            f"columns={len(df.columns):3} "
            f"missing={missing}"
        )

    except Exception as e:
        print(
            f"{file.name:15} ERROR: {e}"
        )