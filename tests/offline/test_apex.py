"""Independent Git/test-process grading; scripted author, no provider calls."""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from gigaforge import apex
from gigaforge.energetics import EnergyBudget, PATH_ENV, ID_ENV
from gigaforge.evolution import ExperimentPlan, Genome, fingerprint
from gigaforge.policy_registry import PolicyRegistry


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args])


def fixture(tmp, *, meter=False):
    repo = tmp/'source'; repo.mkdir()
    git(repo,'init','-q')
    git(repo,'config','core.autocrlf','false')
    (repo/'calc.py').write_text('def mul(a,b):\n    return a+b\n')
    (repo/'protected.py').write_text('x=1\n')
    git(repo,'add','.'); git(repo,'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','base')
    base=git(repo,'rev-parse','HEAD').decode().strip()
    manifest={'schema':apex.SCHEMA,'environment_id':'a'*64,'assets':[], 'meter_argv':None,'tasks':[
        {'name':'multiply','repo':str(repo),'base':base,'goal':'Fix multiplication', 'allowed':['calc.py'],
         'checks':[{'argv':[sys.executable,'-B','-c','from calc import mul; assert mul(0,0)==0'],'witness':False},
                   {'argv':[sys.executable,'-B','-c','from calc import mul; assert mul(2,3)==6'],'witness':True}],
         'budget':100,'energy_cap':1000,'timeout':10}]}
    if meter:
        meter_file=tmp/'meter.py'
        meter_file.write_text('import sys,json,hashlib\n'
             'request=json.load(open(sys.argv[1]))\n'
             'digest=hashlib.sha256(json.dumps(request,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()\n'
             'print(json.dumps({"request_sha256":digest,"cost_micros":7,"source":"scripted test fixture","complete":True}))\n')
        manifest['meter_argv']=[sys.executable,str(meter_file)]
        manifest['assets']=[{'path':str(meter_file),'sha256':hashlib.sha256(meter_file.read_bytes()).hexdigest()}]
    catalog=tmp/'catalog.json'; catalog.write_text(json.dumps(manifest))
    return catalog,manifest,repo


def scripted(*, change='    return a*b\n', status='succeeded', usage='known', tokens=13, error=False, extra=None):
    def author(task, root, directory, env):
        assert 'GIGAFORGE_TRIAL_SPEC' not in env
        energy=EnergyBudget(Path(env[PATH_ENV]),env[ID_ENV]); key=energy.reserve(50)
        if usage != 'pending': energy.settle(key,13 if usage=='known' else None)
        (root/'calc.py').write_text('def mul(a,b):\n'+change)
        report=dict(status=status,accepted=status=='succeeded',tokens=tokens,calls=1,cache_hit=False,
                    degraded=[],dlq=[],diff=git(root,'diff').decode())
        report.update(extra or {})
        (directory/'author.json').write_text(json.dumps(report))
        return {'returncode':0 if status=='succeeded' else 1,'timeout':error,'error':''}
    return author


def execute(tmp_path, *, author=None, meter=False, modify=None):
    path,manifest,repo=fixture(tmp_path,meter=meter)
    if modify:
        modify(manifest);path.write_text(json.dumps(manifest))
    catalog=apex.load_catalog(path)
    return apex.run(catalog,tmp_path/'results',author=author or scripted()),repo


def test_real_git_grade_and_independent_cost(tmp_path):
    report,repo=execute(tmp_path,meter=True)
    row=report['rows'][0]
    assert row['success'] is True and row['status']=='verified'
    assert row['tokens_total']==13 and row['cost_micros']==7
    assert row['baseline'][1]['returncode']==1 and row['checks'][1]['returncode']==0
    assert row['usage']['attempts']==1 and row['usage']['charged_units']==50
    assert row['evidence_vm']['schema']=='gf-evm-acceptance-v1'
    assert row['billing_receipt_sha256']==fingerprint(json.loads((tmp_path/'results/task-0000/meter.json').read_text()))
    assert (tmp_path/'results/task-0000/candidate.patch').is_file()
    assert not git(repo,'status','--porcelain')
    assert json.loads((tmp_path/'results/diagnostic.json').read_text())==report
    assert not (tmp_path/'results/egee.json').exists()


def test_false_self_assessment_independently_rejected(tmp_path):
    report,_=execute(tmp_path,author=scripted(change='    return 0\n'))
    row=report['rows'][0]
    assert row['success'] is False and row['grade_complete'] and row['status']=='test_failed'
    assert row['cost_micros'] is None


