from src.local_config import load_provider_token


def test_local_provider_token_is_optional(tmp_path, monkeypatch):
    monkeypatch.delenv("FOOTBALL_DATA_TOKEN", raising=False)
    assert not load_provider_token(tmp_path / ".env.local")


def test_local_provider_token_loads_only_named_credential(tmp_path, monkeypatch):
    monkeypatch.delenv("FOOTBALL_DATA_TOKEN", raising=False)
    monkeypatch.delenv("FOOTBOT_PIPELINE_ENABLED", raising=False)
    path = tmp_path / ".env.local"
    path.write_text("# Local configuration\nFOOTBALL_DATA_TOKEN=test-only\nFOOTBOT_PIPELINE_ENABLED=true\n")
    assert load_provider_token(path)
    import os
    assert os.environ["FOOTBALL_DATA_TOKEN"] == "test-only"
    assert "FOOTBOT_PIPELINE_ENABLED" not in os.environ


def test_explicit_environment_overrides_file_even_when_empty(tmp_path, monkeypatch):
    path = tmp_path / ".env.local"
    path.write_text("FOOTBALL_DATA_TOKEN=test-only\n")
    monkeypatch.setenv("FOOTBALL_DATA_TOKEN", "explicit")
    import os
    assert load_provider_token(path)
    assert os.environ["FOOTBALL_DATA_TOKEN"] == "explicit"
    monkeypatch.setenv("FOOTBALL_DATA_TOKEN", "")
    assert not load_provider_token(path)
    assert os.environ["FOOTBALL_DATA_TOKEN"] == ""
