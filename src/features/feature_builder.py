import pandas as pd
from src.settings import MASTER, FEATURES
from src.features.prematch import replay

def build_full_feature_pipeline():
    df, _ = replay(pd.read_csv(MASTER, low_memory=False))
    FEATURES.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(FEATURES,index=False)
    print(f"Pre-match dataset: {len(df):,} rows, {len(df.columns)-5} predictive features")
    return df

if __name__ == "__main__":
    build_full_feature_pipeline()
