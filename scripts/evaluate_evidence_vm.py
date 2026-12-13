#!/usr/bin/env python3
"""Paired exact-output and latency evaluation on current GigaForge source.

No model calls; graph retrieval is explicitly on to exercise both operators.
Cold/warm timings include fresh discovery, reads, hashes, BM25 and rendering.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import statistics
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from evaluate_context import load_compiler
from gigaforge.evidence_vm import EvidenceVM, Operator, Instruction


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',type=Path,default=Path('.'))
    p.add_argument('--cases',type=Path,default=Path('docs/context_eval_cases.json'))
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    queries=[c['query'] for c in json.loads(args.cases.read_text())]
    cc=load_compiler()
    rows=[]
    with tempfile.TemporaryDirectory(prefix='gf-evm-') as name:
        root=Path(name)
        shutil.copytree(args.repo/'gigaforge',root/'gigaforge',ignore=shutil.ignore_patterns('__pycache__','.git'))
        vm=cc.context_vm()
        for phase in ('initial','warm','one_file_edit'):
            if phase=='one_file_edit':
                f=root/'gigaforge/agents/context_compiler.py'
                f.write_bytes(f.read_bytes()+b'\n# EVM diagnostic edit\n')
            for i,query in enumerate(queries):
                row=dict(phase=phase,query=query)
                before=vm.stats()
                values={}
                # Alternate execution order to reduce systematic warm filesystem effects.
                for label in (('uncached','evm') if i%2==0 else ('evm','uncached')):
                    start=time.perf_counter()
                    result=cc.compile_context(root,query,graph=True,vm=vm if label=='evm' else None)
                    row[label+'_seconds']=time.perf_counter()-start
                    values[label]=result
                after=vm.stats()
                row.update(equal=values['uncached']==values['evm'],partial=values['evm'].incomplete,
                           hits=after['hits']-before['hits'],misses=after['misses']-before['misses'],
                           cache_bytes=after['bytes'],cache_entries=after['entries'])
                if not row['equal']:
                    raise RuntimeError(f'output mismatch {phase}: {query}')
                rows.append(row)
    summary={}
    for phase in ('initial','warm','one_file_edit'):
        subset=[r for r in rows if r['phase']==phase]
        summary[phase]=dict(pairs=len(subset),exact_matches=sum(r['equal'] for r in subset),
                            uncached_median_s=statistics.median(r['uncached_seconds'] for r in subset),
                            evm_median_s=statistics.median(r['evm_seconds'] for r in subset),
                            cache_hits=sum(r['hits'] for r in subset),cache_misses=sum(r['misses'] for r in subset),
                            partial_cases=sum(r['partial'] for r in subset))
    # Synthetic small dependency graph: value changes stop at an unchanged intermediate.
    vm=EvidenceVM((Operator('parity','1',('int',),'int',lambda x:x%2),
                   Operator('double','1',('int',),'int',lambda x:x*2)))
    program=(Instruction('parity','parity',('x',)),Instruction('answer','double',('parity',)))
    a=vm.evaluate({'x':1},program); b=vm.evaluate({'x':3},program)
    report=dict(scope='source-only diagnostic, forced graph, exact result parity; no LLM',summary=summary,
                early_cutoff=dict(initial_executed=a.executed,changed_executed=b.executed,
                                  changed_reused=b.reused,same_output=a.value('answer')==b.value('answer'),
                                  changed_receipt=a.receipts['answer']!=b.receipts['answer']),rows=rows)
    args.out.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='rows'},indent=2))

if __name__=='__main__':main()
