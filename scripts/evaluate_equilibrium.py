#!/usr/bin/env python3
"""Matched resource-policy comparison using the existing Economy workload.

Includes a root-heavy counterexample: completion-bound redistribution cannot
increase a running producer's quota. All arms use the current runtime and
identical mock HTTP responses; this is not a live model or billing benchmark.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import statistics
import tempfile

from evaluate_economy import CASES, COST, git, trial

MODES=('shared','delegated','elastic')
WORKLOADS={**CASES,'root_heavy':((3,3),(1,1))}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--iterations',type=int,default=10)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    if not 1<=args.iterations<=30: p.error('iterations must be 1–30')
    os.environ['GIGAFORGE_RUNTIME_PROFILE']='native'
    os.environ['GIGAFORGE_REACT_ENGINE']='native'
    os.environ['GIGAFORGE_COLLECTIVE']='off'
    rows=[]
    with tempfile.TemporaryDirectory(prefix='gf-equilibrium-') as td:
        root=Path(td)/'repo'; root.mkdir()
        (root/'src.py').write_text('value = 1\n')
        (root/'.gitignore').write_text('.gigaforge/\n')
        git(root,'init','-q'); git(root,'add','.')
        git(root,'-c','user.name=Replay','-c','user.email=replay@example.invalid','commit','-qm','base')
        for i in range(args.iterations):
            for j,case in enumerate(WORKLOADS):
                order=list(MODES); shift=(i+j)%3
                order=order[shift:]+order[:shift]
                if (i+j)%2: order.reverse()
                row={'matched_set':i,'scenario':case,'order':order}
                for mode in order:
                    row[mode]=trial(root,Path(td)/f'{i}-{case}-{mode}.sqlite3',case,mode,workloads=WORKLOADS)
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
                                 'transferred_units':sum(r.get('transferred_units',0) for r in arm),
                                 'median_seconds':statistics.median(r['seconds'] for r in arm)}
    report={'schema':'gf-equilibrium-replay-v1','live_llm':False,'transport':'httpx.MockTransport',
            'iterations_per_case':args.iterations,'matched_sets':len(rows),'runs':len(rows)*len(MODES),
            'allocation_per_attempt':COST,'global_capacity':4*COST,'initial_per_agent':2*COST,
            'elastic_successor_maximum':3*COST,'workloads':WORKLOADS,'summary':summary,'trials':rows,
            'scope':'constructed workloads, same completion DAG, actual worktrees and SQLite; controls are preserved policies in current code; no live billing or quality estimate'}
    args.out.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(summary,indent=2))


if __name__=='__main__': main()
