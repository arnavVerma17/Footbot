import pandas as pd
from pathlib import Path


project_root = Path(__file__).resolve().parents[2]

file_path = project_root / "data" / "raw" / "E0_2425.csv"

df = pd.read_csv(file_path)


print("=" * 50)
print("DATASET INFORMATION")
print("=" * 50)

print(f"File: {file_path}")
print(f"Rows: {len(df)}")
print(f"Columns: {len(df.columns)}")

print("\nFirst 5 matches:")
print(df.head())

print("\nColumns:")
print(df.columns.tolist())