def test_definite_author_rejection_is_loss(tmp_path):
    report,_=execute(tmp_path,author=scripted(status='rejected'))
    assert report['rows'][0]['status']=='author_rejected' and report['rows'][0]['success'] is False


@pytest.mark.parametrize('author',[scripted(usage='unknown'),scripted(usage='pending'),scripted(tokens=14),
    scripted(error=True),scripted(status='failed'),scripted(extra={'cache_hit':True}),
    scripted(extra={'degraded':[{'reason':'unknown'}]}),scripted(extra={'calls':2}),
    scripted(extra={'diff':''})])
def test_incomplete_is_never_negative_evidence(tmp_path,author):
    report,_=execute(tmp_path,author=author)
    row=report['rows'][0]
    assert report['status']=='incomplete' and row['success'] is None and not row['grade_complete']


def test_baseline_must_fail_before_author(tmp_path):
    report,_=execute(tmp_path,author=lambda *a:pytest.fail('must not author'),
                     modify=lambda m:m['tasks'][0]['checks'][1].update(argv=[sys.executable,'-c','pass']))
    assert report['rows'][0]['status']=='incomplete'


def test_grader_infrastructure_failure_not_loss(tmp_path):
    def change(m):
        m['tasks'][0]['checks'][1]['argv']=[sys.executable,'-B','-c',
            'from calc import mul; raise SystemExit(2 if mul(2,3)==6 else 1)']
    report,_=execute(tmp_path,modify=change)
    assert report['rows'][0]['success'] is None


def test_out_of_scope_patch_rejected(tmp_path):
    def author(task, root, directory, env):
        result=scripted()(task,root,directory,env)
        (root/'protected.py').write_text('x=2\n')
        path=directory/'author.json'; data=json.loads(path.read_text());data['diff']=git(root,'diff').decode();path.write_text(json.dumps(data))
        return result
    report,_=execute(tmp_path,author=author)
    assert report['rows'][0]['success'] is None
    assert 'allowlist' in report['rows'][0]['error']


def test_catalog_rejects_duplicate_contracts(tmp_path):
    path,m,_=fixture(tmp_path);m['tasks'].append({**m['tasks'][0],'name':'alias'})
    path.write_text(json.dumps(m))
    with pytest.raises(ValueError,match='duplicate task contract'): apex.load_catalog(path)


def test_pinned_source_before_author(tmp_path):
    path,m,repo=fixture(tmp_path); c=apex.load_catalog(path)
    (repo/'calc.py').write_text('dirty')
    with pytest.raises(ValueError,match='clean pinned'):apex.run(c,tmp_path/'result',author=lambda *a:pytest.fail('must not author'))


def test_pinned_asset_change(tmp_path):
    path,m,_=fixture(tmp_path,meter=True); c=apex.load_catalog(path)
    Path(m['assets'][0]['path']).write_text('modified')
    with pytest.raises(ValueError,match='pinned asset changed'):apex.run(c,tmp_path/'result')


def make_spec(c,monkeypatch):
    g=Genome(react_engine='native'); plan=ExperimentPlan(g,replace(g,intelligence='active'),('multiply',),
                            tuple(f'h{i}' for i in range(12)),c.identity)
    for k,v in g.env().items():monkeypatch.setenv(k,v)
    return plan,{'manifest':plan.manifest('train','champion'),'tasks':['multiply'],'env':g.env()}


def test_trial_report_validates_existing_egee(tmp_path,monkeypatch):
    path,_,_=fixture(tmp_path,meter=True);c=apex.load_catalog(path);plan,spec=make_spec(c,monkeypatch)
    report=apex.run(c,tmp_path/'result',spec=spec,author=scripted())
    from gigaforge.evolution import _report
    assert _report(plan,'train','champion',report)=={'multiply':(True,13,7)}
    assert json.loads((tmp_path/'result/egee.json').read_text())==report


def test_incomplete_trial_has_no_egee_report(tmp_path,monkeypatch):
    path,_,_=fixture(tmp_path,meter=True);c=apex.load_catalog(path);_,spec=make_spec(c,monkeypatch)
    with pytest.raises(ValueError,match='incomplete measurements'):
        apex.run(c,tmp_path/'result',spec=spec,author=scripted(usage='unknown'))
    assert not (tmp_path/'result/egee.json').exists()
    assert (tmp_path/'result/diagnostic.json').exists()


