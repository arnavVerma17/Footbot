import argparse
import sys
import time
from pathlib import Path

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def run_download():
    print("\n" + "=" * 70)
    print("STEP 1: DOWNLOADING DATA")
    print("=" * 70)
    from src.data.download_data import main as download_main
    download_main()


def run_clean():
    print("\n" + "=" * 70)
    print("STEP 2: CLEANING DATA")
    print("=" * 70)
    from src.data.clean_data import main as clean_main
    clean_main()


def run_features():
    print("\n" + "=" * 70)
    print("STEP 3: FEATURE ENGINEERING")
    print("=" * 70)
    from src.features.feature_builder import build_full_feature_pipeline
    build_full_feature_pipeline()


def run_split():
    print("\n" + "=" * 70)
    print("STEP 4: SPLITTING DATA")
    print("=" * 70)
    from src.training.split_data import main as split_main
    split_main()


def run_train():
    print("\n" + "=" * 70)
    print("STEP 5: TRAINING & PERSISTING MODELS")
    print("=" * 70)
    from src.models.train_advanced_models import main as train_main
    train_main()


def run_predict_sample():
    print("\n" + "=" * 70)
    print("STEP 6: SAMPLE PREDICTION TEST")
    print("=" * 70)
    from src.prediction.match_predictor import MatchPredictor
    predictor = MatchPredictor(model_type="xgboost")
    res = predictor.predict_match("Arsenal", "Chelsea", "Premier_League")
    print(f"\nSample Prediction for Arsenal vs Chelsea:")
    print(f"Outcome    : {res['predicted_outcome']} ({res['confidence']}% confidence)")
    print(f"Home Win % : {res['probabilities']['home_win'] * 100:.1f}%")
    print(f"Draw %     : {res['probabilities']['draw'] * 100:.1f}%")
    print(f"Away Win % : {res['probabilities']['away_win'] * 100:.1f}%")
    print(f"Scoreline  : {res['poisson_most_likely_score']}")


def run_backtest():
    print("\n" + "=" * 70)
    print("PHASE 2: WALK-FORWARD BACKTEST & CALIBRATION")
    print("=" * 70)
    from src.evaluation.backtest import main as backtest_main
    backtest_main()


def run_phase3():
    print("\n" + "=" * 70)
    print("PHASE 3: TEAM STRENGTH FEATURES & DRAW-AWARE ENSEMBLE")
    print("=" * 70)
    from src.evaluation.phase3 import main as phase3_main
    phase3_main()


def run_phase4():
    print("\n" + "=" * 70)
    print("PHASE 4: LEAGUE CALIBRATION & REPRODUCIBLE BENCHMARK")
    print("=" * 70)
    from src.evaluation.phase4 import main as phase4_main
    phase4_main()


def run_phase5():
    print("\n" + "=" * 70)
    print("PHASE 5: FROZEN-MODEL VALIDATION & DRAW DECISION POLICY")
    print("=" * 70)
    from src.evaluation.phase5 import main as phase5_main
    phase5_main()


def run_phase6():
    print("\n" + "=" * 70)
    print("PHASE 6: FROZEN PERFORMANCE AND DRIFT MONITORING")
    print("=" * 70)
    from src.evaluation.phase6 import main as phase6_main
    phase6_main()


def run_refresh_monitoring():
    """Refresh and evaluate using frozen artifacts before any model retraining."""
    from src.data.refresh_phase3 import refresh
    from requests import RequestException
    try:
        refresh(["2526","2627"])
    except (OSError, RequestException, ValueError) as exc:
        raise SystemExit(f"Fresh-season refresh failed; no scoring or retraining performed: {exc}") from exc
    run_phase5()
    run_phase6()


def main():
    parser = argparse.ArgumentParser(description="Football Match Prediction End-to-End Pipeline Orchestrator")
    parser.add_argument("--download", action="store_true", help="Download raw CSV datasets")
    parser.add_argument("--clean", action="store_true", help="Clean raw datasets into master CSV")
    parser.add_argument("--features", action="store_true", help="Generate all Elo, Form, Stats, H2H, Poisson xG features")
    parser.add_argument("--split", action="store_true", help="Perform time-based train/val/test split")
    parser.add_argument("--train", action="store_true", help="Train and save models")
    parser.add_argument("--backtest", action="store_true", help="Train and evaluate the calibrated ensemble using expanding windows")
    parser.add_argument("--phase3", action="store_true", help="Build team-strength features and compare Phase 3 with Phase 2")
    parser.add_argument("--phase4", action="store_true", help="Train a hybrid model and league calibrators; export reproducible benchmark")
    parser.add_argument("--phase5", action="store_true", help="Evaluate frozen models on imported seasons and benchmark optional draw decisions")
    parser.add_argument("--phase6", action="store_true", help="Build frozen performance, calibration and drift monitoring report")
    parser.add_argument("--refresh-monitoring", action="store_true", help="Import newer seasons and run frozen Phase 5/6 scoring; never retrain")
    parser.add_argument("--predict", action="store_true", help="Run sample prediction test")
    parser.add_argument("--all", action="store_true", help="Run the local end-to-end pipeline (use --download to refresh raw inputs)")

    args = parser.parse_args()

    if args.refresh_monitoring:
        if any(value for key,value in vars(args).items() if key!="refresh_monitoring"):
            parser.error("--refresh-monitoring must run alone to preserve the frozen evaluation protocol")
        run_refresh_monitoring()
        return

    # If no flags passed, default to --all
    if not any(vars(args).values()):
        args.all = True

    start_time = time.time()

    if args.download:
        run_download()

    if args.all or args.clean:
        run_clean()

    if args.all or args.features:
        run_features()

    if args.all or args.split:
        run_split()

    if args.all or args.train:
        run_train()

    if args.all or args.backtest:
        run_backtest()

    if args.all or args.phase3:
        run_phase3()

    if args.all or args.phase4:
        run_phase4()

    if args.all or args.phase5:
        run_phase5()

    if args.all or args.phase6:
        run_phase6()

    if args.all or args.predict:
        run_predict_sample()

    elapsed = time.time() - start_time
    print("\n" + "=" * 70)
    print(f" PIPELINE COMPLETED SUCCESSFULLY IN {elapsed:.2f} SECONDS")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()
