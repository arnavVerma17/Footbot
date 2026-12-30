"""Manual synchronization command for an external scheduler."""
import argparse
import json
from src.live.service import sync, CODES


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["sync"])
    parser.add_argument("--competition",required=True,choices=list(CODES))
    args=parser.parse_args()
    try:
        print(json.dumps(sync(args.competition),indent=2))
    except (ValueError,OSError,RuntimeError) as exc:
        parser.exit(1,f"Live sync failed: {exc}\n")


if __name__=="__main__":
    main()