def test_trial_without_billing_adapter_refused(tmp_path,monkeypatch):
    path,_,_=fixture(tmp_path);c=apex.load_catalog(path);_,spec=make_spec(c,monkeypatch)
    with pytest.raises(ValueError,match='billing evidence'):apex.run(c,tmp_path/'result',spec=spec,author=scripted())


def test_mismatching_environment_refused(tmp_path,monkeypatch):
    path,_,_=fixture(tmp_path,meter=True);c=apex.load_catalog(path);_,spec=make_spec(c,monkeypatch)
    monkeypatch.setenv('GIGAFORGE_INTELLIGENCE','active')
    with pytest.raises(ValueError,match='effective policy'):apex.run(c,tmp_path/'result',spec=spec,author=scripted())


def test_no_reuse_of_output(tmp_path):
    path,_,_=fixture(tmp_path);c=apex.load_catalog(path)
    out=tmp_path/'result';out.mkdir()
    with pytest.raises(FileExistsError):apex.run(c,out,author=scripted())


def test_default_author_calls_real_cli_and_no_cache(tmp_path,monkeypatch):
    path,_,_=fixture(tmp_path);c=apex.load_catalog(path);task=c.tasks['multiply']
    def fake(argv,cwd,log,timeout,env):
        assert argv[:5]==[sys.executable,'-P','-m','gigaforge.cli','run']
        assert env['PYTHONPATH']==str(apex.HARNESS_ROOT)
        assert '--no-cache' in argv and '--no-dashboard' in argv
        assert '--budget' in argv and argv[argv.index('--budget')+1]=='100'
        assert 'assert mul' not in argv[5]
        return {'returncode':0}
    monkeypatch.setattr(apex.p,'_execute',fake)
    assert apex._author(task,task.repo,tmp_path,{})=={'returncode':0}


def test_preflight_validates_baseline_without_creating_energy(tmp_path):
    path,_,_=fixture(tmp_path); c=apex.load_catalog(path)
    report=apex.preflight(c,tmp_path/'preflight')
    assert report['status']=='complete' and report['rows'][0]['baseline_valid']
    assert not list((tmp_path/'preflight').rglob('energy.sqlite3'))
    assert not list((tmp_path/'preflight').rglob('author.json'))


def test_preflight_rejects_already_passing_bug(tmp_path):
    path,m,_=fixture(tmp_path); m['tasks'][0]['checks'][1]['argv']=[sys.executable,'-c','pass']
    path.write_text(json.dumps(m)); c=apex.load_catalog(path)
    report=apex.preflight(c,tmp_path/'preflight')
    assert report['status']=='incomplete' and not report['rows'][0]['baseline_valid']


def test_cli_fingerprint_and_preflight(tmp_path):
    path,_,_=fixture(tmp_path)
    command=[sys.executable,'-m','gigaforge.apex']
    fp=subprocess.run([*command,'fingerprint',str(path)],capture_output=True,text=True,check=True)
    assert fp.stdout.strip()==apex.load_catalog(path).identity
    proc=subprocess.run([*command,'preflight',str(path),'--out',str(tmp_path/'preflight'),
                         '--trust-local-code'],capture_output=True,text=True,timeout=30)
    assert proc.returncode==0, proc.stderr
    assert json.loads(proc.stdout)['status']=='complete'


def test_billing_receipt_must_bind_request(tmp_path):
    path,m,_=fixture(tmp_path,meter=True)
    meter=Path(m['assets'][0]['path']);meter.write_text('print(\'{"request_sha256":"bad","cost_micros":0,"source":"fixture","complete":true}\')')
    m['assets'][0]['sha256']=hashlib.sha256(meter.read_bytes()).hexdigest()
    path.write_text(json.dumps(m))
    result=apex.run(apex.load_catalog(path),tmp_path/'result',author=scripted())
    assert result['status']=='incomplete' and result['rows'][0]['cost_micros'] is None


