import asyncio
import hashlib
import json
from dataclasses import asdict, replace
from types import SimpleNamespace

import pytest
from gigaforge import hypothesis as h
from gigaforge.cognitive_body import CACHEABLE_TOOLS, READ_ONLY_TOOLS
from gigaforge.evolution import Genome, fingerprint


def matrix(limit=2):
    return {'hypotheses':['A','B','C','D'], 'limit':limit, 'probes':[
        {'id':'weak','path':'weak.py','literal':'alpha','present':['A']},
        {'id':'split','path':'split.py','literal':'enabled','present':['A','B']},
        {'id':'ab','path':'ab.py','literal':'alpha','present':['A']},
        {'id':'cd','path':'cd.py','literal':'gamma','present':['C']},
    ]}


def seed(root):
    for name,value in [('weak','no'),('split','enabled'),('ab','no'),('cd','gamma')]:
        (root/f'{name}.py').write_text(value)


def evaluate(root, obj):
    return h.evaluate(root,h.parse(json.dumps(obj)))


def test_minimax_selects_balanced_then_conditioned_probe(tmp_path):
    seed(tmp_path)
    result=evaluate(tmp_path,matrix())
    assert result['status']=='one_consistent' and result['remaining']==['B']
    assert [r['id'] for r in result['observations']]==['split','weak']
    assert result['observations'][0]['worst_case_eliminations']==2
    assert result['excluded']==['A','C','D']
    assert result['observations'][0]['sha256']==hashlib.sha256(b'enabled').hexdigest()
    assert result['untried']==['ab','cd']


def test_budget_preserves_ambiguity(tmp_path):
    seed(tmp_path); result=evaluate(tmp_path,matrix(1))
    assert result['remaining']==['A','B'] and result['status']=='probe_limit'
    assert result['attempted']==1


def test_nondiscriminating_predicates_not_sampled(tmp_path,monkeypatch):
    m=matrix();m['probes']=[dict(m['probes'][0],present=m['hypotheses'])]
    def fail(*a,**k): raise AssertionError('must not read')
    monkeypatch.setattr(h,'sample_regular_text',fail)
    result=evaluate(tmp_path,m)
    assert result['status']=='no_discriminator' and result['attempted']==0
    assert result['remaining']==m['hypotheses']


@pytest.mark.parametrize('bad',['missing','stale','oversize','binary','invalid_utf8','symlink','fifo'])
def test_unavailable_never_eliminates(tmp_path,bad):
    import os
    seed(tmp_path);m=matrix(1);p=tmp_path/'split.py'
    if bad=='missing':p.unlink()
    elif bad=='stale':m['probes'][1]['sha256']='a'*64
    elif bad=='oversize':p.write_bytes(b'x'*(h.MAX_FILE_BYTES+1))
    elif bad=='binary':p.write_bytes(b'enabled\x00')
    elif bad=='invalid_utf8':p.write_bytes(b'\xffenabled')
    elif bad=='symlink':
        p.unlink()
        try:
            p.symlink_to(tmp_path/'cd.py')
        except (OSError, NotImplementedError):
            pytest.skip('no symlink support')
    elif bad=='fifo':
        if not hasattr(os,'mkfifo'):pytest.skip('no FIFO on platform')
        p.unlink();os.mkfifo(p)
    result=evaluate(tmp_path,m)
    assert result['status']=='incomplete' and result['excluded']==[]
    assert result['remaining']==m['hypotheses']
    assert result['observations'][0]['status']==('stale' if bad=='stale' else 'unavailable')


def test_pinned_current_literal_and_byte_identity(tmp_path):
    seed(tmp_path);m=matrix(1);m['probes'][1]['sha256']=hashlib.sha256(b'enabled').hexdigest()
    assert evaluate(tmp_path,m)['remaining']==['A','B']
    (tmp_path/'split.py').write_bytes(b'enabled\r\n')
    assert evaluate(tmp_path,m)['excluded']==[]


def test_changed_snapshot_discards_all_eliminations(tmp_path,monkeypatch):
    seed(tmp_path); real=h.sample_regular_text
    def read(root,path,*a,**k):
        value=real(root,path,*a,**k)
        if path=='weak.py':(root/'split.py').write_text('changed')
        return value
    monkeypatch.setattr(h,'sample_regular_text',read)
    result=evaluate(tmp_path,matrix())
    assert result['status']=='snapshot_changed' and result['remaining']==matrix()['hypotheses']
    assert result['excluded']==[] and result['observations']==[]


def test_same_file_sampled_once(tmp_path,monkeypatch):
    seed(tmp_path);m=matrix();m['probes'][0]['path']='split.py';real=h.sample_regular_text;calls=[]
    def read(root,path,*a,**k):
        calls.append(path);return real(root,path,*a,**k)
    monkeypatch.setattr(h,'sample_regular_text',read)
    assert evaluate(tmp_path,m)['remaining']==['B'] and calls==['split.py']


@pytest.mark.parametrize('path',['../x.py','/tmp/x.py','x/../y.py','.git/config.py','.env.example','.hidden/a.py','secrets/x.py','a/credentials.json','a.pem','a\\x.py','C:/x.py','a//x.py','a/./x.py'])
def test_forbidden_paths_reject_entire_plan(path):
    m=matrix();m['probes'][-1]['path']=path
    with pytest.raises(ValueError):h.parse(json.dumps(m))


