#!/usr/bin/env python3
"""Compare local minimax and exact lookahead on files and paired Git interventions.

Constructed counterexample, not a representative benchmark or live LLM run.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gigaforge import apex, causality, hypothesis
from evaluate_causality import git

WORLDS = list('ABCDEF')
SUBSETS = ['A','AB','AC','BD']
MODES = ('minimax','lookahead')


def static_run(iterations):
    rows=[]
    with tempfile.TemporaryDirectory(prefix='gf-lookahead-files-') as td:
        root=Path(td)
        for wi,world in enumerate(WORLDS):
            spec={'hypotheses':WORLDS,'limit':2,'probes':[]}
            for m in SUBSETS:
                path=f'{m}.py';(root/path).write_text('yes' if world in m else 'no')
                spec['probes'].append({'id':'p'+m,'path':path,'literal':'yes','present':list(m)})
            row={'world':world}
            for mode in MODES[::(-1 if wi%2 else 1)]:
                plan=hypothesis.parse(json.dumps(dict(spec,strategy=mode)))
                timings=[]
                for _ in range(iterations):
                    start=time.perf_counter_ns();r=hypothesis.evaluate(root,plan);timings.append(time.perf_counter_ns()-start)
                    assert world in r['remaining'] and r['attempted']<=2
                row[mode]={'remaining':r['remaining'],'attempts':r['attempted'],'probes':[x['id'] for x in r['observations']],
                           'median_us':statistics.median(timings)/1000}
            rows.append(row)
    return rows


def causal_run():
    rows=[]
    with tempfile.TemporaryDirectory(prefix='gf-lookahead-git-') as td:
        root=Path(td)
        for wi,world in enumerate(WORLDS):
            directory=root/world;directory.mkdir();repo=directory/'repo';repo.mkdir()
            git(repo,'init','-q')
            (repo/'world.py').write_text(f'WORLD = {world!r}\n')
            source='from world import WORLD\nMASK = ""\ndef fixed():\n    return WORLD in MASK\n'
            (repo/'solver.py').write_text(source)
            git(repo,'add','.');git(repo,'-c','user.name=Replay','-c','user.email=replay@example.invalid','commit','-qm','base')
            base=git(repo,'rev-parse','HEAD').decode().strip()
            cp=directory/'catalog.json'
            cp.write_text(json.dumps({'schema':apex.SCHEMA,'environment_id':'a'*64,'assets':[],'meter_argv':None,'tasks':[
                {'name':'diagnosis','repo':str(repo),'base':base,'goal':'Distinguish synthetic activation conditions','allowed':['solver.py'],
                 'checks':[{'argv':[sys.executable,'-B','-c','from solver import fixed; assert isinstance(fixed(),bool)'],'witness':False},
                           {'argv':[sys.executable,'-B','-c','from solver import fixed; assert fixed()'],'witness':True}],
                 'budget':100,'energy_cap':1000,'timeout':10}]}))
            cat=apex.load_catalog(cp);probes=[]
            for m in SUBSETS:
                (repo/'solver.py').write_text(source.replace('MASK = ""',f'MASK = {m!r}'))
                probes.append({'id':'p'+m,'patch':git(repo,'diff').decode(),'check':1,'passes':list(m)})
            git(repo,'checkout','--','solver.py');row={'world':world,'base':base}
            for mode in MODES[::(-1 if wi%2 else 1)]:
                pp=directory/f'{mode}.json'
                pp.write_text(json.dumps({'schema':causality.SCHEMA,'catalog_sha256':cat.identity,'task':'diagnosis',
                    'hypotheses':WORLDS,'probes':probes,'limit':2,'repetitions':1,'strategy':mode}))
                r=causality.run(cat,causality.load_plan(pp,cat),directory/mode,trust_local_code=True)
                assert r['evidence_valid'] and r['status']!='incomplete' and world in r['remaining'],r
                assert not git(repo,'status','--porcelain')
                row[mode]={'remaining':r['remaining'],'attempts':r['check_attempts'],'probes':[x['id'] for x in r['observations']],
                           'seconds':r['seconds'],'plan_sha256':r['plan_sha256'],'receipts':[x['receipt_sha256'] for x in r['observations']]}
            rows.append(row)
    return rows


def summarize(rows):
    return {mode:{'worst_remaining':max(len(r[mode]['remaining']) for r in rows),
                  'mean_remaining':statistics.mean(len(r[mode]['remaining']) for r in rows),
                  'resolved_worlds':sum(len(r[mode]['remaining'])==1 for r in rows),
                  'total_attempts':sum(r[mode]['attempts'] for r in rows),
                  **({'median_us_across_worlds':statistics.median(r[mode]['median_us'] for r in rows)} if 'median_us' in rows[0][mode] else {'total_seconds':sum(r[mode]['seconds'] for r in rows)})}
            for mode in MODES}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True);parser.add_argument('--iterations',type=int,default=200)
    args=parser.parse_args()
    if not 1<=args.iterations<=10000:parser.error('iterations must be 1-10000')
    static=static_run(args.iterations);causal=causal_run()
    result={'schema':'gf-foresight-replay-v1','scenario':'constructed counterexample with 6 possible worlds and four binary predicates; no representative task sample',
            'probe_limit':2,'repetitions':1,'iterations_per_static_world_and_mode':args.iterations,'live_llm':False,
            'static':{'summary':summarize(static),'worlds':static},'causal':{'summary':summarize(causal),'worlds':causal}}
    args.out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:result[k]['summary'] for k in ('static','causal')},indent=2))


if __name__=='__main__':main()
