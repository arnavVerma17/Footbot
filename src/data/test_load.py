import pandas as pd

file_path = r"D:\Vs_code\Football_Project\data\raw\E0_2425.csv"

df = pd.read_csv(file_path)

print("Dataset loaded successfully!")
print()

print("First 5 matches:")
print(df.head())

print()
print("Dataset shape:")
print(df.shape)

print()
print("Columns:")
print(df.columns.tolist())