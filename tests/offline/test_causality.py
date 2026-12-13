"""Real Git and independent processes; no LLM, no provider credentials."""
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys

import pytest
from gigaforge import apex, causality as c
from gigaforge.evolution import fingerprint


def git(repo,*args):
    return subprocess.check_output(['git','-C',str(repo),*args])


def fixture(tmp, *, check=None, repetitions=2):
    repo=tmp/'repo';repo.mkdir()
    git(repo,'init','-q')
    git(repo,'config','core.autocrlf','false')
    (repo/'calc.py').write_text('def mul(a,b):\n    return a+b\n')
    (repo/'protected.py').write_text('x=1\n')
    git(repo,'add','.');git(repo,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','base')
    base=git(repo,'rev-parse','HEAD').decode().strip()
    checks=[{'argv':[sys.executable,'-B','-c','from calc import mul; assert mul(0,0)==0'],'witness':False},
            {'argv':check or [sys.executable,'-B','-c','from calc import mul; assert mul(2,3)==6'],'witness':True}]
    catalog_path=tmp/'catalog.json'
    catalog_path.write_text(json.dumps({'schema':apex.SCHEMA,'environment_id':'a'*64,'assets':[],'meter_argv':None,'tasks':[
        {'name':'mul','repo':str(repo),'base':base,'goal':'Fix multiplication','allowed':['calc.py'],'checks':checks,'budget':100,'energy_cap':1000,'timeout':2}]}))
    cat=apex.load_catalog(catalog_path)
    patches=[]
    for value in ('a*b','0','a-b'):
        (repo/'calc.py').write_text(f'def mul(a,b):\n    return {value}\n')
        patches.append(git(repo,'diff').decode())
    git(repo,'checkout','--','calc.py')
    spec={'schema':c.SCHEMA,'catalog_sha256':cat.identity,'task':'mul','hypotheses':['correct','wrong','other'],
          'limit':2,'repetitions':repetitions,'probes':[
            {'id':'fix','patch':patches[0],'check':1,'passes':['correct']},
            {'id':'zero','patch':patches[1],'check':0,'passes':['correct','wrong']}]}
    path=tmp/'plan.json';path.write_text(json.dumps(spec))
    return cat,path,spec,repo


def run(tmp,cat,path):
    return c.run(cat,c.load_plan(path,cat),tmp/'out',trust_local_code=True)


def test_stage_cleanup_handles_readonly_objects(tmp_path):
    stage=tmp_path/'stage'/'objects'
    stage.mkdir(parents=True)
    obj=stage/'object'
    obj.write_text('git object')
    obj.chmod(stat.S_IREAD)
    c._remove_stage(stage.parent)
    assert not stage.parent.exists()


def test_verified_paired_effect(tmp_path):
    cat,path,spec,repo=fixture(tmp_path)
    r=run(tmp_path,cat,path)
    assert r['status']=='one_consistent' and r['remaining']==['correct'] and r['excluded']==['wrong','other']
    assert r['check_attempts']==4 and r['max_check_attempts']==8 and r['untried']==['zero']
    row=r['observations'][0]
    assert row['changed'] and row['control_passed'] is False and row['candidate_passed'] is True
    assert row['receipt_sha256']==fingerprint({'plan':r['plan_sha256'],'base':r['base'],'observation':{k:v for k,v in row.items() if k!='receipt_sha256'}})
    for pair in row['replicates']:
        for arm in pair.values():
            rec=arm['records'][0]
            assert rec['log_sha256']==hashlib.sha256(Path(rec['log']).read_bytes()).hexdigest()
    assert not git(repo,'status','--porcelain') and not git(repo,'for-each-ref','refs/gigaforge')
    assert r['acceptance'] is False and json.loads((tmp_path/'out/diagnostic.json').read_text())==r


def test_negative_effect_is_observation(tmp_path):
    cat,path,spec,_=fixture(tmp_path,repetitions=1)
    spec['probes'][0]['check']=0  # both pass; no flip
    spec['probes'][0]['passes']=['wrong']
    path.write_text(json.dumps(spec))
    r=run(tmp_path,cat,path)
    assert r['remaining']==['wrong'] and not r['observations'][0]['changed']


@pytest.mark.parametrize('command',[
    'raise SystemExit(2)',
    'import time; time.sleep(3)',
    'from pathlib import Path; Path("calc.py").write_text("changed"); raise SystemExit(1)',
    'pass', # witness mismatch
])
def test_unknown_or_control_mismatch_never_eliminates(tmp_path,command):
    cat,path,spec,_=fixture(tmp_path,check=[sys.executable,'-B','-c',command],repetitions=1)
    spec['probes']=spec['probes'][:1];spec['limit']=1;path.write_text(json.dumps(spec))
    r=run(tmp_path,cat,path)
    assert r['status']=='incomplete' and r['remaining']==spec['hypotheses'] and r['excluded']==[]
    assert r['observations'][0]['status']=='unknown'


def test_nonrepeatable_candidate(tmp_path):
    marker=tmp_path/'counter'
    cmd=f'from calc import mul; from pathlib import Path; p=Path({str(marker)!r}); fixed=mul(2,3)==6; old=p.exists(); p.touch() if fixed else None; raise SystemExit(0 if fixed and not old else 1)'
    cat,path,spec,_=fixture(tmp_path,check=[sys.executable,'-B','-c',cmd])
    spec['probes']=spec['probes'][:1];spec['limit']=1;path.write_text(json.dumps(spec))
    r=run(tmp_path,cat,path)
    assert r['status']=='incomplete' and r['excluded']==[] and r['check_attempts']==4
    assert [x['candidate']['passed'] for x in r['observations'][0]['replicates']]==[True,False]


def test_all_patches_admitted_before_checks(tmp_path):
    cat,path,spec,repo=fixture(tmp_path)
    (repo/'protected.py').write_text('x=2\n')
    spec['probes'][1]['patch']=git(repo,'diff').decode();git(repo,'checkout','--','protected.py')
    path.write_text(json.dumps(spec))
    r=run(tmp_path,cat,path)
    assert r['status']=='incomplete' and r['check_attempts']==0 and 'allowlist' in r['error']


def test_duplicate_effective_intervention(tmp_path):
    cat,path,spec,_=fixture(tmp_path)
    spec['probes'][1].update(patch=spec['probes'][0]['patch'],check=1)
    path.write_text(json.dumps(spec))
    r=run(tmp_path,cat,path)
    assert r['status']=='incomplete' and r['check_attempts']==0 and 'duplicate' in r['error']


@pytest.mark.parametrize('key,value',[('limit',True),('limit',5),('repetitions',0),('repetitions',3),('catalog_sha256','bad'),('hypotheses',['a','a'])])
def test_bad_plan(tmp_path,key,value):
    cat,path,spec,_=fixture(tmp_path);spec[key]=value;path.write_text(json.dumps(spec))
    with pytest.raises(ValueError):c.load_plan(path,cat)


def test_explicit_trust_and_no_reuse(tmp_path):
    cat,path,spec,_=fixture(tmp_path,repetitions=1);plan=c.load_plan(path,cat)
    with pytest.raises(ValueError,match='trust'):c.run(cat,plan,tmp_path/'out')
    assert not (tmp_path/'out').exists()
    run(tmp_path,cat,path)
    with pytest.raises(FileExistsError):run(tmp_path,cat,path)


def test_changed_plan_rejected_before_execution(tmp_path):
    cat,path,spec,_=fixture(tmp_path);plan=c.load_plan(path,cat)
    spec['limit']=1;path.write_text(json.dumps(spec))
    with pytest.raises(ValueError,match='plan changed'):c.run(cat,plan,tmp_path/'out',trust_local_code=True)


def test_global_drift_revokes_results(tmp_path,monkeypatch):
    cat,path,spec,repo=fixture(tmp_path,repetitions=1)
    original=c._arm
    def mutate(*a,**kw):
        row=original(*a,**kw)
        if kw.get('candidate') is not None:(repo/'protected.py').write_text('drift')
        return row
    monkeypatch.setattr(c,'_arm',mutate)
    r=run(tmp_path,cat,path)
    assert r['status']=='incomplete' and r['remaining']==spec['hypotheses'] and not r['excluded']
    assert r['pending']['arm']=='candidate'


def test_cli_requires_explicit_trust(tmp_path):
    cat,path,spec,_=fixture(tmp_path)
    with pytest.raises(SystemExit) as exc:c.main([str(cat.path),str(path),'--out',str(tmp_path/'out')])
    assert exc.value.code==2


def test_declared_selection_is_explicit_and_pinned(tmp_path):
    cat,path,spec,_=fixture(tmp_path,repetitions=1)
    spec['strategy']='declared'; spec['probes'].reverse()
    path.write_text(json.dumps(spec))
    r=run(tmp_path,cat,path)
    assert r['strategy']=='declared' and r['evidence_valid'] is True
    assert [q['id'] for q in r['observations']]==['zero','fix']
    assert r['remaining']==['correct'] and r['check_attempts']==4


def test_real_cli_and_no_publication(tmp_path):
    cat,path,spec,repo=fixture(tmp_path,repetitions=1)
    proc=subprocess.run([sys.executable,'-m','gigaforge.causality',str(cat.path),str(path),
                         '--out',str(tmp_path/'out'),'--trust-local-code'],capture_output=True,timeout=60)
    assert proc.returncode==0,proc.stderr.decode()
    r=json.loads(proc.stdout)
    assert r['remaining']==['correct'] and r['evidence_valid'] is True
    assert not git(repo,'status','--porcelain') and not git(repo,'for-each-ref','refs/gigaforge')


def test_real_interruption_retains_pending_without_replaying(tmp_path):
    cat,path,spec,repo=fixture(tmp_path,repetitions=1)
    # Terminate the experiment process after the actual control check returns,
    # before the coordinator commits its outcome to the report.
    script='''import os,sys
from pathlib import Path
from gigaforge import apex, causality as c
original=c._arm
def crash(*a,**kw):
    original(*a,**kw)
    os._exit(73)
c._arm=crash
cat=apex.load_catalog(Path(sys.argv[1]))
c.run(cat,c.load_plan(Path(sys.argv[2]),cat),Path(sys.argv[3]),trust_local_code=True)
'''
    out=tmp_path/'out'
    proc=subprocess.run([sys.executable,'-c',script,str(cat.path),str(path),str(out)],capture_output=True,timeout=60)
    assert proc.returncode==73,proc.stderr.decode()
    r=json.loads((out/'diagnostic.json').read_text())
    assert r['status']=='running' and r['evidence_valid'] is False
    assert r['pending']=={'probe':'fix','replicate':0,'arm':'control'} and not r['excluded']
    assert list(out.glob('patch-*/r0-control/check-0.log'))
    assert not git(repo,'status','--porcelain')
    with pytest.raises(FileExistsError):run(tmp_path,cat,path)


def test_late_drift_revokes_previous_eliminations(tmp_path,monkeypatch):
    cat,path,spec,repo=fixture(tmp_path,repetitions=1)
    spec['strategy']='declared';spec['probes'].reverse();path.write_text(json.dumps(spec))
    original=c._arm
    def mutate(*a,**kw):
        row=original(*a,**kw)
        if 'patch-01' in str(a[2]) and kw.get('candidate') is not None:
            (repo/'protected.py').write_text('drift')
        return row
    monkeypatch.setattr(c,'_arm',mutate)
    r=run(tmp_path,cat,path)
    assert r['observations'][0]['excluded']==['other']
    assert r['status']=='incomplete' and r['evidence_valid'] is False
    assert r['remaining']==spec['hypotheses'] and r['excluded']==[]


def test_definite_regression_flip(tmp_path):
    cat,path,spec,repo=fixture(tmp_path,repetitions=1)
    (repo/'calc.py').write_text('def mul(a,b):\n    return 99\n')
    spec['probes'][0].update(patch=git(repo,'diff').decode(),check=0,passes=['correct','wrong'])
    git(repo,'checkout','--','calc.py')
    spec['probes']=spec['probes'][:1];spec['limit']=1;path.write_text(json.dumps(spec))
    r=run(tmp_path,cat,path)
    row=r['observations'][0]
    assert row['control_passed'] is True and row['candidate_passed'] is False and row['changed']
    assert r['remaining']==['other'] and r['acceptance'] is False


def test_lookahead_cost_admission_and_real_pair(tmp_path):
    cat,path,spec,repo=fixture(tmp_path,repetitions=1)
    spec.update(strategy='lookahead',budget=1)
    spec['probes'][0]['cost']=2
    path.write_text(json.dumps(spec))
    r=run(tmp_path,cat,path)
    assert r['status']=='budget_limit' and r['spent']==1 and r['check_attempts']==2
    assert r['remaining']==['correct','wrong'] and r['observations'][0]['id']=='zero'
    assert r['observations'][0]['projected_worst_remaining']==2
    assert r['observations'][0]['projected_worst_cost']==1
    assert not git(repo,'status','--porcelain')


def test_lookahead_zero_affordable_pairs(tmp_path):
    cat,path,spec,repo=fixture(tmp_path,repetitions=1)
    spec.update(strategy='lookahead',budget=1)
    for probe in spec['probes']:probe['cost']=2
    path.write_text(json.dumps(spec))
    r=run(tmp_path,cat,path)
    assert r['status']=='budget_limit' and r['spent']==0 and r['check_attempts']==0
    assert r['remaining']==spec['hypotheses'] and r['acceptance'] is False


def test_lookahead_unknown_pair_is_charged(tmp_path):
    cat,path,spec,_=fixture(tmp_path,check=[sys.executable,'-B','-c','raise SystemExit(2)'],repetitions=1)
    spec.update(strategy='lookahead',budget=1)
    spec['probes']=spec['probes'][:1];spec['limit']=1
    path.write_text(json.dumps(spec))
    r=run(tmp_path,cat,path)
    assert r['status']=='incomplete' and r['spent']==1 and r['check_attempts']==2 and not r['excluded']
