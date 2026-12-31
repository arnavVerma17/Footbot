"""Offline release preflight; validates the real prepared historical resources."""
import json
import math
import os
import re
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
            or any(x in (".ssh", ".aws") for x in parts)
            or (parts[-1].startswith(".env") and p != ".env.example")
            or parts[-1] in ("credentials.json", "secrets.json", ".npmrc", "id_rsa", "id_ed25519")
            or ".tfstate" in parts[-1]
            or parts[-1].endswith((".joblib", ".pkl", ".sqlite", ".sqlite3", ".sqlite3-wal", ".sqlite3-shm", ".db", ".log", ".pem", ".key", ".p12", ".pfx")))


# High-confidence signatures; this is intentionally not a claim of exhaustive
# secret detection. Keep the matcher(s), not credential values, in source.
SECRET_SIGNATURES = (
    rb"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    rb"gh[pousr]_[A-Za-z0-9]{36,255}",
    rb"github_pat_[A-Za-z0-9_]{50,255}",
    rb"(AKIA|ASIA)[A-Z0-9]{16}",
    rb"AIza[A-Za-z0-9_-]{35}",
    rb"xox[baprs]-[A-Za-z0-9-]{20,255}",
    rb"FOOTBALL_DATA_TOKEN[[:blank:]]*=[[:blank:]]*[\"']?[A-Fa-f0-9]{32}",
)
SECRET_FILE_LIMIT = 16 * 1024 * 1024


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
        history_paths = set(git("log", "--all", "--format=", "--name-only", "-z").stdout.decode("utf-8").split("\0"))-{ "" }
        revisions = git("rev-list", "--all").stdout.decode("ascii").splitlines()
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
        candidates = [root / name for name in names]
        safe_files = all(not p.is_symlink() and (not p.is_file() or p.stat().st_size <= SECRET_FILE_LIMIT) for p in candidates)
        checks.append({"name":"release candidates contain no symlinks or oversized unreviewed files", "ready":safe_files})
        found = not safe_files
        # Git grep consumes patterns on stdin and suppresses all matches, so
        # neither matched values nor credentials are printed or put on argv.
        for token in tokens:
            raw = token.encode("utf-8")
            for name in names:
                candidate = root / name
                if candidate.is_symlink():
                    found = True  # do not read an out-of-tree link
                elif candidate.is_file() and candidate.stat().st_size <= SECRET_FILE_LIMIT and raw in candidate.read_bytes():
                    found = True
            pattern = raw + b"\n"
            if git("grep", "-q", "-F", "-f", "-", "--cached", data=pattern, ok=(0,1)).returncode==0:
                found = True
            for rev in revisions:
                if git("grep", "-q", "-F", "-f", "-", rev, data=pattern, ok=(0,1)).returncode==0:
                    found = True
        checks.append({"name":"configured provider token absent from release candidates, index and reachable history",
                       "ready":not found, "token_available_for_check":bool(tokens)})
        expression = re.compile(b"|".join(SECRET_SIGNATURES).replace(b"[[:blank:]]", b"[ \\t]"))
        signatures_found = not safe_files or any(expression.search(p.read_bytes()) for p in candidates if p.is_file() and not p.is_symlink())
        patterns = b"\n".join(SECRET_SIGNATURES)+b"\n"
        if git("grep", "-q", "-I", "-E", "-f", "-", "--cached", data=patterns, ok=(0,1)).returncode==0:
            signatures_found = True
        for rev in revisions:
            if git("grep", "-q", "-I", "-E", "-f", "-", rev, data=patterns, ok=(0,1)).returncode==0:
                signatures_found = True
        checks.append({"name":"known credential signatures absent from candidates, index and reachable history", "ready":not signatures_found})
    except (OSError, RuntimeError, ValueError, UnicodeError):
        checks.append({"name":"Git inspection completed", "ready":False})
    return {"ready":all(c["ready"] for c in checks), "checks":checks,
            "scope":"Targeted paths, configured token and common credential signatures; not a comprehensive secret scanner. Review staged diff and rotate exposed credentials."}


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
