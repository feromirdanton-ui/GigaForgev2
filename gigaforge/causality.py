"""ForgeCausality: bounded paired intervention experiments over a pinned Apex task.

Trusted local code/checks only. Diagnostic observations, not acceptance, causal
identification, or a ReAct process-execution capability. Never publishes.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import time

from gigaforge import apex, portfolio as p
from gigaforge.evolution import fingerprint
from gigaforge.foresight import choose, planning_options, probe_cost
from gigaforge.hypothesis import _ID, _rank
from gigaforge.neuroscheduler import _check_outcome

SCHEMA = 'gf-causality-plan-v1'
MAX_PLAN = 16 * 1024 * 1024
MAX_TOTAL_PATCH = 4 * 1024 * 1024


@dataclass(frozen=True)
class Probe:
    id: str
    patch: bytes
    check: int
    present: frozenset[str]  # hypotheses predicting candidate test PASS
    cost: int = 1


@dataclass(frozen=True)
class Plan:
    path: Path
    identity: str
    catalog_identity: str
    task: str
    ids: tuple[str, ...]
    probes: tuple[Probe, ...]
    limit: int
    repetitions: int
    strategy: str
    budget: int = 4

    def validate(self):
        if fingerprint(apex._read(self.path, MAX_PLAN)) != self.identity:
            raise ValueError('intervention plan changed after admission')


def load_plan(path: Path, catalog: apex.Catalog) -> Plan:
    path = path.resolve(strict=True)
    raw = apex._read(path, MAX_PLAN)
    if (type(raw) is not dict or not {'schema','catalog_sha256','task','hypotheses','probes','limit','repetitions'} <= set(raw)
            or set(raw) - {'schema','catalog_sha256','task','hypotheses','probes','limit','repetitions','strategy','budget'}
            or raw['schema'] != SCHEMA or raw['catalog_sha256'] != catalog.identity
            or type(raw['task']) is not str or raw['task'] not in catalog.tasks):
        raise ValueError('invalid plan or mismatched catalog identity')
    if any(path.is_relative_to(t.repo) for t in catalog.tasks.values()):
        raise ValueError('plan must be outside author repositories')
    ids, items, limit, reps = (raw[k] for k in ('hypotheses','probes','limit','repetitions'))
    if (type(ids) is not list or not 2 <= len(ids) <= 6 or any(type(i) is not str or not _ID.fullmatch(i) for i in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError('need 2-6 unique hypothesis IDs')
    if (type(items) is not list or not 1 <= len(items) <= 8 or type(limit) is not int or not 1 <= limit <= min(4,len(items))
            or type(reps) is not int or reps not in (1,2)):
        raise ValueError('need 1-8 probes, limit 1-4, repetitions 1-2')
    strategy,budget = planning_options(raw,limit,strategies=('minimax','declared','lookahead'))
    task = catalog.tasks[raw['task']]
    names, probes, total = set(), [], 0
    for item in items:
        if type(item) is not dict or not {'id','patch','check','passes'} <= set(item) or set(item) - {'id','patch','check','passes','cost'}:
            raise ValueError('invalid probe fields')
        name, patch, check, passes = (item[k] for k in ('id','patch','check','passes'))
        if type(name) is not str or not _ID.fullmatch(name) or name in names:
            raise ValueError('invalid or duplicate probe ID')
        if type(check) is not int or not 0 <= check < len(task.checks):
            raise ValueError('check index outside pinned contract')
        if type(passes) is not list or any(type(x) is not str or x not in ids for x in passes) or len(set(passes)) != len(passes):
            raise ValueError('passes must list unique known hypothesis IDs')
        if type(patch) is not str or not patch or '\0' in patch:
            raise ValueError('invalid textual patch')
        data = patch.encode('utf-8', 'strict')
        total += len(data)
        if len(data) > p.MAX_PATCH or total > MAX_TOTAL_PATCH:
            raise ValueError('patch budget exceeded')
        names.add(name)
        probes.append(Probe(name,data,check,frozenset(passes),probe_cost(item,strategy)))
    return Plan(path,fingerprint(raw),catalog.identity,raw['task'],tuple(ids),tuple(probes),limit,reps,strategy,budget)


def _validate(catalog, plan, task):
    catalog.validate()
    plan.validate()
    apex._source(task)


def _remove_stage(path: Path) -> None:
    """Remove a Git stage even when Windows marks object files read-only."""
    def retry_writable(func, name, _exc):
        os.chmod(name, stat.S_IWRITE)
        func(name)

    shutil.rmtree(path, onerror=retry_writable)


def _prepare(catalog, plan, task, output):
    """Admit every intervention before executing any check; dedup by actual tree+argv."""
    prepared, seen = {}, set()
    for i, probe in enumerate(plan.probes):
        _validate(catalog, plan, task)
        directory = output / f'patch-{i:02d}'
        directory.mkdir(mode=0o700)
        stage = directory / 'stage'
        p._clone(task.repo, task.base, stage)
        try:
            tree, canonical, count = p._patch_tree(stage,probe.patch,task.allowed)
            key = (tree,task.checks[probe.check].argv)
            if key in seen:
                raise ValueError('duplicate intervention tree and check')
            seen.add(key)
            p._atomic(directory/'candidate.patch',canonical)
            prepared[probe.id] = (tree,canonical,count,directory)
        finally:
            _remove_stage(stage)
    _validate(catalog, plan, task)
    return prepared


def _arm(task, check, directory, *, candidate=None):
    directory.mkdir(mode=0o700)
    repo = directory/'repo'
    p._clone(task.repo,task.base,repo)
    tree = p._git(repo,'write-tree').strip()
    if candidate is not None:
        expected, canonical, _, _ = candidate
        tree, replay, _ = p._patch_tree(repo,canonical,task.allowed)
        if tree != expected or replay != canonical:
            raise ValueError('intervention replay mismatch')
    baseline = candidate is None
    # Existing phase-aware exit contract: 0 pass, 1 definite failure,
    # everything else unknown. For pytest use apex_pytest in the catalog.
    ok, records = p._checks(repo,(check,),directory,task.timeout,baseline=baseline,tree=tree)
    row = {'tree':tree.decode(),'check':{'argv':list(check.argv),'witness':check.witness},'records':records,'passed':None}
    for rec in records:
        with Path(rec['log']).open('rb') as f:
            rec['log_sha256'] = hashlib.file_digest(f,'sha256').hexdigest()
    try:
        if _check_outcome(records,[row['check']],baseline=baseline) is not ok:
            raise ValueError('inconsistent check evidence')
        if (p._git(repo,'rev-parse','HEAD').decode().strip() != task.base
                or p._git(repo,'write-tree').strip() != tree or p._git(repo,'diff','--name-only','-z')):
            raise ValueError('check changed pinned state')
        row['passed'] = records[0]['returncode'] == 0
        row['status'] = 'observed' if not baseline or ok else 'control_mismatch'
    except (ValueError,RuntimeError,OSError) as exc:
        row.update(status='unknown',passed=None,error=str(exc)[:500])
    return row


def run(catalog: apex.Catalog, plan: Plan, output: Path, *, trust_local_code=False) -> dict:
    if trust_local_code is not True:
        raise ValueError('explicit trust in local code and checks required')
    if plan.catalog_identity != catalog.identity:
        raise ValueError('plan catalog identity mismatch')
    plan.validate()
    if load_plan(plan.path,catalog) != plan:
        raise ValueError('in-memory plan differs from pinned plan')
    task = catalog.tasks[plan.task]
    _validate(catalog,plan,task)
    output, _ = apex._admit_output(catalog,output,[plan.task])
    report = {'schema':'gf-causality-diagnostic-v1','plan_sha256':plan.identity,'catalog_sha256':catalog.identity,
              'task':task.name,'base':task.base,'allowed':list(task.allowed),'status':'running',
              'hypotheses':list(plan.ids),'remaining':list(plan.ids),'excluded':[], 'observations':[],
              'pending':None,'evidence_valid':False,'strategy':plan.strategy,'limit':plan.limit,'repetitions':plan.repetitions,'max_check_attempts':2*plan.limit*plan.repetitions,
              'check_attempts':0,'untried':[q.id for q in plan.probes], 'acceptance':False}
    if plan.strategy == 'lookahead':
        report.update(budget=plan.budget,spent=0)
    path = output/'diagnostic.json'
    p._json(path,report)
    remaining, unused = set(plan.ids), list(plan.probes)
    start = time.monotonic()
    try:
        prepared = _prepare(catalog,plan,task,output)
        report['interventions'] = [{'id':q.id,'tree':prepared[q.id][0].decode(),
                                    'patch_sha256':hashlib.sha256(prepared[q.id][1]).hexdigest(),
                                    'patch_path':str(prepared[q.id][3]/'candidate.patch'),
                                    'check':q.check,'passes':[h for h in plan.ids if h in q.present],
                                    **({'cost':q.cost} if plan.strategy=='lookahead' else {})} for q in plan.probes]
        for step in range(plan.limit):
            ranked = _rank(unused,remaining)
            if not ranked or len(remaining) <= 1:
                break
            decision = None
            if plan.strategy == 'lookahead':
                decision = choose(remaining,unused,plan.limit-step,plan.budget-report['spent'])
                if decision is None:
                    break
                q = unused[decision.index]
                gain = min(len(remaining & q.present),len(remaining-q.present))
                report['spent'] += q.cost
            elif plan.strategy == 'declared':
                scores = {q.id:score for score,q in ranked}
                q = next(q for q in unused if q.id in scores)
                gain = scores[q.id]
            else:
                gain, q = ranked[0]
            unused.remove(q)
            candidate = prepared[q.id]
            row = {'id':q.id,'check_index':q.check,'worst_case_eliminations':gain,
                   'candidate_tree':candidate[0].decode(),'patch_sha256':hashlib.sha256(candidate[1]).hexdigest(),
                   'replicates':[],'excluded':[],'status':'running'}
            if decision is not None:
                row.update(cost=q.cost,projected_worst_remaining=decision.worst_remaining,projected_worst_cost=decision.worst_cost)
            report['observations'].append(row)
            report['untried'] = [x.id for x in unused]
            check = task.checks[q.check]
            for i in range(plan.repetitions):
                pair = {}
                row['replicates'].append(pair)
                # Alternate pair order across repetitions; a fresh clone per arm.
                for arm in (('control','candidate') if i%2==0 else ('candidate','control')):
                    _validate(catalog,plan,task)
                    report['pending'] = {'probe':q.id,'replicate':i,'arm':arm}
                    p._json(path,report)
                    pair[arm] = _arm(task,check,candidate[3]/f'r{i}-{arm}',candidate=candidate if arm=='candidate' else None)
                    report['check_attempts'] += len(pair[arm]['records'])
                    _validate(catalog,plan,task)
                    report['pending'] = None
                    p._json(path,report)
            outcomes = [r['candidate']['passed'] for r in row['replicates']]
            if (all(r['control']['status']=='observed' and r['candidate']['status']=='observed' for r in row['replicates'])
                    and all(type(o) is bool for o in outcomes) and len(set(outcomes))==1):
                observed = outcomes[0]
                rejected = (remaining-q.present) if observed else (remaining & q.present)
                remaining -= rejected
                row.update(status='observed',candidate_passed=observed,control_passed=not check.witness,
                           changed=observed != (not check.witness),excluded=[h for h in plan.ids if h in rejected])
            else:
                row.update(status='unknown',reason='control mismatch, unavailable check, or inconsistent replicates')
            row['receipt_sha256'] = fingerprint({'plan':plan.identity,'base':task.base,'observation':row})
            report.update(remaining=[h for h in plan.ids if h in remaining],excluded=[h for h in plan.ids if h not in remaining])
            p._json(path,report)
        _validate(catalog,plan,task)
        report['evidence_valid'] = True
        report['status'] = ('incomplete' if any(r['status']!='observed' for r in report['observations']) else 'one_consistent' if len(remaining)==1
                            else 'probe_limit' if _rank(unused,remaining) else 'no_discriminator')
        if plan.strategy == 'lookahead' and report['status']=='probe_limit' and len(report['observations'])<plan.limit:
            report['status']='budget_limit'
    except Exception as exc:
        # Do not let a failed global integrity check leave usable elimination
        # claims in a finalized report. Raw observations are diagnostics only.
        report.update(status='incomplete',evidence_valid=False,remaining=list(plan.ids),excluded=[],error=f'{type(exc).__name__}: {exc}'[:1500])
    finally:
        report['seconds'] = round(time.monotonic()-start,6)
        p._json(path,report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('catalog',type=Path)
    parser.add_argument('plan',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--trust-local-code',action='store_true')
    args = parser.parse_args(argv)
    if not args.trust_local_code:
        parser.error('--trust-local-code is required')
    catalog = apex.load_catalog(args.catalog)
    result = run(catalog,load_plan(args.plan,catalog),args.out,trust_local_code=True)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 2 if result['status']=='incomplete' else 0


if __name__ == '__main__':
    raise SystemExit(main())
