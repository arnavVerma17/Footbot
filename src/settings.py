from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
MASTER = ROOT / "data/processed/master_matches.csv"
FEATURES = ROOT / "data/features/advanced_features.csv"
SPLITS = ROOT / "data/features/splits_advanced"
ARTIFACTS = ROOT / "models/phase1"
BACKTEST_ARTIFACTS = ROOT / "models/phase2"
PHASE3_ARTIFACTS = ROOT / "models/phase3"
PHASE3_FEATURES = ROOT / "data/features/phase3_features.csv"
PHASE3_MASTER = ROOT / "data/processed/phase3_matches.csv"
PHASE4_ARTIFACTS = ROOT / "models/phase4"
PHASE5_ARTIFACTS = ROOT / "models/phase5"
PHASE6_ARTIFACTS = ROOT / "models/phase6"
FIXTURE_DB = ROOT / "data/fixtures/footbot.sqlite3"
UCL_RAW = ROOT / "data/ucl/raw"
UCL_ARTIFACTS = ROOT / "models/ucl"
