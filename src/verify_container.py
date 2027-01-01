"""Verify the owner's running, loopback-only historical Docker preview.

Run on the Docker host with ``python -m src.verify_container``. This is a
read-only release gate, not a vulnerability scan or a public hosting test.
"""
import json
from pathlib import Path
import subprocess
import tomllib
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener


CONTAINER = "footbot-preview"
BASE_URL = "http://127.0.0.1:8000"
ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
BOOTSTRAP_PINS = dict(line.split("==", 1) for line in
                      (ROOT / "requirements-bootstrap.txt").read_text(encoding="utf-8").splitlines()
                      if line and not line.startswith("#"))
PIP_VERSION = BOOTSTRAP_PINS["pip"]
SETUPTOOLS_VERSION = BOOTSTRAP_PINS["setuptools"]
IMAGE = f"footbot:{VERSION}"
ARTIFACT_CHECKS = {
    "xgboost", "random_forest", "logistic_regression", "calibrated_ensemble",
    "strength_ensemble", "phase4_global", "league_ensemble",
    "phase5 evaluation fingerprints", "phase6 monitoring fingerprints",
    "Champions League model", "tournament options", "league-stage options",
    "tactical options",
}
DENIED_PATHS = ("/admin", "/openapi.json", "/api/live", "/api/fixtures",
                "/api/pipeline", "/api/live/ledger/export", "/static/.env.local")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def docker(*args):
    # Do not print raw Docker output: inspect data can include credentials.
    result = subprocess.run(["docker", *args], capture_output=True, text=True,
                            timeout=20, check=True)
    return result.stdout.strip()


def get_http(path):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(BASE_URL + path, timeout=10) as response:
            return response.status, response.headers, response.read(1024 * 1024)
    except HTTPError as error:
        with error:
            return error.code, error.headers, error.read(1024 * 1024)


def verify(run_docker=docker, get=get_http):
    checks = []
    http_unavailable = False

    def request(path):
        nonlocal http_unavailable
        if http_unavailable:
            raise ConnectionError("Previous HTTP transport failure; remaining probes skipped")
        try:
            return get(path)
        except OSError:
            http_unavailable = True
            raise

    def check(name, probe):
        try:
            ok = bool(probe())
        except (OSError, subprocess.SubprocessError, ValueError, TypeError,
                KeyError, IndexError, AttributeError) as error:
            ok = False
            checks.append({"name": name, "ready": False, "error_type": type(error).__name__})
        else:
            checks.append({"name": name, "ready": ok})
        return ok

    info = {}

    def inspect():
        info.update(json.loads(run_docker("inspect", "--type", "container", CONTAINER))[0])
        return (info["State"]["Running"] is True and
                info["State"]["Health"]["Status"] == "healthy")

    check("named container healthy", inspect)
    check("current tagged image", lambda: info["Config"]["Image"] == IMAGE and
          info["Image"] == run_docker("image", "inspect", "--format", "{{.Id}}", IMAGE))
    local_binding = {"8000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8000"}]}
    check("only loopback port published", lambda: info["NetworkSettings"]["Ports"] == local_binding and
          info["HostConfig"]["PortBindings"] == local_binding and info["HostConfig"]["NetworkMode"] != "host")
    check("read-only root filesystem", lambda: info["HostConfig"]["ReadonlyRootfs"] is True)
    check("no privileged mode or extra capabilities", lambda: info["HostConfig"]["Privileged"] is False and
          not info["HostConfig"]["CapAdd"] and not info["HostConfig"]["Devices"])
    check("all Linux capabilities dropped", lambda: "ALL" in (info["HostConfig"]["CapDrop"] or []) and
          run_docker("exec", CONTAINER, "python", "-c",
                     "from pathlib import Path; print(next(s for s in Path('/proc/1/status').read_text().splitlines() if s.startswith('CapBnd:')).split()[1])") == "0000000000000000")
    check("no new privileges enforced", lambda: any(opt in ("no-new-privileges", "no-new-privileges=true")
          for opt in (info["HostConfig"]["SecurityOpt"] or [])) and
          run_docker("exec", CONTAINER, "python", "-c",
                     "from pathlib import Path; print(next(s for s in Path('/proc/1/status').read_text().splitlines() if s.startswith('NoNewPrivs:')).split()[1])") == "1")
    check("no host or persistent volume mounts", lambda: not any(
        m["Type"] != "tmpfs" or m["Destination"] != "/tmp" for m in info["Mounts"]) and
        set(info["HostConfig"]["Tmpfs"] or {}) == {"/tmp"})
    check("non-root application process", lambda: info["Config"]["User"] == "footbot" and
          run_docker("exec", CONTAINER, "python", "-c",
                     "from pathlib import Path; print(next(s for s in Path('/proc/1/status').read_text().splitlines() if s.startswith('Uid:')).split()[2])") == "10001")
    check("no provider token passed to demo", lambda: not any(
        item.startswith("FOOTBALL_DATA_TOKEN=") and item.split("=", 1)[1]
        for item in info["Config"]["Env"]))
    def runtime_tool_absent(distribution, modules):
        return info["State"]["Running"] is True and run_docker(
            "exec", CONTAINER, "python", "-c",
            "import sys; from importlib.util import find_spec; from importlib.metadata import distributions; "
            "names={d.metadata.get('Name', '').lower() for d in distributions()}; "
            "print('absent' if sys.argv[1] not in names and all(find_spec(name) is None for name in sys.argv[2:]) else 'present')",
            distribution, *modules) == "absent"

    check("pip excluded from runtime", lambda: runtime_tool_absent("pip", ("pip",)))
    check("setuptools excluded from runtime", lambda: runtime_tool_absent("setuptools", ("setuptools", "pkg_resources")))
    check("ensurepip bootstrap excluded from runtime", lambda: runtime_tool_absent("ensurepip", ("ensurepip",)))
    check("pytest excluded from runtime", lambda: runtime_tool_absent("pytest", ("pytest",)))

    def json_response(path, validate):
        status, _, body = request(path)
        return status == 200 and validate(json.loads(body))

    check("running version and demo mode", lambda: json_response("/healthz", lambda d:
          d["status"] == "ok" and d["mode"] == "demo" and d["version"] == VERSION))
    check("all 13 historical artifacts ready", lambda: json_response("/readyz", lambda d:
          d["ready"] is True and d["mode"] == "demo" and d["version"] == VERSION and
          len(d["checks"]) == len(ARTIFACT_CHECKS) and
          {c["name"] for c in d["checks"] if c["ready"] is True} == ARTIFACT_CHECKS))

    def homepage():
        code, headers, body = request("/")
        return (code == 200 and b'data-mode="demo"' in body and
                headers.get("X-Content-Type-Options") == "nosniff" and
                "frame-ancestors 'none'" in headers.get("Content-Security-Policy", ""))

    check("demo homepage and security headers", homepage)
    check("historical API available", lambda: json_response("/api/overview", lambda d:
          d["matches"] > 0 and len(d["leagues"]) == 5))
    for path in DENIED_PATHS:
        check(f"denied {path}", lambda path=path: request(path)[0] == 403)

    return {"ready": all(c["ready"] for c in checks), "version": VERSION,
            "checks": checks, "scope": "Local running Docker preview only; not dependency, browser, provider, or public deployment certification."}


if __name__ == "__main__":
    report = verify()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ready"] else 1)