def test_real_managed_process_runs_apex(tmp_path):
    path,_,_=fixture(tmp_path,meter=True);c=apex.load_catalog(path)
    g=Genome(react_engine='native'); plan=ExperimentPlan(g,replace(g,intelligence='active'),('multiply',),
                            tuple(f'h{i}' for i in range(12)),c.identity)
    # The author is explicitly a test fixture, never a production CLI option.
    script=f'''import os,json,sys
from pathlib import Path
sys.path.insert(0,{str(Path(__file__).parent)!r})
from test_apex import scripted
from gigaforge import apex
spec=json.load(open(os.environ['GIGAFORGE_TRIAL_SPEC']))
report=apex.run(apex.load_catalog(Path({str(path)!r})),Path({str(tmp_path/'trial')!r}),spec=spec,author=scripted())
print(json.dumps(report))'''
    with PolicyRegistry(tmp_path/'registry.sqlite3') as registry:
        registry.initialize(g,c.identity);registry.register(plan)
        report=registry.run_trial(plan.id,'train','champion',c.identity,[sys.executable,'-c',script],timeout_s=60)
        stored=json.loads((tmp_path/'trial/diagnostic.json').read_text())
        assert report['diagnostic_sha256']==fingerprint(stored)
        assert report['rows']==[{'name':'multiply','success':True,'tokens_total':13,'cost_micros':7,'complete':True,
                                'evidence_sha256':fingerprint(stored['rows'][0])}]
        assert registry.trial_result(plan.id,'train','champion')['report']==report
        assert registry.current()['revision']==0
        with pytest.raises(ValueError,match='already launched'):
            registry.run_trial(plan.id,'train','champion',c.identity,[sys.executable,'-c',script])


@pytest.mark.parametrize('code,expected,cases',[
    ('def test_case():\n    assert True\n',0,1),
    ('def test_case():\n    assert False\n',1,1),
    ('import pytest\n@pytest.mark.skip\ndef test_case(): pass\n',2,1),
    ('import nonexistent_module_123\ndef test_case(): pass\n',2,1),
    ('import pytest\n@pytest.fixture\ndef missing(): raise RuntimeError("setup")\ndef test_case(missing): pass\n',2,1),
    ('def test_case(): pass\n',2,2),
    ('import pytest\n@pytest.mark.xfail\ndef test_case(): assert False\n',2,1),
    ('import pytest\n@pytest.mark.xfail(strict=False)\ndef test_case(): assert True\n',2,1),
    ('import pytest\n@pytest.mark.xfail(strict=True)\ndef test_case(): assert True\n',2,1),
    ('import pytest\n@pytest.fixture\ndef resource(): yield 1; raise RuntimeError("teardown")\ndef test_case(resource): pass\n',2,1),
])
def test_pytest_adapter_classifies_actual_test_evidence(tmp_path,code,expected,cases):
    path=tmp_path/'test_subject.py';path.write_text(code)
    env={**os.environ,'PYTHONPATH':str(Path(apex.__file__).resolve().parents[1])}
    proc=subprocess.run([sys.executable,'-m','gigaforge.apex_pytest','--expect-cases',str(cases),
                         str(path)+'::test_case'],cwd=tmp_path,env=env,capture_output=True,text=True,timeout=30)
    assert proc.returncode==expected,(proc.stdout,proc.stderr)


def test_transport_total_must_fit_same_budget_even_if_pipeline_undercounts(tmp_path):
    def author(task, root, directory, env):
        result=scripted()(task,root,directory,env)
        budget=EnergyBudget(Path(env[PATH_ENV]),env[ID_ENV]);key=budget.reserve(100)
        budget.settle(key,100)
        return result
    result,_=execute(tmp_path,author=author)
    row=result['rows'][0]
    assert row['tokens_total']==113 and row['success'] is None


def test_pinned_pytest_adapter_runs_in_clean_external_grading_clones(tmp_path):
    path,m,_=fixture(tmp_path)
    checks=tmp_path/'independent_checks.py'
    checks.write_text('from calc import mul\n\ndef test_zero(): assert mul(0,0)==0\n\ndef test_bug(): assert mul(2,3)==6\n')
    adapter=Path(apex.__file__).with_name('apex_pytest.py').resolve()
    m['assets']=[{'path':str(x),'sha256':hashlib.sha256(x.read_bytes()).hexdigest()} for x in (checks,adapter)]
    # The external test script can import from cwd: pytest rootdir import mode
    # is intentionally not an OS isolation boundary.
    checks.write_text('import sys,os\nsys.path.insert(0,os.getcwd())\n'+checks.read_text())
    m['assets'][0]['sha256']=hashlib.sha256(checks.read_bytes()).hexdigest()
    m['tasks'][0]['checks']=[{'argv':[sys.executable,str(adapter),'--expect-cases','1',str(checks)+'::'+node],
                              'witness':witness} for node,witness in [('test_zero',False),('test_bug',True)]]
    path.write_text(json.dumps(m))
    report=apex.run(apex.load_catalog(path),tmp_path/'result',author=scripted())
    assert report['rows'][0]['success'] is True,report['rows'][0]


