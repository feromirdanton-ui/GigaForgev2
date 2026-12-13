"""Real Git and subprocess verification; only model authoring is injected."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

path = Path(__file__).resolve().parents[2] / 'gigaforge/portfolio.py'
spec = importlib.util.spec_from_file_location('gf_offline_portfolio', path)
m = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = m
spec.loader.exec_module(m)


def git(repo, *args):
    return subprocess.check_output(['git', *args], cwd=repo)


@pytest.fixture
def project(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    git(repo, 'init', '-q')
    git(repo, 'config', 'core.autocrlf', 'false')
    (repo / 'calc.py').write_text('def mul(a, b):\n    return a + b\n')
    (repo / 'protected.py').write_text('x = 1\n')
    git(repo, 'add', '.')
    git(repo, '-c', 'user.email=test@example.com', '-c', 'user.name=Test', 'commit', '-qm', 'base')
    return repo


def command(code, witness=False):
    return m.Check((sys.executable, '-B', '-c', code), witness)


def config(project, tmp_path, **kwargs):
    values = dict(repo=project, output=tmp_path / 'result', task='Fix multiplication',
                  budget=1000, candidates=3, parallel=2, allowed=('calc.py',),
                  checks=(command('from calc import mul; assert mul(0, 0) == 0'),
                          command('from calc import mul; assert mul(2, 3) == 6', True)),
                  timeout=10, exhaustive=False)
    values.update(kwargs)
    return m.Config(**values)


def diff(project, content, filename='calc.py'):
    p = project / filename
    old = p.read_bytes()
    try:
        p.write_text(content)
        return git(project, 'diff', '--', filename).decode()
    finally:
        p.write_bytes(old)


def proposal(patch, tokens=10, **kwargs):
    return dict(execution={'returncode': 0, 'timeout': False}, accepted=True,
                status='succeeded', tokens=tokens, diff=patch, **kwargs)


def test_exact_allocation():
    assert m.allocations(11, 3) == [4, 4, 3]
    with pytest.raises(ValueError):
        m.allocations(2, 3)


def test_real_git_witness_and_dedup(project, tmp_path):
    cfg = config(project, tmp_path)
    good = diff(project, 'def mul(a, b):\n    return a * b\n')
    calls = []
    def generate(c, base, index, cap, directory):
        calls.append((index, cap))
        return proposal(good)
    result = m.run(cfg, generate=generate)
    assert result['status'] == 'verified'
    assert [r['status'] for r in result['candidates']] == ['verified', 'duplicate']
    assert result['winner'] == 0 and result['allocated_started'] == 667
    assert sorted(calls) == [(0, 334), (1, 333)]
    assert (cfg.output / 'winner.patch').is_file()
    assert not git(project, 'status', '--porcelain')
    assert (project / 'calc.py').read_text().endswith('a + b\n')
    assert json.loads((cfg.output / 'portfolio.json').read_text()) == result
    assert result['baseline'][1]['expected'] == 1
    assert result['candidates'][0]['checks'][1]['expected'] == 0


def test_failed_witness_and_scope_rejection(project, tmp_path):
    cfg = config(project, tmp_path, exhaustive=True)
    bad = diff(project, 'def mul(a, b):\n    return 0\n')
    protected = diff(project, 'x = 2\n', 'protected.py')
    good = diff(project, 'def mul(a, b):\n    return a * b\n')
    result = m.run(cfg, generate=lambda c,b,i,cap,d: proposal([bad, protected, good][i]))
    assert [r['status'] for r in result['candidates']] == ['verification_rejected', 'error', 'verified']
    assert 'allowlist' in result['candidates'][1]['error']
    assert result['winner'] == 2


def test_baseline_failure_prevents_authoring(project, tmp_path):
    cfg = config(project, tmp_path, checks=(command('raise SystemExit(2)'),))
    result = m.run(cfg, generate=lambda *a: pytest.fail('must not generate'))
    assert result['status'] == 'baseline_rejected' and result['allocated_started'] == 0
    assert not (cfg.output / 'winner.patch').exists()


def test_already_passing_witness_rejected(project, tmp_path):
    cfg = config(project, tmp_path, checks=(command('pass'), command('pass', True)))
    assert m.run(cfg, generate=lambda *a: pytest.fail('must not generate'))['status'] == 'baseline_rejected'


def test_unverified_usage_cannot_win(project, tmp_path):
    cfg = config(project, tmp_path, candidates=2, exhaustive=True)
    good = diff(project, 'def mul(a, b):\n    return a * b\n')
    result = m.run(cfg, generate=lambda c,b,i,cap,d: proposal(good, [None, cap+1][i]))
    assert [r['status'] for r in result['candidates']] == ['usage_unverified'] * 2
    assert result['status'] == 'no_verified_candidate'


def test_check_that_changes_tracked_source_rejected(project, tmp_path):
    cfg = config(project, tmp_path, checks=(command("from pathlib import Path; Path('calc.py').write_text('bad')"),))
    result = m.run(cfg, generate=lambda *a: pytest.fail('must not generate'))
    assert result['status'] == 'baseline_rejected'
    assert result['baseline'][0]['intact'] is False


def test_dirty_repository_fails_before_output(project, tmp_path):
    (project / 'calc.py').write_text('dirty')
    cfg = config(project, tmp_path)
    with pytest.raises(ValueError, match='local changes'):
        m.run(cfg)
    assert not cfg.output.exists()


@pytest.mark.parametrize('bad', ['.', '../other', '/tmp', '.git/config', '.gigaforge', 'src/../other', 'a\\b'])
def test_bad_allowlist(project, tmp_path, bad):
    with pytest.raises(ValueError, match='invalid allowed path'):
        m._validate(config(project, tmp_path, allowed=(bad,)))


def test_generation_adapter_uses_existing_pipeline(project, tmp_path, monkeypatch):
    cfg = config(project, tmp_path)
    directory = tmp_path / 'candidate'
    directory.mkdir()
    def execute(argv, cwd, log, timeout, env):
        assert argv[:4] == [sys.executable, '-m', 'gigaforge.cli', 'run']
        assert '--no-cache' in argv and '--no-dashboard' in argv
        assert argv[argv.index('--budget')+1] == '123'
        assert 'Localize the root cause' in argv[4]
        assert cwd != project and env['GIGAFORGE_DB_PATH'].startswith(str(cwd))
        Path(argv[argv.index('--report-out')+1]).write_text(json.dumps(dict(accepted=True,status='succeeded',tokens=7,diff='patch')))
        return {'returncode': 0, 'timeout': False}
    monkeypatch.setattr(m, '_execute', execute)
    result = m._generate(cfg, git(project,'rev-parse','HEAD').decode().strip(), 0, 123, directory)
    assert result['tokens'] == 7 and result['diff'] == 'patch'


def test_real_timeout(tmp_path):
    result = m._execute([sys.executable,'-c','import time; time.sleep(20)'], tmp_path, tmp_path/'log', 1)
    assert result['timeout'] and result['seconds'] < 10


def test_model_free_reverification_and_tamper_detection(project, tmp_path):
    cfg = config(project, tmp_path, candidates=1, parallel=1)
    good = diff(project, 'def mul(a, b):\n    return a * b\n')
    result = m.run(cfg, generate=lambda *a: proposal(good))
    assert result['status'] == 'verified'
    # Advance source HEAD; replay must still use the recorded base commit.
    (project / 'protected.py').write_text('x = 2\n')
    git(project, 'add', '.')
    git(project, '-c', 'user.email=test@example.com', '-c', 'user.name=Test', 'commit', '-qm', 'next')
    replay = m.reverify(project, cfg.output/'portfolio.json', tmp_path/'replay', timeout=10)
    assert replay['status'] == 'verified' and replay['model_calls'] == 0
    assert replay['base'] == result['base']
    assert not git(project, 'status', '--porcelain')
    (cfg.output/'winner.patch').write_bytes(b'tampered')
    with pytest.raises(ValueError, match='integrity'):
        m.reverify(project, cfg.output/'portfolio.json', tmp_path/'bad-replay')
    assert not (tmp_path/'bad-replay').exists()


def test_exhaustive_selects_smallest_verified_patch(project, tmp_path):
    cfg = config(project, tmp_path, candidates=2, exhaustive=True)
    verbose = diff(project, 'def mul(a, b):\n    # Compute the product of two values.\n    return a * b\n')
    minimal = diff(project, 'def mul(a, b):\n    return a * b\n')
    result = m.run(cfg, generate=lambda c,b,i,cap,d: proposal([verbose, minimal][i]))
    assert [r['status'] for r in result['candidates']] == ['verified', 'verified']
    assert result['winner'] == 1


def test_reported_overrun_blocks_next_batch(project,tmp_path):
    cfg=config(project,tmp_path,budget=100,candidates=2,parallel=1,exhaustive=True)
    calls=[]
    def generate(c,b,i,cap,d):
        calls.append(i)
        return proposal('',tokens=cap+1)
    result=m.run(cfg,generate=generate)
    assert calls==[0]
    assert result['stop_reason']=='resource_envelope_exhausted'
    assert result['resource_envelope']['charged']==51
    assert result['resource_envelope']['remaining']==49


def test_failed_author_retains_full_reservation(project,tmp_path):
    cfg=config(project,tmp_path,budget=100,candidates=1,parallel=1)
    def generate(*args): raise RuntimeError('uncertain provider result')
    result=m.run(cfg,generate=generate)
    assert result['resource_envelope']['charged']==100
    assert result['resource_envelope']['claims'][0]['status']=='pending'


def test_native_journal_isolated_per_author(tmp_path,monkeypatch):
    monkeypatch.setenv('GIGAFORGE_NATIVE_JOURNAL','/some/shared/journal.sqlite3')
    assert m._author_env(tmp_path)['GIGAFORGE_NATIVE_JOURNAL']==str(tmp_path/'.gigaforge/forgeflow.sqlite3')


def scheduler_history(cells, n=16):
    from gigaforge.neuroscheduler import History, SCHEMA, strategy_digest
    digest = strategy_digest(m.STRATEGIES)
    return History.parse(json.dumps(dict(schema=SCHEMA, context='fixture-v1', strategy_digest=digest,
        tasks=[f'train-{i}' for i in range(n)], cells=[dict(strategy=a, budget=b,
        verified=[i in wins for i in range(n)]) for (a,b),wins in cells.items()])).encode(),
        context='fixture-v1', strategies=digest)


@pytest.mark.parametrize('mode, first', [('shadow', 0), ('adaptive', 1)])
def test_scheduler_changes_only_active_admission(project, tmp_path, mode, first):
    history = scheduler_history({(0,100):{0},(0,50):{0},(1,100):set(range(8)),(1,150):set(range(16))})
    cfg = config(project,tmp_path,budget=200,candidates=2,parallel=1,scheduler=mode,
                 scheduler_history=history,scheduler_task_id='holdout-1')
    good = diff(project,'def mul(a, b):\n    return a * b\n')
    calls=[]
    def generate(c,b,i,cap,d):
        calls.append((i,cap))
        return proposal(good)
    result=m.run(cfg,generate=generate)
    assert calls == [(first, 150 if first==1 else 100)]
    assert result['winner']==first and result['status']=='verified'
    assert result['scheduler']['decisions'][0]['plan'][0] == {'strategy':1,'budget':150}
    assert result['resource_envelope']['charged']==calls[0][1]
    assert m.reverify(project,cfg.output/'portfolio.json',tmp_path/'replay')['status']=='verified'


def test_scheduler_unknown_outcome_disables_conditioning(project,tmp_path):
    history=scheduler_history({(0,100):set(range(16)),(1,100):set(range(8)),(2,100):set(range(8,16))})
    cfg=config(project,tmp_path,budget=300,candidates=3,parallel=1,scheduler='adaptive',
               scheduler_history=history,scheduler_task_id='holdout-1')
    good=diff(project,'def mul(a, b):\n    return a * b\n')
    calls=[]
    def generate(c,b,i,cap,d):
        calls.append(i)
        if i==0: raise RuntimeError('uncertain provider outcome')
        return proposal(good)
    result=m.run(cfg,generate=generate)
    assert calls==[0,1] and result['winner']==1
    assert result['scheduler']['decisions'][1]['conditioning_valid'] is False
    assert result['resource_envelope']['charged']==200
    assert result['resource_envelope']['claims'][0]['status']=='pending'


def test_scheduler_definite_failure_conditions_next_batch(project,tmp_path):
    history=scheduler_history({(0,100):set(range(16)),(1,100):set(range(8)),(2,100):set(range(8,16))},n=24)
    cfg=config(project,tmp_path,budget=300,candidates=3,parallel=1,scheduler='adaptive',
               scheduler_history=history,scheduler_task_id='holdout-1')
    good=diff(project,'def mul(a, b):\n    return a * b\n')
    bad=diff(project,'def mul(a, b):\n    return 0\n')
    result=m.run(cfg,generate=lambda c,b,i,cap,d: proposal(bad if i==0 else good))
    assert result['candidates'][0]['status']=='verification_rejected'
    assert result['scheduler']['decisions'][1]['conditioned_on']==[[0,100]]
    assert result['scheduler']['decisions'][1]['comparable_tasks']==8
    assert result['scheduler']['decisions'][1]['conditioning_valid'] is True


def test_scheduler_rejects_training_leak_before_execution(project,tmp_path):
    history=scheduler_history({(0,100):{0}})
    cfg=config(project,tmp_path,budget=100,candidates=1,parallel=1,scheduler='adaptive',
               scheduler_history=history,scheduler_task_id='train-0')
    with pytest.raises(ValueError,match='absent from its training'):
        m.run(cfg,generate=lambda *a: pytest.fail('must not generate'))
    assert not cfg.output.exists()


def test_training_mode_independently_verifies_duplicate_trees(project,tmp_path):
    cfg=config(project,tmp_path,budget=200,candidates=2,parallel=1,exhaustive=True,
               matrix_training=True,scheduler_context='fixture',scheduler_task_id='train-1')
    good=diff(project,'def mul(a, b):\n    return a * b\n')
    result=m.run(cfg,generate=lambda *a: proposal(good))
    assert [r['status'] for r in result['candidates']]==['verified','verified']
    assert all(len(r['checks'])==2 for r in result['candidates'])
    assert result['scheduler']['matrix_training'] is True
    assert result['scheduler']['context']=='fixture'


def test_training_mode_requires_exhaustive(project,tmp_path):
    cfg=config(project,tmp_path,matrix_training=True,scheduler_context='fixture',scheduler_task_id='train-1')
    with pytest.raises(ValueError,match='matrix training requires'):
        m.run(cfg)
    assert not cfg.output.exists()


def test_training_reports_build_real_paired_matrix(project,tmp_path):
    from gigaforge.neuroscheduler import build_history, History, strategy_digest
    good=diff(project,'def mul(a, b):\n    return a * b\n')
    bad=diff(project,'def mul(a, b):\n    return 0\n')
    reports=[]
    for i in range(8):
        cfg=config(project,tmp_path,output=tmp_path/f'training-{i}',task=f'fixture task {i}',
                   budget=100,candidates=1,parallel=1,exhaustive=True,matrix_training=True,
                   scheduler_context='fixture',scheduler_task_id=f'train-{i}')
        m.run(cfg,generate=lambda *a: proposal(good if i%2==0 else bad))
        reports.append((cfg.output/'portfolio.json').read_bytes())
    digest=strategy_digest(m.STRATEGIES)
    raw=build_history(reports,context='fixture',strategies=digest)
    h=History.parse(raw,context='fixture',strategies=digest)
    assert len(h.tasks)==8 and h.cells[0].wins.bit_count()==4


def test_evm_portfolio_receipt_detects_contract_tamper(project,tmp_path):
    cfg=config(project,tmp_path,candidates=1,parallel=1)
    good=diff(project,'def mul(a, b):\n    return a * b\n')
    result=m.run(cfg,generate=lambda *args:proposal(good))
    receipt=result['evidence_vm']; assert receipt['schema']=='gf-evm-acceptance-v1'
    replay=m.reverify(project,cfg.output/'portfolio.json',tmp_path/'replayed',timeout=10)
    assert replay['evidence_vm']==receipt
    result['task']='different task'
    (cfg.output/'portfolio.json').write_text(json.dumps(result))
    with pytest.raises(ValueError,match='receipt mismatch'):
        m.reverify(project,cfg.output/'portfolio.json',tmp_path/'tampered',timeout=10)
    assert not (tmp_path/'tampered').exists()
