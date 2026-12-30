import numpy as np
import pytest
from pydantic import ValidationError
from fastapi import HTTPException

from src.ucl import league_stage as lab
from app import league_stage_options, league_stage_simulate, UCLLeagueStageRequest


@pytest.mark.parametrize("season", ["2024-25", "2025-26"])
def test_schedule_and_simulation_invariants(season):
    options = lab.options()
    selected = next(s for s in options["seasons"] if s["season"] == season)
    assert len(selected["clubs"]) == 36 and selected["fixtures"] == 144
    r = lab.simulate(season, 1000, 42)
    assert r["rating_cutoff"] < r["schedule_start"]
    assert r["rating_cutoff"] == selected["rating_cutoff"]
    assert len(r["clubs"]) == len(r["sample_table"]) == 36
    for key, total in (("top8", 8), ("playoff", 16), ("top24", 24), ("eliminated", 12), ("first", 1)):
        assert sum(c[key] for c in r["clubs"]) == pytest.approx(total)
    assert sum(c["expected_rank"] for c in r["clubs"]) == pytest.approx(666)
    assert 288 <= sum(c["expected_points"] for c in r["clubs"]) <= 432
    sample = {s["club"]: s for s in r["sample_table"]}
    for c in r["clubs"]:
        assert sum(c["rank_distribution"]) == pytest.approx(1)
        assert c["top8"] + c["playoff"] + c["eliminated"] == pytest.approx(1)
        assert c["top8"] + c["playoff"] == pytest.approx(c["top24"])
        assert c["expected_rank"] == pytest.approx(sum(i*p for i,p in enumerate(c["rank_distribution"],1)))
        assert 0 <= c["expected_points"] <= 24
        fixtures = c["fixtures"]
        assert len(fixtures) == len({f["opponent"] for f in fixtures}) == 8
        assert sum(f["venue"] == "Home" for f in fixtures) == 4
        assert sum(f["venue"] == "Away" for f in fixtures) == 4
        for f in fixtures:
            assert f["win"]+f["draw"]+f["loss"] == pytest.approx(1)
            assert f["expected_points"] == pytest.approx(3*f["win"]+f["draw"])
        # Monte Carlo expected points match the analytical fixture expectation.
        assert c["expected_points"] == pytest.approx(sum(f["expected_points"] for f in fixtures),abs=.6)
        goals = [f["sample_score"] for f in fixtures]
        s = sample[c["club"]]
        assert s["gf"] == sum(h for h,a in goals)
        assert s["ga"] == sum(a for h,a in goals)
        assert s["wins"] == sum(h>a for h,a in goals)
        assert s["draws"] == sum(h==a for h,a in goals)
        assert s["losses"] == sum(h<a for h,a in goals)
        assert s["points"] == 3*s["wins"] + s["draws"]
        assert s["gd"] == s["gf"] - s["ga"]
        assert s["zone"] == ("direct" if s["rank"]<=8 else "playoff" if s["rank"]<=24 else "eliminated")
        if c["prior_games"] == 0:
            assert c["preseason_elo"] == 1500
    assert sum(s["gf"] for s in sample.values()) == sum(s["ga"] for s in sample.values())
    assert sum(s["wins"] for s in sample.values()) == sum(s["losses"] for s in sample.values())


def test_target_season_scores_do_not_leak(monkeypatch):
    season = "2025-26"
    baseline = lab.simulate(season, 1000, 42)
    resources = lab.resources()
    modified = [dict(m, home_goals=99, away_goals=0, result=2) if m["season"]==season else m
                for m in resources[0]]
    monkeypatch.setattr(lab, "resources", lambda: (modified, *resources[1:]))
    assert lab.simulate(season, 1000, 42) == baseline
    assert lab.simulate(season, 1000, 43) != baseline


def test_ranking_tie_break_order():
    rng = np.random.default_rng(42)
    # A and B tied on individual metrics; stronger opponents break the tie.
    pts = np.array([[10, 10, 8, 7]])
    gd = np.array([[2, 2, 0, -1]])
    gf = np.array([[5, 5, 3, 2]])
    away_gf = np.array([[2, 2, 1, 1]])
    wins = np.array([[3, 3, 2, 2]])
    away_wins = np.array([[1, 1, 1, 0]])
    opponents = np.array([[0,0,0,1],[0,0,1,0],[0,1,0,0],[1,0,0,0]])
    rank = lambda: lab._rank_table(rng, pts, gd, gf, away_gf, wins, away_wins, opponents)[0].tolist()
    assert rank() == [1,0,2,3]
    away_wins[0,0] = 2
    assert rank() == [0,1,2,3]
    wins[0,1] = 4
    assert rank() == [1,0,2,3]
    away_gf[0,0] = 3
    assert rank() == [0,1,2,3]
    gf[0,1] = 6
    assert rank() == [1,0,2,3]
    gd[0,0] = 3
    assert rank() == [0,1,2,3]


def test_api_and_invalid_settings():
    assert league_stage_options()["default_season"] == "2025-26"
    r = league_stage_simulate(UCLLeagueStageRequest(season="2025-26",trials=1000))
    assert r["mode"] == "archived_preseason_league_stage"
    for season in ("2023-24", "2026-27"):
        with pytest.raises(HTTPException) as exc:
            league_stage_simulate(UCLLeagueStageRequest(season=season,trials=1000))
        assert exc.value.status_code == 422
    for trials,seed in [(999,42),(20001,42),(1000,-1),(1000,2**32),(True,42)]:
        with pytest.raises(ValidationError):
            UCLLeagueStageRequest(season="2025-26",trials=trials,seed=seed)
