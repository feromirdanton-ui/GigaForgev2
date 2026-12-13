"""Real SQLite, Git and check processes; model authoring is a controlled stub."""
from dataclasses import replace
import os
import sqlite3

import pytest
from gigaforge.evidence_memory import EvidenceMemory, scope_key
from gigaforge import evidence_memory as em
from test_portfolio import project, config, diff, git, command, proposal, m


def scope(**changes):
    fields = dict(repository='/repo', base='a'*40, task='Fix x', context='env-v1',
                  allowed=('src',), checks=[{'argv': ['python','test.py'], 'witness': True}], timeout=10)
    fields.update(changes)
    return scope_key(**fields)


@pytest.mark.parametrize('change', [dict(repository='/another'), dict(base='b'*40),
    dict(task='Fix X'), dict(context='env-v2'), dict(allowed=('other',)),
    dict(checks=[{'argv':['python','test2.py'],'witness':True}]), dict(timeout=11)])
def test_scope_changes_invalidate(change):
    assert scope(**change) != scope()


def test_positive_negative_conflict_and_no_duplicate_count(tmp_path):
    db = tmp_path/'memory.sqlite3'
    with EvidenceMemory(db) as mem:
        k, t, p = scope(), 'a'*40, b'patch'
        mem.remember(k,t,verified=True,receipt='1'*64,patch=p)
        mem.remember(k,t,verified=True,receipt='1'*64,patch=p)
        assert mem.summary(k)['records'] == 1
        assert mem.recall(k)[0].patch == p
        mem.remember(k,t,verified=False,receipt='2'*64)
        assert mem.summary(k) == dict(records=1,positive=0,negative=0,conflicted=1,patch_bytes=0)
        mem.remember(k,t,verified=True,receipt='3'*64,patch=p)
        assert not mem.recall(k) and mem.summary(k)['conflicted'] == 1
        mem.remember(k,'b'*40,verified=False,receipt='4'*64)
        assert mem.summary(k)['negative'] == 1
    with EvidenceMemory(db) as mem:
        assert mem.summary()['records'] == 2
        assert not mem.recall(scope(context='env2'))


def test_bounded_store_and_recall(tmp_path, monkeypatch):
    monkeypatch.setattr(em,'MAX_RECORDS',4)
    monkeypatch.setattr(em,'MAX_PAYLOAD',8)
    with EvidenceMemory(tmp_path/'memory.db') as mem:
        for i in range(8):
            mem.remember(scope(),f'{i:040x}',verified=True,receipt='1'*64,patch=b'abc')
        assert mem.summary() == dict(records=2,positive=2,negative=0,conflicted=0,patch_bytes=6)
        assert len(mem.recall(scope())) == 2


def test_tamper_detected(tmp_path):
    with EvidenceMemory(tmp_path/'memory.db') as mem:
        mem.remember(scope(),'a'*40,verified=True,receipt='1'*64,patch=b'abc')
        with mem.db:
            mem.db.execute('UPDATE evidence_memory_v1 SET patch=?',(b'bad',))
        with pytest.raises(ValueError,match='integrity'):
            mem.recall(scope())


@pytest.mark.skipif(os.name!='posix',reason='POSIX permission test')
def test_private_storage(tmp_path):
    path=tmp_path/'memory.db'
    with EvidenceMemory(path):
        assert path.stat().st_mode & 0o777 == 0o600
    path.chmod(0o644)
    with pytest.raises(ValueError,match='private'):
        EvidenceMemory(path)
    path.chmod(0o600)
    link=tmp_path/'link.db'; link.symlink_to(path)
    with pytest.raises(ValueError,match='private'):
        EvidenceMemory(link)


def memory_cfg(project,tmp_path,**changes):
    values=dict(candidates=1,parallel=1,memory_mode='shadow',memory_path=tmp_path/'memory.db',memory_context='python-local-v1')
    values.update(changes)
    return config(project,tmp_path,**values)


def test_shadow_then_zero_author_replay_and_reverify(project,tmp_path):
    cfg=memory_cfg(project,tmp_path)
    patch=diff(project,'def mul(a,b):\n    return a*b\n')
    first=m.run(cfg,generate=lambda *a: proposal(patch))
    assert first['memory']['before']['records']==0 and first['memory']['after']['positive']==1
    second=m.run(replace(cfg,output=tmp_path/'shadow2'),generate=lambda *a: proposal(patch))
    assert len(second['memory']['hits'])==1 and second['allocated_started']==cfg.budget
    third_cfg=replace(cfg,output=tmp_path/'replay',memory_mode='replay')
    third=m.run(third_cfg,generate=lambda *a: pytest.fail('must not author'))
    assert third['status']=='verified' and third['memory']['reused'] is True
    assert third['allocated_started']==0 and third['reported_tokens_sum']==0
    assert third['resource_envelope']['charged']==0 and third['candidates'][0]['source']=='memory_replay'
    assert (cfg.output/'winner.patch').read_bytes()==(third_cfg.output/'winner.patch').read_bytes()
    assert not git(project,'status','--porcelain')
    result=m.reverify(project,third_cfg.output/'portfolio.json',tmp_path/'reverify',timeout=10)
    assert result['status']=='verified'


def test_replay_scope_change_falls_back(project,tmp_path):
    cfg=memory_cfg(project,tmp_path)
    patch=diff(project,'def mul(a,b):\n    return a*b\n')
    m.run(cfg,generate=lambda *a: proposal(patch))
    next_cfg=replace(cfg,output=tmp_path/'next',memory_mode='replay',memory_context='v2')
    result=m.run(next_cfg,generate=lambda *a: proposal(patch))
    assert not result['memory']['hits'] and result['allocated_started']==cfg.budget
    (project/'protected.py').write_text('x=2\n')
    git(project,'add','.'); git(project,'-c','user.email=test@example.com','-c','user.name=Test','commit','-qm','next')
    result=m.run(replace(cfg,output=tmp_path/'nextbase',memory_mode='replay'),generate=lambda *a: proposal(patch))
    assert not result['memory']['hits'] and result['allocated_started']==cfg.budget


