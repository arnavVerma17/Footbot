"""Import fixtures from the terminal or run a sync from an external scheduler."""
import argparse
import json
from pathlib import Path

from src.fixtures.service import import_csv, sync_provider, predict_fixture
from src.fixtures.store import FixtureStore


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sync", help="Request fixtures and results from football-data.org")
    imp = commands.add_parser("import", help="Import a fixture CSV")
    imp.add_argument("path", type=Path)
    pred = commands.add_parser("predict", help="Record a single eligible pre-kickoff forecast")
    pred.add_argument("source", choices=["manual_csv","football-data.org"])
    pred.add_argument("fixture_id")
    commands.add_parser("ledger", help="Print the audit ledger as JSON")
    args = parser.parse_args()
    try:
        if args.command == "sync":
            result = sync_provider()
        elif args.command == "import":
            result = import_csv(args.path.read_text(encoding="utf-8-sig"))
        elif args.command == "predict":
            result = predict_fixture(args.source,args.fixture_id)
        else:
            result = FixtureStore().audit_export()
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(1,f"Fixture action failed: {exc}\n")
    print(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False))


if __name__ == "__main__":
    main()
