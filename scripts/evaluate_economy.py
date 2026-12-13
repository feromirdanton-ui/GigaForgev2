#!/usr/bin/env python3
"""Paired quota-allocation study with real native worktrees and mock HTTP.

The workloads are deliberately constructed: no inference or actual billing.
A balanced case, greedy producer and asymmetric demand expose both advantages
and opportunity costs of hard per-agent limits.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from evaluate_symbiosis import git, request
from gigaforge.client.errors import BudgetExceeded
from gigaforge.core.agents import SubAgentRunner
from gigaforge.core.config import CoreConfig
from gigaforge.core.contracts import SubAgentSpec
from gigaforge.energetics import EnergyBudget, PATH_ENV, ID_ENV, allocation_units

COST = allocation_units({'model':'test-model','messages':[{'role':'user','content':'hello'}],
                         'temperature':.2,'stream':False,'max_tokens':50})
CASES = {'balanced':((2,2),(2,2)), 'greedy':((4,2),(2,2)), 'asymmetric':((1,1),(3,3))}


def trial(root, path, scenario, mode, *, workloads=CASES):
    if mode not in ('shared', 'delegated', 'elastic'):
        raise ValueError('unknown quota policy')
    b=EnergyBudget.initialize(path,4*COST)
    os.environ[PATH_ENV]=str(b.path);os.environ[ID_ENV]=b.identity
    calls={'first':0,'next':0}; denied={'first':0,'next':0}
    limits=dict(zip(calls,workloads[scenario]))
    def child(s,ctx):
        demand, required=limits[s.name]
        def handler(req):
            assert allocation_units(json.loads(req.content))==COST
            calls[s.name]+=1
            return httpx.Response(200,json={'choices':[{'message':{'content':'ok'}}], 'usage':{'total_tokens':10}})
        for _ in range(demand):
            try: asyncio.run(request(handler))
            except BudgetExceeded:
                denied[s.name]+=1;break
        return {'ok':calls[s.name]>=required,'tokens':10*calls[s.name], 'calls':calls[s.name],
                'cost_micros':0,'usage_reported':True}
    quota=0 if mode=='shared' else 2*COST
    specs=[SubAgentSpec('first','inspect',budget_tokens=100,energy_units=quota),
           SubAgentSpec('next','follow up',budget_tokens=100,depends_on=('first',),energy_units=quota,
                        energy_max_units=3*COST if mode=='elastic' else 0)]
    runner=SubAgentRunner(child,config=CoreConfig(repo_root=str(root)),max_workers=1)
    start=time.perf_counter(); rows=runner.spawn(specs,parallel=False); elapsed=time.perf_counter()-start
    summary=b.summary()
    assert summary['charged']==sum(calls.values())*COST
    assert summary['pending_attempts']==summary['unknown_attempts']==0
    assert summary.get('delegated_held',0)==0
    assert git(root,'status','--porcelain')=='' and not runner.worktrees.active()
    first, required=limits['first']
    n=min(first,4 if mode=='shared' else 2)
    allowance=4-n if mode=='shared' else 2 if mode=='delegated' else min(3,4-n)
    m=min(limits['next'][0],allowance) if n>=required else 0
    assert tuple(calls.values())==(n,m)
    result={'seconds':elapsed,'attempts':calls,'denials':denied,'completed':{r.name:r.ok for r in rows},
            'charged':summary['charged'],'remaining':summary['remaining']}
    if mode=='elastic':
        result['transferred_units']=sum(t['units'] for r in rows for t in r.metrics.get('energy_redistributed',[]))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--iterations',type=int,default=10);p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    if not 1<=args.iterations<=30:p.error('iterations must be 1–30')
    os.environ['GIGAFORGE_RUNTIME_PROFILE']='native';os.environ['GIGAFORGE_REACT_ENGINE']='native'
    os.environ['GIGAFORGE_COLLECTIVE']='off'
    rows=[]
    with tempfile.TemporaryDirectory(prefix='gf-economy-') as td:
        root=Path(td)/'repo';root.mkdir();(root/'src.py').write_text('value = 1\n');(root/'.gitignore').write_text('.gigaforge/\n')
        git(root,'init','-q');git(root,'add','.');git(root,'-c','user.name=Replay','-c','user.email=replay@example.invalid','commit','-qm','base')
        for i in range(args.iterations):
            for case in CASES:
                order=['shared','delegated'][::(-1 if i%2 else 1)]
                row={'pair':i,'scenario':case,'order':order}
                for mode in order:row[mode]=trial(root,Path(td)/f'{i}-{case}-{mode}.sqlite3',case,mode)
                rows.append(row)
    summary={case:{mode:{'attempts':sum(sum(r[mode]['attempts'].values()) for r in rows if r['scenario']==case),
                         'completed_batches':sum(all(r[mode]['completed'].values()) for r in rows if r['scenario']==case),
                         'completed_agents':sum(sum(r[mode]['completed'].values()) for r in rows if r['scenario']==case),
                         'charged':sum(r[mode]['charged'] for r in rows if r['scenario']==case),
                         'median_seconds':statistics.median(r[mode]['seconds'] for r in rows if r['scenario']==case)}
                   for mode in ('shared','delegated')} for case in CASES}
    out={'schema':'gf-economy-replay-v1','live_llm':False,'transport':'httpx.MockTransport','iterations_per_case':args.iterations,
         'allocation_per_attempt':COST,'global_capacity':4*COST,'delegated_per_agent':2*COST,
         'workloads':CASES,'summary':summary,'trials':rows,
         'scope':'constructed workloads, same completion DAG, actual worktrees and SQLite; no live billing or quality estimate'}
    args.out.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(summary,indent=2))


if __name__=='__main__':main()
