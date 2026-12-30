import pandas as pd
from pathlib import Path


RAW_DIR = Path("data/raw")

LEAGUES = ["E0", "SP1", "I1", "D1", "F1"]


print("=" * 70)
print("DATE FORMAT DIAGNOSTIC")
print("=" * 70)


for league in LEAGUES:

    for file in sorted(
        RAW_DIR.glob(f"{league}_*.csv")
    ):

        df = pd.read_csv(file)

        dates = df["Date"].dropna().astype(str)

        print(f"\n{file.name}")

        print("First 5 dates:")
        print(
            dates.head(5).tolist()
        )

        print("Last 5 dates:")
        print(
            dates.tail(5).tolist()
        )

        # Try different parsing methods
        parsed_dayfirst = pd.to_datetime(
            dates,
            dayfirst=True,
            errors="coerce"
        )

        parsed_monthfirst = pd.to_datetime(
            dates,
            dayfirst=False,
            errors="coerce"
        )

        print(
            f"Total dates: {len(dates)}"
        )

        print(
            f"Day-first valid: "
            f"{parsed_dayfirst.notna().sum()}"
        )

        print(
            f"Month-first valid: "
            f"{parsed_monthfirst.notna().sum()}"
        )

        print(
            f"Day-first invalid: "
            f"{parsed_dayfirst.isna().sum()}"
        )

        print(
            f"Month-first invalid: "
            f"{parsed_monthfirst.isna().sum()}"
        )