"""Security regression checks: explicit routes, literal SQL and Git leak detection."""
import ast
from pathlib import Path
import subprocess

from src import deployment
from src.release_check import git_safety, _blocked_path

ROOT=Path(__file__).resolve().parents[1]


def test_all_api_routes_are_explicitly_classified():
    from app import app
    for route in app.routes:
        if route.path=='/static':
            continue
        if 'GET' in route.methods:
            assert route.path in deployment.LOCAL_GET
        if 'POST' in route.methods:
            assert route.path in deployment.LOCAL_POST
        assert not any(route.path.startswith(p) for p in ('/admin','/login','/signup','/checkout','/orders','/payments','/coupons'))
    assert not any(p.startswith(('/api/live','/api/pipeline','/api/fixtures')) for p in deployment.DEMO_GET|deployment.DEMO_POST)


def test_sql_query_structure_is_static():
    for filename in ('src/fixtures/store.py','src/live/store.py','src/live/pipeline.py'):
        tree=ast.parse((ROOT/filename).read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if not isinstance(node,ast.Call) or not isinstance(node.func,ast.Attribute):
                continue
            if node.func.attr in ('execute','executemany'):
                query=node.args[0]
                assert isinstance(query,ast.Constant) and isinstance(query.value,str) or (
                    isinstance(query,ast.IfExp) and all(isinstance(x,ast.Constant) and isinstance(x.value,str) for x in (query.body,query.orelse))
                ),(filename,node.lineno)
            elif node.func.attr=='executescript':
                assert isinstance(node.args[0],ast.Name) and node.args[0].id=='SCHEMA'


def test_secret_path_policy():
    for name in ('.env.local','web/.env','src/.env.production','web/credentials.json','src/.ssh/id_rsa','data/live/test.sqlite3','models/test.joblib','foo.p12'):
        assert _blocked_path(name)
    assert not _blocked_path('.env.example') and not _blocked_path('web/app.js')


def test_git_scanner_detects_historical_secret_without_printing_value(tmp_path,monkeypatch):
    monkeypatch.delenv('FOOTBALL_DATA_TOKEN',raising=False)
    def git(*args):
        subprocess.run(['git','-c','user.name=Security Test','-c','user.email=security@example.invalid',*args],cwd=tmp_path,check=True,capture_output=True)
    git('init','--quiet')
    (tmp_path/'.gitignore').write_text('.env.local\n',encoding='utf-8')
    (tmp_path/'example.txt').write_text('example\n',encoding='utf-8')
    git('add','.');git('commit','-m','Initial test fixture')
    assert git_safety(tmp_path)['ready']
    # Construct a synthetic signature without committing a literal apparent token
    # to Footbot or using an actual credential.
    (tmp_path/'example.txt').write_text('gh'+'p_'+'A'*36,encoding='utf-8')
    git('add','example.txt');git('commit','-m','Synthetic test fixture')
    (tmp_path/'example.txt').write_text('example\n',encoding='utf-8')
    git('add','example.txt');git('commit','-m','Remove test fixture')
    report=git_safety(tmp_path)
    assert not report['ready']
    assert any(not c['ready'] and 'credential signatures' in c['name'] for c in report['checks'])
