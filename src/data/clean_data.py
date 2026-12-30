from pathlib import Path
import pandas as pd
from src.settings import ROOT, CONFIG, MASTER

RAW_DIR = ROOT / "data/raw"
LEAGUES = CONFIG["leagues"]
STATS = {"HS":"home_shots","AS":"away_shots","HST":"home_shots_on_target","AST":"away_shots_on_target","HF":"home_fouls","AF":"away_fouls","HC":"home_corners","AC":"away_corners","HY":"home_yellow","AY":"away_yellow","HR":"home_red","AR":"away_red"}
RENAME = {"Date":"date","HomeTeam":"home_team","AwayTeam":"away_team","FTHG":"home_goals","FTAG":"away_goals","FTR":"result", **STATS}
KEY = ["league", "date", "home_team", "away_team"]
REQUIRED = ["date","home_team","away_team","home_goals","away_goals","result"]

def parse_dates(series):
    return pd.to_datetime(series.astype("string").str.strip(), format="mixed", dayfirst=True, errors="coerce")

def clean_file(path, code, season):
    df = pd.read_csv(path, low_memory=False).rename(columns=RENAME)
    missing = set(REQUIRED) - set(df)
    if missing:
        raise ValueError(f"{path.name}: missing {missing}")
    df = df.reindex(columns=REQUIRED + list(STATS.values()))
    df["date"] = parse_dates(df["date"])
    for col in ["home_goals", "away_goals", *STATS.values()]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        df.loc[df[col] < 0, col] = float("nan")
    df = df.dropna(subset=REQUIRED).copy()
    for col in ("home_team", "away_team", "result"):
        df[col] = df[col].astype(str).str.strip()
    expected = df.home_goals.gt(df.away_goals).map({True:"H",False:"A"}).where(df.home_goals.ne(df.away_goals),"D")
    df = df[(df.result == expected) & (df.home_team != df.away_team) & (df.home_team != "") & (df.away_team != "") & (df.home_goals % 1 == 0) & (df.away_goals % 1 == 0)].copy()
    df["league"] = LEAGUES[code]
    df["season"] = season
    return df

def main():
    frames = []
    for code in LEAGUES:
        inputs = {p.stem.split("_")[1]: p for p in RAW_DIR.glob(f"{code}_*.csv")}
        if code == "E0" and "2425" not in inputs and (RAW_DIR / "E0.csv").exists():
            inputs["2425"] = RAW_DIR / "E0.csv"
        for season, path in sorted(inputs.items()):
            frames.append(clean_file(path, code, season))
    if not frames:
        raise FileNotFoundError("No raw CSV files found")
    df = pd.concat(frames, ignore_index=True)
    duplicates = df.duplicated(KEY, keep=False)
    conflicting = df.loc[duplicates].groupby(KEY)[["home_goals","away_goals","result"]].nunique().gt(1).any(axis=1)
    if conflicting.any():
        raise ValueError("Conflicting duplicate fixtures")
    df = df.drop_duplicates(KEY).sort_values(KEY[1:2]+KEY[:1]+KEY[2:]).reset_index(drop=True)
    MASTER.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(MASTER,index=False)
    print(f"Clean matches: {len(df):,} | {df.date.min():%Y-%m-%d} to {df.date.max():%Y-%m-%d}")
    return df

if __name__ == "__main__":
    main()
