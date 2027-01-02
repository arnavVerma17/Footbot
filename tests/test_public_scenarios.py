"""Pure historical scenario checks (no network or private artifacts)."""
from copy import deepcopy

import pytest

from src.public_scenarios import Goals, bracket, league_options, league_simulation, prepare_goals, score_scenario, tie_probability
from src.ucl.data import load_snapshot


def match(day,h,a,hg,ag,season='2024-25'):
    return {'date':day,'season':season,'home':h,'away':a,'home_goals':hg,'away_goals':ag,
            'result':2 if hg>ag else 1 if hg==ag else 0,'neutral':False}


def test_goal_model_same_day_results_do_not_leak(monkeypatch):
    # Deliberately repeat a team inside a synthetic calendar-day batch so that
    # an incorrect per-row state update would visibly affect the second rate.
    rows=[match('2023-08-01','A','B',2,1,'2023-24'),match('2024-08-01','A','B',9,0),
          match('2024-08-01','A','C',0,1)]
    original=Goals.rates;observed=[]
    def capture(self,*args):
        value=original(self,*args);observed.append(value);return value
    monkeypatch.setattr(Goals,'rates',capture)
    _,report=prepare_goals(rows,['2024-25']);first=observed[:];observed.clear()
    changed=deepcopy(rows);changed[1].update(home_goals=0,away_goals=9,result=0)
    _,alternative=prepare_goals(changed,['2024-25'])
    assert observed==first and report['matches']==alternative['matches']==2
    assert report['score_log_loss']!=alternative['score_log_loss']


def test_goal_scenarios_and_bracket_are_bounded_and_symmetric():
    state=Goals();clubs=[f'Club {i}' for i in range(16)]
    for i in range(0,16,2):state.update(match('2024-08-01',clubs[i],clubs[i+1],3,1))
    a,b=clubs[:2];p=score_scenario(state,a,b,True,120,80);q=score_scenario(state,b,a,True,80,120)
    assert p['probabilities']==pytest.approx(q['probabilities'][::-1])
    assert tie_probability(state,a,b,True)+tie_probability(state,b,a,True)==pytest.approx(1)
    assert sum(p['probabilities'])==pytest.approx(1)
    assert p['scenario_rates'][0]>=p['baseline_rates'][0] and p['scenario_rates'][1]<=p['baseline_rates'][1]
    for size in (4,8,16):
        result=bracket(state,clubs[:size],250,42)
        assert result==bracket(state,clubs[:size],250,42)
        assert len(result['sample_bracket'])==size-1 and sum(r['champion'] for r in result['results'])==pytest.approx(1)
        assert sum(r['final'] for r in result['results'])==pytest.approx(2)
    for bad in (clubs[:3],clubs[:3]+clubs[:1],clubs[:3]+['missing club']):
        with pytest.raises(ValueError): bracket(state,bad,250,42)
    for invalid in (0,251,100000,True):
        with pytest.raises(ValueError): bracket(state,clubs[:4],invalid,42)


def test_league_stage_does_not_use_target_season_results():
    rows=load_snapshot()[0];season='2025-26'
    target=league_options(rows,'2023-24')[season]
    changed=[{**m,'home_goals':30,'away_goals':0,'result':2} if m['season']==season else m for m in rows]
    alternate=league_options(changed,'2023-24')[season]
    assert target['rating_cutoff']==alternate['rating_cutoff']
    assert target['fixtures']==alternate['fixtures'] and len(target['fixtures'])==144
    result=league_simulation(target,250,42)
    assert result==league_simulation(alternate,250,42)
    assert sum(v['top8'] for v in result['results'])==pytest.approx(8)
    assert sum(v['playoff'] for v in result['results'])==pytest.approx(16)
    assert sum(v['eliminated'] for v in result['results'])==pytest.approx(12)
