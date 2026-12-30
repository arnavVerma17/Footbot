import pandas as pd
import numpy as np
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BASE_FILE = PROJECT_ROOT / "data" / "features" / "final_features.csv"
STATS_FILE = PROJECT_ROOT / "data" / "features" / "matches_with_stats.csv"
OUTPUT_FILE = PROJECT_ROOT / "data" / "features" / "advanced_features.csv"

WINDOW = 5


def get_team_history(history, team, venue=None):
    """Return previous matches for a team, optionally filtered by venue."""
    team_history = history[
        (history["home_team"] == team) |
        (history["away_team"] == team)
    ].copy()

    if venue == "home":
        team_history = team_history[
            team_history["home_team"] == team
        ]
    elif venue == "away":
        team_history = team_history[
            team_history["away_team"] == team
        ]

    return team_history.tail(WINDOW)


def calculate_team_metrics(history, team):
    if len(history) == 0:
        return {
            "matches": 0,
            "win_rate": 0.0,
            "draw_rate": 0.0,
            "loss_rate": 0.0,
            "avg_goals_for": 0.0,
            "avg_goals_against": 0.0,
            "avg_goal_difference": 0.0
        }

    wins = 0
    draws = 0
    losses = 0
    goals_for = []
    goals_against = []

    for _, match in history.iterrows():
        if match["home_team"] == team:
            gf = match["home_goals"]
            ga = match["away_goals"]
            result = match["result"]
            if result == "H":
                wins += 1
            elif result == "D":
                draws += 1
            else:
                losses += 1
        else:
            gf = match["away_goals"]
            ga = match["home_goals"]
            result = match["result"]
            if result == "A":
                wins += 1
            elif result == "D":
                draws += 1
            else:
                losses += 1

        goals_for.append(gf)
        goals_against.append(ga)

    matches = len(history)

    return {
        "matches": matches,
        "win_rate": wins / matches,
        "draw_rate": draws / matches,
        "loss_rate": losses / matches,
        "avg_goals_for": float(np.mean(goals_for)),
        "avg_goals_against": float(np.mean(goals_against)),
        "avg_goal_difference": float(
            np.mean(np.array(goals_for) - np.array(goals_against))
        )
    }


def compute_advanced_features(df):
    """Compute rolling win rates, goal difference metrics, and venue stats."""
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(
        ["date", "league", "home_team", "away_team"]
    ).reset_index(drop=True)

    new_features = {
        "home_win_rate": [],
        "away_win_rate": [],
        "home_draw_rate": [],
        "away_draw_rate": [],
        "home_loss_rate": [],
        "away_loss_rate": [],
        "home_avg_goal_difference": [],
        "away_avg_goal_difference": [],
        "goal_difference_strength": [],
        "home_home_win_rate": [],
        "away_away_win_rate": [],
        "home_home_draw_rate": [],
        "away_away_draw_rate": [],
        "home_home_avg_goal_difference": [],
        "away_away_avg_goal_difference": [],
        "draw_tendency": [],
        "home_history_matches": [],
        "away_history_matches": [],
        "home_venue_history_matches": [],
        "away_venue_history_matches": []
    }

    histories = {}

    for _, match in df.iterrows():
        league = match["league"]
        home_team = match["home_team"]
        away_team = match["away_team"]

        home_history = histories.get((league, home_team), [])
        away_history = histories.get((league, away_team), [])

        home_history_df = pd.DataFrame(home_history)
        away_history_df = pd.DataFrame(away_history)

        home_metrics = calculate_team_metrics(home_history_df, home_team)
        away_metrics = calculate_team_metrics(away_history_df, away_team)

        home_venue_history = [
            m for m in home_history if m["home_team"] == home_team
        ][-WINDOW:]
        away_venue_history = [
            m for m in away_history if m["away_team"] == away_team
        ][-WINDOW:]

        home_venue_df = pd.DataFrame(home_venue_history)
        away_venue_df = pd.DataFrame(away_venue_history)

        home_venue_metrics = calculate_team_metrics(home_venue_df, home_team)
        away_venue_metrics = calculate_team_metrics(away_venue_df, away_team)

        new_features["home_win_rate"].append(home_metrics["win_rate"])
        new_features["away_win_rate"].append(away_metrics["win_rate"])
        new_features["home_draw_rate"].append(home_metrics["draw_rate"])
        new_features["away_draw_rate"].append(away_metrics["draw_rate"])
        new_features["home_loss_rate"].append(home_metrics["loss_rate"])
        new_features["away_loss_rate"].append(away_metrics["loss_rate"])

        new_features["home_avg_goal_difference"].append(
            home_metrics["avg_goal_difference"]
        )
        new_features["away_avg_goal_difference"].append(
            away_metrics["avg_goal_difference"]
        )
        new_features["goal_difference_strength"].append(
            home_metrics["avg_goal_difference"] - away_metrics["avg_goal_difference"]
        )

        new_features["home_home_win_rate"].append(home_venue_metrics["win_rate"])
        new_features["away_away_win_rate"].append(away_venue_metrics["win_rate"])
        new_features["home_home_draw_rate"].append(home_venue_metrics["draw_rate"])
        new_features["away_away_draw_rate"].append(away_venue_metrics["draw_rate"])

        new_features["home_home_avg_goal_difference"].append(
            home_venue_metrics["avg_goal_difference"]
        )
        new_features["away_away_avg_goal_difference"].append(
            away_venue_metrics["avg_goal_difference"]
        )

        new_features["draw_tendency"].append(
            (home_metrics["draw_rate"] + away_metrics["draw_rate"]) / 2.0
        )

        new_features["home_history_matches"].append(home_metrics["matches"])
        new_features["away_history_matches"].append(away_metrics["matches"])
        new_features["home_venue_history_matches"].append(home_venue_metrics["matches"])
        new_features["away_venue_history_matches"].append(away_venue_metrics["matches"])

        match_record = {
            "home_team": home_team,
            "away_team": away_team,
            "home_goals": match["home_goals"],
            "away_goals": match["away_goals"],
            "result": match["result"]
        }

        histories.setdefault((league, home_team), []).append(match_record)
        histories.setdefault((league, away_team), []).append(match_record)

        histories[(league, home_team)] = histories[(league, home_team)][-WINDOW:]
        histories[(league, away_team)] = histories[(league, away_team)][-WINDOW:]

    for col, vals in new_features.items():
        df[col] = vals

    return df


def main():
    print("=" * 70)
    print("ADVANCED FOOTBALL FEATURE ENGINEERING")
    print("=" * 70)

    input_path = BASE_FILE if BASE_FILE.exists() else STATS_FILE
    if not input_path.exists():
        input_path = PROJECT_ROOT / "data" / "features" / "matches_with_stats.csv"

    print(f"Loading input dataset from: {input_path}")
    df = pd.read_csv(input_path)

    df = compute_advanced_features(df)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTPUT_FILE, index=False)

    print("\nAdvanced feature dataset created.")
    print(f"Rows: {len(df):,}")
    print(f"Columns: {len(df.columns)}")
    print(f"Saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()