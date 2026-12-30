"""Load the optional, git-ignored local provider credential for local launchers."""
import os
from pathlib import Path


def load_provider_token(path=None):
    # The process environment always wins, even when explicitly set to blank.
    if "FOOTBALL_DATA_TOKEN" in os.environ:
        return bool(os.environ["FOOTBALL_DATA_TOKEN"].strip())
    path = Path(path) if path is not None else Path(__file__).resolve().parents[1] / ".env.local"
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return False
    for line in lines:
        name, sep, value = line.strip().partition("=")
        if sep and name == "FOOTBALL_DATA_TOKEN":
            value = value.strip()
            if value:
                os.environ["FOOTBALL_DATA_TOKEN"] = value
                return True
            return False
    return False
