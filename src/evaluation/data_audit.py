import pandas as pd
from pathlib import Path


def build_features(df):
    df = df.copy()

    # --------------------------------------------------
    # DIFFERENCE FEATURES
    # --------------------------------------------------

    df["form_points_difference"] = (
        df["home_form_points"]
        - df["away_form_points"]
    )

    df["form_wins_difference"] = (
        df["home_form_wins"]
        - df["away_form_wins"]
    )

    df["form_draws_difference"] = (
        df["home_form_draws"]
        - df["away_form_draws"]
    )

    df["form_losses_difference"] = (
        df["home_form_losses"]
        - df["away_form_losses"]
    )

    df["goals_for_difference"] = (
        df["home_form_goals_for"]
        - df["away_form_goals_for"]
    )

    df["goals_against_difference"] = (
        df["home_form_goals_against"]
        - df["away_form_goals_against"]
    )

    df["shots_difference"] = (
        df["home_avg_shots"]
        - df["away_avg_shots"]
    )

    df["shots_on_target_difference"] = (
        df["home_avg_shots_on_target"]
        - df["away_avg_shots_on_target"]
    )

    df["corners_difference"] = (
        df["home_avg_corners"]
        - df["away_avg_corners"]
    )

    df["fouls_difference"] = (
        df["home_avg_fouls"]
        - df["away_avg_fouls"]
    )

    df["yellow_difference"] = (
        df["home_avg_yellow"]
        - df["away_avg_yellow"]
    )

    df["red_difference"] = (
        df["home_avg_red"]
        - df["away_avg_red"]
    )

    df["shots_against_difference"] = (
        df["home_avg_shots_against"]
        - df["away_avg_shots_against"]
    )

    df["shots_on_target_against_difference"] = (
        df["home_avg_shots_on_target_against"]
        - df["away_avg_shots_on_target_against"]
    )

    # --------------------------------------------------
    # GOAL DIFFERENCE
    # --------------------------------------------------

    df["home_form_goal_difference"] = (
        df["home_form_goals_for"]
        - df["home_form_goals_against"]
    )

    df["away_form_goal_difference"] = (
        df["away_form_goals_for"]
        - df["away_form_goals_against"]
    )

    df["goal_difference_comparison"] = (
        df["home_form_goal_difference"]
        - df["away_form_goal_difference"]
    )

    # --------------------------------------------------
    # HOME ADVANTAGE
    # --------------------------------------------------

    df["home_advantage"] = 1

    # --------------------------------------------------
    # SELECT FINAL FEATURES
    # --------------------------------------------------

    feature_columns = [

        # Match information
        "date",
        "league",
        "home_team",
        "away_team",

        # Target
        "result",

        # Elo
        "home_elo",
        "away_elo",
        "elo_difference",

        # Form
        "home_form_points",
        "away_form_points",
        "home_form_wins",
        "away_form_wins",
        "home_form_draws",
        "away_form_draws",
        "home_form_losses",
        "away_form_losses",

        # Goals
        "home_form_goals_for",
        "away_form_goals_for",
        "home_form_goals_against",
        "away_form_goals_against",

        # Rolling statistics
        "home_avg_shots",
        "away_avg_shots",
        "home_avg_shots_on_target",
        "away_avg_shots_on_target",
        "home_avg_corners",
        "away_avg_corners",
        "home_avg_fouls",
        "away_avg_fouls",
        "home_avg_yellow",
        "away_avg_yellow",
        "home_avg_red",
        "away_avg_red",
        "home_avg_shots_against",
        "away_avg_shots_against",
        "home_avg_shots_on_target_against",
        "away_avg_shots_on_target_against",

        # Difference features
        "form_points_difference",
        "form_wins_difference",
        "form_draws_difference",
        "form_losses_difference",
        "goals_for_difference",
        "goals_against_difference",
        "shots_difference",
        "shots_on_target_difference",
        "corners_difference",
        "fouls_difference",
        "yellow_difference",
        "red_difference",
        "shots_against_difference",
        "shots_on_target_against_difference",
        "goal_difference_comparison",

        # Home advantage
        "home_advantage"
    ]

    return df[feature_columns]


def main():

    input_path = Path(
        "data/features/matches_with_stats.csv"
    )

    output_path = Path(
        "data/features/final_features.csv"
    )

    print("Loading feature dataset...")

    df = pd.read_csv(input_path)

    df["date"] = pd.to_datetime(df["date"])

    print(f"Matches loaded: {len(df):,}")

    df = build_features(df)

    # Sort chronologically
    df = df.sort_values("date").reset_index(drop=True)

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    df.to_csv(
        output_path,
        index=False
    )

    print("\nFinal feature dataset created.")
    print(f"Rows: {len(df):,}")
    print(f"Columns: {len(df.columns)}")
    print(f"Saved to: {output_path}")

    print("\nTarget distribution:")
    print(df["result"].value_counts())

    print("\nMissing values:")
    print(
        df.isna()
        .sum()
        .sort_values(ascending=False)
        .head(15)
    )

    print("\nFinal columns:")
    print(df.columns.tolist())


if __name__ == "__main__":
    main()