def test_replay_rechecks_changed_external_state_and_quarantines(project,tmp_path):
    marker=tmp_path/'flag'; marker.write_text('old')
    # Baseline regression always passes; witness needs correct result and, on
    # the new external environment, a distinct implementation marker.
    witness=command(f"from calc import mul; from pathlib import Path; assert mul(2,3)==6 and (Path({str(marker)!r}).read_text()=='old' or 'new' in Path('calc.py').read_text())",True)
    cfg=memory_cfg(project,tmp_path,checks=(command('from calc import mul; assert mul(0,0)==0'),witness))
    old=diff(project,'def mul(a,b):\n    return a*b\n')
    new=diff(project,'def mul(a,b):\n    return a*b # new\n')
    m.run(cfg,generate=lambda *a: proposal(old))
    marker.write_text('new')
    result=m.run(replace(cfg,output=tmp_path/'next',memory_mode='replay'),generate=lambda *a: proposal(new))
    assert result['status']=='verified' and result['allocated_started']==cfg.budget
    assert result['memory']['attempts'][0]['status']=='verification_rejected'
    assert result['memory']['after']['conflicted']==1 and result['memory']['after']['positive']==1
    result=m.run(replace(cfg,output=tmp_path/'third',memory_mode='replay'),generate=lambda *a: pytest.fail('must replay new'))
    assert len(result['memory']['hits'])==1 and result['allocated_started']==0


def test_negative_only_and_unknown_not_learned(project,tmp_path):
    cfg=memory_cfg(project,tmp_path)
    bad=diff(project,'def mul(a,b):\n    return 0\n')
    result=m.run(cfg,generate=lambda *a: proposal(bad))
    assert result['memory']['after']['negative']==1 and not result['memory']['hits']
    result=m.run(replace(cfg,output=tmp_path/'unknown'),generate=lambda *a: proposal(bad,tokens=None))
    assert result['memory']['after']['records']==1
    # Nonstandard exit is not evidence of semantic failure.
    uncertain=replace(cfg,output=tmp_path/'uncertain',checks=(command('pass'),command('from calc import mul; raise SystemExit(1 if mul(2,3)==5 else 2)',True)))
    result=m.run(uncertain,generate=lambda *a: proposal(bad))
    assert result['memory']['after']['records']==0 and result['memory']['errors']


def test_corrupt_memory_is_fail_soft(project,tmp_path):
    cfg=memory_cfg(project,tmp_path)
    patch=diff(project,'def mul(a,b):\n    return a*b\n')
    m.run(cfg,generate=lambda *a: proposal(patch))
    with sqlite3.connect(cfg.memory_path) as db:
        db.execute('UPDATE evidence_memory_v1 SET patch=?',(b'bad',))
    result=m.run(replace(cfg,output=tmp_path/'next',memory_mode='replay'),generate=lambda *a: proposal(patch))
    assert result['status']=='verified' and result['memory']['errors'] and result['allocated_started']==cfg.budget


@pytest.mark.parametrize('changes', [dict(memory_context=None),dict(memory_path=None),dict(matrix_training=True),
    dict(memory_mode='replay',exhaustive=True),dict(memory_mode='replay',scheduler='adaptive'),dict(memory_mode='off')])
def test_incompatible_modes(project,tmp_path,changes):
    with pytest.raises(ValueError):
        m.run(memory_cfg(project,tmp_path,**changes))


def test_memory_no_witness_or_inside_repo(project,tmp_path):
    with pytest.raises(ValueError,match='witness'):
        m.run(memory_cfg(project,tmp_path,checks=(command('pass'),)))
    with pytest.raises(ValueError,match='outside'):
        m.run(memory_cfg(project,tmp_path,memory_path=project/'memory.db'))


def test_forged_hash_cannot_bypass_current_allowlist(project,tmp_path):
    cfg=memory_cfg(project,tmp_path)
    good=diff(project,'def mul(a,b):\n    return a*b\n')
    original=m.run(cfg,generate=lambda *a: proposal(good))
    malicious=diff(project,'x=99\n','protected.py').encode()
    from hashlib import sha256
    with sqlite3.connect(cfg.memory_path) as db:
        db.execute('UPDATE evidence_memory_v1 SET patch=?,patch_sha=?',
                   (malicious,sha256(malicious).hexdigest()))
    result=m.run(replace(cfg,output=tmp_path/'next',memory_mode='replay'),generate=lambda *a: proposal(good))
    assert result['status']=='verified' and not result['memory']['reused']
    assert result['memory']['attempts'][0]['status']=='error'
    assert result['allocated_started']==cfg.budget
    assert (project/'protected.py').read_text()=='x = 1\n'


def test_memory_cannot_skip_baseline_gate(project,tmp_path):
    cfg=memory_cfg(project,tmp_path,checks=(command('raise SystemExit(2)'),command('raise SystemExit(1)',True)))
    result=m.run(cfg,generate=lambda *a: pytest.fail('must not author'))
    assert result['status']=='baseline_rejected' and not cfg.memory_path.exists()


def test_recall_limit_and_deterministic_preference(tmp_path):
    with EvidenceMemory(tmp_path/'memory.db') as mem:
        for i in range(6):
            mem.remember(scope(),f'{i:040x}',verified=True,receipt='1'*64,patch=b'x'*(6-i))
        hints=mem.recall(scope())
        assert [len(h.patch) for h in hints]==[1,2,3]
