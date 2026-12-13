"""Real Git transaction tests, including independently executed checks."""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import subprocess
import sys

import pytest
from gigaforge import transactions as m
from gigaforge import portfolio as p


def git(repo, *args):
    return subprocess.check_output(['git', *args], cwd=repo).decode().strip()


def commit(repo, message='base'):
    git(repo, 'add', '.')
    git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@local', 'commit', '-qm', message)
    return git(repo, 'rev-parse', 'HEAD')


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / 'repo'; root.mkdir()
    git(root, 'init', '-q')
    git(root, 'config', 'core.autocrlf', 'false')
    (root/'a.py').write_text('x = 0\n')
    (root/'b.py').write_text('y = 0\n')
    commit(root)
    return root


def check(code, witness=False):
    return m.Check((sys.executable, '-B', '-c', code), witness)


def fragment(repo, name, filename, content, allowed=None):
    file = repo / filename
    old = file.read_bytes()
    try:
        file.write_text(content)
        patch = subprocess.check_output(['git', 'diff', '--', filename], cwd=repo)
    finally:
        file.write_bytes(old)
    return m.Fragment(name, patch, allowed or (filename,), hashlib.sha256(patch).hexdigest())


def tx(repo, tmp_path, **kwargs):
    vals = dict(repo=repo, output=tmp_path/'out', name='proposal', base=git(repo,'rev-parse','HEAD'),
                task='Set both values', allowed=('a.py','b.py'),
                checks=(check('from a import x; from b import y; assert x == y'),
                        check('from a import x; from b import y; assert x == y == 1', True)),
                fragments=(fragment(repo,'a','a.py','x = 1\n'), fragment(repo,'b','b.py','y = 1\n')), timeout=10)
    vals.update(kwargs)
    return m.Transaction(**vals)


def refs(repo):
    return git(repo,'for-each-ref','--format=%(refname)',m.PREFIX)


def test_composed_tree_and_publication(repo,tmp_path):
    t=tx(repo,tmp_path)
    result=m.run(t,publish=True)
    assert result['status']=='published'
    assert git(repo,'rev-parse',result['ref'])==result['commit']
    assert git(repo,'rev-parse','HEAD')==t.base
    assert git(repo,'status','--porcelain')==''
    assert git(repo,'show',result['ref']+':a.py')=='x = 1'
    assert git(repo,'show',result['ref']+':b.py')=='y = 1'
    assert (repo/'a.py').read_text()=='x = 0\n'
    assert result['fragments'][0]['after_tree']==result['fragments'][1]['before_tree']
    assert result['evidence_vm']['schema']=='gf-evm-acceptance-v1'
    assert m.inspect(repo,t.output/'transaction.json')['status']=='observed_published'
    assert not (repo/'.git/FETCH_HEAD').exists()


def test_stage_only(repo,tmp_path):
    t=tx(repo,tmp_path)
    assert m.run(t)['status']=='verified'
    assert not refs(repo)
    assert git(repo,'status','--porcelain')==''


def test_composition_failure_no_publication(repo,tmp_path):
    t=tx(repo,tmp_path)
    t=replace(t,fragments=(t.fragments[0],fragment(repo,'b','b.py','y = 2\n')))
    assert m.run(t,publish=True)['status']=='verification_rejected'
    assert not refs(repo)


def test_baseline_failure(repo,tmp_path):
    t=tx(repo,tmp_path,checks=(check('raise SystemExit(2)'),))
    assert m.run(t,publish=True)['status']=='baseline_rejected'
    assert not refs(repo)


def test_scope_violation(repo,tmp_path):
    t=tx(repo,tmp_path)
    t=replace(t,fragments=(replace(t.fragments[0],allowed=('b.py',)),))
    with pytest.raises(ValueError,match='assigned scope'):
        m.run(t,publish=True)
    assert not refs(repo)
    assert git(repo,'status','--porcelain')==''


