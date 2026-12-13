#!/usr/bin/env python3
"""Compare completion edges with required evidence on a constructed corpus.

Real Git worktrees, host observations, SQLite and mock HTTP model calls. No
provider is contacted. The control intentionally has no required-range gate.
"""
from __future__ import annotations

import argparse
import asyncio
from dataclasses import replace
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from gigaforge.agents.context_compiler import read_range
from gigaforge.client.giga_client import GigaClient
from gigaforge.conductor import EvidenceRequirement
from gigaforge.core.agents import SubAgentRunner
from gigaforge.core.config import CoreConfig
from gigaforge.core.contracts import SubAgentSpec
from gigaforge.energetics import EnergyBudget, PATH_ENV, ID_ENV


class Token:
    async def aget_token(self): return 'mock-token'
    async def ainvalidate(self): pass


class Limiter:
    async def acquire(self, tokens): pass
    def update_retry_after(self, wait): pass


def git(root, *args):
    return subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True,text=True).stdout


async def request(handler):
    client=GigaClient(Token(),Limiter(),http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    try:
        reply=await client.chat('test-model',[{'role':'user','content':'hello'}],max_tokens=50)
        assert reply.content=='ok'
    finally:
        await client._http.aclose()


def trial(root, ledger_path, scenario, mode):
    ledger=EnergyBudget.initialize(ledger_path,100000)
    os.environ[PATH_ENV]=str(ledger.path);os.environ[ID_ENV]=ledger.identity
    calls=[];callbacks=[];created=[]
    def child(s,ctx):
        callbacks.append(s.name)
        if s.name=='inspect' and scenario!='missing':
            workspace=Path(ctx.extras['worktree'])
            if scenario=='stale': (workspace/'src.py').write_text('modified\nversion\n')
            read_range(workspace,'src.py',1,1 if scenario=='partial' else 2,
                       observer=ctx.collective.publish_range)
        def handler(req):
            calls.append(s.name)
            return httpx.Response(200,json={'choices':[{'message':{'content':'ok'}}], 'usage':{'total_tokens':10}})
        asyncio.run(request(handler))
        return {'ok':True,'tokens':10,'calls':1,'cost_micros':0,'usage_reported':True}
    specs=[SubAgentSpec('inspect','inspect',focus_paths=('src.py',),budget_tokens=100),
           SubAgentSpec('followup','use line two',focus_paths=('src.py',),budget_tokens=100,
                        depends_on=('inspect',))]
    if mode=='evidence':
        specs[1]=replace(specs[1],requires_evidence=(EvidenceRequirement('inspect','src.py',2,2),))
    runner=SubAgentRunner(child,config=CoreConfig(repo_root=str(root)),max_workers=1)
    original=runner.worktrees.create
    def create(name,**kwargs):
        created.append(name);return original(name,**kwargs)
    runner.worktrees.create=create
    start=time.perf_counter();results=runner.spawn(specs,parallel=False);elapsed=time.perf_counter()-start
    allowed=mode=='completion' or scenario=='valid'
    assert [r.ok for r in results]==[True,allowed]
    assert callbacks==calls==(['inspect','followup'] if allowed else ['inspect'])
    assert git(root,'status','--porcelain')=='' and not runner.worktrees.active()
    summary=ledger.summary()
    assert summary['pending_attempts']==summary['unknown_attempts']==0
    return {'seconds':elapsed,'model_attempts':len(calls),'worktrees':len(created),
            'followup_started':allowed,'charged_allocation_units':summary['charged'],
            'followup_error':results[1].error}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True);parser.add_argument('--iterations',type=int,default=5)
    args=parser.parse_args()
    if not 1<=args.iterations<=30:parser.error('iterations must be 1–30')
    os.environ['GIGAFORGE_COLLECTIVE']='active'
    rows=[]
    with tempfile.TemporaryDirectory(prefix='gf-symbiosis-') as td:
        root=Path(td)/'repo';root.mkdir();(root/'src.py').write_text('first\nsecond\n')
        (root/'.gitignore').write_text('.gigaforge/\n')
        git(root,'init','-q');git(root,'add','.');git(root,'-c','user.name=Replay','-c','user.email=replay@example.invalid','commit','-qm','base')
        for i in range(args.iterations):
            for scenario in ('valid','missing','partial','stale'):
                order=['completion','evidence'][::(-1 if i%2 else 1)]
                row={'pair':i,'scenario':scenario,'order':order}
                for mode in order:
                    row[mode]=trial(root,Path(td)/f'{i}-{scenario}-{mode}.sqlite3',scenario,mode)
                rows.append(row)
    summary={mode:{'model_attempts':sum(r[mode]['model_attempts'] for r in rows),
                   'worktrees':sum(r[mode]['worktrees'] for r in rows),
                   'charged_allocation_units':sum(r[mode]['charged_allocation_units'] for r in rows),
                   'qualified_followups':sum(r[mode]['followup_started'] for r in rows if r['scenario']=='valid'),
                   'unqualified_followups':sum(r[mode]['followup_started'] for r in rows if r['scenario']!='valid'),
                   'median_seconds':statistics.median(r[mode]['seconds'] for r in rows)}
             for mode in ('completion','evidence')}
    result={'schema':'gf-symbiosis-replay-v1','scenario':'constructed source-observation contract; three of four cases lack fresh complete evidence',
            'live_llm':False,'transport':'httpx.MockTransport','iterations_per_case':args.iterations,
            'summary':summary,'trials':rows}
    args.out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(summary,indent=2))


if __name__=='__main__':main()
