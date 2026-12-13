#!/usr/bin/env python3
"""Paired retrieval-only ablation. No provider credentials or runtime deps.

Input cases: [{"query":"...", "targets":[{"path":"...", "needle":"literal"}]}].
A target's line is the first line containing the literal. File recall and exact
line recall use the rendered hit ranges, not the pre-budget candidate pool.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import statistics
import sys
import time
import shutil
import tempfile
from pathlib import Path


def load_compiler():
    path = Path(__file__).resolve().parents[1] / 'gigaforge/agents/context_compiler.py'
    spec = importlib.util.spec_from_file_location('gf_eval_context', path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repo', type=Path, default=Path('.'))
    ap.add_argument('--cases', type=Path, required=True)
    ap.add_argument('--out', type=Path)
    ap.add_argument('--source-dir', help='evaluate only this relative directory (excludes benchmark manifests/tests/docs outside it)')
    args = ap.parse_args()
    root = args.repo.resolve()
    # Use a fresh copy for a source-only ablation so the gold manifest cannot
    # become a retrieved document. Relative paths remain unchanged.
    if args.source_dir:
        rel = Path(args.source_dir)
        if rel.is_absolute() or '..' in rel.parts or not rel.parts or not (root/rel).is_dir():
            ap.error('source-dir must be a relative directory below repo')
        temp = tempfile.TemporaryDirectory(prefix='gf-retrieval-')
        dest = Path(temp.name)
        shutil.copytree(root/rel,dest/rel,symlinks=True,ignore=shutil.ignore_patterns('__pycache__','.git','.pytest_cache'))
        root = dest
    cc = load_compiler()
    cases = json.loads(args.cases.read_text(encoding='utf-8'))
    if not isinstance(cases,list) or not cases:
        ap.error('expected a non-empty list of cases')
    rows = []
    for case in cases:
        targets = []
        for target in case['targets']:
            path = cc._safe_path(root,target['path'])
            lines = path.read_text(encoding='utf-8').splitlines()
            line = next((i for i,t in enumerate(lines,1) if target['needle'] in t),None)
            if line is None:
                raise ValueError(f'gold needle missing: {target}')
            targets.append((target['path'],line))
        if not targets or len(set(targets))!=len(targets):
            raise ValueError('each case needs nonduplicate targets')
        row = {'query':case['query'],'targets':[{'path':p,'line':i} for p,i in targets]}
        for label,graph in (("lexical",False),("hybrid",True),("auto",None)):
            begin=time.perf_counter()
            result=cc.compile_context(root,case['query'],graph=graph)
            elapsed=time.perf_counter()-begin
            row[label]={
                'file_hits':sum(any(h.path==p for h in result.hits) for p,i in targets),
                'line_hits':sum(any(h.path==p and h.start<=i<=h.end for h in result.hits) for p,i in targets),
                'chars':len(result.text),'seconds':round(elapsed,4),'partial':result.incomplete,
                'hits':[{'path':h.path,'start':h.start,'end':h.end,'reason':h.reason} for h in result.hits],
            }
        rows.append(row)
    total=sum(len(r['targets']) for r in rows)
    summary={}
    for kind in ('lexical','hybrid','auto'):
        summary[kind]={
            'file_recall':sum(r[kind]['file_hits'] for r in rows)/total,
            'line_recall':sum(r[kind]['line_hits'] for r in rows)/total,
            'mean_chars':round(statistics.mean(r[kind]['chars'] for r in rows),1),
            'median_seconds':round(statistics.median(r[kind]['seconds'] for r in rows),4),
            'partial_cases':sum(r[kind]['partial'] for r in rows),
        }
    report={'cases':len(rows),'targets':total,'summary':summary,'results':rows,
            'scope':'retrieval-only paired ablation; not a model benchmark',
            'source_dir':args.source_dir}
    body=json.dumps(report,indent=2,ensure_ascii=False)+'\n'
    if args.out:
        args.out.write_text(body,encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='results'},indent=2,ensure_ascii=False))

if __name__=='__main__':
    main()
