import pandas as pd
from pathlib import Path


WINDOW = 5


def calculate_rolling_stats(df):
    df = df.copy()

    # Sort matches chronologically
    df = df.sort_values(
        ["date", "league", "home_team", "away_team"]
    ).reset_index(drop=True)

    # Store previous statistics for each team
    team_history = {}

    features = []

    for _, row in df.iterrows():

        league = row["league"]
        home = row["home_team"]
        away = row["away_team"]

        home_key = (league, home)
        away_key = (league, away)

        if home_key not in team_history:
            team_history[home_key] = []

        if away_key not in team_history:
            team_history[away_key] = []

        home_history = team_history[home_key]
        away_history = team_history[away_key]

        # Previous 5 matches only
        home_recent = home_history[-WINDOW:]
        away_recent = away_history[-WINDOW:]

        # Function for calculating averages
        def get_average(history, column):
            values = [
                match[column]
                for match in history
                if pd.notna(match[column])
            ]

            if not values:
                return 0

            return sum(values) / len(values)

        # -----------------------------------
        # HOME TEAM
        # -----------------------------------

        home_shots = get_average(home_recent, "shots_for")
        home_shots_on_target = get_average(
            home_recent, "shots_on_target_for"
        )
        home_corners = get_average(
            home_recent, "corners_for"
        )
        home_fouls = get_average(
            home_recent, "fouls_for"
        )
        home_yellow = get_average(
            home_recent, "yellow_for"
        )
        home_red = get_average(
            home_recent, "red_for"
        )

        home_shots_against = get_average(
            home_recent, "shots_against"
        )

        home_shots_on_target_against = get_average(
            home_recent,
            "shots_on_target_against"
        )

        # -----------------------------------
        # AWAY TEAM
        # -----------------------------------

        away_shots = get_average(
            away_recent, "shots_for"
        )

        away_shots_on_target = get_average(
            away_recent,
            "shots_on_target_for"
        )

        away_corners = get_average(
            away_recent,
            "corners_for"
        )

        away_fouls = get_average(
            away_recent,
            "fouls_for"
        )

        away_yellow = get_average(
            away_recent,
            "yellow_for"
        )

        away_red = get_average(
            away_recent,
            "red_for"
        )

        away_shots_against = get_average(
            away_recent,
            "shots_against"
        )

        away_shots_on_target_against = get_average(
            away_recent,
            "shots_on_target_against"
        )

        # -----------------------------------
        # SAVE FEATURES BEFORE CURRENT MATCH
        # -----------------------------------

        features.append({

            "home_avg_shots": home_shots,
            "away_avg_shots": away_shots,

            "home_avg_shots_on_target": home_shots_on_target,
            "away_avg_shots_on_target": away_shots_on_target,

            "home_avg_corners": home_corners,
            "away_avg_corners": away_corners,

            "home_avg_fouls": home_fouls,
            "away_avg_fouls": away_fouls,

            "home_avg_yellow": home_yellow,
            "away_avg_yellow": away_yellow,

            "home_avg_red": home_red,
            "away_avg_red": away_red,

            "home_avg_shots_against": home_shots_against,
            "away_avg_shots_against": away_shots_against,

            "home_avg_shots_on_target_against":
                home_shots_on_target_against,

            "away_avg_shots_on_target_against":
                away_shots_on_target_against,
        })

        # -----------------------------------
        # UPDATE TEAM HISTORIES
        # -----------------------------------

        home_history.append({
            "shots_for": row["home_shots"],
            "shots_against": row["away_shots"],

            "shots_on_target_for":
                row["home_shots_on_target"],

            "shots_on_target_against":
                row["away_shots_on_target"],

            "corners_for": row["home_corners"],
            "fouls_for": row["home_fouls"],
            "yellow_for": row["home_yellow"],
            "red_for": row["home_red"],
        })

        away_history.append({
            "shots_for": row["away_shots"],
            "shots_against": row["home_shots"],

            "shots_on_target_for":
                row["away_shots_on_target"],

            "shots_on_target_against":
                row["home_shots_on_target"],

            "corners_for": row["away_corners"],
            "fouls_for": row["away_fouls"],
            "yellow_for": row["away_yellow"],
            "red_for": row["away_red"],
        })

    feature_df = pd.DataFrame(features)

    df = pd.concat(
        [df.reset_index(drop=True), feature_df],
        axis=1
    )

    return df


def main():

    input_path = Path(
        "data/features/matches_with_form.csv"
    )

    output_path = Path(
        "data/features/matches_with_stats.csv"
    )

    print("Loading form dataset...")

    df = pd.read_csv(input_path)

    df["date"] = pd.to_datetime(df["date"])

    print(f"Matches loaded: {len(df):,}")

    print("Calculating rolling statistics...")

    df = calculate_rolling_stats(df)

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    df.to_csv(
        output_path,
        index=False
    )

    print("\nRolling statistics complete.")
    print(f"Saved to: {output_path}")

    print("\nSample:")

    print(
        df[
            [
                "date",
                "league",
                "home_team",
                "away_team",
                "home_avg_shots",
                "away_avg_shots",
                "home_avg_shots_on_target",
                "away_avg_shots_on_target",
                "home_avg_corners",
                "away_avg_corners"
            ]
        ].head(15).to_string(index=False)
    )


if __name__ == "__main__":
    main()