def test_runtime_source_identity_bound_to_catalog(tmp_path,monkeypatch):
    path,_,_=fixture(tmp_path); c=apex.load_catalog(path)
    assert c.identity==fingerprint({'catalog_sha256':c.document_sha256,'runtime_sha256':c.runtime_sha256})
    monkeypatch.setattr(apex,'runtime_identity',lambda:'f'*64)
    with pytest.raises(ValueError,match='runtime source changed'):
        apex.run(c,tmp_path/'results',author=lambda *a:pytest.fail('must not author'))


def test_default_child_does_not_import_harness_from_target_checkout(tmp_path,monkeypatch):
    path,_,repo=fixture(tmp_path);c=apex.load_catalog(path)
    shadow=repo/'gigaforge';shadow.mkdir();(shadow/'__init__.py').write_text('raise RuntimeError("wrong package")')
    def inspect(argv,cwd,log,timeout,env):
        proc=subprocess.run([sys.executable,'-P','-c','import gigaforge;print(gigaforge.__file__)'],
                            cwd=cwd,env={**os.environ,**env},capture_output=True,text=True,timeout=10)
        assert proc.returncode==0,proc.stderr
        assert Path(proc.stdout.strip())==apex.HARNESS_ROOT/'gigaforge/__init__.py'
        return {'returncode':0}
    monkeypatch.setattr(apex.p,'_execute',inspect)
    assert apex._author(c.tasks['multiply'],repo,tmp_path,{})=={'returncode':0}


def test_navigation_trial_pin_and_legacy_id(tmp_path,monkeypatch):
    path,_,_=fixture(tmp_path,meter=True);c=apex.load_catalog(path)
    old=Genome(react_engine='native');new=replace(old,navigation='active')
    plan=ExperimentPlan(old,new,('multiply',),tuple(f'h{i}' for i in range(12)),c.identity)
    for key,value in old.env().items():monkeypatch.setenv(key,value)
    with PolicyRegistry(tmp_path/'navigation.sqlite3') as registry:
        registry.initialize(old,c.identity);registry.register(plan)
        spec=registry.trial(plan.id,'train','challenger')
        assert spec['env']['GIGAFORGE_NAVIGATION']=='active'
        with pytest.raises(ValueError,match='effective policy'):
            apex._trial(c,spec,os.environ)
        monkeypatch.setenv('GIGAFORGE_NAVIGATION','active')
        assert apex._trial(c,spec,os.environ)==(['multiply'],plan.manifest('train','challenger'))


def test_compass_trial_pin(tmp_path,monkeypatch):
    path,_,_=fixture(tmp_path,meter=True);c=apex.load_catalog(path)
    old=Genome(react_engine='native');new=replace(old,compass='active')
    plan=ExperimentPlan(old,new,('multiply',),tuple(f'h{i}' for i in range(12)),c.identity)
    for key,value in old.env().items():monkeypatch.setenv(key,value)
    with PolicyRegistry(tmp_path/'compass.sqlite3') as registry:
        registry.initialize(old,c.identity);registry.register(plan)
        spec=registry.trial(plan.id,'train','challenger')
        assert spec['env']['GIGAFORGE_COMPASS']=='active'
        with pytest.raises(ValueError,match='effective policy'):
            apex._trial(c,spec,os.environ)
        monkeypatch.setenv('GIGAFORGE_COMPASS','active')
        assert apex._trial(c,spec,os.environ)==(['multiply'],plan.manifest('train','challenger'))


def test_hypothesis_trial_pin(tmp_path,monkeypatch):
    path,_,_=fixture(tmp_path,meter=True);c=apex.load_catalog(path)
    old=Genome(react_engine='native');new=replace(old,hypothesis='active')
    plan=ExperimentPlan(old,new,('multiply',),tuple(f'h{i}' for i in range(12)),c.identity)
    for key,value in old.env().items():monkeypatch.setenv(key,value)
    with PolicyRegistry(tmp_path/'hypothesis.sqlite3') as registry:
        registry.initialize(old,c.identity);registry.register(plan)
        spec=registry.trial(plan.id,'train','challenger')
        assert spec['env']['GIGAFORGE_HYPOTHESIS']=='active'
        with pytest.raises(ValueError,match='effective policy'):
            apex._trial(c,spec,os.environ)
        monkeypatch.setenv('GIGAFORGE_HYPOTHESIS','active')
        assert apex._trial(c,spec,os.environ)==(['multiply'],plan.manifest('train','challenger'))
