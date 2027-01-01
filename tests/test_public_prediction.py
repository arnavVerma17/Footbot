import json
import math
import shutil
import subprocess
from collections import Counter
from itertools import permutations
from pathlib import Path

import pytest

from src.ucl.data import load_snapshot
from src.ucl.public_prediction import (CLASSES, features, fit, forecast, head_to_head, predict_probabilities,
                                       public_model, reliability, replay, winner_only)
from src.public_domestic import domestic_models, LEAGUES, load_league, parse_snapshot, ROOT


def test_public_model_partitions_and_selection():
    model = public_model()
    rows, _, digest, clubs = load_snapshot()
    report = model['report']
    assert model['snapshot_sha256'] == digest
    assert model['data_as_of'] == rows[-1]['date']
    assert list(model['classes']) == list(CLASSES)
    assert set(model['teams']) == set(clubs)
    assert report['train_matches'] == 994 and report['validation']['matches'] == 125
    assert report['test']['matches'] == 378 == report['baseline_test']['matches']
    assert report['train_matches'] + report['validation']['matches'] + report['test']['matches'] == len(rows)
    assert report['training_seasons'] == ['2015-16', '2022-23']
    assert report['validation_season'] == '2023-24' and report['test_seasons'] == ['2024-25', '2025-26']
    assert min(report['candidate_validation'], key=lambda c: c['log_loss'])['label'] == model['label']
    assert report['test']['log_loss'] < report['baseline_test']['log_loss']
    assert all(math.isfinite(w) for row in model['weights'] for w in row)
    assert all(len(row) == len(model['columns']) for row in model['weights'])
    assert sum(t['games'] for t in model['teams'].values()) == 2 * len(rows)


def test_replay_does_not_learn_from_same_day_results_or_future_results():
    rows, _, _, _ = load_snapshot()
    first_date = rows[0]['date']
    day = [m for m in rows if m['date'] == first_date]
    changed = [dict(m, home_goals=9, away_goals=0, result=2) for m in day]
    first, _ = replay(day)
    second, _ = replay(changed)
    assert len(day) > 1
    assert [x for _, x, _ in first] == [x for _, x, _ in second]
    prefix, _ = replay(rows[:200])
    whole, _ = replay(rows)
    assert prefix == whole[:200]


def test_public_forecast_normalization_and_inputs():
    model = public_model()
    default = forecast(model, 'Real Madrid', 'Liverpool')
    neutral = forecast(model, 'Real Madrid', 'Liverpool', True)
    swapped = forecast(model, 'Liverpool', 'Real Madrid')
    for p in (default, neutral, swapped):
        assert len(p) == 3 and all(0 < x < 1 for x in p)
        assert sum(p) == pytest.approx(1)
    assert default != neutral and default != swapped
    assert neutral == pytest.approx(list(reversed(forecast(model, 'Liverpool', 'Real Madrid', True))), abs=1e-12)
    for home, away, venue in [('Real Madrid','Real Madrid',False), ('unknown','Liverpool',False), ('Real Madrid','Liverpool','true')]:
        with pytest.raises(ValueError):
            forecast(model, home, away, venue)
    model['weights'][0][0] = 999
    assert forecast(public_model(), 'Real Madrid', 'Liverpool') == default


def test_fixed_optimizer_reproducible_and_nonconstant():
    samples = [('2015-16', (1., -2.), 2), ('2015-16', (1., 0.), 1), ('2015-16', (1., 2.), 0)]
    weights = fit(samples, (0, 1))
    assert weights == fit(samples, (0, 1))
    assert weights[0][1] > 0 > weights[2][1]