@pytest.mark.parametrize('change',[{'limit':True},{'limit':4},{'hypotheses':['A','A']},{'hypotheses':['A','x\n']},{'hypotheses':['A']},{'extra':1},{'probes':[]}])
def test_invalid_plan_rejected(change):
    with pytest.raises(ValueError):h.parse(json.dumps(dict(matrix(),**change)))


@pytest.mark.parametrize('change',[{'present':['Z']},{'present':['A','A']},{'present':'A'},{'literal':''},{'literal':'x'*257},{'sha256':None},{'sha256':'bad'},{'id':'split'},{'command':'rm'}])
def test_invalid_probe_rejected(change):
    m=matrix();m['probes'][0].update(change)
    with pytest.raises(ValueError):h.parse(json.dumps(m))


def test_duplicate_json_keys_and_predicates():
    with pytest.raises(ValueError,match='duplicate JSON'):h.parse('{"hypotheses":[],"hypotheses":[]}')
    m=matrix();m['probes'][0]=dict(m['probes'][1],id='different')
    with pytest.raises(ValueError,match='duplicate predicate'):h.parse(json.dumps(m))


def test_result_never_copies_source_or_literals(tmp_path,monkeypatch):
    seed(tmp_path);m=matrix(1);m['probes'][1]['literal']='DO_NOT_ECHO_LITERAL'
    (tmp_path/'split.py').write_text('DO_NOT_ECHO_LITERAL SECRET_SOURCE_BYTES')
    monkeypatch.setenv('GIGAFORGE_HYPOTHESIS','active')
    output=asyncio.run(h.HypothesisTool().run(json.dumps(m),ctx=SimpleNamespace(worktree=tmp_path)))
    assert 'DO_NOT_ECHO_LITERAL' not in output and 'SECRET_SOURCE_BYTES' not in output
    assert json.loads(output)['remaining']==['A','B']
    assert h.HypothesisTool.name in READ_ONLY_TOOLS and h.HypothesisTool.name not in CACHEABLE_TOOLS


def test_mode_genome_and_continuity(monkeypatch):
    from gigaforge.core.continuity import environment_id
    old=Genome(compass='active');fields=asdict(old);del fields['hypothesis']
    for k in ('intelligence','navigation'):del fields[k]
    assert old.id==fingerprint(fields)
    new=replace(old,hypothesis='active');assert new in old.neighbors() and old.id!=new.id
    assert old.env()['GIGAFORGE_HYPOTHESIS']=='off'
    for key in ('GIGAFORGE_INTELLIGENCE','GIGAFORGE_NAVIGATION','GIGAFORGE_COMPASS','GIGAFORGE_HYPOTHESIS'):monkeypatch.setenv(key,'off')
    for key in ('GIGAFORGE_ENERGY_LEDGER','GIGAFORGE_ENERGY_ID','GIGAFORGE_GOAL_PROPOSAL'):monkeypatch.delenv(key,raising=False)
    monkeypatch.setenv('GIGAFORGE_CONTINUITY_ID','a'*64);assert environment_id()=='a'*64
    monkeypatch.setenv('GIGAFORGE_HYPOTHESIS','active');assert environment_id()!='a'*64
    with pytest.raises(ValueError):h.hypothesis_mode('shadow')


def test_tool_off_and_invalid_request(tmp_path,monkeypatch):
    ctx=SimpleNamespace(worktree=tmp_path); tool=h.HypothesisTool()
    monkeypatch.setenv('GIGAFORGE_HYPOTHESIS','off')
    assert asyncio.run(tool.run(json.dumps(matrix()),ctx=ctx)).startswith('ERROR:')
    monkeypatch.setenv('GIGAFORGE_HYPOTHESIS','active')
    assert asyncio.run(tool.run('{',ctx=ctx)).startswith('ERROR:')


def test_first_literal_witness_coordinates_and_absence(tmp_path):
    m=matrix(1);m['probes'][1]['literal']='enabled\r\nnext'
    (tmp_path/'split.py').write_bytes(b'header\r\nenabled\r\nnext\r\nenabled\r\nnext')
    row=evaluate(tmp_path,m)['observations'][0]
    assert row['present'] is True and (row['start_line'],row['end_line'])==(2,3)
    (tmp_path/'split.py').write_bytes(b'enabled\nnext')
    row=evaluate(tmp_path,m)['observations'][0]
    assert row['present'] is False and 'start_line' not in row and 'end_line' not in row


def test_maximum_report_remains_within_existing_observation_limit(tmp_path):
    ids=[f'H{i:015d}' for i in range(6)]
    probes=[]
    for i in range(3):
        path='a'*150+str(i)+'.py';(tmp_path/path).write_text('none')
        probes.append({'id':f'P{i:015d}', 'path':path,'literal':'yes','present':[ids[i]]})
    plan={'hypotheses':ids,'probes':probes,'limit':3}
    result=evaluate(tmp_path,plan)
    assert result['attempted']==3 and len(h._json(result))<6000
