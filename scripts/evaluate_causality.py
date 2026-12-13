#!/usr/bin/env python3
"""Paired synthetic intervention replay with real Git and independent processes."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gigaforge import apex, causality


def git(repo,*args):
    return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.DEVNULL)


def run():
    worlds=list('ABCDEF')
    subsets=[(f'p{x}',[x]) for x in worlds[:-1]]+[('balanced',worlds[:3])]
    results=[]
    with tempfile.TemporaryDirectory(prefix='gf-causal-replay-') as td:
        root=Path(td)
        for wi,world in enumerate(worlds):
            directory=root/world;directory.mkdir();repo=directory/'repo';repo.mkdir()
            git(repo,'init','-q')
            (repo/'world.py').write_text(f'WORLD = {world!r}\n')
            source='from world import WORLD\nMASK = ""\ndef fixed():\n    return WORLD in MASK\n'
            (repo/'solver.py').write_text(source)
            git(repo,'add','.');git(repo,'-c','user.name=Replay','-c','user.email=replay@example.invalid','commit','-qm','base')
            base=git(repo,'rev-parse','HEAD').decode().strip()
            catalog_path=directory/'catalog.json'
            catalog_path.write_text(json.dumps({'schema':apex.SCHEMA,'environment_id':'a'*64,'assets':[],'meter_argv':None,'tasks':[
                {'name':'diagnosis','repo':str(repo),'base':base,'goal':'Distinguish synthetic activation conditions','allowed':['solver.py'],
                 'checks':[{'argv':[sys.executable,'-B','-c','from solver import fixed; assert isinstance(fixed(),bool)'],'witness':False},
                           {'argv':[sys.executable,'-B','-c','from solver import fixed; assert fixed()'],'witness':True}],
                 'budget':100,'energy_cap':1000,'timeout':10}]}))
            cat=apex.load_catalog(catalog_path)
            probes=[]
            for name,members in subsets:
                (repo/'solver.py').write_text(source.replace('MASK = ""',f'MASK = {"".join(members)!r}'))
                probes.append({'id':name,'patch':git(repo,'diff').decode(),'check':1,'passes':members})
            git(repo,'checkout','--','solver.py')
            row={'world':world,'base':base}
            for strategy in (('declared','minimax') if wi%2==0 else ('minimax','declared')):
                plan_path=directory/f'{strategy}.json'
                plan_path.write_text(json.dumps({'schema':causality.SCHEMA,'catalog_sha256':cat.identity,'task':'diagnosis',
                    'hypotheses':worlds,'probes':probes,'limit':3,'repetitions':1,'strategy':strategy}))
                start=time.monotonic()
                r=causality.run(cat,causality.load_plan(plan_path,cat),directory/strategy,trust_local_code=True)
                assert r['evidence_valid'] and r['status']!='incomplete' and world in r['remaining'],r
                assert not git(repo,'status','--porcelain')
                row[strategy]={'remaining':r['remaining'],'attempts':r['check_attempts'],'probes':[x['id'] for x in r['observations']],
                               'seconds':round(time.monotonic()-start,6),'plan_sha256':r['plan_sha256'],
                               'receipts':[x['receipt_sha256'] for x in r['observations']]}
            results.append(row)
    modes={}
    for name in ('declared','minimax'):
        modes[name]={'resolved_worlds':sum(len(r[name]['remaining'])==1 for r in results),
                     'total_check_attempts':sum(r[name]['attempts'] for r in results),
                     'mean_remaining':sum(len(r[name]['remaining']) for r in results)/len(results),
                     'total_seconds':round(sum(r[name]['seconds'] for r in results),3)}
    return {'schema':'gf-causality-replay-v1','scenario':'six constructed activation conditions; Git patches modify MASK only; independent control/candidate subprocesses',
            'probe_limit':3,'repetitions':1,'live_llm':False,'modes':modes,'worlds':results}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    r=run();args.out.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r['modes'],indent=2))


if __name__=='__main__':main()