def test_javascript_matches_python_and_rounded_probabilities():
    node = shutil.which('node')
    if not node:
        pytest.skip('Node.js required for cross-language parity; available on Pages CI runners')
    model = public_model()
    cases = [['Real Madrid','Liverpool',False], ['Real Madrid','Liverpool',True],
             ['Liverpool','Real Madrid',False], ['Liverpool','Real Madrid',True], ['Manchester City','Paris Saint-Germain',True],
             ['Barcelona','FC Kairat' if 'FC Kairat' in model['teams'] else 'FK Kairat',False]]
    script = """
    const fs=require('node:fs');
    const engine=require(process.argv[1]);
    const {model,cases}=JSON.parse(fs.readFileSync(0,'utf8'));
    console.log(JSON.stringify(cases.map(args=>{
      const p=engine.predict(model,...args); const w=engine.winnerOnly(p); return {p,rounded:engine.wholePercent(p),w,wr:engine.wholePercent(w)};
    })));
    """
    path = Path(__file__).resolve().parents[1] / 'web/showcase/prediction.js'
    output = subprocess.run([node, '-e', script, str(path)], input=json.dumps({'model': model, 'cases': cases}),
                            capture_output=True, text=True, encoding='utf-8', check=True, timeout=20)
    parsed = json.loads(output.stdout)
    for args, result in zip(cases, parsed, strict=True):
        assert result['p'] == pytest.approx(forecast(model, *args), abs=1e-12)
        assert sum(result['rounded']) == 100 and all(0 <= x <= 100 for x in result['rounded'])
        assert result['w'] == pytest.approx(winner_only(result['p']), abs=1e-12)
        assert result['wr'][1] == 0 and sum(result['wr']) == 100
    assert parsed[1]['p'] == pytest.approx(list(reversed(parsed[3]['p'])), abs=1e-12)
    assert parsed[1]['rounded'] == list(reversed(parsed[3]['rounded']))
    assert parsed[1]['w'] == pytest.approx(list(reversed(parsed[3]['w'])), abs=1e-12)


def test_winner_only_is_conditional_not_a_new_forecast():
    assert winner_only([.52,.22,.26]) == pytest.approx([2/3,0,1/3])
    assert winner_only([0,.3,.7]) == [0,0,1]
    assert winner_only([.4,.2,.4]) == [.5,0,.5]
    for invalid in ([0,1,0], [float('nan'),0,1], [.3,-1,.7], [.4,.6]):
        with pytest.raises(ValueError):
            winner_only(invalid)
    report = public_model()['report']
    assert 0 < report['decisive_test']['matches'] < report['test']['matches']
    assert report['decisive_test']['matches'] == report['decisive_baseline_test']['matches']


@pytest.mark.parametrize('code,count', [('en',1900),('es',1900),('de',1530),('it',1520),('fr',1752)])
def test_domestic_snapshot_and_model(code, count):
    rows, clubs, label = load_league(code)
    assert len(rows) == count
    with pytest.raises(ValueError, match='checksum'):
        parse_snapshot(code, (ROOT / f'{code}.json').read_bytes() + b' ')
    item = domestic_models()[code]
    model, report = item['model'], item['model']['report']
    assert item['label'] == label and item['license'] == 'CC0-1.0'
    assert model['snapshot_sha256'] == LEAGUES[code][1]
    assert set(model['teams']) == clubs and model['data_as_of'] == rows[-1]['date']
    assert report['train_matches'] + report['validation']['matches'] + report['test']['matches'] == count
    assert report['training_seasons'][-1] < report['validation_season'] < report['test_seasons'][0]
    a,b = sorted(clubs)[:2]
    p = forecast(model,a,b,True)
    assert sum(p) == pytest.approx(1)
    assert p == pytest.approx(list(reversed(forecast(model,b,a,True))))
    assert winner_only(p)[1] == 0
    assert 0 < report['decisive_test']['matches'] < report['test']['matches']


