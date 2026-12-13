"""ForgeApex: a pinned, independently graded code-task evaluator for EGEE.

Trusted repositories, operators, checks and billing adapters only; Git clones
are not an OS sandbox. Diagnostic reports are intentionally not EGEE reports.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from gigaforge import portfolio as p
from gigaforge.energetics import EnergyBudget, PATH_ENV, ID_ENV
from gigaforge.evolution import Genome, VERSION as EGEE_VERSION, fingerprint
from gigaforge.evidence_receipts import acceptance_receipt
from gigaforge.backend_profile import backend_plan
from gigaforge.neuroscheduler import _check_outcome

SCHEMA = 'gf-apex-catalog-v1'
HARNESS_ROOT = Path(__file__).resolve().parents[1]
MAX_JSON = 16 * 1024 * 1024
HEX = re.compile(r'[0-9a-f]{64}\Z')
TASK_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z')


def _read(path: Path, limit=MAX_JSON):
    with path.open('rb') as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError('oversized JSON input')
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError('duplicate JSON key')
            result[k] = v
        return result
    # Duplicate fields and non-finite numbers are never canonical evidence.
    def reject_constant(_):
        raise ValueError('nonfinite JSON')
    return json.loads(data, object_pairs_hook=pairs, parse_constant=reject_constant)


def _integer(x, *, positive=False):
    if type(x) is not int or not int(positive) <= x < 2**63:
        raise ValueError('invalid integer measurement or limit')
    return x


def _argv(x):
    if not isinstance(x, list) or not x or any(type(a) is not str or not a or '\0' in a for a in x):
        raise ValueError('expected nonempty argv array')
    return tuple(x)


def _absolute(value):
    if type(value) is not str or not Path(value).is_absolute() or Path(value).resolve() != Path(value):
        raise ValueError('expected absolute canonical path')
    return Path(value)


def runtime_identity():
    """Measure Python implementation/source identity; external environment remains attested."""
    paths = sorted((HARNESS_ROOT / 'gigaforge').rglob('*.py'))
    if (HARNESS_ROOT / 'pyproject.toml').is_file():
        paths.append(HARNESS_ROOT / 'pyproject.toml')
    rows = []
    for path in paths:
        if path.is_symlink() or path.resolve() != path:
            raise ValueError('noncanonical harness source')
        with path.open('rb') as f:
            rows.append((path.relative_to(HARNESS_ROOT).as_posix(), hashlib.file_digest(f, 'sha256').hexdigest()))
    return fingerprint({'schema':'gf-apex-runtime-v1','python':sys.version,'implementation':sys.implementation.name,'files':rows})


@dataclass(frozen=True)
class Task:
    name: str
    repo: Path
    base: str
    goal: str
    allowed: tuple[str, ...]
    checks: tuple[p.Check, ...]
    budget: int
    energy_cap: int
    timeout: int

    def config(self, output):
        return p.Config(self.repo, output, self.goal, self.budget, 1, 1, self.allowed,
                        self.checks, timeout=self.timeout)


@dataclass(frozen=True)
class Catalog:
    path: Path
    identity: str
    document_sha256: str
    runtime_sha256: str
    tasks: dict[str, Task]
    assets: tuple[tuple[Path, str], ...]
    meter: tuple[str, ...] | None

    def validate(self):
        if fingerprint(_read(self.path)) != self.document_sha256:
            raise ValueError('catalog changed after admission')
        if runtime_identity() != self.runtime_sha256:
            raise ValueError('harness runtime source changed after admission')
        for path, digest in self.assets:
            if path.resolve() != path or not path.is_file() or path.is_symlink():
                raise ValueError('pinned asset unavailable')
            with path.open('rb') as f:
                if hashlib.file_digest(f, 'sha256').hexdigest() != digest:
                    raise ValueError('pinned asset changed')


def load_catalog(path: Path) -> Catalog:
    path = path.resolve(strict=True)
    raw = _read(path)
    if (not isinstance(raw, dict) or set(raw) != {'schema', 'environment_id', 'tasks', 'assets', 'meter_argv'}
            or raw['schema'] != SCHEMA or type(raw['environment_id']) is not str
            or not HEX.fullmatch(raw['environment_id'])):
        raise ValueError('invalid catalog schema or attested environment identity')
    if not isinstance(raw['tasks'], list) or not 1 <= len(raw['tasks']) <= 1000:
        raise ValueError('invalid task catalog size')
    tasks, identities = {}, set()
    for row in raw['tasks']:
        if not isinstance(row, dict) or set(row) != {'name','repo','base','goal','allowed','checks','budget','energy_cap','timeout'}:
            raise ValueError('invalid task fields')
        name, base, goal = row['name'], row['base'], row['goal']
        if (type(name) is not str or not TASK_ID.fullmatch(name) or name in tasks or name in ('.','..')
                or type(base) is not str or not re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})', base)
                or type(goal) is not str or not goal.strip() or len(goal) > 32000):
            raise ValueError('invalid or duplicate task identity')
        if not isinstance(row['allowed'], list) or any(type(x) is not str for x in row['allowed']):
            raise ValueError('invalid allowed paths')
        if not isinstance(row['checks'], list) or not 1 <= len(row['checks']) <= 32:
            raise ValueError('invalid checks')
        checks = []
        for c in row['checks']:
            if not isinstance(c, dict) or set(c) != {'argv','witness'} or type(c['witness']) is not bool:
                raise ValueError('invalid check')
            checks.append(p.Check(_argv(c['argv']), c['witness']))
        if not any(c.witness for c in checks):
            raise ValueError('a failing baseline witness is mandatory')
        task = Task(name, _absolute(row['repo']), base, goal, tuple(row['allowed']), tuple(checks),
                    _integer(row['budget'], positive=True), _integer(row['energy_cap'], positive=True),
                    _integer(row['timeout'], positive=True))
        if task.timeout > 3600 or path.is_relative_to(task.repo):
            raise ValueError('invalid timeout or catalog inside author repository')
        if len(set(task.allowed)) != len(task.allowed):
            raise ValueError('duplicate allowed paths')
        p._validate(task.config(path))
        # Duplicate IDs cannot disguise an identical task/verification contract.
        identity = fingerprint({k: row[k] for k in ('base','goal','allowed','checks')})
        if identity in identities:
            raise ValueError('duplicate task contract')
        identities.add(identity)
        tasks[name] = task
    if not isinstance(raw['assets'], list) or len(raw['assets']) > 256:
        raise ValueError('invalid pinned assets')
    assets = []
    for a in raw['assets']:
        if (not isinstance(a, dict) or set(a) != {'path','sha256'} or type(a['sha256']) is not str
                or not HEX.fullmatch(a['sha256'])):
            raise ValueError('invalid asset')
        asset = _absolute(a['path'])
        if any(asset.is_relative_to(t.repo) for t in tasks.values()) or any(asset == x[0] for x in assets):
            raise ValueError('asset must be unique and outside author repositories')
        assets.append((asset, a['sha256']))
    meter = None if raw['meter_argv'] is None else _argv(raw['meter_argv'])
    document, runtime = fingerprint(raw), runtime_identity()
    identity = fingerprint({'catalog_sha256':document,'runtime_sha256':runtime})
    catalog = Catalog(path, identity, document, runtime, tasks, tuple(assets), meter)
    catalog.validate()
    return catalog


def _source(task: Task):
    if (Path(os.fsdecode(p._git(task.repo, 'rev-parse', '--show-toplevel').strip())) != task.repo
            or p._git(task.repo, 'rev-parse', 'HEAD').decode().strip() != task.base
            or p._git(task.repo, 'status', '--porcelain', '--untracked-files=normal')):
        raise ValueError('source is not the clean pinned checkout')


def _usage(budget: EnergyBudget):
    with budget._open() as envelope:
        snapshot = envelope.snapshot()
    claims = snapshot['claims']
    if not claims or any(c['status'] != 'reported' or type(c['actual']) is not int
                         or not c['key'].startswith('model-') or type(c['reserved']) is not int
                         or c['reserved'] <= 0 or c['charged'] != max(c['reserved'], c['actual'])
                         for c in claims):
        raise ValueError('missing or uncertain transport usage')
    total = sum(_integer(c['actual']) for c in claims)
    if not total or snapshot['overdrawn']:
        raise ValueError('zero transport usage or resource overrun')
    return {'ledger_id': budget.identity, 'tokens_total': _integer(total),
            'attempts': len(claims), 'charged_units': snapshot['charged'],
            'receipt_sha256': fingerprint(snapshot)}


def _baseline(catalog: Catalog, task: Task, directory: Path):
    catalog.validate()
    _source(task)
    baseline = directory / 'baseline'
    p._clone(task.repo, task.base, baseline)
    checks = [{'argv': list(c.argv), 'witness': c.witness} for c in task.checks]
    ok, records = p._checks(baseline, task.checks, directory, task.timeout,
                            baseline=True, tree=p._git(baseline,'write-tree').strip())
    catalog.validate()
    return ok, records, checks


def _author(task: Task, author: Path, directory: Path, env: dict):
    goal = task.goal + '\n\nModify only these source paths: ' + ', '.join(task.allowed)
    # Never run an identically named package in the benchmark target clone.
    # Python 3.11+ -P excludes cwd; pin the actual harness tree instead of a
    # potentially stale editable install or inherited PYTHONPATH.
    env = {**env, 'PYTHONPATH':str(HARNESS_ROOT)}
    args = [sys.executable, '-P', '-m', 'gigaforge.cli', 'run', goal, '--repo', str(author),
            '--budget', str(task.budget), '--no-cache', '--no-dashboard', '--report-out', str(directory / 'author.json')]
    return p._execute(args, author, directory / 'author.log', task.timeout, env)


def _cost(catalog: Catalog, directory: Path, task: Task, usage: dict, window: dict):
    if catalog.meter is None:
        return None
    request = {'schema': 'gf-apex-meter-v1', 'catalog_sha256': catalog.identity,
               'name': task.name, **usage, **window}
    p._json(directory / 'meter-request.json', request)
    # Trusted adapter reads the request as its last argv and writes a JSON
    # receipt to stdout; no provider credentials are deliberately passed.
    result = p._execute([*catalog.meter, str(directory / 'meter-request.json')], directory,
                        directory / 'meter.json', task.timeout, p._test_env())
    if result['returncode'] != 0 or result['timeout'] or result['error']:
        raise ValueError('billing adapter failed')
    receipt = _read(directory / 'meter.json')
    if (not isinstance(receipt, dict) or set(receipt) != {'request_sha256','cost_micros','source','complete'}
            or receipt['request_sha256'] != fingerprint(request) or receipt['complete'] is not True
            or type(receipt['source']) is not str or not receipt['source'].strip() or len(receipt['source']) > 512):
        raise ValueError('missing or mismatched billing evidence')
    _integer(receipt['cost_micros'])
    return receipt


def evaluate(catalog: Catalog, name: str, directory: Path, *, author: Callable = _author) -> dict:
    """One task. Infrastructure errors stay incomplete, never model losses."""
    task = catalog.tasks[name]
    p._validate(task.config(directory))
    directory.mkdir(mode=0o700, parents=False, exist_ok=False)
    row = {'name': name, 'base': task.base, 'success': None, 'grade_complete': False,
           'usage_complete': False, 'tokens_total': None, 'cost_micros': None, 'status': 'running'}
    start = time.monotonic()
    try:
        ok, records, checks = _baseline(catalog, task, directory)
        row['baseline'] = records
        if not _check_outcome(records, checks, baseline=True) or not ok:
            raise ValueError('baseline contract rejected')
        work = directory / 'author'
        p._clone(task.repo, task.base, work)
        energy = EnergyBudget.initialize(directory / 'energy.sqlite3', task.energy_cap)
        env = p._author_env(work)
        env.pop('GIGAFORGE_TRIAL_SPEC', None)
        env.update({PATH_ENV: str(energy.path), ID_ENV: energy.identity})
        started_ns = time.time_ns()
        execution = author(task, work, directory, env)
        window = {'author_started_unix_ns':started_ns,'author_finished_unix_ns':time.time_ns()}
        row['author_window'] = window
        row['execution'] = execution
        if (execution.get('timeout') is not False or execution.get('error') != ''
                or type(execution.get('returncode')) is not int or execution['returncode'] not in (0,1)):
            raise ValueError('author process incomplete')
        report = _read(directory / 'author.json')
        if not isinstance(report, dict):
            raise ValueError('invalid author report')
        row['author_sha256'] = fingerprint(report)
        usage = _usage(energy)
        row.update(usage=usage, tokens_total=usage['tokens_total'], usage_complete=True)
        # A fresh metered run must have actual transport calls; disagreement
        # between pipeline totals and transport counts is not silently hidden.
        tokens, calls = _integer(report.get('tokens')), _integer(report.get('calls'), positive=True)
        if (not tokens or tokens > usage['tokens_total'] or calls > usage['attempts']
                or report.get('cache_hit') is not False or report.get('degraded') != []
                or report.get('dlq') != [] or usage['tokens_total'] > task.budget):
            raise ValueError('inconsistent or incomplete pipeline report')
        row['pipeline_tokens'] = tokens
        row['pipeline_calls'] = calls
        catalog.validate()
        _source(task)
        status, accepted = report.get('status'), report.get('accepted')
        if (status, accepted, execution['returncode']) == ('rejected', False, 1) and accepted is False:
            row.update(success=False, grade_complete=True, status='author_rejected')
        elif (status, accepted, execution['returncode']) == ('succeeded', True, 0) and accepted is True:
            patch = report.get('diff')
            if not isinstance(patch, str) or not patch or len(patch.encode()) > p.MAX_PATCH:
                raise ValueError('missing or oversized author patch')
            grade = directory / 'grade'
            p._clone(task.repo, task.base, grade)
            tree, canonical, count = p._patch_tree(grade, patch.encode(), task.allowed)
            p._atomic(directory / 'candidate.patch', canonical)
            row.update(tree=tree.decode(), patch_sha256=hashlib.sha256(canonical).hexdigest(), files=count)
            (directory / 'grade-logs').mkdir()
            ok, records = p._checks(grade, task.checks, directory / 'grade-logs', task.timeout, baseline=False, tree=tree)
            row['checks'] = records
            if _check_outcome(records, checks, baseline=False) is not ok:
                raise ValueError('inconsistent grade outcome')
            if ok:
                row['evidence_vm'] = acceptance_receipt(base=task.base, task=task.goal,
                    allowed=list(task.allowed), checks=checks, timeout=task.timeout,
                    tree=row['tree'], patch_sha256=row['patch_sha256'], baseline=row['baseline'], candidate=records)
            row.update(success=ok, grade_complete=True, status='verified' if ok else 'test_failed')
        else:
            raise ValueError('indeterminate author status')
        _source(task)
        catalog.validate()
        receipt = _cost(catalog, directory, task, usage, window)
        if receipt is not None:
            row['cost_micros'] = receipt['cost_micros']
            row['billing_receipt_sha256'] = fingerprint(receipt)
        catalog.validate()
        if _usage(energy) != usage:
            raise ValueError('transport ledger changed after grading')
    except Exception as exc:
        row.update(status='incomplete', success=None, grade_complete=False, error=f'{type(exc).__name__}: {exc}'[:1500])
    finally:
        row['seconds'] = round(time.monotonic() - start, 6)
        p._json(directory / 'result.json', row)
    return row


def _trial(catalog: Catalog, spec: dict, env):
    if not isinstance(spec, dict) or set(spec) != {'manifest','tasks','env'}:
        raise ValueError('invalid EGEE spec')
    manifest, pins, names = spec['manifest'], spec['env'], spec['tasks']
    if not isinstance(pins, dict) or set(pins) != set(Genome().env()):
        raise ValueError('invalid genome environment')
    genome = Genome(react_engine=pins['GIGAFORGE_REACT_ENGINE'], adaptive_react=pins['GIGAFORGE_ADAPTIVE_REACT'],
                    context_tools=pins['GIGAFORGE_CONTEXT_TOOLS'], intelligence=pins['GIGAFORGE_INTELLIGENCE'],
                    navigation=pins['GIGAFORGE_NAVIGATION'], compass=pins['GIGAFORGE_COMPASS'],
                    hypothesis=pins['GIGAFORGE_HYPOTHESIS'])
    if (not isinstance(manifest, dict) or set(manifest) != {'version','plan_id','split','arm','genome_id','environment_sha256'}
            or manifest['version'] != EGEE_VERSION or manifest['environment_sha256'] != catalog.identity
            or manifest['genome_id'] != genome.id or type(manifest['plan_id']) is not str or not HEX.fullmatch(manifest['plan_id'])
            or manifest['split'] not in ('train','holdout') or manifest['arm'] not in ('champion','challenger')
            or any(env.get(k) != v for k,v in pins.items())):
        raise ValueError('EGEE spec does not match pinned catalog or effective policy')
    if catalog.meter is None:
        raise ValueError('EGEE mode requires external billing evidence adapter')
    return names, manifest


def _admit_output(catalog: Catalog, output: Path, names):
    names = list(catalog.tasks) if names is None else names
    if (not isinstance(names, list) or not names or any(type(n) is not str or n not in catalog.tasks for n in names)
            or len(set(names)) != len(names)):
        raise ValueError('invalid or duplicate task selection')
    output = output.absolute()
    if output.resolve() != output or any(output.is_relative_to(t.repo) for t in catalog.tasks.values()):
        raise ValueError('output must be canonical and outside author repositories')
    # Validate all contracts before making any model call.
    catalog.validate()
    for name in names:
        p._validate(catalog.tasks[name].config(output / name))
        _source(catalog.tasks[name])
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    return output, names


def preflight(catalog: Catalog, output: Path, *, names=None):
    """Validate every selected baseline without invoking any model."""
    output, names = _admit_output(catalog, output, names)
    rows = []
    report = {'schema':'gf-apex-preflight-v1','catalog_sha256':catalog.identity,
              'catalog_document_sha256':catalog.document_sha256,'runtime_sha256':catalog.runtime_sha256,
              'rows':rows,'status':'running'}
    p._json(output/'preflight.json', report)
    for i, name in enumerate(names):
        directory = output/f'task-{i:04d}'; directory.mkdir(mode=0o700)
        task = catalog.tasks[name]
        row = {'name':name,'baseline_valid':False}
        try:
            ok, records, checks = _baseline(catalog, task, directory)
            row['checks'] = records
            row['baseline_valid'] = _check_outcome(records, checks, baseline=True) and ok
            _source(task)
        except Exception as exc:
            row.update(baseline_valid=False,error=f'{type(exc).__name__}: {exc}'[:1500])
        rows.append(row)
        p._json(output/'preflight.json', report)
    report['status'] = 'complete' if all(r['baseline_valid'] for r in rows) else 'incomplete'
    p._json(output/'preflight.json', report)
    return report


def run(catalog: Catalog, output: Path, *, names=None, spec=None, author: Callable = _author):
    if spec is not None:
        if names is not None:
            raise ValueError('trial must use exact registered task set')
        names, manifest = _trial(catalog, spec, os.environ)
    else:
        manifest = None
    output, names = _admit_output(catalog, output, names)
    rows = []
    policy_keys = ('GIGAFORGE_ADAPTIVE_REACT','GIGAFORGE_CONTEXT_TOOLS','GIGAFORGE_INTELLIGENCE',
                   'GIGAFORGE_COGNITIVE_BODY','GIGAFORGE_HOMEOSTASIS','GIGAFORGE_COLLECTIVE',
                   'GIGAFORGE_PREDICT','GIGAFORGE_EVM_CONTEXT','GIGAFORGE_NAVIGATION','GIGAFORGE_COMPASS','GIGAFORGE_HYPOTHESIS')
    diagnostic = {'schema':'gf-apex-diagnostic-v1','catalog_sha256':catalog.identity,
                  'catalog_document_sha256':catalog.document_sha256,'runtime_sha256':catalog.runtime_sha256,'manifest':manifest,
                  'policy':{'backends':backend_plan(), 'explicit_modes':{k:os.environ[k] for k in policy_keys if k in os.environ}},
                  'rows':rows,'status':'running'}
    p._json(output/'diagnostic.json', diagnostic)
    for i, name in enumerate(names):
        row = evaluate(catalog, name, output/f'task-{i:04d}', author=author)
        rows.append(row)
        p._json(output/'diagnostic.json', diagnostic)
    complete = all(r['grade_complete'] and r['usage_complete'] for r in rows)
    diagnostic['status'] = 'complete' if complete else 'incomplete'
    p._json(output/'diagnostic.json', diagnostic)
    if manifest is None:
        return diagnostic
    if not complete or any(r['cost_micros'] is None for r in rows):
        raise ValueError('trial contains incomplete measurements; no EGEE report emitted')
    report = {'manifest':manifest,'diagnostic_sha256':fingerprint(diagnostic),
              'rows':[{**{k:r[k] for k in ('name','success','tokens_total','cost_micros')},
                       'evidence_sha256':fingerprint(r),'complete':True} for r in rows]}
    p._json(output/'egee.json', report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    identify = sub.add_parser('fingerprint'); identify.add_argument('catalog', type=Path)
    for command in ('preflight','evaluate'):
        cmd = sub.add_parser(command); cmd.add_argument('catalog', type=Path)
        cmd.add_argument('--out', type=Path, required=True)
        cmd.add_argument('--task', action='append')
        cmd.add_argument('--trust-local-code', action='store_true', required=True)
        if command == 'evaluate':
            cmd.add_argument('--trial', action='store_true')
    args = parser.parse_args(argv)
    try:
        catalog = load_catalog(args.catalog)
        if args.command == 'fingerprint':
            print(catalog.identity); return 0
        if args.command == 'preflight':
            if os.environ.get('GIGAFORGE_TRIAL_SPEC'):
                raise ValueError('preflight is not a managed trial')
            result = preflight(catalog, args.out, names=args.task)
            print(json.dumps(result, ensure_ascii=False))
            return int(result['status'] != 'complete')
        spec = _read(Path(os.environ['GIGAFORGE_TRIAL_SPEC'])) if args.trial else None
        if not args.trial and os.environ.get('GIGAFORGE_TRIAL_SPEC'):
            raise ValueError('managed trial requires explicit --trial')
        result = run(catalog, args.out, names=args.task, spec=spec)
        print(json.dumps(result, ensure_ascii=False))
        return int(result.get('status') == 'incomplete')
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print(f'Apex: {exc}', file=sys.stderr); return 1


if __name__ == '__main__':
    raise SystemExit(main())
