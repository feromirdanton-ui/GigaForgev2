#!/usr/bin/env python3
"""Matched comparison of reserved live contingency and existing policies.

Constructed workloads with real native worktrees, actual HTTP client code and
SQLite; no LLM inference. All arms use the same global capacity and task demand.
The delegated arms guarantee two request units per child. A fifth unit remains
free in fixed/completion-only controls, and is held by the two live policies.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import statistics
import tempfile
import time

from evaluate_economy import (COST, git, request, httpx, BudgetExceeded,
                              SubAgentRunner, CoreConfig, SubAgentSpec,
                              EnergyBudget, PATH_ENV, ID_ENV, allocation_units)

MODES = ('shared', 'fixed', 'completion', 'live_both', 'live_successor')
WORKLOADS = {
    'balanced': ((2, 2), (2, 2)),
    'greedy': ((5, 2), (2, 2)),
    'successor_heavy': ((1, 1), (4, 4)),
    'root_heavy': ((3, 3), (2, 2)),
    'contended_pool': ((3, 2), (3, 3)),
}


def expected_counts(workload, mode):
    """Independent two-actor arithmetic for this specific workload."""
    (demand, required), (next_demand, _) = workload
    if mode == 'shared':
        first = min(demand, 5)
        allowance = 5-first
    else:
        first = min(demand, 3 if mode == 'live_both' else 2)
        allowance = 2
        if mode in ('completion', 'live_both', 'live_successor'):
            allowance += max(0, 2-first)
        if mode.startswith('live_'):
            allowance += 1-max(0, first-2)
        allowance = min(4, allowance)
    return first, min(next_demand, allowance) if first >= required else 0


def trial(root, path, scenario, mode):
    b = EnergyBudget.initialize(path, 5*COST)
    os.environ[PATH_ENV], os.environ[ID_ENV] = str(b.path), b.identity
    calls = {'first': 0, 'next': 0}
    limits = dict(zip(calls, WORKLOADS[scenario]))
    def child(s, ctx):
        demand, required = limits[s.name]
        def handler(req):
            assert allocation_units(json.loads(req.content)) == COST
            calls[s.name] += 1
            return httpx.Response(200, json={'choices':[{'message':{'content':'ok'}}], 'usage':{'total_tokens':10}})
        for _ in range(demand):
            try:
                asyncio.run(request(handler))
            except BudgetExceeded:
                break
        return {'ok':calls[s.name]>=required,'tokens':10*calls[s.name], 'calls':calls[s.name],
                'cost_micros':0,'usage_reported':True}
    quota = 0 if mode=='shared' else 2*COST
    live = mode.startswith('live_')
    specs = [SubAgentSpec('first','inspect',budget_tokens=100,energy_units=quota,
                          energy_max_units=3*COST if mode=='live_both' else 0,
                          energy_live=mode=='live_both', energy_contingency_units=COST if live else 0),
             SubAgentSpec('next','follow up',budget_tokens=100,depends_on=('first',),energy_units=quota,
                          energy_max_units=4*COST if mode in ('completion','live_both','live_successor') else 0,
                          energy_live=live)]
    runner = SubAgentRunner(child,config=CoreConfig(repo_root=str(root)),max_workers=1)
    start=time.perf_counter(); rows=runner.spawn(specs,parallel=False); elapsed=time.perf_counter()-start
    summary=b.summary()
    assert summary['charged']==sum(calls.values())*COST
    assert summary['pending_attempts']==summary['unknown_attempts']==0
    assert summary.get('delegated_held',0)==0
    assert git(root,'status','--porcelain')=='' and not runner.worktrees.active()
    assert tuple(calls.values()) == expected_counts(WORKLOADS[scenario], mode)
    import sqlite3
    drawn=0
    if live:
        with sqlite3.connect(b.path) as db:
            drawn=db.execute('SELECT COALESCE(SUM(units),0) FROM energy_draws_v1').fetchone()[0]
    return {'seconds':elapsed,'attempts':calls,'completed':{r.name:r.ok for r in rows},
            'charged':summary['charged'],'remaining':summary['remaining'],'drawn_units':drawn,
            'transferred_units':sum(t['units'] for r in rows for t in r.metrics.get('energy_redistributed',[]))}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--iterations',type=int,default=5)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    if not 1<=args.iterations<=30: p.error('iterations must be 1–30')
    os.environ.update(GIGAFORGE_RUNTIME_PROFILE='native',GIGAFORGE_REACT_ENGINE='native',GIGAFORGE_COLLECTIVE='off')
    rows=[]
    with tempfile.TemporaryDirectory(prefix='gf-vitality-') as td:
        root=Path(td)/'repo';root.mkdir()
        (root/'src.py').write_text('value = 1\n');(root/'.gitignore').write_text('.gigaforge/\n')
        git(root,'init','-q');git(root,'add','.');git(root,'-c','user.name=Replay','-c','user.email=replay@example.invalid','commit','-qm','base')
        for i in range(args.iterations):
            for j,case in enumerate(WORKLOADS):
                shift=(i+j)%len(MODES); order=MODES[shift:]+MODES[:shift]
                if (i+j)%2: order=order[::-1]
                row={'matched_set':i,'scenario':case,'order':order}
                for mode in order:
                    row[mode]=trial(root,Path(td)/f'{i}-{case}-{mode}.sqlite3',case,mode)
                rows.append(row)
    summary={}
    for case in WORKLOADS:
        summary[case]={}
        for mode in MODES:
            arm=[r[mode] for r in rows if r['scenario']==case]
            summary[case][mode]={'completed_batches':sum(all(r['completed'].values()) for r in arm),
                                 'completed_agents':sum(sum(r['completed'].values()) for r in arm),
                                 'attempts':sum(sum(r['attempts'].values()) for r in arm),
                                 'charged':sum(r['charged'] for r in arm),
                                 'drawn_units':sum(r['drawn_units'] for r in arm),
                                 'transferred_units':sum(r['transferred_units'] for r in arm),
                                 'median_seconds':statistics.median(r['seconds'] for r in arm)}
    report={'schema':'gf-vitality-replay-v1','live_llm':False,'transport':'httpx.MockTransport',
            'iterations_per_case':args.iterations,'matched_sets':len(rows),'runs':len(rows)*len(MODES),
            'allocation_per_attempt':COST,'global_capacity':5*COST,'initial_per_agent':2*COST,
            'contingency_units':COST,'root_maximum':3*COST,'successor_maximum':4*COST,
            'workloads':WORKLOADS,'summary':summary,'trials':rows,
            'scope':'constructed workloads, same completion DAG, actual worktrees and SQLite; controls are current policies, not separate binaries; no live billing or quality estimate'}
    args.out.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
