"""Manual tracked synchronization and inspection of the backend pipeline."""
import argparse
import json
from src.live.service import CODES
from src.live.pipeline import Pipeline
from src.live.readiness import audit
from src.local_config import load_provider_token


def main():
    load_provider_token()
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["sync","status","doctor"])
    parser.add_argument("--competition",choices=list(CODES))
    args=parser.parse_args()
    try:
        pipeline=Pipeline()
        if args.action=="sync":
            if not args.competition:
                parser.error("sync requires --competition")
            result=pipeline.run(args.competition,"cli")
        elif args.action=="doctor":
            result=audit(pipeline,args.competition)
        else:
            result=pipeline.status()
        print(json.dumps(result,indent=2,ensure_ascii=True,allow_nan=False))
    except (ValueError,OSError,RuntimeError) as exc:
        parser.exit(1,f"Live sync failed: {exc}\n")


if __name__=="__main__":
    main()
