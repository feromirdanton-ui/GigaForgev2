"""Repeated-task evaluation using actual Git/test processes and a stub author.

This measures author invocations, not LLM performance or provider billing.
Each case is a small distinct repository. No network or provider required.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gigaforge.portfolio import Check, Config, run


def git(repo: Path, *args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=repo)


def evaluate(cases: int) -> dict:
    rows = []
    with tempfile.TemporaryDirectory(prefix='gf-memory-eval-') as name:
        root = Path(name)
        for i in range(cases):
            base = root / str(i)
            base.mkdir()
            repo = base / 'repo'
            repo.mkdir()
            git(repo, 'init', '-q')
            file = repo / 'calc.py'
            old = f'def calculate(x):\n    return x - {i+1}\n'
            new = f'def calculate(x):\n    return x + {i+1}\n'
            file.write_text(old)
            git(repo, 'add', '.')
            git(repo, '-c', 'user.email=eval@example.com', '-c', 'user.name=Evaluation', 'commit', '-qm', 'base')
            file.write_text(new)
            patch = git(repo, 'diff', '--', 'calc.py').decode()
            file.write_text(old)
            checks = (Check((sys.executable, '-B', '-c', 'from calc import calculate; assert isinstance(calculate(0), int)')),
                      Check((sys.executable, '-B', '-c', f'from calc import calculate; assert calculate(0)=={i+1}'), True))
            cfg = Config(repo, base/'cold', f'Fix increment by {i+1}', 1000, 1, 1, ('calc.py',), checks, 15,
                         memory_mode='shadow', memory_path=base/'memory.db', memory_context='synthetic-local-v1')
            def trial(c: Config, label: str):
                calls = 0
                def author(*args):
                    nonlocal calls
                    calls += 1
                    return dict(execution={'returncode': 0, 'timeout': False}, accepted=True,
                                status='succeeded', tokens=20, diff=patch)
                start = time.perf_counter()
                r = run(c, generate=author)
                rows.append(dict(case=i, mode=label, verified=r['status']=='verified', author_invocations=calls,
                                 reserved_tokens=r['allocated_started'], reported_stub_tokens=r['reported_tokens_sum'],
                                 seconds=round(time.perf_counter()-start,6),
                                 hit_count=len(r.get('memory',{}).get('hits',[])),
                                 replayed=r.get('memory',{}).get('reused',False)))
                if r['status']!='verified' or git(repo, 'status', '--porcelain'):
                    raise RuntimeError('unexpected evaluation result or dirty source')
            trial(cfg,'cold_record')
            # Alternate order to reduce systematic warm filesystem effects.
            off = replace(cfg, output=base/'off', memory_mode='off', memory_path=None, memory_context=None)
            warm = replace(cfg, output=base/'warm', memory_mode='replay')
            for c,label in ([(off,'repeated_off'),(warm,'repeated_replay')] if i%2==0 else
                            [(warm,'repeated_replay'),(off,'repeated_off')]):
                trial(c,label)
            trial(replace(cfg, output=base/'changed', memory_mode='replay', memory_context='synthetic-local-v2'), 'changed_context')
    aggregate = {}
    for label in ('cold_record','repeated_off','repeated_replay','changed_context'):
        subset = [r for r in rows if r['mode']==label]
        aggregate[label] = dict(trials=len(subset), verified=sum(r['verified'] for r in subset),
                                author_invocations=sum(r['author_invocations'] for r in subset),
                                reserved_tokens=sum(r['reserved_tokens'] for r in subset),
                                reported_stub_tokens=sum(r['reported_stub_tokens'] for r in subset),
                                median_seconds=round(statistics.median(r['seconds'] for r in subset),6),
                                replayed=sum(r['replayed'] for r in subset))
    return dict(schema='gf-memory-evaluation-v1', workload='synthetic repeated repairs; real git and checks, stub author',
                cases=cases, aggregate=aggregate, trials=rows,
                limitations=['not a live model or provider billing experiment', 'exact repeats only', 'tiny local repositories'])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases', type=int, default=6)
    parser.add_argument('--out', type=Path, required=True)
    args=parser.parse_args()
    if not 1<=args.cases<=32:
        parser.error('cases must be between 1 and 32')
    result=evaluate(args.cases)
    args.out.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result['aggregate'], indent=2))

if __name__=='__main__':
    main()
