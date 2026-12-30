import pandas as pd
from pathlib import Path


WINDOW = 5


def calculate_form(df):
    df = df.copy()

    # Sort chronologically
    df = df.sort_values(
        ["date", "league", "home_team", "away_team"]
    ).reset_index(drop=True)

    # Store previous match information for every team
    team_history = {}

    features = []

    for _, row in df.iterrows():

        league = row["league"]
        home = row["home_team"]
        away = row["away_team"]

        home_key = (league, home)
        away_key = (league, away)

        # Initialize teams
        if home_key not in team_history:
            team_history[home_key] = []

        if away_key not in team_history:
            team_history[away_key] = []

        home_history = team_history[home_key]
        away_history = team_history[away_key]

        # -----------------------------------
        # HOME TEAM PREVIOUS 5 MATCHES
        # -----------------------------------

        home_recent = home_history[-WINDOW:]

        if home_recent:
            home_points = sum(x["points"] for x in home_recent)
            home_wins = sum(x["result"] == "W" for x in home_recent)
            home_draws = sum(x["result"] == "D" for x in home_recent)
            home_losses = sum(x["result"] == "L" for x in home_recent)

            home_goals_for = sum(
                x["goals_for"] for x in home_recent
            )

            home_goals_against = sum(
                x["goals_against"] for x in home_recent
            )
        else:
            home_points = 0
            home_wins = 0
            home_draws = 0
            home_losses = 0
            home_goals_for = 0
            home_goals_against = 0

        # -----------------------------------
        # AWAY TEAM PREVIOUS 5 MATCHES
        # -----------------------------------

        away_recent = away_history[-WINDOW:]

        if away_recent:
            away_points = sum(x["points"] for x in away_recent)
            away_wins = sum(x["result"] == "W" for x in away_recent)
            away_draws = sum(x["result"] == "D" for x in away_recent)
            away_losses = sum(x["result"] == "L" for x in away_recent)

            away_goals_for = sum(
                x["goals_for"] for x in away_recent
            )

            away_goals_against = sum(
                x["goals_against"] for x in away_recent
            )
        else:
            away_points = 0
            away_wins = 0
            away_draws = 0
            away_losses = 0
            away_goals_for = 0
            away_goals_against = 0

        # -----------------------------------
        # SAVE FEATURES BEFORE CURRENT MATCH
        # -----------------------------------

        features.append({
            "home_form_points": home_points,
            "home_form_wins": home_wins,
            "home_form_draws": home_draws,
            "home_form_losses": home_losses,
            "home_form_goals_for": home_goals_for,
            "home_form_goals_against": home_goals_against,

            "away_form_points": away_points,
            "away_form_wins": away_wins,
            "away_form_draws": away_draws,
            "away_form_losses": away_losses,
            "away_form_goals_for": away_goals_for,
            "away_form_goals_against": away_goals_against,
        })

        # -----------------------------------
        # UPDATE HISTORY AFTER MATCH
        # -----------------------------------

        if row["result"] == "H":
            home_result = "W"
            away_result = "L"

            home_points_match = 3
            away_points_match = 0

        elif row["result"] == "D":
            home_result = "D"
            away_result = "D"

            home_points_match = 1
            away_points_match = 1

        else:
            home_result = "L"
            away_result = "W"

            home_points_match = 0
            away_points_match = 3

        home_history.append({
            "result": home_result,
            "points": home_points_match,
            "goals_for": row["home_goals"],
            "goals_against": row["away_goals"]
        })

        away_history.append({
            "result": away_result,
            "points": away_points_match,
            "goals_for": row["away_goals"],
            "goals_against": row["home_goals"]
        })

    # Add features
    feature_df = pd.DataFrame(features)

    df = pd.concat(
        [df.reset_index(drop=True), feature_df],
        axis=1
    )

    return df


def main():

    input_path = Path(
        "data/features/matches_with_elo.csv"
    )

    output_path = Path(
        "data/features/matches_with_form.csv"
    )

    print("Loading Elo dataset...")

    df = pd.read_csv(input_path)

    df["date"] = pd.to_datetime(df["date"])

    print(f"Matches loaded: {len(df):,}")

    print("Calculating recent form...")

    df = calculate_form(df)

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    df.to_csv(
        output_path,
        index=False
    )

    print("\nForm calculation complete.")
    print(f"Saved to: {output_path}")

    print("\nSample:")

    print(
        df[
            [
                "date",
                "league",
                "home_team",
                "away_team",
                "result",
                "home_form_points",
                "away_form_points",
                "home_form_goals_for",
                "away_form_goals_for"
            ]
        ].head(15).to_string(index=False)
    )


if __name__ == "__main__":
    main()