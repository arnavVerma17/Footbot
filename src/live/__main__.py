"""Manual tracked synchronization and inspection of the backend pipeline."""
import argparse
import json
from src.live.service import CODES, review_cached_identities
from src.live.pipeline import Pipeline
from src.live.readiness import audit
from src.local_config import load_provider_token


def main():
    load_provider_token()
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["sync","status","doctor","review-identities"])
    parser.add_argument("--competition",choices=list(CODES))
    parser.add_argument("--apply",action="store_true",help="Append reviewed canonical-name corrections; otherwise preview")
    args=parser.parse_args()
    if args.apply and args.action!="review-identities":
        parser.error("--apply is only valid with review-identities")
    try:
        pipeline=Pipeline()
        if args.action=="sync":
            if not args.competition:
                parser.error("sync requires --competition")
            result=pipeline.run(args.competition,"cli")
        elif args.action=="doctor":
            result=audit(pipeline,args.competition)
        elif args.action=="review-identities":
            if not args.competition:
                parser.error("review-identities requires --competition")
            result=review_cached_identities(args.competition,pipeline.store,apply=args.apply)
        else:
            result=pipeline.status()
        print(json.dumps(result,indent=2,ensure_ascii=True,allow_nan=False))
    except (ValueError,OSError,RuntimeError) as exc:
        parser.exit(1,f"Live sync failed: {exc}\n")


if __name__=="__main__":
    main()
