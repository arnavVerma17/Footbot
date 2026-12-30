import pandas as pd
from src.settings import CONFIG, FEATURES, SPLITS

def main():
    df = pd.read_csv(FEATURES,parse_dates=["date"]).sort_values("date")
    a,b = map(pd.Timestamp,(CONFIG["splits"]["train_end"],CONFIG["splits"]["validation_end"]))
    sets = {"train":df[df.date<a],"validation":df[(df.date>=a)&(df.date<b)],"test":df[df.date>=b]}
    SPLITS.mkdir(parents=True,exist_ok=True)
    for name,part in sets.items():
        if part.empty:
            raise ValueError(f"{name} split empty")
        part.to_csv(SPLITS/f"{name}.csv",index=False)
        print(f"{name}: {len(part):,} | {part.date.min():%Y-%m-%d} to {part.date.max():%Y-%m-%d}")
    return sets

if __name__ == "__main__":
    main()
