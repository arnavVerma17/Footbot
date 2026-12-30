import pandas as pd
from pathlib import Path

K_FACTOR = 20
INITIAL_ELO = 1500
HOME_ADVANTAGE = 60


def expected_score(rating_a, rating_b):
    return 1 / (1 + 10 ** ((rating_b - rating_a) / 400))


def result_score(result):
    if result == "H":
        return 1.0
    elif result == "D":
        return 0.5
    elif result == "A":
        return 0.0
    return None


def calculate_elo(df):

    df = df.copy()

    # Important: chronological order
    df = df.sort_values(
        ["date", "league", "home_team", "away_team"]
    ).reset_index(drop=True)

    # Separate Elo ratings for each league
    ratings = {}

    home_elo_list = []
    away_elo_list = []
    elo_difference_list = []

    for _, row in df.iterrows():

        league = row["league"]
        home_team = row["home_team"]
        away_team = row["away_team"]

        # Create league if it doesn't exist
        if league not in ratings:
            ratings[league] = {}

        # Initialize teams
        if home_team not in ratings[league]:
            ratings[league][home_team] = INITIAL_ELO

        if away_team not in ratings[league]:
            ratings[league][away_team] = INITIAL_ELO

        home_elo = ratings[league][home_team]
        away_elo = ratings[league][away_team]

        # Store PRE-MATCH ratings
        home_elo_list.append(home_elo)
        away_elo_list.append(away_elo)

        # Include home advantage
        adjusted_home_elo = home_elo + HOME_ADVANTAGE

        expected_home = expected_score(
            adjusted_home_elo,
            away_elo
        )

        actual_result = result_score(row["result"])

        # Elo update
        change = K_FACTOR * (
            actual_result - expected_home
        )

        ratings[league][home_team] += change
        ratings[league][away_team] -= change

        elo_difference_list.append(
            home_elo - away_elo
        )

    df["home_elo"] = home_elo_list
    df["away_elo"] = away_elo_list
    df["elo_difference"] = elo_difference_list

    return df


def main():

    input_path = Path(
        "data/processed/master_matches.csv"
    )

    output_path = Path(
        "data/features/matches_with_elo.csv"
    )

    print("Loading master dataset...")

    df = pd.read_csv(input_path)

    df["date"] = pd.to_datetime(df["date"])

    print(f"Matches loaded: {len(df):,}")

    print("Calculating Elo ratings...")

    df = calculate_elo(df)

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    df.to_csv(
        output_path,
        index=False
    )

    print("\nElo calculation complete.")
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
                "home_elo",
                "away_elo",
                "elo_difference"
            ]
        ].head(10).to_string(index=False)
    )


if __name__ == "__main__":
    main()