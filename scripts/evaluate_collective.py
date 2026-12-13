#!/usr/bin/env python3
"""Local metadata/revalidation benchmark, not an LLM quality experiment."""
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
from gigaforge.collective import Blackboard
from gigaforge.cognitive_body import workflow_frame


def evaluate(iterations: int) -> dict:
    rows = []
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        paths = [f'source{i}.py' for i in range(8)]
        body = 'def example():\n    return 42  # sample source\n' * 180
        for path in paths:
            (root/path).write_text(body,encoding='utf-8')
        digest = hashlib.sha256(body.encode()).hexdigest()
        for scenario in ('empty','matched','stale','conflict'):
            board = Blackboard('active',paths,2,budgets=[1000,1000])
            board.start(0); board.start(1)
            if scenario != 'empty':
                for path in paths:
                    board.endpoint(0).publish_range(path,1,24,digest)
            if scenario == 'stale':
                for path in paths:
                    (root/path).write_text(body+'# changed\n',encoding='utf-8')
            if scenario == 'conflict':
                for path in paths:
                    board.endpoint(1).publish_range(path,1,24,hashlib.sha256(b'other').hexdigest())
            ep = board.endpoint(1)
            samples=[]
            for _ in range(iterations):
                start=time.perf_counter_ns()
                snap=ep.snapshot(root)
                samples.append((time.perf_counter_ns()-start)/1000)
            args=dict(phase='code',node='act',actor_role='subagent',task_remaining=1000,
                      phase_remaining={'tokens':1000,'calls':2},attempt=1,contract_unmet=0)
            extra=len(workflow_frame(**args,collective=snap).text)-len(workflow_frame(**args).text)
            rows.append({'scenario':scenario,'iterations':iterations,'median_us':round(statistics.median(samples),3),
                         'p95_us':round(sorted(samples)[min(len(samples)-1,int(len(samples)*.95))],3),
                         'hints':len(snap['hints']),'conflicting_paths':snap['conflicting_paths'],
                         'stale_paths_checked':snap['stale_paths_checked'],
                         'additional_frame_chars':extra,'rough_additional_tokens':(extra+2)//3})
            for path in paths:
                (root/path).write_text(body,encoding='utf-8')
    return {'schema':'gf-collective-local-benchmark-v1','source_files':len(paths),'bytes_per_file':len(body.encode()),
            'note':'Synthetic bounded file reads and metadata construction; no LLM, provider tokenizer or task-quality evaluation.',
            'cases':rows}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--iterations',type=int,default=1000)
    ap.add_argument('--out',type=Path,required=True)
    args=ap.parse_args()
    if not 1<=args.iterations<=10000:
        ap.error('iterations must be in [1,10000]')
    report=evaluate(args.iterations)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))

if __name__=='__main__':
    main()
