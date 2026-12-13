"""Reproducible evaluator smoke test (not a model-quality benchmark)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gigaforge import apex, portfolio as p
from gigaforge.energetics import EnergyBudget, PATH_ENV, ID_ENV


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix='gf-apex-smoke-') as temp:
        root=Path(temp).resolve()
        repo=root/'repo';repo.mkdir()
        p._git(repo,'init','-q')
        (repo/'calc.py').write_text('def multiply(a,b):\n    return a+b\n')
        p._git(repo,'add','.')
        p._git(repo,'-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-qm','buggy base')
        base=p._git(repo,'rev-parse','HEAD').decode().strip()
        tests=root/'trusted_checks.py'
        tests.write_text('import os,sys\nsys.path.insert(0,os.getcwd())\nfrom calc import multiply\n'
                         'def test_regression(): assert multiply(0,0)==0\n'
                         'def test_witness(): assert multiply(2,3)==6\n')
        adapter=Path(apex.__file__).with_name('apex_pytest.py')
        catalog_file=root/'catalog.json'
        catalog_file.write_text(json.dumps({'schema':apex.SCHEMA,'environment_id':'a'*64,
            'assets':[{'path':str(x),'sha256':hashlib.sha256(x.read_bytes()).hexdigest()} for x in (tests,adapter)],
            'meter_argv':None,'tasks':[{'name':'multiply','repo':str(repo),'base':base,
            'goal':'Fix multiplication','allowed':['calc.py'],'budget':100,'energy_cap':1000,'timeout':20,
            'checks':[{'argv':[sys.executable,str(adapter),'--expect-cases','1',str(tests)+'::'+node],
                       'witness':witness} for node,witness in [('test_regression',False),('test_witness',True)]]}]}))
        catalog=apex.load_catalog(catalog_file)
        preflight=apex.preflight(catalog,root/'preflight')
        assert preflight['status']=='complete'
        rows=[]
        cases=[('correct','a*b','succeeded','known','verified',True),
               ('incorrect','0','succeeded','known','test_failed',False),
               ('rejected','a+b','rejected','known','author_rejected',False),
               ('unknown_usage','a*b','succeeded','unknown','incomplete',None),
               ('budget_overrun','a*b','succeeded','overrun','incomplete',None)]
        for name,expression,status,usage,expected,success in cases:
            def author(task, work, directory, env):
                ledger=EnergyBudget(Path(env[PATH_ENV]),env[ID_ENV]);key=ledger.reserve(50)
                ledger.settle(key,{'known':20,'unknown':None,'overrun':120}[usage])
                (work/'calc.py').write_text(f'def multiply(a,b):\n    return {expression}\n')
                p._json(directory/'author.json',{'status':status,'accepted':status=='succeeded',
                    'tokens':20,'calls':1,'cache_hit':False,'degraded':[],'dlq':[],
                    'diff':p._git(work,'diff').decode()})
                return {'returncode':0 if status=='succeeded' else 1,'timeout':False,'error':''}
            report=apex.run(catalog,root/name,author=author)
            row=report['rows'][0]
            assert row['status']==expected and row['success'] is success, row
            rows.append({'scenario':name,'status':row['status'],'success':row['success'],
                         'grade_complete':row['grade_complete'],'usage_complete':row['usage_complete'],
                         'scripted_reported_tokens':row['tokens_total'],'cost_micros':row['cost_micros'],
                         'evm_receipt':bool(row.get('evidence_vm')),'seconds':row['seconds']})
        result={'schema':'gf-apex-smoke-v1','source':'controlled author and synthetic usage; real Git clones and pytest processes',
                'live_model_calls':0,'baseline_preflight':preflight['status'],'scenarios':rows,
                'assertions_passed':len(rows),'source_unchanged':not bool(p._git(repo,'status','--porcelain')),
                'quality_comparison':False,'billing_measured':False}
        assert result['source_unchanged']
        args.out.write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
