import pytest

from src.ucl.service import overview
from src.ucl.rankings import build_rankings
from src.ucl.model import forecast


def test_three_ranking_scopes_and_title_conservation():
    data = overview()
    views = data['ranking_views']
    assert len(views['historical']) == 100
    assert len(views['current']) == len(views['overall']) == 36
    assert {r['name'] for r in views['current']} == {r['name'] for r in views['overall']}
    # Current Elo ordering is unchanged from the original overview.
    assert [(r['name'],r['elo']) for r in views['current']] == [(r['name'],r['elo']) for r in data['rankings']]
    assert sum(r['titles'] for r in views['historical']) == len(data['seasons']) == 11
    assert sum(r['finals'] for r in views['historical']) == 22
    assert sum(r['semifinals_or_better'] for r in views['historical']) == 44
    assert sum(r['quarterfinals_or_better'] for r in views['historical']) == 88
    assert sum(r['round_of_16_or_better'] for r in views['historical']) == 176
    madrid = next(r for r in views['historical'] if r['name']=='Real Madrid')
    assert (madrid['titles'],madrid['finals'],madrid['legacy_points']) == (5,5,78)
    assert madrid['historical_rank'] == 1 and madrid['strength_rank'] == 4
    assert views['overall'][0]['name']=='Real Madrid'
    assert views['current'][0]['name']!='Real Madrid'


def test_normalization_and_combined_formula():
    v=overview()['ranking_views']
    meta=v['method']
    assert meta['strength_weight'] + meta['historical_weight']==100
    assert max(r['strength_score'] for r in v['current'])==pytest.approx(100)
    assert min(r['strength_score'] for r in v['current'])==pytest.approx(0)
    assert max(r['historical_score'] for r in v['historical'])==pytest.approx(100)
    assert all(0<=r['overall_score']<=100 for r in v['overall'])
    for i,r in enumerate(v['overall'],1):
        assert r['overall_rank']==i
        assert r['overall_score']==pytest.approx((meta['strength_weight']*r['strength_score']+meta['historical_weight']*r['historical_score'])/100)
    assert all(a['overall_score']>=b['overall_score'] for a,b in zip(v['overall'],v['overall'][1:]))


def test_points_reward_deepest_finish_not_repeated_matches():
    clubs=[dict(name=n,country='XXX',elo=1500.0,last_seen='2025-05-01',latest_season=True) for n in ['A','B','C','D']]
    def m(stage,h,a,hg=1,ag=0):
        return dict(season='2024-25',stage=stage,home=h,away=a,home_goals=hg,away_goals=ag)
    rows=[m('League stage','A','D'),m('Round of 16','A','C'),m('Quarterfinals','A','C'),
          m('Semifinals','A','C'),m('Semifinals','C','A'),m('Final','A','B')]
    v=build_rankings(rows,[dict(season='2024-25',champion='A')],clubs)
    legacy={r['name']:r['legacy_points'] for r in v['historical']}
    assert legacy=={'A':12,'B':8,'C':5,'D':0}
    assert all(r['seasons']==1 for r in v['historical'])
    assert all(r['strength_score']==50 for r in v['current'])


def test_presentation_ranking_does_not_change_predictions():
    before=forecast('Real Madrid','Arsenal')
    overview()
    assert forecast('Real Madrid','Arsenal')==before
