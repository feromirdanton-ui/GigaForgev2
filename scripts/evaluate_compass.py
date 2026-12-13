#!/usr/bin/env python3
"""Local goal-contract snapshot overhead and feedback reproducibility (no model)."""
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
from gigaforge.compass import requirements_for, snapshot, message
from gigaforge.harness.goal_contract import check_artifacts


def evaluate(iterations):
    fixtures = [
        ('palette', 'Create a page with cyan and magenta', {'page.html': '<style>body { color: cyan; }</style>'}),
        ('exact_words', 'Write exactly 500 words', {'docs/note.txt': 'alpha '*480}),
        ('eight_files', 'Write exactly 500 words', {f'docs/note{i}.txt': 'alpha '*1000 for i in range(8)}),
    ]
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        for name,goal,files in fixtures:
            root=Path(tmp)/name;root.mkdir()
            for path,text in files.items():
                p=root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text,encoding='utf-8')
            reqs=requirements_for(goal);paths=list(files)
            before=[];after=[];report=None
            for i in range(iterations):
                # Alternate order to reduce systematic warm filesystem bias.
                def legacy():
                    t=time.perf_counter_ns();v=check_artifacts(reqs,root,paths);before.append((time.perf_counter_ns()-t)/1000);return v
                def early():
                    t=time.perf_counter_ns();p=snapshot(root,paths,reqs);hint=message(p);after.append((time.perf_counter_ns()-t)/1000);return p,hint
                if i%2: v=legacy(); p,hint=early()
                else: p,hint=early();v=legacy()
                assert p['status']=='checked' and p['ok']==v.ok and p['met']==v.met
                assert len(p['missing'])+p['additional_failures']==len(v.unmet)
                if report is None: report=p
                else: assert report==p
            def times(values):
                return {'median_us':round(statistics.median(values),3),'p95_us':round(sorted(values)[min(len(values)-1,(95*len(values)+99)//100-1)],3)}
            rows.append({'fixture':name,'files':len(paths),'bytes':sum(len(v.encode()) for v in files.values()),
                         'final_checker':times(before),'snapshot_and_hint':times(after),
                         'hint_chars':len(hint['content']) if hint else 0,'met':report['met'],'missing':report['missing'],
                         'measurements':report['measurements'],'snapshot':report['snapshot']})
    source=Path(__file__).resolve().parents[1]/'gigaforge/compass.py'
    return {'schema':'gf-compass-local-v1','iterations_per_fixture':iterations,'rows':rows,
            'compass_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
            'note':'Synthetic bounded fixtures. Timings include local filesystem reads and predicates; early includes hashes, path checks and JSON. No model calls, token-count service, or live billing. Reuses same checker; not a claim of agent quality or task-level speedup.'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--iterations',type=int,default=200);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if not 1<=a.iterations<=2000:p.error('iterations must be in [1,2000]')
    result=evaluate(a.iterations);a.out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