def test_domestic_javascript_parity_all_pairings():
    node = shutil.which('node')
    if not node:
        pytest.skip('Node.js required for cross-language parity')
    models = {code: item['model'] for code, item in domestic_models().items()}
    script = """
    const engine=require(process.argv[1]);
    const models=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
    const result={};
    for (const [code,model] of Object.entries(models)) {
      const names=Object.keys(model.teams);
      result[code]=[];
      for (const h of names) for (const a of names) if (h!==a) for (const n of [false,true]) {
        const p=engine.predict(model,h,a,n), w=engine.winnerOnly(p);
        result[code].push([h,a,n,p,w,engine.wholePercent(w)]);
      }
    }
    console.log(JSON.stringify(result));
    """
    path = Path(__file__).resolve().parents[1] / 'web/showcase/prediction.js'
    output = subprocess.run([node,'-e',script,str(path)], input=json.dumps(models), capture_output=True,
                            text=True, encoding='utf-8', check=True, timeout=30)
    for code, results in json.loads(output.stdout).items():
        model = models[code]
        assert len(results) == 2 * len(model['teams']) * (len(model['teams'])-1)
        for h,a,n,p,w,rounded in results:
            assert p == pytest.approx(forecast(model,h,a,n), abs=1e-12)
            assert w == pytest.approx(winner_only(p), abs=1e-12)
            assert rounded[1] == 0 and sum(rounded) == 100


def test_reliability_bins_include_boundaries_and_empty_samples():
    samples = [('test', (.4,), 0), ('test', (.5,), 1), ('test', (1.,), 0)]
    bins = reliability(samples, lambda x: [x[0], (1-x[0])/2, (1-x[0])/2])
    assert sum(b['matches'] for b in bins) == 3
    assert bins[0]['matches'] == 0 and bins[0]['accuracy'] is None and bins[0]['mean_probability'] is None
    assert bins[1]['matches'] == 1 and bins[1]['accuracy'] == 1
    assert bins[2]['matches'] == 1 and bins[2]['accuracy'] == 0
    assert bins[-1]['matches'] == 1 and bins[-1]['mean_probability'] == 1


def test_all_models_form_head_to_head_and_held_out_reliability():
    sources = [(public_model(), load_snapshot()[0])]
    sources += [(item['model'], load_league(code)[0]) for code, item in domestic_models().items()]
    for model, rows in sources:
        report = model['report']
        pairs = model['head_to_head']
        assert pairs == head_to_head(list(reversed(rows)))
        assert sum(pair['a_wins']+pair['draws']+pair['b_wins'] for group in pairs.values() for pair in group.values()) == len(rows)
        assert sum(pair['a_goals']+pair['b_goals'] for group in pairs.values() for pair in group.values()) == sum(m['home_goals']+m['away_goals'] for m in rows)
        games = Counter()
        last = {}
        for m in rows:
            for team, opponent, gf, ga in [(m['home'],m['away'],m['home_goals'],m['away_goals']), (m['away'],m['home'],m['away_goals'],m['home_goals'])]:
                a,b = sorted((team,opponent))
                pair = pairs[a][b]
                assert pair['last_seen'] >= m['date']
                games[team] += 1
                last.setdefault(team, []).append('W' if gf>ga else 'D' if gf==ga else 'L')
        for name, team in model['teams'].items():
            assert team['recent_form'] == last[name][-8:]
            assert team['recent_matches'] == len(team['recent_form']) and team['games'] == games[name]
        examples,_ = replay(rows)
        test = [item for item in examples if item[0] in report['test_seasons']]
        pred = lambda x: predict_probabilities(model['weights'], model['columns'], x)
        for key, split, predictor, metrics_key in [('reliability', test, pred, 'test'), ('decisive_reliability', [item for item in test if item[2]!=1], lambda x: winner_only(pred(x)), 'decisive_test')]:
            bins = report[key]
            assert bins == reliability(split,predictor)
            assert sum(b['matches'] for b in bins) == report[metrics_key]['matches']
            assert sum(b['correct'] for b in bins) / len(split) == pytest.approx(report[metrics_key]['accuracy'])
            for b in bins:
                if b['matches']:
                    assert b['low'] <= b['mean_probability'] <= b['high']
                    assert b['accuracy'] == b['correct']/b['matches']
                else:
                    assert b['accuracy'] is None and b['mean_probability'] is None


