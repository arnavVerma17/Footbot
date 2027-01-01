import json
import subprocess

from src import verify_container as gate


def sample():
    binding = {"8000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8000"}]}
    info = {
        "State": {"Running": True, "Health": {"Status": "healthy"}},
        "Config": {"Image": gate.IMAGE, "User": "footbot", "Env": ["FOOTBOT_MODE=demo"]},
        "Image": "sha256:test-image",
        "NetworkSettings": {"Ports": binding},
        "HostConfig": {"PortBindings": binding, "NetworkMode": "bridge", "ReadonlyRootfs": True,
                       "Privileged": False, "CapAdd": None, "CapDrop": ["ALL"],
                       "SecurityOpt": ["no-new-privileges=true"], "Devices": [], "Tmpfs": {"/tmp": ""}},
        "Mounts": [],
    }
    health = {"status": "ok", "mode": "demo", "version": gate.VERSION}
    readiness = {**health, "ready": True, "checks": [
        {"name": name, "ready": True} for name in sorted(gate.ARTIFACT_CHECKS)]}
    responses = {path: (403, {}, b"") for path in gate.DENIED_PATHS}
    responses["/healthz"] = (200, {}, json.dumps(health).encode())
    responses["/readyz"] = (200, {}, json.dumps(readiness).encode())
    responses["/api/overview"] = (200, {}, b'{"matches":10,"leagues":[1,2,3,4,5]}')
    responses["/"] = (200, {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "frame-ancestors 'none'"}, b'<html data-mode="demo">')
    return info, responses


def runner(info, uid="10001", image="sha256:test-image", pip_state="absent",
           setuptools_state="absent", ensurepip_state="absent", pytest_state="absent",
           cap_bound="0000000000000000", no_new_privs="1"):
    def run(*args):
        if args[0] == "inspect":
            return json.dumps([info])
        if args[0] == "image":
            return image
        if args[0] == "exec":
            if "sys.argv[1] not in names" in args[4]:
                return {"pip": pip_state, "setuptools": setuptools_state,
                        "ensurepip": ensurepip_state, "pytest": pytest_state}[args[5]]
            if "CapBnd:" in args[-1]:
                return cap_bound
            if "NoNewPrivs:" in args[-1]:
                return no_new_privs
            if "/proc/1/status" in args[-1]:
                return uid
        raise AssertionError("Unexpected command")
    return run


def test_gate_accepts_expected_container_and_http():
    info, responses = sample()
    report = gate.verify(runner(info), responses.__getitem__)
    assert report["ready"] and len(report["checks"]) == 25


def test_gate_rejects_runtime_packaging_and_test_tools():
    info, responses = sample()
    report = gate.verify(runner(info, pip_state="present", ensurepip_state="present", pytest_state="present"), responses.__getitem__)
    assert not report["ready"]
    assert {c["name"] for c in report["checks"] if not c["ready"]} == {
        "pip excluded from runtime", "ensurepip bootstrap excluded from runtime", "pytest excluded from runtime"}


def test_gate_rejects_runtime_setuptools_and_missing_kernel_mitigations():
    info, responses = sample()
    report = gate.verify(runner(info, setuptools_state="present",
                                cap_bound="00000000a80425fb", no_new_privs="0"), responses.__getitem__)
    assert not report["ready"]
    assert {c["name"] for c in report["checks"] if not c["ready"]} == {
        "setuptools excluded from runtime", "all Linux capabilities dropped", "no new privileges enforced"}


def test_gate_rejects_unsafe_runtime_without_leaking_token():
    info, responses = sample()
    info["NetworkSettings"]["Ports"]["8000/tcp"][0]["HostIp"] = "0.0.0.0"
    info["HostConfig"]["ReadonlyRootfs"] = False
    info["HostConfig"]["Privileged"] = True
    info["Mounts"] = [{"Type": "bind", "Destination": "/private"}]
    info["Config"]["Env"].append("FOOTBALL_DATA_TOKEN=synthetic-private-value")
    report = gate.verify(runner(info, uid="0", image="sha256:other"), responses.__getitem__)
    assert not report["ready"]
    assert sum(not check["ready"] for check in report["checks"]) == 7
    assert "synthetic-private-value" not in json.dumps(report)


def test_gate_rejects_outdated_or_incomplete_http_and_exposed_private_route():
    info, responses = sample()
    responses["/healthz"] = (200, {}, b'{"status":"ok","mode":"demo","version":"old"}')
    responses["/readyz"] = (200, {}, b'{"ready":true,"mode":"demo","checks":[]}')
    responses["/api/live"] = (200, {}, b"private payload")
    report = gate.verify(runner(info), responses.__getitem__)
    assert not report["ready"]
    assert sum(not check["ready"] for check in report["checks"]) == 3
    assert "private payload" not in json.dumps(report)


def test_gate_fails_closed_when_docker_and_http_unavailable():
    def docker_unavailable(*args):
        raise subprocess.CalledProcessError(1, args, stderr="sensitive diagnostic")

    def http_unavailable(path):
        raise ConnectionRefusedError()

    report = gate.verify(docker_unavailable, http_unavailable)
    assert not report["ready"] and not any(c["ready"] for c in report["checks"])
    assert "sensitive diagnostic" not in json.dumps(report)