def test_digest_violation(repo,tmp_path):
    t=tx(repo,tmp_path)
    with pytest.raises(ValueError,match='integrity'):
        m.run(replace(t,fragments=(replace(t.fragments[0],sha256='0'*64),)),publish=True)
    assert not t.output.exists()


def test_stale_base(repo,tmp_path):
    t=tx(repo,tmp_path)
    (repo/'a.py').write_text('x = 2\n'); commit(repo,'next')
    with pytest.raises(ValueError,match='HEAD differs'):
        m.run(t,publish=True)
    assert not t.output.exists()


def test_head_moves_at_publication(repo,tmp_path,monkeypatch):
    t=tx(repo,tmp_path)
    original=m._publish_ref
    def move(repo,ref,base,oid):
        (repo/'a.py').write_text('x = 2\n'); commit(repo,'next')
        original(repo,ref,base,oid)
    monkeypatch.setattr(m,'_publish_ref',move)
    with pytest.raises(RuntimeError,match='update-ref'):
        m.run(t,publish=True)
    assert not refs(repo)
    assert m.inspect(repo,t.output/'transaction.json')['status']=='not_observed'


def test_existing_ref_not_overwritten(repo,tmp_path):
    t=tx(repo,tmp_path)
    git(repo,'update-ref',m.PREFIX+t.name,t.base)
    with pytest.raises(RuntimeError,match='update-ref'):
        m.run(t,publish=True)
    assert git(repo,'rev-parse',m.PREFIX+t.name)==t.base
    assert m.inspect(repo,t.output/'transaction.json')['status']=='conflict'


def test_symbolic_ref_not_overwritten(repo,tmp_path):
    t=tx(repo,tmp_path)
    branch=git(repo,'symbolic-ref','HEAD')
    git(repo,'symbolic-ref',m.PREFIX+t.name,branch)
    with pytest.raises(RuntimeError,match='update-ref'):
        m.run(t,publish=True)
    assert git(repo,'symbolic-ref',m.PREFIX+t.name)==branch
    assert git(repo,'rev-parse','HEAD')==t.base


def test_unknown_after_successful_update(repo,tmp_path,monkeypatch):
    t=tx(repo,tmp_path)
    original=m._publish_ref
    def interrupted(*args):
        original(*args)
        raise KeyboardInterrupt()
    monkeypatch.setattr(m,'_publish_ref',interrupted)
    with pytest.raises(KeyboardInterrupt):
        m.run(t,publish=True)
    assert json.loads((t.output/'transaction.json').read_text())['status']=='publication_unknown'
    assert m.inspect(repo,t.output/'transaction.json')['status']=='observed_published'


def test_concurrent_same_ref(repo,tmp_path):
    t=tx(repo,tmp_path)
    def attempt(task):
        try: return m.run(task,publish=True)['status']
        except RuntimeError: return 'rejected'
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(attempt,(t,replace(t,output=tmp_path/'out2'))))
    assert sorted(results)==['published','rejected']
    assert git(repo,'rev-parse','HEAD')==t.base


def test_same_file_disjoint_hunks_rejected(repo,tmp_path):
    old=''.join(f'x{i} = 0\n' for i in range(40))
    (repo/'a.py').write_text(old); commit(repo,'long')
    a=fragment(repo,'a','a.py',old.replace('x0 = 0','x0 = 1'))
    b=fragment(repo,'b','a.py',old.replace('x39 = 0','x39 = 1'))
    t=tx(repo,tmp_path,fragments=(a,b))
    with pytest.raises(ValueError,match='overlapping'):
        m.run(t,publish=True)
    assert not refs(repo)


def test_check_modifies_tree_rejected(repo,tmp_path):
    t=tx(repo,tmp_path,checks=(check("from pathlib import Path; Path('a.py').write_text('x = 3')"),))
    assert m.run(t,publish=True)['status']=='baseline_rejected'
    assert not refs(repo)


