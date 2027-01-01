import ast
import json
from pathlib import Path

import pytest

from src import public_runtime
from src.ucl import data as ucl_data


def test_runtime_is_exact_and_excludes_private_dependencies(tmp_path):
    target=tmp_path/"runtime"
    assert public_runtime.pack(target)["ready"]
    assert public_runtime.verify(target)["verified"]
    files={p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()}
    assert files==public_runtime.FILES|{public_runtime.MANIFEST}
    assert not (target/"app.py").exists() and not (target/"models").exists() and not (target/".env.local").exists()
    requirements=(target/"requirements-public.txt").read_text(encoding="utf-8")
    assert {line.split("==")[0] for line in requirements.splitlines() if "==" in line}=={
        "fastapi","uvicorn","starlette","anyio","pydantic","pydantic-core","typing-extensions","typing-inspection",
        "annotated-doc","annotated-types","opentelemetry-api","idna","click","h11"}
    # All internal imports in this minimal runtime resolve to its own allowlist.
    modules={name.removesuffix(".py").replace("/",".").removesuffix(".__init__") for name in public_runtime.FILES if name.endswith(".py")}
    for name in public_runtime.FILES:
        if not name.endswith(".py"):
            continue
        tree=ast.parse((target/name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node,ast.ImportFrom) and (node.module or "").startswith("src."):
                assert node.module in modules, (name,node.module)
            if isinstance(node,ast.Import):
                for alias in node.names:
                    if alias.name.startswith("src."):
                        assert alias.name in modules
                    assert alias.name.split(".")[0] not in {"requests","joblib","pickle","sqlite3","pandas","numpy","sklearn","xgboost"}
    with pytest.raises(ValueError):
        public_runtime.pack(target)


def test_runtime_verifier_rejects_extra_missing_and_tampered_files(tmp_path):
    target=tmp_path/"runtime"
    public_runtime.pack(target)
    extra=target/"secret-example.txt"
    extra.write_text("synthetic",encoding="utf-8")
    with pytest.raises(ValueError,match="Unexpected"):
        public_runtime.verify(target)
    extra.unlink()
    unwanted=target/"unwanted-empty"
    unwanted.mkdir()
    with pytest.raises(ValueError,match="Unexpected"):
        public_runtime.verify(target)
    unwanted.rmdir()
    file=target/"src/public_guard.py"
    original=file.read_bytes()
    file.write_bytes(original+b"\n")
    with pytest.raises(ValueError,match="mismatch"):
        public_runtime.verify(target)
    file.unlink()
    with pytest.raises(ValueError,match="Missing"):
        public_runtime.verify(target)
    file.write_bytes(original)
    assert public_runtime.verify(target)["verified"]


def test_ucl_manifest_rejects_path_escape_before_reading_file(tmp_path,monkeypatch):
    manifest=json.loads((ucl_data.UCL_RAW/"manifest.json").read_text(encoding="utf-8"))
    manifest["files"][0]["file"]="../synthetic-outside.txt"
    (tmp_path/"manifest.json").write_text(json.dumps(manifest),encoding="utf-8")
    monkeypatch.setattr(ucl_data,"UCL_RAW",tmp_path)
    with pytest.raises(ValueError,match="unexpected source or season paths"):
        ucl_data.load_snapshot()
