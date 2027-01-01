from pathlib import Path
import tomllib

from app import app
from src.verify_container import PIP_VERSION, SETUPTOOLS_VERSION


ROOT = Path(__file__).resolve().parents[1]


def test_runtime_install_excludes_development_tools():
    runtime = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    dev = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    bootstrap = (ROOT / "requirements-bootstrap.txt").read_text(encoding="utf-8")
    docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")

    assert "pytest" not in runtime.lower()
    assert "-r requirements.txt" in dev and "pytest==9.0.3" in dev
    assert f"pip=={PIP_VERSION}" in bootstrap and PIP_VERSION == "26.3.1"
    assert f"setuptools=={SETUPTOOLS_VERSION}" in bootstrap and SETUPTOOLS_VERSION == "84.1.0"
    assert "!requirements-bootstrap.txt" in ignore
    assert "requirements-dev.txt" not in docker and "!requirements-dev.txt" not in ignore
    assert "--upgrade -r requirements-bootstrap.txt" in docker
    assert "-r requirements.txt" in docker and "python -m pip check" in docker
    assert "find_spec('pytest') is None" in docker
    assert "python -m pip uninstall -y setuptools" in docker
    assert "python -m pip uninstall -y pip" in docker
    assert "shutil.rmtree(Path(sysconfig.get_path('stdlib')) / 'ensurepip')" in docker
    assert "('pip', 'setuptools', 'pkg_resources', 'ensurepip', 'pytest')" in docker
    assert docker.index("python -m pip uninstall -y pip") < docker.index("python -m src.release_check")


def test_release_versions_agree():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert app.version == version
    assert f"Engine v{version}" in (ROOT / "web/index.html").read_text(encoding="utf-8")