def test_portfolio_adapter(repo,tmp_path):
    t=tx(repo,tmp_path)
    cfg=p.Config(repo,tmp_path/'portfolio','Set both values',100,1,1,t.allowed,t.checks,10)
    patch=b''.join(f.patch for f in t.fragments).decode()
    report=p.run(cfg,generate=lambda *a: dict(execution={'returncode':0,'timeout':False},accepted=True,status='succeeded',tokens=10,diff=patch))
    assert report['status']=='verified'
    loaded=m.from_portfolio(repo,cfg.output/'portfolio.json',t.output,t.name,10)
    assert m.run(loaded,publish=True)['status']=='published'
    assert m.inspect(repo,t.output/'transaction.json')['status']=='observed_published'


def test_dirty_checkout_is_not_modified(repo,tmp_path):
    t=tx(repo,tmp_path)
    (repo/'a.py').write_text('user unsaved\n')
    assert m.run(t,publish=True)['status']=='published'
    assert (repo/'a.py').read_text()=='user unsaved\n'


def test_reject_duplicate_fragment_ids(repo,tmp_path):
    t=tx(repo,tmp_path)
    with pytest.raises(ValueError,match='duplicate fragment'):
        m.run(replace(t,fragments=(t.fragments[0],replace(t.fragments[1],name='a'))))


def test_manifest_cli(repo,tmp_path):
    t=tx(repo,tmp_path)
    manifest=tmp_path/'input.json'
    for f in t.fragments: (tmp_path/(f.name+'.patch')).write_bytes(f.patch)
    manifest.write_text(json.dumps(dict(schema='gf-transaction-input-v1',base=t.base,task=t.task,allowed=t.allowed,
        checks=[dict(argv=c.argv,witness=c.witness) for c in t.checks],fragments=[dict(name=f.name,patch=f.name+'.patch',allowed=f.allowed,sha256=f.sha256) for f in t.fragments])))
    args=['compose','--repo',str(repo),'--out',str(t.output),'--name',t.name,'--manifest',str(manifest),'--trust-checks','--publish']
    assert m.main(args)==0
    assert m.main(['inspect','--repo',str(repo),'--report',str(t.output/'transaction.json')])==0


def test_source_subdirectory_rejected(repo,tmp_path):
    t=tx(repo,tmp_path)
    (repo/'sub').mkdir()
    with pytest.raises(ValueError,match='repository root'):
        m.run(replace(t,repo=repo/'sub'))
    assert not t.output.exists()


def test_bad_scope_shape_rejected(repo,tmp_path):
    t=tx(repo,tmp_path)
    with pytest.raises(ValueError,match='string array'):
        m.run(replace(t,allowed='a.py'))


def test_actual_process_death_after_ref_update(repo,tmp_path):
    # Persist an intent and crash after real Git publication, before completion.
    t=tx(repo,tmp_path)
    manifest=tmp_path/'crash-input.json'
    for f in t.fragments: (tmp_path/(f.name+'.patch')).write_bytes(f.patch)
    manifest.write_text(json.dumps(dict(schema='gf-transaction-input-v1',base=t.base,task=t.task,allowed=t.allowed,
        checks=[dict(argv=c.argv,witness=c.witness) for c in t.checks],fragments=[dict(name=f.name,patch=f.name+'.patch',allowed=f.allowed,sha256=f.sha256) for f in t.fragments])))
    code='''import os,sys
from pathlib import Path
from gigaforge import transactions as m
original=m._publish_ref
def crash(*a):
    original(*a)
    os._exit(77)
m._publish_ref=crash
m.run(m.from_manifest(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]),'proposal',10),publish=True)
'''
    proc=subprocess.run([sys.executable,'-c',code,str(repo),str(manifest),str(t.output)],timeout=60)
    assert proc.returncode==77
    record=json.loads((t.output/'transaction.json').read_text())
    assert record['status']=='publication_intent'
    assert m.inspect(repo,t.output/'transaction.json')['status']=='observed_published'
    assert git(repo,'rev-parse','HEAD')==t.base
