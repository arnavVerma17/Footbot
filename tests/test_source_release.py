from src.source_release import allowed_source_path, clean_env
from src.source_test_runner import loopback_host


def test_source_release_accepts_only_reviewed_file_types_and_ucl_snapshots():
    for name in ("README.md", ".env.example", "requirements-bootstrap.txt", "requirements-public.txt", "src/a/b.py", "web/index.html",
                 "tests/test_source_release.py", "docs/RELEASE_CHECKLIST.md", "data/ucl/raw/2025-26.txt",
                 "data/ucl/raw/manifest.json", "data/public_domestic/en.json", "data/public_domestic/fr.json",
                 ".github/workflows/source-ci.yml", ".github/workflows/pages-showcase.yml", ".github/workflows/public-runtime-ci.yml"):
        assert allowed_source_path(name), name
    for name in (".env.local", "data/raw/E0_2425.csv", "models/x.joblib", "data/ucl/raw/unknown.txt",
                 "data/ucl/raw/extra.csv", "data/public_domestic/unknown.json", "data/public_domestic/provider.json",
                 "src/.env", "src/../app.py", "../app.py", "C:/app.py",
                 "web\\style.css", "web/private.json", ".github/workflows/unknown.yml", "docs/private.pdf",
                 "src/cache.sqlite3", "src/.hidden.py"):
        assert not allowed_source_path(name), name


def test_source_test_child_environment_has_no_live_provider_configuration():
    env = clean_env({"PATH": "/example", "FOOTBALL_DATA_TOKEN": "synthetic", "footbot_pipeline_enabled": "true",
                     "FOOTBOT_MODE": "local", "PYTHONPATH": "private", "PYTEST_ADDOPTS": "extra",
                     "GITHUB_TOKEN": "synthetic", "AWS_ACCESS_KEY_ID": "synthetic"}, home="isolated-home")
    assert env["FOOTBALL_DATA_TOKEN"] == "" and env["FOOTBOT_MODE"] == "demo"
    assert "PYTHONPATH" not in env and "PYTEST_ADDOPTS" not in env and "footbot_pipeline_enabled" not in env
    assert env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] == "1" and env["PATH"] == "/example"
    assert "GITHUB_TOKEN" not in env and "AWS_ACCESS_KEY_ID" not in env
    assert env["HOME"] == "isolated-home" and env["USERPROFILE"] == "isolated-home"


def test_source_network_policy_allows_local_bus_but_not_external_hosts():
    assert all(loopback_host(host) for host in ("localhost", "127.0.0.1", "::1"))
    assert not any(loopback_host(host) for host in ("example.invalid", "192.0.2.1", "0.0.0.0", "2001:db8::1"))
