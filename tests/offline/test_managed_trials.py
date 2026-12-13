"""Real evaluator subprocesses, durable one-launch admission, legacy registry."""
from dataclasses import replace
import json
import sys

import pytest
from gigaforge.evolution import ExperimentPlan, Genome
from gigaforge.policy_registry import PolicyRegistry


SCRIPT = '''
import json, os
with open(os.environ['GIGAFORGE_TRIAL_SPEC']) as f: spec=json.load(f)
assert all(os.environ[k]==v for k,v in spec['env'].items())
active=os.environ['GIGAFORGE_INTELLIGENCE']=='active'
print(json.dumps({'manifest':spec['manifest'],'rows':[
  {'name':t,'success':active,'tokens_total':100,'cost_micros':10,'complete':True}
  for t in spec['tasks']]}))
'''


def plan():
    c=Genome(react_engine='native',adaptive_react='active')
    return ExperimentPlan(c,replace(c,intelligence='active'),('train-a','train-b'),
                          tuple('holdout-'+str(i) for i in range(12)),'a'*64)


def create(tmp_path):
    p=plan(); r=PolicyRegistry(tmp_path/'trials.sqlite3')
    r.initialize(p.champion,p.environment_sha256);r.register(p)
    return p,r


def run(r,p,split,arm,script=SCRIPT):
    return r.run_trial(p.id,split,arm,p.environment_sha256,[sys.executable,'-c',script])


def test_managed_evaluation_two_arms_and_no_automatic_promotion(tmp_path,monkeypatch):
    monkeypatch.setenv('GIGAFORGE_INTELLIGENCE','shadow')
    p,r=create(tmp_path)
    with r:
        with pytest.raises(ValueError,match='not open'):
            run(r,p,'holdout','champion')
        with pytest.raises(ValueError,match='fingerprint mismatch'):
            r.run_trial(p.id,'train','champion','b'*64,[sys.executable,'-c','raise Exception()'])
        before=run(r,p,'train','champion')
        with pytest.raises(ValueError,match='already launched'):
            run(r,p,'train','champion')
        with pytest.raises(ValueError,match='two complete'):
            r.submit_train(p.id,{'champion':before,'challenger':before})
        after=run(r,p,'train','challenger')
        tampered=json.loads(json.dumps(after));tampered['rows'][0]['tokens_total']=0
        with pytest.raises(ValueError,match='differs'):
            r.submit_train(p.id,{'champion':before,'challenger':tampered})
        assert r.submit_train(p.id,{'champion':before,'challenger':after})['state']=='train_passed'
        holds={a:run(r,p,'holdout',a) for a in ('champion','challenger')}
        assert r.submit_holdout(p.id,holds)['state']=='holdout_accepted'
        assert r.current()['revision']==0
        assert r.trial_result(p.id,'holdout','challenger')['report']==holds['challenger']
        assert r.promote(p.id,expected_revision=0)['env']['GIGAFORGE_INTELLIGENCE']=='active'
    with PolicyRegistry(tmp_path/'trials.sqlite3') as r:
        assert r.trial_result(p.id,'holdout','challenger')['state']=='complete'


@pytest.mark.parametrize('bad_script', ['raise SystemExit(4)','print("not JSON")','print("{}")'])
def test_failed_evaluation_consumes_launch_and_blocks_manual_substitution(tmp_path,bad_script):
    p,r=create(tmp_path)
    with r:
        with pytest.raises(ValueError): run(r,p,'train','champion',bad_script)
        assert r.trial_result(p.id,'train','champion')['state']=='failed'
        with pytest.raises(ValueError,match='already launched'):run(r,p,'train','champion')
        after=run(r,p,'train','challenger')
        with pytest.raises(ValueError,match='two complete'):r.submit_train(p.id,{'champion':after,'challenger':after})


def test_concurrent_launch_only_one_child(tmp_path):
    import concurrent.futures
    p,r=create(tmp_path);r.db.close()
    marker=tmp_path/'launches.txt'
    script=f'with open({str(marker)!r}, "a") as f: f.write("one\\n")\n'+SCRIPT
    def execute():
        with PolicyRegistry(tmp_path/'trials.sqlite3') as other:
            try:
                run(other,p,'train','champion',script);return True
            except ValueError as exc:
                assert 'already launched' in str(exc);return False
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        results=list(pool.map(lambda _:execute(),range(2)))
    assert sorted(results)==[False,True]
    assert marker.read_text()=='one\n'


def test_cli_managed_arm_and_retrieval(tmp_path):
    import subprocess
    p,r=create(tmp_path);r.db.close()
    base=[sys.executable,'-m','gigaforge.policy_registry',str(tmp_path/'trials.sqlite3')]
    done=subprocess.run(base+['trial-run',p.id,'train','champion',p.environment_sha256,'--',sys.executable,'-c',SCRIPT],capture_output=True,text=True,timeout=10)
    assert done.returncode==0,done.stderr
    stored=subprocess.run(base+['trial-result',p.id,'train','champion'],capture_output=True,text=True,timeout=10)
    assert stored.returncode==0 and json.loads(stored.stdout)['report']==json.loads(done.stdout)


def test_abrupt_launcher_death_leaves_unreplayable_intent(tmp_path):
    import subprocess,time
    p,r=create(tmp_path);r.db.close()
    marker=tmp_path/'started'
    child=f'import time\nopen({str(marker)!r}, "w").close()\ntime.sleep(1)\n'+SCRIPT
    command=[sys.executable,'-m','gigaforge.policy_registry',str(tmp_path/'trials.sqlite3'),
             'trial-run',p.id,'train','champion',p.environment_sha256,'--',sys.executable,'-c',child]
    proc=subprocess.Popen(command,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        deadline=time.monotonic()+10
        while not marker.exists() and time.monotonic()<deadline and proc.poll() is None:time.sleep(.01)
        assert marker.exists() and proc.poll() is None
        proc.kill();proc.wait(timeout=5)
        with PolicyRegistry(tmp_path/'trials.sqlite3') as r:
            assert r.trial_result(p.id,'train','champion')['state']=='running'
            with pytest.raises(ValueError,match='already launched'):run(r,p,'train','champion')
    finally:
        if proc.poll() is None:proc.kill();proc.wait(timeout=5)
