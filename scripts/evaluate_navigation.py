#!/usr/bin/env python3
"""Measure bounded local search continuation, not LLM performance or cost."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import statistics
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gigaforge.agents.context_compiler import SearchContextTool, compile_context, EvidenceRef

ADDRESS=re.compile(r'^"([^"\n]+)":(\d+)-(\d+) sha256=([0-9a-f]{64})', re.M)
CURSOR=re.compile(r'next_cursor=([0-9a-f]{24})')


def replay(root, mode, pages):
    os.environ['GIGAFORGE_NAVIGATION']='active' if mode=='cursor' else 'off'
    tool=SearchContextTool()
    ctx=SimpleNamespace(worktree=root)
    query='frobnicator'
    found=[]
    seen=[]
    cursor=None
    request_chars=observation_chars=0
    start=time.perf_counter_ns()
    async def execute():
        nonlocal cursor,request_chars,observation_chars
        for i in range(pages):
            if mode=='manual_seen' and i:
                arg=json.dumps({'query':query,'seen':seen},separators=(',',':'))
            elif mode=='cursor' and i:
                arg=json.dumps({'cursor':cursor},separators=(',',':'))
            else:
                arg=query
            request_chars+=len(arg)
            result=await tool.run(arg,ctx=ctx)
            assert not result.startswith('ERROR:'),result
            observation_chars+=len(result)
            for path,a,b,sha in ADDRESS.findall(result):
                ref={'path':path,'start':int(a),'end':int(b),'sha256':sha}
                found.append((path,int(a),int(b),sha))
                if ref not in seen:seen.append(ref)
            if mode=='cursor' and i<pages-1:
                cursor=CURSOR.search(result).group(1)
    asyncio.run(execute())
    elapsed=(time.perf_counter_ns()-start)/1e6
    return {'distinct_ranges':len(set(found)),'returned_ranges':len(found),
            'target_found':any(row[0]=='mod17.py' for row in found),
            'action_input_chars':request_chars,'observation_chars':observation_chars,
            'combined_chars':request_chars+observation_chars,'elapsed_ms':elapsed},set(found)


def baseline_result(archive, root, source, digest):
    # Explicit trusted historical code input; do not use untrusted archives.
    import hashlib
    import importlib.util
    import zipfile
    with zipfile.ZipFile(archive) as z:
        raw=z.read('GigaForge-main/gigaforge/agents/context_compiler.py')
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'baseline_compiler.py';path.write_bytes(raw)
        spec=importlib.util.spec_from_file_location('gf_navigation_baseline',path)
        module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module
        try:
            spec.loader.exec_module(module)
            result=module.compile_context(root,'frobnicator',graph=False,
                seen=(module.EvidenceRef(source.name,1,3840,digest),))
        finally:
            sys.modules.pop(spec.name,None)
    return {'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
            'compiler_sha256':hashlib.sha256(raw).hexdigest(),
            'returned_paths':[h.path for h in result.hits]}


def evaluate(iterations, baseline_zip=None):
    # Keep EVM off in all arms to compare identical lexical implementation;
    # a separate test establishes EVM parity.
    old={k:os.environ.get(k) for k in ('GIGAFORGE_NAVIGATION','GIGAFORGE_EVM_CONTEXT')}
    os.environ['GIGAFORGE_EVM_CONTEXT']='off'
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i in range(42):
                (root/f'mod{i:02}.py').write_text(f'def frobnicator():\n    return {i:02}\n',encoding='utf-8')
            results={}; identities={}
            for mode in ('repeat_query','manual_seen','cursor'):
                timings=[]
                for _ in range(iterations):
                    row,identity=replay(root,mode,3)
                    timings.append(row.pop('elapsed_ms'))
                    if mode in results:
                        assert {k:v for k,v in results[mode].items() if k!='median_ms'}==row
                        assert identities[mode]==identity
                    else:
                        results[mode]=row;identities[mode]=identity
                results[mode]['median_ms']=round(statistics.median(timings),3)
            assert identities['manual_seen']==identities['cursor']
            assert results['cursor']['distinct_ranges']==18 and results['repeat_query']['distinct_ranges']==6
            assert results['cursor']['target_found'] and not results['repeat_query']['target_found']
            # A second controlled fixture exercises the old ranked frontier
            # failure: all top 144 entries are already observed.
            dense=root/'dense';dense.mkdir()
            source=dense/'dense.py';source.write_text('frobnicator frobnicator frobnicator\n'*3840)
            (dense/'target.py').write_text('frobnicator = 1\n')
            import hashlib
            seen=(EvidenceRef('dense.py',1,3840,hashlib.sha256(source.read_bytes()).hexdigest()),)
            after=compile_context(dense,'frobnicator',graph=False,seen=seen)
            assert [h.path for h in after.hits]==['target.py']
            frontier={'already_observed_passages':160,'target_recovered':True,'returned_paths':[h.path for h in after.hits]}
            if baseline_zip is not None:
                frontier['baseline']=baseline_result(baseline_zip,dense,source,seen[0].sha256)
            return {'schema':'gf-navigation-local-v1','iterations_per_arm':iterations,'pages_per_arm':3,
                    'fixture_files':42,'target':'mod17.py','modes':results,'same_manual_cursor_evidence':True,
                    'frontier_fixture':frontier,
                    'note':'Controlled local search replay, no LLM, real API billing, or benchmark task-quality measurement. Character counts exclude common prompt, conversation envelope, and new opening instruction.'}
    finally:
        for k,v in old.items():
            if v is None:os.environ.pop(k,None)
            else:os.environ[k]=v


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--iterations',type=int,default=30)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--baseline-zip',type=Path,help='optional TRUSTED Wave 20 archive (imports its historical compiler)')
    args=ap.parse_args()
    if not 1<=args.iterations<=1000:ap.error('iterations must be in [1,1000]')
    report=evaluate(args.iterations,args.baseline_zip)
    args.out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