def test_exact_probability_explanations_and_head_to_head_browser_parity():
    node = shutil.which('node')
    if not node:
        pytest.skip('Node.js required for cross-language explanation parity')
    models = {'ucl':public_model(), **{code:item['model'] for code,item in domestic_models().items()}}
    cases = []
    for code,model in models.items():
        a,b = sorted(model['teams'], key=lambda t: model['teams'][t]['elo'])[-2:]
        first, group = next(iter(model['head_to_head'].items()))
        second = next(iter(group))
        for h,g in [(a,b),(b,a),(first,second),(second,first)]:
            for neutral in (False,True):
                for decisive in (False,True):
                    cases.append([code,h,g,neutral,decisive])
    script = """
    const engine=require(process.argv[1]);
    const {models,cases}=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
    const output=cases.map(([code,h,a,n,d]) => ({expl:engine.explain(models[code],h,a,n,d),h2h:engine.meetings(models[code],h,a)}));
    console.log(JSON.stringify(output));
    """
    path = Path(__file__).resolve().parents[1] / 'web/showcase/prediction.js'
    output = subprocess.run([node,'-e',script,str(path)], input=json.dumps({'models':models,'cases':cases}),
                            capture_output=True, text=True, encoding='utf-8', check=True, timeout=30)
    for (code,h,a,n,d), result in zip(cases,json.loads(output.stdout),strict=True):
        model = models[code]
        x = features(model['teams'][h], model['teams'][a], n)
        # Independent oracle: average marginal contributions over all 5!
        # orderings, not the JavaScript coalition/subset-weight formula.
        def evaluate(values):
            p = predict_probabilities(model['weights'], model['columns'], values)
            return winner_only(p) if d else p
        base = evaluate([1.,0.,0.,0.,0.,0.])
        target = evaluate(x)
        expected = [[0.,0.,0.] for _ in range(5)]
        for order in permutations(range(5)):
            current = [1.,0.,0.,0.,0.,0.]
            prev = base
            for j in order:
                current[j+1] = x[j+1]
                after = evaluate(current)
                for k in range(3):
                    expected[j][k] += (after[k]-prev[k])/120
                prev = after
        expl = result['expl']
        assert expl['reference'] == pytest.approx(base,abs=1e-12)
        assert expl['probabilities'] == pytest.approx(target,abs=1e-12)
        for j,item in enumerate(expl['contributions']):
            assert item['feature'] == model['features'][j+1]
            assert item['values'] == pytest.approx(expected[j],abs=1e-12)
            assert sum(item['values']) == pytest.approx(0,abs=1e-12)
            if n and j==1 or j+1 not in model['columns']:
                assert item['values'] == pytest.approx([0,0,0],abs=1e-12)
        for k in range(3):
            assert base[k]+sum(item['values'][k] for item in expl['contributions']) == pytest.approx(target[k],abs=1e-12)
        if d:
            assert all(item['values'][1]==0 for item in expl['contributions'])
        first,second = sorted((h,a))
        pair = model['head_to_head'].get(first,{}).get(second)
        h2h = result['h2h']
        if pair:
            assert h2h['homeWins'] == pair['a_wins' if h==first else 'b_wins']
            assert h2h['awayWins'] == pair['b_wins' if h==first else 'a_wins']
            assert h2h['homeGoals'] == pair['a_goals' if h==first else 'b_goals']
            assert h2h['awayGoals'] == pair['b_goals' if h==first else 'a_goals']
            assert h2h['draws'] == pair['draws']
            assert h2h['played'] == h2h['homeWins']+h2h['draws']+h2h['awayWins']
        else:
            assert h2h['played'] == 0 and h2h['lastSeen'] is None
