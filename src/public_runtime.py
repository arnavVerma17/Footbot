"""Package only the public historical service, not the private application.

No external network, dependencies, Git changes, credentials or prepared models.
The destination must be new/empty; verify compares it to current source bytes.
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = frozenset({
    "requirements-public.txt", "src/__init__.py", "src/public_api.py", "src/public_guard.py", "src/public_views.py",
    "src/public_insights.py", "src/public_domestic.py", "src/public_showcase.py", "src/public_fixtures.py", "src/public_model_lab.py", "src/public_scenarios.py", "src/ucl/__init__.py",
    "src/ucl/data.py", "src/ucl/history.py", "src/ucl/public_prediction.py",
    "data/ucl/raw/manifest.json", *{f"data/ucl/raw/{y}-{(y+1)%100:02d}.txt" for y in range(2015,2026)},
    *{f"data/public_domestic/{code}.json" for code in ("en","es","de","it","fr")},
    *{f"web/showcase/{name}" for name in ("index.html","style.css","prediction.js","app.js","server-prediction.js","model-lab.html","workstation.css","scenario-labs.html","scenario-labs.js")},
})
MANIFEST = "runtime-manifest.json"
MAX_FILE = 2 * 1024 * 1024


def linked(path):
    return path.is_symlink() or path.is_junction()


def source_files(root=ROOT):
    root = Path(root).resolve()
    content = {}
    for name in sorted(FILES):
        path = root / name
        if (not path.is_file() or not path.resolve().is_relative_to(root) or
                any(linked(part) for part in (path,*path.parents) if part.is_relative_to(root) and part!=root) or
                path.stat().st_nlink != 1 or path.stat().st_size > MAX_FILE):
            raise ValueError("Missing, linked or oversized public runtime input")
        content[name] = path.read_bytes()
    manifest = {"scope":"Read-only historical service; optional domain-gated upcoming fixture client; no credentials, private backend, cached provider data or prepared artifacts",
                "files":{name:{"bytes":len(blob),"sha256":hashlib.sha256(blob).hexdigest()} for name,blob in content.items()}}
    content[MANIFEST] = (json.dumps(manifest,indent=2)+"\n").encode("utf-8")
    return content


def pack(output):
    path = Path(output)
    if linked(path) or (path.exists() and (not path.is_dir() or any(path.iterdir()))):
        raise ValueError("Runtime output must be a new or empty directory")
    content = source_files()
    path.mkdir(parents=True,exist_ok=True)
    for name, blob in content.items():
        dest = path / name
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open("xb") as stream:
            stream.write(blob)
    return {"ready":True,"files":len(content),"bytes":sum(map(len,content.values()))}


def verify(output):
    path = Path(output)
    if not path.is_dir() or linked(path):
        raise ValueError("Invalid runtime output")
    content = source_files()
    allowed_dirs = {str(parent).replace("\\","/") for name in content for parent in Path(name).parents if parent != Path(".")}
    files, dirs = set(),set()
    # Walk only approved real directories; never follow a linked directory.
    pending = [path]
    while pending:
        directory = pending.pop()
        for entry in directory.iterdir():
            name = entry.relative_to(path).as_posix()
            if linked(entry):
                raise ValueError("Unexpected link in runtime output")
            if entry.is_dir():
                if name not in allowed_dirs:
                    raise ValueError("Unexpected directory in runtime output")
                dirs.add(name)
                pending.append(entry)
            elif entry.is_file() and name in content and entry.stat().st_nlink==1:
                if entry.stat().st_size!=len(content[name]) or entry.read_bytes()!=content[name]:
                    raise ValueError("Runtime content mismatch")
                files.add(name)
            else:
                raise ValueError("Unexpected runtime file")
    if files!=set(content) or dirs!=allowed_dirs:
        raise ValueError("Missing runtime content")
    return {"ready":True,"verified":True,"files":len(content),"bytes":sum(map(len,content.values()))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--verify-only",action="store_true")
    args = parser.parse_args()
    try:
        result = verify(args.output) if args.verify_only else pack(args.output)
    except (OSError,ValueError):
        parser.exit(1,"Public runtime packaging failed; inspect the source/output allowlist.\n")
    print(json.dumps(result,indent=2))


if __name__ == "__main__":
    main()
