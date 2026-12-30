import pandas as pd
import numpy as np
from math import factorial, exp
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def poisson_pmf(k, mu):
    """Poisson probability mass function."""
    if mu <= 0:
        return 1.0 if k == 0 else 0.0
    return (mu ** k) * exp(-mu) / factorial(k)


def calculate_poisson_probabilities(expected_home_goals, expected_away_goals, max_goals=8, include_details=False):
    """
    Calculate outcome probabilities (Home, Draw, Away) and most likely scorelines
    given expected goals (xG) for home and away teams.
    """
    prob_matrix = np.zeros((max_goals + 1, max_goals + 1))

    for h in range(max_goals + 1):
        p_h = poisson_pmf(h, expected_home_goals)
        for a in range(max_goals + 1):
            p_a = poisson_pmf(a, expected_away_goals)
            prob_matrix[h, a] = p_h * p_a

    # Dixon-Coles adjustment for low scores (0-0, 1-0, 0-1, 1-1)
    rho = -0.05
    if expected_home_goals > 0 and expected_away_goals > 0:
        tau_00 = 1.0 - (expected_home_goals * expected_away_goals * rho)
        tau_10 = 1.0 + (expected_away_goals * rho)
        tau_01 = 1.0 + (expected_home_goals * rho)
        tau_11 = 1.0 - rho

        prob_matrix[0, 0] *= max(0.0, tau_00)
        prob_matrix[1, 0] *= max(0.0, tau_10)
        prob_matrix[0, 1] *= max(0.0, tau_01)
        prob_matrix[1, 1] *= max(0.0, tau_11)

    total_p = prob_matrix.sum()
    if total_p > 0:
        prob_matrix /= total_p

    p_home = float(np.tril(prob_matrix, -1).sum())
    p_draw = float(np.trace(prob_matrix))
    p_away = float(np.triu(prob_matrix, 1).sum())

    # Find most probable scoreline
    h_idx, a_idx = np.unravel_index(np.argmax(prob_matrix), prob_matrix.shape)

    result = {
        "poisson_home_prob": p_home,
        "poisson_draw_prob": p_draw,
        "poisson_away_prob": p_away,
        "predicted_home_xg": float(expected_home_goals),
        "predicted_away_xg": float(expected_away_goals),
        "most_likely_score": f"{h_idx}-{a_idx}"
    }
    if include_details:
        flat = prob_matrix.ravel()
        top = np.argsort(-flat, kind="stable")[:5]
        result["scorelines"] = [{"score":f"{idx//(max_goals+1)}-{idx%(max_goals+1)}", "probability":float(flat[idx])} for idx in top]
        result["remaining_probability"] = float(max(0, 1-flat[top].sum()))
        result["both_teams_score"] = float(prob_matrix[1:,1:].sum())
        result["three_plus_goals"] = float(prob_matrix[np.indices(prob_matrix.shape).sum(axis=0)>=3].sum())
    return result


def add_poisson_features(df, window=10):
    """
    Calculate rolling attack and defense strength for each team and compute
    poisson-based expected goals (xG) and outcome probabilities.
    """
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(["date", "league", "home_team", "away_team"]).reset_index(drop=True)

    team_histories = {}
    
    exp_home_goals = []
    exp_away_goals = []
    poisson_home_p = []
    poisson_draw_p = []
    poisson_away_p = []

    for _, row in df.iterrows():
        league = row["league"]
        home = row["home_team"]
        away = row["away_team"]

        h_hist = team_histories.get((league, home), [])[-window:]
        a_hist = team_histories.get((league, away), [])[-window:]

        if h_hist and a_hist:
            avg_h_gf = np.mean([m["gf"] for m in h_hist])
            avg_h_ga = np.mean([m["ga"] for m in h_hist])
            avg_a_gf = np.mean([m["gf"] for m in a_hist])
            avg_a_ga = np.mean([m["ga"] for m in a_hist])

            # Expected goals estimation
            xg_home = max(0.2, (avg_h_gf + avg_a_ga) / 2.0 * 1.1)  # 1.1 home advantage factor
            xg_away = max(0.2, (avg_a_gf + avg_h_ga) / 2.0 * 0.9)
        else:
            xg_home = 1.4
            xg_away = 1.1

        res = calculate_poisson_probabilities(xg_home, xg_away)

        exp_home_goals.append(xg_home)
        exp_away_goals.append(xg_away)
        poisson_home_p.append(res["poisson_home_prob"])
        poisson_draw_p.append(res["poisson_draw_prob"])
        poisson_away_p.append(res["poisson_away_prob"])

        # Update history
        team_histories.setdefault((league, home), []).append({
            "gf": row["home_goals"],
            "ga": row["away_goals"]
        })
        team_histories.setdefault((league, away), []).append({
            "gf": row["away_goals"],
            "ga": row["home_goals"]
        })

    df["expected_home_xg"] = exp_home_goals
    df["expected_away_xg"] = exp_away_goals
    df["poisson_home_prob"] = poisson_home_p
    df["poisson_draw_prob"] = poisson_draw_p
    df["poisson_away_prob"] = poisson_away_p

    return df


def main():
    input_path = PROJECT_ROOT / "data" / "features" / "advanced_features.csv"
    if not input_path.exists():
        input_path = PROJECT_ROOT / "data" / "features" / "final_features.csv"

    print(f"Loading data for Poisson features from: {input_path}")
    df = pd.read_csv(input_path)

    df = add_poisson_features(df)

    output_path = PROJECT_ROOT / "data" / "features" / "advanced_features.csv"
    df.to_csv(output_path, index=False)
    print(f"Saved Poisson xG features to: {output_path}")


if __name__ == "__main__":
    main()
