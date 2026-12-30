import pandas as pd
import numpy as np
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def calculate_h2h_features(df, max_h2h_matches=5):
    """
    Calculate Head-to-Head historical features between home and away teams.
    Includes overall H2H win rates, average goal differences, and recent H2H trends.
    """
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(["date", "league", "home_team", "away_team"]).reset_index(drop=True)

    h2h_history = {}

    h2h_matches_count = []
    h2h_home_wins = []
    h2h_away_wins = []
    h2h_draws = []
    h2h_home_goals = []
    h2h_away_goals = []

    for _, match in df.iterrows():
        home_team = match["home_team"]
        away_team = match["away_team"]
        pair_key = tuple(sorted([home_team, away_team]))

        past_matches = h2h_history.get(pair_key, [])[-max_h2h_matches:]

        if past_matches:
            count = len(past_matches)
            h_wins = 0
            a_wins = 0
            draws = 0
            h_g = 0
            a_g = 0

            for m in past_matches:
                # Map to current perspective
                if m["home_team"] == home_team:
                    h_g += m["home_goals"]
                    a_g += m["away_goals"]
                    if m["result"] == "H":
                        h_wins += 1
                    elif m["result"] == "A":
                        a_wins += 1
                    else:
                        draws += 1
                else:
                    h_g += m["away_goals"]
                    a_g += m["home_goals"]
                    if m["result"] == "A":
                        h_wins += 1
                    elif m["result"] == "H":
                        a_wins += 1
                    else:
                        draws += 1

            h2h_matches_count.append(count)
            h2h_home_wins.append(h_wins / count)
            h2h_away_wins.append(a_wins / count)
            h2h_draws.append(draws / count)
            h2h_home_goals.append(h_g / count)
            h2h_away_goals.append(a_g / count)
        else:
            h2h_matches_count.append(0)
            h2h_home_wins.append(0.0)
            h2h_away_wins.append(0.0)
            h2h_draws.append(0.0)
            h2h_home_goals.append(0.0)
            h2h_away_goals.append(0.0)

        match_record = {
            "home_team": home_team,
            "away_team": away_team,
            "home_goals": match["home_goals"],
            "away_goals": match["away_goals"],
            "result": match["result"]
        }
        h2h_history.setdefault(pair_key, []).append(match_record)

    df["h2h_matches_count"] = h2h_matches_count
    df["h2h_home_win_rate"] = h2h_home_wins
    df["h2h_away_win_rate"] = h2h_away_wins
    df["h2h_draw_rate"] = h2h_draws
    df["h2h_home_avg_goals"] = h2h_home_goals
    df["h2h_away_avg_goals"] = h2h_away_goals
    df["h2h_goal_diff"] = np.array(h2h_home_goals) - np.array(h2h_away_goals)

    return df


def main():
    input_path = PROJECT_ROOT / "data" / "features" / "advanced_features.csv"
    if not input_path.exists():
        input_path = PROJECT_ROOT / "data" / "features" / "final_features.csv"

    print(f"Loading features from: {input_path}")
    df = pd.read_csv(input_path)

    df = calculate_h2h_features(df)

    output_path = PROJECT_ROOT / "data" / "features" / "advanced_features.csv"
    df.to_csv(output_path, index=False)
    print(f"Saved H2H enhanced features to: {output_path}")


if __name__ == "__main__":
    main()
