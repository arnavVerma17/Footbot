"""Offline release preflight; validates the real prepared historical resources."""
import json
import math
import os
from pathlib import Path
import subprocess


MODELS = ("xgboost", "random_forest", "logistic_regression", "calibrated_ensemble",
          "strength_ensemble", "phase4_global", "league_ensemble")


def check_artifacts():
    # Import only on invocation, once FastAPI's routes are initialized.
    import app as server
    from src.prediction.match_predictor import MatchPredictor
    from src.ucl import model, tournament, league_stage
    from src.prediction import tactical

    checks = []

    def check(name, probe):
        try:
            probe()
        except Exception:
            checks.append({"name": name, "ready": False})
        else:
            checks.append({"name": name, "ready": True})

    def probability_check(result):
        p = tuple(result["probabilities"].values())
        if len(p) != 3 or not all(math.isfinite(v) and 0 <= v <= 1 for v in p) or not math.isclose(sum(p), 1, abs_tol=1e-6):
            raise ValueError("Invalid probability vector")

    def domestic(kind):
        probability_check(MatchPredictor(kind).predict_match("Arsenal", "Chelsea", "Premier_League"))

    def ucl():
        _, _, codes, _, _, _ = model.resources()
        home, away = sorted(codes)[:2]
        probability_check(model.forecast(home, away))

    for kind in MODELS:
        check(kind, lambda kind=kind: domestic(kind))
    check("phase5 evaluation fingerprints", server.get_phase5)
    check("phase6 monitoring fingerprints", server.get_phase6)
    check("Champions League model", ucl)
    check("tournament options", tournament.options)
    check("league-stage options", league_stage.options)
    check("tactical options", tactical.options)
    return {"ready": all(c["ready"] for c in checks), "checks": checks,
            "scope": "Historical demo artifacts and inference; no live provider verification."}


def _blocked_path(name):
    p = name.replace("\\", "/").lower()
    parts = p.split("/")
    private_prefixes = ("data/raw/", "data/raw_phase3/", "data/processed/", "data/features/",
                        "data/live/", "data/fixtures/", "models/", "archive/", "logs/")
    return (p.startswith(private_prefixes) or any(x in (".venv", "venv", "__pycache__", ".pytest_cache") for x in parts)
            or (parts[-1].startswith(".env") and p != ".env.example")
            or parts[-1].endswith((".joblib", ".pkl", ".sqlite", ".sqlite3", ".sqlite3-wal", ".sqlite3-shm", ".db", ".log", ".pem", ".key")))


def git_safety(root=None):
    """Check ignored private paths and the locally configured token without echoing it.

    Includes current index/worktree release candidates and reachable commit trees.
    This is a targeted check, not a general-purpose secret scanner.
    """
    root = Path(root) if root else Path(__file__).resolve().parents[1]
    checks = []
    try:
        def git(*args, data=None, ok=(0,)):
            result = subprocess.run(["git", *args], cwd=root, input=data, capture_output=True, check=False)
            if result.returncode not in ok:
                raise RuntimeError("Git inspection failed")
            return result

        names = set(git("ls-files", "-z", "--cached", "--others", "--exclude-standard").stdout.decode("utf-8").split("\0"))-{ "" }
        history = git("rev-list", "--objects", "--all").stdout.decode("utf-8").splitlines()
        history_paths = [line.split(" ",1)[1] for line in history if " " in line]
        checks.append({"name":"private paths excluded from release candidates and reachable history",
                       "ready":not any(_blocked_path(n) for n in (*names,*history_paths))})
        checks.append({"name":"local credential file ignored and untracked", "ready":
                       git("check-ignore", "-q", ".env.local", ok=(0,1)).returncode==0 and ".env.local" not in names})
        tokens = {os.environ.get("FOOTBALL_DATA_TOKEN", "").strip()}
        path = root / ".env.local"
        if path.exists():
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                name,sep,value = line.strip().partition("=")
                if sep and name == "FOOTBALL_DATA_TOKEN":
                    tokens.add(value.strip())
        tokens.discard("")
        found = False
        for token in tokens:
            raw = token.encode("utf-8")
            for name in names:
                candidate = root / name
                if candidate.is_symlink():
                    found = True  # do not read an out-of-tree link
                elif candidate.is_file() and raw in candidate.read_bytes():
                    found = True
            pattern = raw + b"\n"
            if git("grep", "-q", "-F", "-f", "-", "--cached", data=pattern, ok=(0,1)).returncode==0:
                found = True
            for rev in git("rev-list", "--all").stdout.decode("ascii").splitlines():
                if git("grep", "-q", "-F", "-f", "-", rev, data=pattern, ok=(0,1)).returncode==0:
                    found = True
        checks.append({"name":"configured provider token absent from release candidates, index and reachable history",
                       "ready":not found, "token_available_for_check":bool(tokens)})
    except (OSError, RuntimeError, ValueError, UnicodeError):
        checks.append({"name":"Git inspection completed", "ready":False})
    return {"ready":all(c["ready"] for c in checks), "checks":checks,
            "scope":"Local paths and configured provider token only; still review the staged diff before publication."}


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git-safety",action="store_true",help="Also audit release candidates and reachable history for local secrets/private paths")
    args=parser.parse_args()
    report=check_artifacts()
    if args.git_safety:
        report["git_safety"]=git_safety()
        report["ready"]=report["ready"] and report["git_safety"]["ready"]
    print(json.dumps(report, indent=2, allow_nan=False))
    raise SystemExit(0 if report["ready"] else 1)
