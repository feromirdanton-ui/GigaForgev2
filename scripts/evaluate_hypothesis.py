#!/usr/bin/env python3
"""Deterministic local paired replay: adaptive selection vs declared order."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gigaforge import hypothesis as h


def run(iterations):
    ids=list('ABCDEF')
    predicates=[(x,[x]) for x in ids[:-1]]+[('balanced',ids[:3])]
    spec={'hypotheses':ids,'limit':3,'probes':[
        {'id':'p'+name,'path':name+'.py','literal':'FLAG = True','present':present}
        for name,present in predicates]}
    plan=h.parse(json.dumps(spec))
    original=h._rank
    def declared(probes, remaining):
        # Same admissible predicates and elimination semantics; only selection
        # differs. No calls for predicates that cannot distinguish survivors.
        ranks={probe.id:score for score,probe in original(probes,remaining)}
        return [(ranks[probe.id],probe) for probe in probes if probe.id in ranks]
    results={name:[] for name in ('declared_order','minimax_greedy')}
    per_world=[]
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        for world in ids:
            for name,present in predicates:
                (root/(name+'.py')).write_text('FLAG = True\n' if world in present else 'FLAG = False\n',encoding='utf-8')
            record={'world':world}
            # Alternate execution order to reduce systematic warm-cache bias.
            for i in range(iterations):
                order=('declared_order','minimax_greedy') if i%2==0 else ('minimax_greedy','declared_order')
                for name in order:
                    with patch.object(h,'_rank',declared if name=='declared_order' else original):
                        t=time.perf_counter_ns();r=h.evaluate(root,plan);us=(time.perf_counter_ns()-t)/1000
                    assert world in r['remaining']
                    summary={'remaining':r['remaining'],'attempted':r['attempted'],'selected':[x['id'] for x in r['observations']]}
                    if name in record:assert record[name]==summary
                    record[name]=summary
                    results[name].append(us)
            per_world.append(record)
    modes={}
    for name,times in results.items():
        modes[name]={'resolved_worlds':sum(len(r[name]['remaining'])==1 for r in per_world),
                     'total_probe_attempts_per_six_worlds':sum(r[name]['attempted'] for r in per_world),
                     'mean_remaining':statistics.mean(len(r[name]['remaining']) for r in per_world),
                     'median_us':statistics.median(times),'p95_us':sorted(times)[int(.95*(len(times)-1))],
                     'measurements':len(times)}
    return {'schema':'gf-hypothesis-replay-v1','scenario':'six synthetic alternative literal assignments; mutually exclusive by construction',
            'plan_sha256':plan.identity,'probe_limit':3,'iterations_per_world_and_mode':iterations,
            'modes':modes,'worlds':per_world,'live_llm':False,'causal_validation':False}


def main():
    p=argparse.ArgumentParser();p.add_argument('--iterations',type=int,default=100);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if not 1<=a.iterations<=10000:p.error('iterations must be 1..10000')
    report=run(a.iterations);a.out.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report['modes'],indent=2))


if __name__=='__main__':main()
