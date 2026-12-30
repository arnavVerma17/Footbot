import numpy as np
import pytest
from fastapi import HTTPException

from src.ucl.model import resources, predict_candidate
from src.ucl.tournament import options, simulate, score_distributions, _tie
from app import tournament_options, tournament_simulate, UCLTournamentRequest


def test_options_default_brackets_and_model_scoreline_distribution():
    data = options()
    assert len(data['clubs']) == 100
    for n in (4, 8, 16):
        assert len(set(data['defaults'][str(n)])) == n
    rows, _, _, model, report, state = resources()
    clubs = data['defaults']['4']
    scores, normal, neutral = score_distributions(rows, report, model, state, clubs)
    assert np.allclose(normal.sum(axis=-1), 1)
    assert np.allclose(neutral.sum(axis=-1), 1)
    # Home/draw/away frequencies agree with the selected regulation model.
    outcome = np.sign(scores[:,0]-scores[:,1])+1
    result = predict_candidate(model,np.array([state.features(clubs[0],clubs[1])]))[0]
    assert np.allclose([normal[0,1,outcome==c].sum() for c in range(3)], result)
    idx = {tuple(s):i for i,s in enumerate(scores)}
    reverse = [idx[(a,h)] for h,a in scores]
    assert np.allclose(neutral, neutral.transpose(1,0,2)[:,:,reverse])


@pytest.mark.parametrize('size', [4, 8, 16])
def test_simulation_probability_conservation_and_sample(size):
    clubs = options()['defaults'][str(size)]
    result = simulate(clubs, 1000, 123)
    assert sum(p['titles'] for p in result['probabilities']) == 1000
    assert sum(p['champion'] for p in result['probabilities']) == pytest.approx(1)
    for i, stage in enumerate(result['rounds']):
        assert sum(p['reach'][stage] for p in result['probabilities']) == pytest.approx(size / 2**i)
    for p in result['probabilities']:
        reach = [p['reach'][s] for s in result['rounds']] + [p['champion']]
        assert reach[0] == 1 and all(a >= b for a,b in zip(reach,reach[1:]))
    for t in result['opening_ties']:
        assert t['a_advance'] + t['b_advance'] == pytest.approx(1)
    previous = clubs
    for stage in result['sample_bracket']:
        assert [c for t in stage['ties'] for c in (t['team_a'],t['team_b'])] == previous
        for t in stage['ties']:
            goals = np.array(t['legs'][0]['score_90'])
            if stage['round']=='Final':
                assert len(t['legs']) == 1 and t['legs'][0]['neutral']
            else:
                assert len(t['legs']) == 2 and not any(l['neutral'] for l in t['legs'])
                assert t['legs'][1]['home'] == t['team_b']
                goals += np.array(t['legs'][1]['score_90'])[::-1]
            if t['extra_time'] is not None:
                assert goals[0] == goals[1]
                goals += np.array(t['extra_time'])
            assert list(goals) == t['aggregate']
            if t['decider']=='penalties':
                assert goals[0] == goals[1]
            else:
                assert t['winner'] == (t['team_a'] if goals[0]>goals[1] else t['team_b'])
        previous = [t['winner'] for t in stage['ties']]
    assert previous == [result['sample_champion']]


def test_seed_reproducibility_and_validation():
    clubs=options()['defaults']['8']
    assert simulate(clubs,1000,42)==simulate(clubs,1000,42)
    assert simulate(clubs,1000,42)!=simulate(clubs,1000,43)
    for invalid in (clubs[:3], clubs[:5], [clubs[0]]*4, ['Unknown']+clubs[:3]):
        with pytest.raises(ValueError):
            simulate(invalid,1000,42)
    for trials,seed in ((0,42),(20001,42),(1000,-1),(1000,2**32)):
        with pytest.raises(ValueError):
            simulate(clubs,trials,seed)


def test_tied_aggregate_resolves_without_away_goals():
    # Both home sides win 1-0; aggregate tied. Zero extra-time means force penalties.
    scores=np.array([[1,0]])
    cdf=np.ones((2,2,1))
    mean=np.zeros((2,2,2))
    a,b=np.zeros(1000,dtype=int),np.ones(1000,dtype=int)
    wins,first,second,aggregate,extra,tied,pens=_tie(np.random.default_rng(2),a,b,scores,cdf,cdf,mean,mean,False)
    assert np.all(aggregate==1) and tied.all() and pens.all() and not extra.any()
    assert .44<(wins==a).mean()<.56


def test_tournament_api_handlers():
    data=tournament_options()
    result=tournament_simulate(UCLTournamentRequest(clubs=data['defaults']['4'],trials=1000,seed=42))
    assert result['mode']=='hypothetical_knockout'
    with pytest.raises(HTTPException) as e:
        tournament_simulate(UCLTournamentRequest(clubs=[data['defaults']['4'][0]]*4,trials=1000))
    assert e.value.status_code==422
