#!/usr/bin/env python3
"""Deterministic policy replay and local microbenchmark, not model evaluation.

Uses the actual adaptive and metacognitive functions on fixed host-record
prefixes. No LLM, learned outcome probability, API cost or quality estimate.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gigaforge.agents.adaptive_policy import decide_probe
from gigaforge.intelligence import advise


def read(i, **kwargs):
    return {**dict(step_idx=i, action='read_file', action_input='x.py',
                   observation='same', ok=True, cached=i>0), **kwargs}


def cases():
    repeat = [read(0),read(1)]
    used = {'reason':'change_observation','emitted':True}
    return [
        ('cache_repeat_alternative',repeat,{}),
        ('cache_repeat_no_alternative',repeat,{'tools':['read_file','web_search']}),
        ('identical_uncached_read',[read(0),read(1,cached=False)],{}),
        ('changed_observation',[read(0),read(1,observation='new')],{}),
        ('blocked_write',[dict(step_idx=0,action='write_file',ok=False,blocked=True,prediction={'status':'blocked'})],{}),
        ('unknown_write',[dict(step_idx=0,action='edit_file',ok=False,prediction={'status':'write_outcome_unknown'})],{}),
        ('partial_batch',[dict(step_idx=0,action='parallel',ok=False,parallel_outcomes=['observed','failed'])],{}),
        ('generic_failures',[dict(step_idx=i,action='run_tests',ok=False) for i in range(2)],{}),
        ('parse_failure',[dict(step_idx=0,ok=False,error='parse_failed')],{}),
        ('contract_priority',repeat,{'contract_pending':True}),
        ('budget_pressure',repeat,{'task_remaining':2000}),
        ('after_deferred_probe',[*repeat,read(2,metacognitive=used,adaptive={'recommend':True,'deferred_by_intelligence':True,'contract_retry':0})],{}),
    ]


def evaluate(steps, overrides, *, mode):
    common=dict(step_idx=len(steps),estimated_input=1000,output_ceiling=1800,
                phase_input_remaining=5000,phase_output_remaining=2000)
    opts=dict(tools=['read_file','read_range','grep','search_context'],contract_pending=False,task_remaining=10000)
    opts.update(overrides)
    probe=decide_probe(steps,mode='active',remaining=opts['task_remaining'],
                       contract_retries=int(opts['contract_pending']),**common)
    advice=advise(steps,mode=mode,**opts,**common)
    deferred=(mode=='active' and advice.emitted and advice.defer_probe and
              probe.recommend and probe.reason=='repeated_read_observation')
    message=advice.message() if mode=='active' and advice.emitted else None
    return {'probe_reason':probe.reason,'probe_requested':probe.recommend and not deferred,
            'advice_reason':advice.reason,'advice_recommended':advice.emitted,'probe_deferred':deferred,
            'added_chars':len(message['content']) if message else 0}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--iterations',type=int,default=2000)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.iterations < 1: parser.error('iterations must be positive')
    results=[]
    for name,steps,opts in cases():
        item={'scenario':name,'modes':{}}
        for mode in ('off','shadow','active'):
            samples=[]
            for _ in range(args.iterations):
                start=time.perf_counter_ns()
                result=evaluate(steps,opts,mode=mode)
                samples.append(time.perf_counter_ns()-start)
            item['modes'][mode]={**result,'median_us':statistics.median(samples)/1000}
        results.append(item)
    report={'schema':'gf-intelligence-replay-v1','iterations_per_case_mode':args.iterations,
            'scenario_count':len(results),'measurements':len(results)*3*args.iterations,
            'results':results,'scope':'Fixed synthetic host-record prefixes; no model, task success, API cost, or live SWE-bench measurement.',
            'summary':{mode:{'probe_requests':sum(r['modes'][mode]['probe_requested'] for r in results),
                             'deferrals':sum(r['modes'][mode]['probe_deferred'] for r in results),
                             'recommendations':sum(r['modes'][mode]['advice_recommended'] for r in results),
                             'max_added_chars':max(r['modes'][mode]['added_chars'] for r in results),
                             'median_of_case_medians_us':statistics.median(r['modes'][mode]['median_us'] for r in results)}
                       for mode in ('off','shadow','active')}}
    args.out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report['summary'],indent=2))

if __name__=='__main__':main()
