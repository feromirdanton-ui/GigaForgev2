#!/usr/bin/env python3
"""Compare a topological wave barrier with the native ready queue.

Uses real worktrees and scripted delays, never a provider or a model. Both
policies honor the same completion dependencies. Not a representative benchmark.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gigaforge.core.agents import SubAgentRunner
from gigaforge.core.config import CoreConfig
from gigaforge.core.contracts import SubAgentSpec

DELAYS = {'scan': .05, 'independent': .25, 'followup': .25}


def git(root,*args):
    return subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True,text=True).stdout


def trial(root, mode):
    started=time.perf_counter();times={};lock=threading.Lock();active=0;peak=0
    def child(spec,ctx):
        nonlocal active,peak
        with lock:
            if spec.name=='followup':
                assert 'finished' in times['scan']
            times[spec.name]={'started':time.perf_counter()-started}
            active+=1;peak=max(peak,active)
        time.sleep(DELAYS[spec.name])
        with lock:
            times[spec.name]['finished']=time.perf_counter()-started
            active-=1
        return {'ok':True,'tokens':0,'calls':0,'cost_micros':0,'usage_reported':True}
    specs=[SubAgentSpec('scan','scan',budget_tokens=100),
           SubAgentSpec('independent','independent',budget_tokens=100),
           SubAgentSpec('followup','follow up',budget_tokens=100,depends_on=('scan',))]
    runner=SubAgentRunner(child,config=CoreConfig(repo_root=str(root)),max_workers=2)
    if mode=='wave_barrier':
        results=runner.spawn(specs[:2])+runner.spawn([replace(specs[2],depends_on=())])
    else:
        results=runner.spawn(specs)
    elapsed=time.perf_counter()-started
    assert all(r.ok for r in results),[r.error for r in results]
    assert peak<=2 and len(times)==3
    assert times['followup']['started']>=times['scan']['finished']
    assert not runner.worktrees.active() and not git(root,'status','--porcelain')
    return {'seconds':elapsed,'peak_workers':peak,'callbacks':len(times),
            'followup_overlaps_independent':times['followup']['started']<times['independent']['finished'],
            'events_seconds':times}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True);parser.add_argument('--iterations',type=int,default=5)
    args=parser.parse_args()
    if not 1<=args.iterations<=100:parser.error('iterations must be 1–100')
    os.environ['GIGAFORGE_COLLECTIVE']='off'  # compare scheduling, not sharing
    rows=[]
    with tempfile.TemporaryDirectory(prefix='gf-conductor-') as td:
        root=Path(td)/'repo';root.mkdir();(root/'src.py').write_text('value = 1\n')
        (root/'.gitignore').write_text('.gigaforge/\n')
        git(root,'init','-q');git(root,'add','.');git(root,'-c','user.name=Replay','-c','user.email=replay@example.invalid','commit','-qm','base')
        for i in range(args.iterations):
            order=['wave_barrier','ready_queue'][::(-1 if i%2 else 1)]
            row={'pair':i,'order':order}
            for mode in order:row[mode]=trial(root,mode)
            rows.append(row)
    summary={mode:{'median_seconds':statistics.median(r[mode]['seconds'] for r in rows),
                   'overlap_pairs':sum(r[mode]['followup_overlaps_independent'] for r in rows),
                   'total_callbacks':sum(r[mode]['callbacks'] for r in rows),
                   'peak_workers':max(r[mode]['peak_workers'] for r in rows)}
             for mode in ('wave_barrier','ready_queue')}
    result={'schema':'gf-conductor-replay-v1','scenario':'constructed three-actor dependency graph with scripted waits and real Git worktrees',
            'live_llm':False,'collective':'off','declared_wait_seconds':DELAYS,'pairs':args.iterations,
            'summary':summary,'trials':rows}
    args.out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(summary,indent=2))


if __name__=='__main__':main()
