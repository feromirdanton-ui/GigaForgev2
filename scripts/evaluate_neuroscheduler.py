#!/usr/bin/env python3
"""Deterministic synthetic paired replay; no model calls or production claims."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gigaforge.neuroscheduler import History, SCHEMA, decide, strategy_digest
from gigaforge.portfolio import STRATEGIES

CAP = 300
BASE = ((0, 100), (1, 100), (2, 100))
CELLS = [(a, b) for a in range(3) for b in (50, 100, 150, 200)]
CONTEXT = 'synthetic-v1-not-for-production'


def population(seed, n, weights):
    rng = random.Random(seed)
    results = []
    # Latent task families and a shared difficulty induce correlated outcomes.
    thresholds = ((170, 45, 130), (175, 145, 50), (100, 180, 170))
    for _ in range(n):
        kind = rng.choices(range(3), weights=weights, k=1)[0]
        hard = rng.choices((-25, 0, 45, 250), weights=(20, 52, 20, 8), k=1)[0]
        req = [max(1, v + hard + rng.choice((-20, 0, 20))) for v in thresholds[kind]]
        results.append({(a, b): b >= req[a] for a, b in CELLS})
    return results


def make_history(train):
    digest = strategy_digest(STRATEGIES)
    raw = json.dumps(dict(schema=SCHEMA, context=CONTEXT, strategy_digest=digest,
                          tasks=[f'synthetic-train-{i}' for i in range(len(train))],
                          cells=[dict(strategy=a, budget=b, verified=[r[a,b] for r in train])
                                 for a,b in CELLS])).encode()
    return History.parse(raw, context=CONTEXT, strategies=digest), raw


def simulate(rows, history, mode, parallel):
    initial = decide(BASE, remaining=CAP, parallel=parallel, exhaustive=False, history=history)
    outcomes=[]
    # A decision is deterministic for each observed failure path; memoizing here
    # is simulation acceleration, not a production scheduler dependency.
    cached={}
    for row in rows:
        plan = BASE if mode=='fixed' else initial.plan
        failures=[]
        charge=0
        solved=False
        replans=0
        while plan:
            if failures and mode=='adaptive':
                key=(plan,CAP-charge,tuple(failures))
                if key not in cached:
                    cached[key]=decide(plan,remaining=CAP-charge,parallel=parallel,
                                       exhaustive=False,history=history,failures=failures)
                decision=cached[key]
                replans+=int(decision.plan!=plan)
                plan=decision.plan
            batch,plan=plan[:parallel],plan[parallel:]
            charge+=sum(b for _,b in batch)
            if charge>CAP:
                raise AssertionError('budget exceeded')
            if any(row[c] for c in batch):
                solved=True
                break
            failures.extend(batch)
        outcomes.append((solved,charge,replans))
    return (dict(solved=sum(x[0] for x in outcomes), tasks=len(outcomes),
                 mean_reserved_tokens=statistics.mean(x[1] for x in outcomes),
                 changed_conditional_plans=sum(x[2] for x in outcomes),
                 initial_plan=list(BASE if mode=='fixed' else initial.plan)), outcomes)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--history-out',type=Path)
    args=parser.parse_args()
    train=population(705,160,(55,25,20))
    history,raw=make_history(train)
    sets={'in_distribution':population(706,1000,(55,25,20)),
          'distribution_shift':population(707,1000,(15,15,70))}
    result=dict(schema='gf-neuroscheduler-synthetic-eval-v1', synthetic=True,
                training_tasks=160, training_seed=705, holdout_seeds=[706,707],
                budget=CAP, task_family_weights={'train':[55,25,20],
                  'in_distribution':[55,25,20],'distribution_shift':[15,15,70]},
                history_sha256=history.digest, evaluations={})
    for name,rows in sets.items():
        result['evaluations'][name]={}
        for p in (1,2):
            modes={m:simulate(rows,history,m,p) for m in ('fixed','static','adaptive')}
            fixed=modes['fixed'][1]
            records={}
            for m,(summary,outcomes) in modes.items():
                summary['paired_vs_fixed']={
                    'newly_solved':sum(not x[0] and y[0] for x,y in zip(fixed,outcomes)),
                    'regressions':sum(x[0] and not y[0] for x,y in zip(fixed,outcomes)),
                    'mean_reserved_delta':statistics.mean(y[1]-x[1] for x,y in zip(fixed,outcomes))}
                records[m]=summary
            result['evaluations'][name][str(p)]=records
    # Separate worst-case-sized planner microbenchmark (four arms, four tiers).
    digest=strategy_digest(STRATEGIES)
    rng=random.Random(708)
    stress=History.parse(json.dumps(dict(schema=SCHEMA,context=CONTEXT,strategy_digest=digest,
        tasks=[str(i) for i in range(512)],cells=[dict(strategy=a,budget=b,
        verified=[rng.random()<.5 for _ in range(512)]) for a in range(4) for b in (50,100,150,200)])).encode(),
        context=CONTEXT,strategies=digest)
    durations=[]
    for _ in range(30):
        start=time.perf_counter()
        d=decide(tuple((a,100) for a in range(4)),remaining=600,parallel=2,exhaustive=False,history=stress)
        durations.append((time.perf_counter()-start)*1000)
    result['planner_microbenchmark']=dict(tasks=512,strategies=4,tiers=4,iterations=30,
        evaluated_plans=d.evaluated_plans,median_ms=statistics.median(durations),
        p95_ms=sorted(durations)[28])
    args.out.write_text(json.dumps(result,indent=2)+'\n')
    if args.history_out:
        args.history_out.write_bytes(raw)
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
