#!/usr/bin/env python3
"""Controlled directional import retrieval benchmark (no model, no network)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gigaforge.agents.context_compiler import ImportFocus, compile_context, context_vm


def put(root, path, body):
    p=root/path
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(body,encoding='utf-8')
    return p


def evaluate(iterations):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        anchor=put(root,'pkg/controller.py','\n'.join(f'from . import engine{i}' for i in range(6))+'\n\ndef entry():\n    return 17\n')
        targets={f'pkg/engine{i}.py' for i in range(6)}
        importers={f'pkg/client{i}.py' for i in range(6)}
        for path in sorted(targets):put(root,path,'def process():\n    return 17\n')
        for path in sorted(importers):put(root,path,'from .controller import entry\n\ndef run():\n    return entry()\n')
        for i in range(96):
            put(root,f'noise/decoy{i:03}.py','entry = 99\n'*24)
        for i in range(40):put(root,f'docs/entry{i:02}.md','entry '*80+'\n')
        anchor_sha=hashlib.sha256(anchor.read_bytes()).hexdigest()
        report={}
        # Shared query includes the known anchor in all arms. The directional
        # arms additionally get its digest and requested relationship.
        query='pkg/controller.py entry'
        for direction,expected in [('imports',targets),('importers',importers)]:
            modes={'legacy_auto':{},'legacy_graph':{'graph':True},
                   'legacy_auto_warm_evm':{'vm':context_vm()},
                   'legacy_graph_warm_evm':{'graph':True,'vm':context_vm()},
                   'focused':{'focus':ImportFocus('pkg/controller.py',anchor_sha,direction)},
                   'focused_warm_evm':{'focus':ImportFocus('pkg/controller.py',anchor_sha,direction),'vm':context_vm()}}
            data={}
            for mode,kwargs in modes.items():
                if 'vm' in kwargs:compile_context(root,query,**kwargs)
                timings=[];snapshot=None
                for _ in range(iterations):
                    started=time.perf_counter_ns()
                    result=compile_context(root,query,**kwargs)
                    timings.append((time.perf_counter_ns()-started)/1e6)
                    returned={h.path for h in result.hits}
                    row={'returned_paths':sorted(returned),'expected_paths_retrieved':len(returned&expected),
                         'unrelated_paths':len(returned-expected),'scanned_files':result.scanned_files,
                         'scanned_bytes':result.scanned_bytes,'ranked_passages':result.passages,
                         'observation_chars':len(result.text),'partial':result.incomplete}
                    if snapshot is None:snapshot=row
                    else:assert row==snapshot
                snapshot['median_ms']=round(statistics.median(timings),3)
                if 'vm' in kwargs:snapshot['evm_stats']=kwargs['vm'].stats()
                if mode.startswith('focused'):
                    assert set(snapshot['returned_paths'])==expected
                data[mode]=snapshot
            report[direction]={'fixture_expected_paths':sorted(expected),'modes':data}
        return {'schema':'gf-import-navigation-local-v1','iterations_per_arm':iterations,
                'fixture_files':149,'query':query,'anchor_sha256':anchor_sha,
                'compiler_sha256':hashlib.sha256((Path(__file__).resolve().parents[1]/'gigaforge/agents/context_compiler.py').read_bytes()).hexdigest(),
                'directions':report,'note':'Synthetic static import localization with known anchor. Compiler only; no model, token billing, full-agent task success, or proof of runtime dependency. Legacy arms use the current unchanged lexical/undirected selection semantics.'}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--iterations',type=int,default=30)
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args()
    if not 1<=args.iterations<=1000:ap.error('iterations must be in [1,1000]')
    report=evaluate(args.iterations)
    args.out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
