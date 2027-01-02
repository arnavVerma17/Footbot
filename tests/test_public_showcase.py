import hashlib
import json
from pathlib import Path

import pytest
import yaml

from src.public_showcase import OUTPUT_FILES, archive_payload, build, verify


def test_public_showcase_archive_scope_and_history():
    data = archive_payload()
    assert data['license'] == 'CC0-1.0'
    assert len(data['seasons']) == 11 and len(data['clubs']) == 100
    assert data['match_count'] == 1497 == sum(s['summary']['matches'] for s in data['seasons'])
    assert sum(t['titles'] for t in data['titles']) == 11
    latest = data['seasons'][0]
    assert latest['season'] == '2025-26' and latest['summary']['champion'] == 'Paris Saint-Germain'
    assert latest['final']['penalties'] == [4, 3]
    assert len(latest['performance']) == 36 and all(r['played'] == 8 for r in latest['performance'])
    oldest = data['seasons'][-1]
    assert oldest['grouped'] and len({r['group'] for r in oldest['performance']}) == 8
    assert next(item for item in data['titles'] if item['club'] == 'Real Madrid')['titles'] > 0


def test_public_showcase_build_is_deterministic_and_allowlisted(tmp_path):
    first, second = tmp_path / 'one', tmp_path / 'two'
    assert build(first)['ready'] and build(second)['ready']
    assert verify(first)['verified'] and verify(second)['verified']
    assert {p.name for p in first.iterdir()} == OUTPUT_FILES
    for name in OUTPUT_FILES:
        assert (first / name).read_bytes() == (second / name).read_bytes()
    manifest = json.loads((first / 'build-manifest.json').read_text(encoding='utf-8'))
    assert manifest['license'] == 'CC0-1.0'
    assert set(manifest['files']) == OUTPUT_FILES - {'build-manifest.json'}
    for name, details in manifest['files'].items():
        body = (first / name).read_bytes()
        assert details == {'bytes': len(body), 'sha256': hashlib.sha256(body).hexdigest()}
    content = (first / 'archive.js').read_text(encoding='ascii')
    data = json.loads(content.removeprefix('window.FOOTBOT_ARCHIVE=').removesuffix(';\n'))
    assert data['match_count'] == 1497
    assert set(data) == {'schema','source','license','scope','snapshot_sha256','data_as_of','match_count','clubs','seasons','titles','prediction','domestic_predictions','domestic_history'}
    assert data['schema'] == 3
    assert data['prediction']['snapshot_sha256'] == data['snapshot_sha256']
    assert manifest['model_version'] == data['prediction']['version']
    assert set(data['domestic_predictions']) == set(manifest['domestic_models']) == {'en','es','de','it','fr'}
    assert sum(len(x['seasons']) for x in data['domestic_history'].values()) == 24
    with pytest.raises(ValueError):
        build(first)


def test_public_showcase_verifier_rejects_tampered_and_extra_files(tmp_path):
    output = tmp_path / 'site'
    build(output)
    assert verify(output)['verified']
    extra = output / 'unexpected.txt'
    extra.write_text('synthetic extra file', encoding='utf-8')
    with pytest.raises(ValueError, match='Unexpected or missing'):
        verify(output)
    extra.unlink()
    original = (output / 'app.js').read_bytes()
    (output / 'app.js').write_bytes(original + b'\n')
    with pytest.raises(ValueError, match='did not match'):
        verify(output)
    (output / 'app.js').write_bytes(original)
    assert verify(output)['verified']


def test_public_showcase_browser_contract(tmp_path):
    build(tmp_path)
    html = (tmp_path / 'index.html').read_text(encoding='utf-8')
    js = (tmp_path / 'app.js').read_text(encoding='utf-8')
    assert "connect-src 'none'" in html and "script-src 'self'" in html
    assert 'src="app.js"' in html and 'src="archive.js"' in html
    assert 'Browser-only prediction, no live scores or provider data' in html
    assert 'data-inference="server"' not in html and 'server-prediction.js' not in html
    assert 'src="prediction.js"' in html and 'id="pred-neutral"' in html and 'id="prediction-title"' in html
    assert 'id="pred-competition"' in html and 'id="pred-mode"' in html and 'id="pred-draw-card"' in html
    assert 'engine.winnerOnly(standard)' in js and 'pred-draw-card").hidden = decisive' in js
    for identifier in ('pred-explain-outcome','pred-drivers','pred-reference','pred-reliability','pred-team-comparison','pred-h2h','pred-brier'):
        assert f'id="{identifier}"' in html
    for identifier in ('league-code','league-season','league-table-body','league-club','league-venue','league-recent'):
        assert f'id="{identifier}"' in html
    for identifier in ('performance-mode','performance-body','performance-competition','performance-calibration','fixtures-mode'):
        assert f'id="{identifier}"' in html
    assert 'Live forecast accuracy is not measured yet' in html
    assert 'id="fixtures" class="panel" aria-labelledby="fixtures-title" hidden' in html
    assert 'engine.explain(model' in js and 'engine.meetings(model' in js
    assert 'innerHTML' not in js and 'fetch(' not in js and 'XMLHttpRequest' not in js
    assert 'textContent' in js


def test_pages_workflow_is_manual_and_only_uploads_the_verified_bundle():
    path = Path(__file__).resolve().parents[1] / '.github/workflows/pages-showcase.yml'
    workflow = yaml.load(path.read_text(encoding='utf-8'), Loader=yaml.BaseLoader)
    assert set(workflow['on']) == {'workflow_dispatch'}
    assert workflow['on']['workflow_dispatch']['inputs']['publish']['default'] == 'false'
    assert workflow['permissions'] == {}
    build_job, deploy_job = workflow['jobs']['build'], workflow['jobs']['deploy']
    assert build_job['permissions'] == {'contents':'read','actions':'read','pages':'read'}
    assert 'refs/heads/main' in build_job['if'] and 'arnavVerma17/Footbot' in build_job['if']
    steps = build_job['steps']
    assert 'head_sha="$GITHUB_SHA"' in steps[0]['run'] and 'status=success' in steps[0]['run']
    assert steps[0]['if'] == '${{ inputs.publish }}'
    assert '--verify-only --output "$RUNNER_TEMP/footbot-pages"' in steps[5]['run']
    assert 'node --check "$RUNNER_TEMP/footbot-pages/prediction.js"' in steps[5]['run']
    upload = steps[-1]
    assert upload['if'] == '${{ inputs.publish }}'
    assert upload['with']['path'] == '${{ runner.temp }}/footbot-pages'
    assert deploy_job['needs'] == 'build' and 'inputs.publish' in deploy_job['if']
    assert deploy_job['permissions'] == {'contents':'read','pages':'write','id-token':'write'}
    assert deploy_job['environment']['name'] == 'github-pages'
    assert all(len(step['uses'].rsplit('@', 1)[-1]) == 40 for job in (build_job, deploy_job)
               for step in job['steps'] if 'uses' in step)
