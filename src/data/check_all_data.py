from pathlib import Path
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]

RAW_DATA_FOLDER = PROJECT_ROOT / "data" / "raw"


files = sorted(RAW_DATA_FOLDER.glob("*.csv"))


print("=" * 70)
print("DOWNLOADED DATASETS")
print("=" * 70)

print(f"Total CSV files: {len(files)}")
print()


for file in files:

    try:

        df = pd.read_csv(file)

        print(
            f"{file.name:<20} "
            f"Rows: {len(df):<5} "
            f"Columns: {len(df.columns)}"
        )

    except Exception as error:

        print(
            f"{file.name:<20} "
            f"ERROR: {error}"
        )