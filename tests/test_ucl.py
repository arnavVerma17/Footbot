from datetime import datetime, timezone

import numpy as np
import pytest
from fastapi import HTTPException

from src.ucl.data import load_snapshot
from src.ucl.model import forecast, replay, resources
from src.ucl import service as ucl_service
from src.ucl.service import season_view, overview
from src.fixtures.store import clean_fixture, SOURCE_CSV
from src.fixtures.service import eligibility
from app import get_ucl, get_ucl_season, predict_ucl, UCLPredictionRequest


def test_verified_snapshot_and_regulation_results():
    rows, manifest, _, clubs = load_snapshot()
    assert len(rows) == 1497 and len(clubs) == 100
    assert len(manifest['files']) == 11
    assert len([m for m in rows if m['extra_time']]) == 17
    final = season_view('2025-26')['summary']['final']
    assert (final['home_goals'], final['away_goals']) == (1, 1)
    assert final['result'] == 1 and final['penalties'] == [4, 3]
    assert season_view('2025-26')['summary']['champion'] == 'Paris Saint-Germain'


def test_stage_formats():
    modern = season_view('2025-26')
    assert modern['stage'] == 'League stage'
    assert len(modern['performance']) == 36
    assert all(r['played'] == 8 for r in modern['performance'])
    assert len([m for m in modern['matches'] if m['stage'] == 'League stage']) == 144
    old = season_view('2015-16')
    assert old['grouped'] and len({r['group'] for r in old['performance']}) == 8
    assert all(r['played'] == 6 for r in old['performance'])
    assert not season_view('2023-24')['grouped']


def test_season_api_does_not_load_prediction_artifacts(monkeypatch):
    def unavailable():
        raise AssertionError('Historical season view must not load prediction artifacts')

    monkeypatch.setattr(ucl_service, 'resources', unavailable)
    view = get_ucl_season('2025-26')
    assert view['summary']['champion'] == 'Paris Saint-Germain'
    assert len(view['performance']) == 36
    with pytest.raises(HTTPException) as exc:
        get_ucl_season('1999-00')
    assert exc.value.status_code == 422


def test_same_date_features_precede_all_results():
    m = {'date':'2025-01-01','season':'2024-25','home':'A','away':'B','neutral':False,
         'home_goals':1,'away_goals':0,'result':2}
    second = {**m,'away':'C'}
    next_day = {**second,'date':'2025-01-02'}
    a, _ = replay([m, second, next_day])
    b, _ = replay([{**m,'home_goals':0,'away_goals':1,'result':0},second,next_day])
    assert np.array_equal(a[:2], b[:2])
    assert not np.array_equal(a[2], b[2])


def test_model_selection_and_probability_scope():
    *_,report,state = resources()
    assert report['train_matches'] == 994
    selected = next(m for m in report['models'] if m['id'] == report['recommended_model'])
    assert selected['validation']['matches'] == 125 and selected['test']['matches'] == 378
    assert selected['validation']['log_loss'] == min(m['validation']['log_loss'] for m in report['models'])
    a = forecast('Real Madrid','Arsenal')
    b = forecast('Real Madrid','Arsenal',True)
    assert sum(a['probabilities'].values()) == pytest.approx(1)
    assert a['probabilities'] != b['probabilities']
    assert a['mode']=='historical_simulation'
    with pytest.raises(ValueError):
        forecast('Arsenal','Arsenal')


def test_fixture_scope_and_api():
    now = datetime(2026,12,29,tzinfo=timezone.utc)
    f = clean_fixture({'fixture_id':'ucl-case','league':'Champions_League','home_team':'Arsenal',
        'away_team':'Real Madrid','kickoff_utc':'2026-12-30T20:00:00Z','status':'TIMED',
        'home_goals':None,'away_goals':None},SOURCE_CSV,{'Champions_League':{'Arsenal','Real Madrid'}},now)
    assert f['home_canonical']=='Arsenal'
    assert 'separate historical simulation' in eligibility(f,None,None,now)
    assert get_ucl()['matches'] == 1497
    with pytest.raises(HTTPException) as exc:
        get_ucl_season('1999-00')
    assert exc.value.status_code == 422
    p = predict_ucl(UCLPredictionRequest(home_team='Arsenal',away_team='Real Madrid',neutral=True))
    assert p['neutral'] is True
    with pytest.raises(HTTPException) as exc:
        predict_ucl(UCLPredictionRequest(home_team='Arsenal',away_team='Arsenal'))
    assert exc.value.status_code == 422
