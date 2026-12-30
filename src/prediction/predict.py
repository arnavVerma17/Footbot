import argparse
import json
import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.prediction.match_predictor import MatchPredictor


def main():
    parser = argparse.ArgumentParser(description="Football Match Predictor CLI")
    parser.add_argument("--home", type=str, required=True, help="Home team name (e.g. Arsenal)")
    parser.add_argument("--away", type=str, required=True, help="Away team name (e.g. Chelsea)")
    parser.add_argument("--league", type=str, default="Premier_League", help="League name")
    parser.add_argument("--model", type=str, default="xgboost", choices=["xgboost", "random_forest", "logistic_regression", "calibrated_ensemble", "strength_ensemble", "phase4_global", "league_ensemble"], help="Model type to use")
    parser.add_argument("--json", action="store_true", help="Output result as JSON")

    args = parser.parse_args()

    predictor = MatchPredictor(model_type=args.model)
    result = predictor.predict_match(args.home, args.away, args.league)

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print("\n" + "=" * 65)
        print(f" MATCH PREDICTION: {args.home.upper()} vs {args.away.upper()}")
        print("=" * 65)
        print(f" League            : {args.league}")
        print(f" Model Used        : {args.model.upper()}")
        print(f" Predicted Outcome : {result['predicted_outcome']} ({result['confidence']}% confidence)")
        print(f" Most Likely Score : {result['poisson_most_likely_score']}")
        print(f" Expected Goals    : {args.home} {result['expected_goals']['home_xg']} - {result['expected_goals']['away_xg']} {args.away}")
        print("-" * 65)
        print(" PROBABILITIES:")
        print(f"   Home Win ({args.home}) : {result['probabilities']['home_win'] * 100:.1f}%")
        print(f"   Draw              : {result['probabilities']['draw'] * 100:.1f}%")
        print(f"   Away Win ({args.away}) : {result['probabilities']['away_win'] * 100:.1f}%")
        print("-" * 65)
        print(" FAIR VALUE BETTING ODDS:")
        print(f"   Home Win : {result['fair_odds']['home_win']}")
        print(f"   Draw     : {result['fair_odds']['draw']}")
        print(f"   Away Win : {result['fair_odds']['away_win']}")
        print("=" * 65 + "\n")


if __name__ == "__main__":
    main()
