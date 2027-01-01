"""Build an offline, CC0-only static Footbot archive and prediction lab.

The output is an explicit six-file allowlist. It contains neither a backend
nor a live-provider client and must be reviewed before public deployment.
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from src.ucl.data import load_snapshot
from src.ucl.history import season_view
from src.ucl.public_prediction import public_model
from src.public_domestic import domestic_models, league_history

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "web" / "showcase"
ASSETS = ("index.html", "style.css", "prediction.js", "app.js")
OUTPUT_FILES = frozenset((*ASSETS, "archive.js", "build-manifest.json"))
MATCH_KEYS = ("date", "stage", "group", "home", "away", "home_goals", "away_goals", "final_score", "penalties", "extra_time")
TABLE_KEYS = ("club", "country", "group", "rank", "played", "wins", "draws", "losses", "gf", "ga", "gd", "points")


def selected(obj, keys):
    return {key: obj[key] for key in keys}


def archive_payload():
    rows, manifest, digest, clubs = load_snapshot()
    if manifest.get("source") != "openfootball/champions-league" or manifest.get("license") != "CC0-1.0":
        raise ValueError("The showcase allows only the verified CC0 Champions League archive.")
    seasons = []
    for name in sorted({row["season"] for row in rows}, reverse=True):
        view = season_view(name)
        summary = view["summary"]
        seasons.append({"season": name, "summary": selected(summary, ("matches", "clubs", "champion", "start", "end")),
                        "final": selected(summary["final"], MATCH_KEYS), "stage": view["stage"],
                        "grouped": view["grouped"], "stages": view["stages"], "note": view["note"],
                        "matches": [selected(m, MATCH_KEYS) for m in view["matches"]],
                        "performance": [selected(m, TABLE_KEYS) for m in view["performance"]]})
    winners = Counter(item["summary"]["champion"] for item in seasons)
    model = public_model()
    if model["snapshot_sha256"] != digest or set(model["teams"]) != set(clubs):
        raise ValueError("Prediction inputs must match the verified archive.")
    return {"schema": 3, "source": "openfootball/champions-league", "license": "CC0-1.0",
            "scope": manifest["scope"], "snapshot_sha256": digest, "data_as_of": rows[-1]["date"],
            "match_count": len(rows), "clubs": sorted(clubs), "seasons": seasons, "prediction": model,
            "domestic_predictions": domestic_models(),
            "domestic_history": league_history(),
            "titles": [{"club": name, "titles": count} for name, count in
                       sorted(winners.items(), key=lambda item: (-item[1], item[0]))]}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def archive_script(data):
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return ("window.FOOTBOT_ARCHIVE=" + payload + ";\n").encode("ascii")


def _expected_bundle():
    data = archive_payload()
    # Only an external script is served; escape HTML-significant characters as
    # defense in depth even if an embedder later handles the data incorrectly.
    assets = {name: (TEMPLATE / name).read_bytes() for name in ASSETS}
    assets["archive.js"] = archive_script(data)
    manifest = {"scope": "Static historical UCL archive and six CC0-trained competition models; no backend, live provider access or private data",
                "source": data["source"], "license": data["license"], "snapshot_sha256": data["snapshot_sha256"],
                "model_version": data["prediction"]["version"],
                "domestic_models": {code: {"version": item["model"]["version"], "snapshot_sha256": item["model"]["snapshot_sha256"],
                                            "revision": item["revision"], "matches": item["matches"]}
                                    for code, item in data["domestic_predictions"].items()},
                "files": {name: {"bytes": len(body), "sha256": digest(body)} for name, body in sorted(assets.items())}}
    assets["build-manifest.json"] = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    if set(assets) != OUTPUT_FILES:
        raise ValueError("Unexpected showcase assets.")
    return assets, {"ready": True, "files": len(assets), "bytes": sum(map(len, assets.values())),
                    "matches": data["match_count"], "clubs": len(data["clubs"]), "seasons": len(data["seasons"]),
                    "data_as_of": data["data_as_of"], "model_version": manifest["model_version"],
                    "model_report": data["prediction"]["report"], "scope": manifest["scope"],
                    "domestic_models": {code: {"label": item["label"], "matches": item["matches"],
                                                "data_as_of": item["model"]["data_as_of"],
                                                "report": item["model"]["report"]}
                                        for code, item in data["domestic_predictions"].items()}}


def build(output):
    """Create a deterministic bundle only in a new or empty output directory."""
    target = Path(output)
    if (target.is_symlink() or target.is_junction()
            or (target.exists() and (not target.is_dir() or any(target.iterdir())))):
        raise ValueError("Output must be a new or empty directory; do not publish a mixed or stale directory.")
    assets, report = _expected_bundle()
    target.mkdir(parents=True, exist_ok=True)
    for name, body in assets.items():
        with (target / name).open("xb") as stream:
            stream.write(body)
    return report


def verify(output):
    """Require exactly the freshly reproducible files before packaging/upload."""
    target = Path(output)
    if not target.is_dir() or target.is_symlink() or target.is_junction():
        raise ValueError("Showcase output must be a real directory.")
    if {path.name for path in target.iterdir()} != OUTPUT_FILES:
        raise ValueError("Unexpected or missing showcase output files.")
    expected, report = _expected_bundle()
    for name, body in expected.items():
        path = target / name
        if (path.is_symlink() or path.is_junction() or not path.is_file()
                or path.stat().st_nlink != 1 or path.stat().st_size != len(body)
                or path.read_bytes() != body):
            raise ValueError(f"Showcase output did not match verified source: {name}")
    return {**report, "verified": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "public-showcase")
    parser.add_argument("--verify-only", action="store_true", help="Compare an existing six-file bundle to the exact verified-source build.")
    args = parser.parse_args()
    try:
        result = verify(args.output) if args.verify_only else build(args.output)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Showcase build failed: {exc}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
