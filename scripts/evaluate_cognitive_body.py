"""Measure host telemetry construction overhead; no provider calls."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gigaforge.cognitive_body import build_frame, workflow_frame


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--samples', type=int, default=5000)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error('samples must be positive')
    tools = ['grep', 'read_file', 'read_structure', 'read_range', 'search_context',
             'web_search', 'think', 'write_file', 'edit_file', 'run_tests', 'repl']
    builders = {
        'react': lambda: build_frame(tools=tools, allow_writes=True, step=4,
            max_steps=12, task_remaining=20000, phase_input=10000, phase_output=4000,
            output_ceiling=1500, steps=[{'action':'grep','ok':True,'observation':'found'},
            {'action':'run_tests','ok':False,'observation':'error'}], actor_role='agent',
            model='GigaChat', backend='native'),
        'workflow': lambda: workflow_frame(phase='code', node='act', actor_role='subagent',
            task_remaining=20000, phase_remaining={'tokens':10000,'calls':4}, attempt=2,
            contract_unmet=1),
    }
    result = {'schema':'gf-cognitive-body-benchmark-v1','samples_per_case':args.samples,
              'scope':'Representative in-process frames; no provider calls; token estimates are chars/3, not provider tokenizer.', 'cases':{}}
    for name, builder in builders.items():
        durations = []
        for _ in range(args.samples):
            t = time.perf_counter_ns()
            frame = builder()
            durations.append((time.perf_counter_ns()-t)/1000)
        result['cases'][name] = {'median_us':round(statistics.median(durations),3),
            'chars':len(frame.text), 'estimated_tokens':(len(frame.text)+2)//3}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))

if __name__ == '__main__':
    main()
