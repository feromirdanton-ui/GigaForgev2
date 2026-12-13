"""Experimental evidence-gated portfolio for code tasks (Wave 3).

Run with ``python -m gigaforge.portfolio --help``. No auto-publication.
Git copies isolate ordinary files, NOT hostile code or processes: use an
external sandbox for untrusted repositories, tests and agent executions.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Callable, Sequence

from gigaforge.resource_envelope import AdmissionDenied, ResourceEnvelope
from gigaforge.neuroscheduler import History, decide, strategy_digest, _check_outcome
from gigaforge.evidence_memory import EvidenceMemory, digest as evidence_digest, scope_key
from gigaforge.evidence_receipts import portfolio_receipt

STRATEGIES = (
    "Localize the root cause first; prefer the smallest correct source change.",
    "Derive the intended invariant and investigate boundary cases before editing.",
    "Trace callers and downstream effects; preserve compatibility and regressions.",
    "Seek a distinct implementation hypothesis; use evidence rather than speculation.",
)
MAX_PATCH = 2 * 1024 * 1024


@dataclass(frozen=True)
class Check:
    argv: tuple[str, ...]
    witness: bool = False  # baseline must fail with exit 1, candidate must pass


@dataclass(frozen=True)
class Config:
    repo: Path
    output: Path
    task: str
    budget: int
    candidates: int
    parallel: int
    allowed: tuple[str, ...]
    checks: tuple[Check, ...]
    timeout: int = 300  # per subprocess, not global
    exhaustive: bool = False
    scheduler: str = "fixed"  # fixed, shadow, adaptive
    scheduler_history: History | None = None
    scheduler_task_id: str | None = None
    scheduler_context: str | None = None
    matrix_training: bool = False
    memory_mode: str = "off"  # off, shadow, replay
    memory_path: Path | None = None
    memory_context: str | None = None


def allocations(total: int, n: int) -> list[int]:
    if n < 1 or total < n:
        raise ValueError("positive token allocation required for every candidate")
    q, r = divmod(total, n)
    return [q + int(i < r) for i in range(n)]


def _atomic(path: Path, data: bytes) -> None:
    temp = path.with_name(path.name + '.tmp')
    with temp.open('wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


def _json(path: Path, data: dict) -> None:
    _atomic(path, (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode())


def _git(cwd: Path, *args: str, data: bytes | None = None, timeout: int = 60) -> bytes:
    # Disable repository hooks and global filters/config overrides where practical.
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT='0', LC_ALL='C')
    proc = subprocess.run(['git', '-c', f'core.hooksPath={os.devnull}', *args],
                          cwd=cwd, input=data, capture_output=True, timeout=timeout, env=env)
    if proc.returncode:
        raise RuntimeError(f"git {args[0]} failed: {proc.stderr[-1500:].decode(errors='replace')}")
    return proc.stdout


def _clone(repo: Path, base: str, dest: Path) -> None:
    _git(repo, 'clone', '--no-local', '--no-checkout', '--', str(repo), str(dest))
    _git(dest, 'checkout', '--detach', base)
    _git(dest, 'remote', 'remove', 'origin')


def _execute(argv: Sequence[str], cwd: Path, log: Path, timeout: int,
             env: dict[str, str] | None = None) -> dict:
    """Spool output to disk; on POSIX kill the process group on timeout."""
    start = time.monotonic()
    result = {'returncode': None, 'timeout': False, 'error': ''}
    try:
        with log.open('wb') as f:
            proc = subprocess.Popen(list(argv), cwd=cwd, stdout=f, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, env=env,
                                    start_new_session=(os.name == 'posix'))
            try:
                result['returncode'] = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                result['timeout'] = True
            finally:
                # Clean up normal child process groups too (background jobs).
                if os.name == 'posix':
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                elif proc.poll() is None:
                    proc.kill()
                proc.wait()
    except OSError as exc:
        result['error'] = str(exc)
    result['seconds'] = round(time.monotonic() - start, 3)
    result['log'] = str(log)
    return result


def _allowed(path: str, allowed: Sequence[str]) -> bool:
    return any(path == p or path.startswith(p + '/') for p in allowed)


def _validate(cfg: Config) -> None:
    if not cfg.task.strip() or not 1 <= cfg.candidates <= len(STRATEGIES):
        raise ValueError('task required; candidates must be between 1 and 4')
    if not 1 <= cfg.parallel <= cfg.candidates or cfg.timeout <= 0:
        raise ValueError('invalid concurrency or timeout')
    allocations(cfg.budget, cfg.candidates)
    if cfg.memory_mode not in ('off', 'shadow', 'replay'):
        raise ValueError('invalid memory mode')
    if cfg.memory_mode != 'off':
        if (cfg.memory_path is None or not isinstance(cfg.memory_context, str)
                or not cfg.memory_context.strip() or len(cfg.memory_context) > 512):
            raise ValueError('memory requires an explicit database and environment identity')
        if not any(c.witness for c in cfg.checks) or cfg.matrix_training:
            raise ValueError('memory requires a bug witness and cannot be used in matrix training')
        if cfg.memory_mode == 'replay' and (cfg.exhaustive or cfg.scheduler != 'fixed'):
            raise ValueError('memory replay requires non-exhaustive fixed scheduling')
        path = Path(cfg.memory_path).expanduser().resolve()
        if path.is_relative_to(cfg.repo.resolve()) or path.is_relative_to(cfg.output.resolve()):
            raise ValueError('memory database must be outside source and run output')
    elif cfg.memory_path is not None or cfg.memory_context is not None:
        raise ValueError('memory settings require an explicit memory mode')
    if cfg.scheduler not in ("fixed", "shadow", "adaptive"):
        raise ValueError("invalid portfolio scheduler")
    if cfg.scheduler_task_id is not None and (not isinstance(cfg.scheduler_task_id, str)
            or not cfg.scheduler_task_id.strip() or len(cfg.scheduler_task_id) > 512):
        raise ValueError("invalid scheduler task identity")
    if cfg.scheduler_context is not None and (not isinstance(cfg.scheduler_context, str)
            or not cfg.scheduler_context.strip() or len(cfg.scheduler_context) > 512):
        raise ValueError("invalid scheduler context identity")
    if cfg.matrix_training and (cfg.scheduler != "fixed" or not cfg.exhaustive
            or not cfg.scheduler_context or not cfg.scheduler_task_id or not any(c.witness for c in cfg.checks)):
        raise ValueError("matrix training requires fixed exhaustive execution, context, task ID and witness")
    if cfg.scheduler_history is not None:
        if cfg.scheduler_context is not None and cfg.scheduler_context != cfg.scheduler_history.context:
            raise ValueError("scheduler context mismatch")
        if cfg.scheduler_task_id is None or cfg.scheduler_task_id in cfg.scheduler_history.tasks:
            raise ValueError("scheduler needs a current task ID absent from its training set")
        if cfg.scheduler == "fixed" or cfg.scheduler_history.strategies != strategy_digest(STRATEGIES):
            raise ValueError("scheduler history incompatible with portfolio")
        if not any(c.witness for c in cfg.checks):
            raise ValueError("evidence-based scheduling requires a bug witness")
    if not cfg.allowed or not cfg.checks or not any(not c.witness for c in cfg.checks):
        raise ValueError('explicit source allowlist and at least one regression check required')
    for path in cfg.allowed:
        p = PurePosixPath(path)
        if (not path or p.is_absolute() or path != p.as_posix() or '\\' in path
                or ':' in path or '..' in p.parts or not p.parts
                or any(x.lower() in ('.git', '.gigaforge') for x in p.parts)):
            raise ValueError(f'invalid allowed path: {path!r}')
    for c in cfg.checks:
        if type(c.witness) is not bool or not c.argv or any(not isinstance(x, str) or not x or '\x00' in x for x in c.argv):
            raise ValueError('each check must be a nonempty argv array')
    if cfg.output.resolve().is_relative_to(cfg.repo.resolve()):
        raise ValueError('output directory must be outside the source repository')


def _test_env() -> dict[str, str]:
    # Avoid handing provider credentials to checks by default; not a sandbox.
    return {k: v for k, v in os.environ.items()
            if k.upper() in {'PATH', 'HOME', 'USERPROFILE', 'SYSTEMROOT', 'WINDIR',
                             'TEMP', 'TMP', 'TMPDIR', 'LANG', 'LC_ALL', 'VIRTUAL_ENV'}
            or k.upper().startswith('LC_')}


def _checks(repo: Path, checks: Sequence[Check], output: Path, timeout: int,
            *, baseline: bool, tree: bytes) -> tuple[bool, list[dict]]:
    records = []
    for i, check in enumerate(checks):
        record = _execute(check.argv, repo, output / f'check-{i}.log', timeout, _test_env())
        expected = 1 if baseline and check.witness else 0
        # A check may create ignored caches but must not alter staged/unstaged tracked code.
        try:
            intact = (_git(repo, 'write-tree').strip() == tree
                      and not _git(repo, 'diff', '--name-only', '-z'))
        except Exception:
            intact = False
        record.update(expected=expected, witness=check.witness, intact=intact,
                      passed=(record['returncode'] == expected and not record['timeout']
                              and not record['error'] and intact))
        records.append(record)
        if not record['passed']:
            return False, records
    return True, records


def _author_env(root: Path) -> dict[str, str]:
    env = dict(os.environ)
    # Runtime's explicit repository-relative storage plus legacy path overrides.
    paths = {'GIGAFORGE_DB_PATH': 'core.sqlite3', 'GIGAFORGE_TRACE_DIR': 'traces',
             'GIGAFORGE_L0_DB': 'l0.sqlite3', 'GF_L0__DB_PATH': 'l0.sqlite3',
             'GF_CORE__DB_PATH': 'core.sqlite3', 'GF_CORE__TRACE_PATH': 'traces/core.jsonl',
             'GF_CORE__SUBAGENTS__WORKTREE_ROOT': 'worktrees'}
    for key, rel in paths.items():
        env[key] = str(root / '.gigaforge' / rel)
    env['GIGAFORGE_SANDBOX_CWD'] = str(root)
    if env.get('GIGAFORGE_NATIVE_JOURNAL', '').strip():
        env['GIGAFORGE_NATIVE_JOURNAL'] = str(root / '.gigaforge' / 'forgeflow.sqlite3')
    return env


def _generate(cfg: Config, base: str, index: int, cap: int, directory: Path) -> dict:
    """Call the existing production pipeline in a fresh process, with cache bypass."""
    author = directory / 'author'
    _clone(cfg.repo, base, author)
    report = directory / 'author.json'
    task = (cfg.task + '\n\nImplementation strategy: ' + STRATEGIES[index]
            + '\nModify only these source paths: ' + ', '.join(cfg.allowed))
    argv = [sys.executable, '-m', 'gigaforge.cli', 'run', task, '--repo', str(author),
            '--budget', str(cap), '--no-cache', '--no-dashboard', '--report-out', str(report)]
    execution = _execute(argv, author, directory / 'author.log', cfg.timeout, _author_env(author))
    result = {'execution': execution}
    if report.is_file() and report.stat().st_size <= 16 * MAX_PATCH:
        raw = json.loads(report.read_bytes())
        result.update(accepted=raw.get('accepted'), status=raw.get('status'),
                      tokens=raw.get('tokens'), diff=raw.get('diff'))
    return result


def _patch_tree(repo: Path, patch: bytes, allowed: Sequence[str]) -> tuple[bytes, bytes, int]:
    if not patch or len(patch) > MAX_PATCH:
        raise ValueError('empty or oversized patch')
    _git(repo, 'apply', '--index', '--check', '-', data=patch)
    _git(repo, 'apply', '--index', '-', data=patch)
    paths = _git(repo, 'diff', '--cached', '--no-renames', '--name-only', '-z').split(b'\0')
    names = [p.decode('utf-8', 'strict') for p in paths if p]
    if not names or any(not _allowed(p, allowed) for p in names):
        raise ValueError('empty change or path outside allowlist')
    # Only ordinary file changes, no symlinks, gitlinks, or executable mode changes.
    raw = _git(repo, 'diff', '--cached', '--no-renames', '--raw', '-z').split(b'\0')
    for header in raw[::2]:
        if not header:
            continue
        old, new, *_ = header[1:].split()
        if (old not in (b'000000', b'100644', b'100755')
                or new not in (b'000000', b'100644', b'100755')
                or (old != new and old != b'000000' and new != b'000000')
                or (old == b'000000' and new == b'100755')):
            raise ValueError('unsupported file mode change')
    canonical = _git(repo, 'diff', '--cached', '--binary', '--full-index', '--no-renames', '--no-ext-diff', '--no-textconv')
    if len(canonical) > MAX_PATCH:
        raise ValueError('oversized canonical patch')
    return _git(repo, 'write-tree').strip(), canonical, len(names)


Generator = Callable[[Config, str, int, int, Path], dict]


def _remember_outcome(memory: EvidenceMemory, scope: str, manifest: dict,
                      row: dict, patch: bytes) -> None:
    """Only definite outcomes from this invocation's independent verifier."""
    try:
        ok = _check_outcome(row['checks'], manifest['checks'], baseline=False)
        if row['status'] != ('verified' if ok else 'verification_rejected'):
            raise ValueError('memory outcome disagrees with verifier')
        if not _check_outcome(manifest['baseline'], manifest['checks'], baseline=True):
            raise ValueError('memory baseline rejected')
        receipt = evidence_digest(dict(scope=scope, tree=row['tree'], patch_sha256=row['patch_sha256'],
                                       baseline=manifest['baseline'], checks=row['checks']))
        memory.remember(scope, row['tree'], verified=ok, receipt=receipt, patch=patch if ok else None)
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        # Unknown check results and storage failure never change acceptance.
        manifest['memory']['errors'].append(type(exc).__name__)


def run(cfg: Config, *, generate: Generator = _generate) -> dict:
    """Separate authoring from verification. Emit artifacts only; never apply winner."""
    _validate(cfg)
    repo, output = cfg.repo.resolve(), cfg.output.resolve()
    cfg = replace(cfg, repo=repo, output=output)
    repo_root = Path(os.fsdecode(_git(repo, 'rev-parse', '--show-toplevel').strip())).resolve()
    if repo_root != repo:
        raise ValueError('repo must be Git top-level')
    if _git(repo, 'status', '--porcelain', '--untracked-files=normal'):
        raise ValueError('commit or remove local changes first; only committed HEAD is evaluated')
    base = _git(repo, 'rev-parse', 'HEAD').decode().strip()
    caps = allocations(cfg.budget, cfg.candidates)
    output.mkdir(parents=True, exist_ok=False)
    manifest = dict(schema='gf-portfolio-v1', base=base, task=cfg.task, budget=cfg.budget,
                    allocations=caps, parallel=cfg.parallel, exhaustive=cfg.exhaustive,
                    timeout_per_process=cfg.timeout, allowed=list(cfg.allowed),
                    checks=[dict(argv=list(c.argv), witness=c.witness) for c in cfg.checks],
                    status='running', candidates=[], winner=None, allocated_started=0,
                    evidence_level=('regression_and_witness' if any(c.witness for c in cfg.checks)
                                    else 'regression_only'))
    manifest['scheduler'] = dict(mode=cfg.scheduler, history_sha256=(cfg.scheduler_history.digest
                                  if cfg.scheduler_history else None),
                                 context=(cfg.scheduler_history.context if cfg.scheduler_history else cfg.scheduler_context),
                                 task_id=cfg.scheduler_task_id, strategy_digest=strategy_digest(STRATEGIES),
                                 matrix_training=cfg.matrix_training, decisions=[])
    report = output / 'portfolio.json'
    _json(report, manifest)
    envelope = ResourceEnvelope(output / 'resource-envelope.sqlite3', cfg.budget)
    memory = None
    scope = None
    try:
        baseline = output / 'baseline'
        _clone(repo, base, baseline)
        passed, records = _checks(baseline, cfg.checks, output, cfg.timeout, baseline=True,
                                  tree=_git(baseline, 'write-tree').strip())
        manifest['baseline'] = records
        if not passed:
            manifest['status'] = 'baseline_rejected'
            return manifest
        if cfg.memory_mode != 'off':
            scope = scope_key(repository=str(repo), base=base, task=cfg.task,
                              context=cfg.memory_context, allowed=cfg.allowed,
                              checks=manifest['checks'], timeout=cfg.timeout)
            memory_report = manifest['memory'] = dict(mode=cfg.memory_mode, scope=scope,
                                                       hits=[], attempts=[], errors=[], reused=False)
            try:
                memory = EvidenceMemory(cfg.memory_path)
                memory_report['before'] = memory.summary(scope)
                hints = memory.recall(scope)
                memory_report['hits'] = [dict(tree=h.tree, patch_sha256=h.patch_sha256,
                                              receipt_sha256=h.receipt_sha256) for h in hints]
            except (OSError, sqlite3.Error, ValueError) as exc:
                memory_report['errors'].append(type(exc).__name__)
                hints = []
            _json(report, manifest)
            if cfg.memory_mode == 'replay':
                for number, hint in enumerate(hints):
                    attempt = dict(tree=hint.tree, patch_sha256=hint.patch_sha256,
                                   prior_receipt_sha256=hint.receipt_sha256, status='started')
                    memory_report['attempts'].append(attempt)
                    _json(report, manifest)
                    directory = output / f'memory-{number}'
                    directory.mkdir()
                    try:
                        grade = directory / 'grade'
                        _clone(repo, base, grade)
                        tree, canonical, count = _patch_tree(grade, hint.patch, cfg.allowed)
                        if tree.decode() != hint.tree or canonical != hint.patch:
                            raise ValueError('remembered tree or canonical patch mismatch')
                        ok, checks = _checks(grade, cfg.checks, directory, cfg.timeout,
                                             baseline=False, tree=tree)
                        attempt.update(status='verified' if ok else 'verification_rejected', checks=checks)
                    except Exception as exc:
                        attempt.update(status='error', error=type(exc).__name__)
                        _json(report, manifest)
                        continue
                    _remember_outcome(memory, scope, manifest, attempt, canonical)
                    _json(report, manifest)
                    if ok:
                        # Keep the existing winner/reverify contract. No worker was
                        # admitted and no historical token count is charged as new.
                        row = dict(index=0, allocation=0, tokens=0, strategy='memory replay',
                                   source='memory_replay', status='verified', tree=tree.decode(),
                                   files=count, patch_bytes=len(canonical), patch_sha256=hint.patch_sha256,
                                   checks=checks)
                        manifest['evidence_vm'] = portfolio_receipt(manifest, row)
                        _atomic(output / 'winner.patch', canonical)
                        manifest['candidates'].append(row)
                        manifest.update(status='verified', winner=0)
                        memory_report['reused'] = True
                        return manifest
        seen: dict[bytes, int] = {}
        eligible: list[dict] = []
        pending = tuple(enumerate(caps))
        failures: list[tuple[int, int]] = []
        conditioning_valid = True
        while pending:
            # In shadow mode the recommendation never affects actual admission.
            if cfg.scheduler != 'fixed':
                remaining = envelope.snapshot()['remaining']
                decision = decide(pending, remaining=remaining, parallel=cfg.parallel,
                                  exhaustive=cfg.exhaustive,
                                  history=cfg.scheduler_history if conditioning_valid else None,
                                  failures=failures)
                record = decision.report()
                record.update(remaining=remaining, conditioned_on=[list(x) for x in failures],
                              conditioning_valid=conditioning_valid)
                manifest['scheduler']['decisions'].append(record)
                if cfg.scheduler == 'adaptive':
                    pending = decision.plan
                _json(report, manifest)
            batch, pending = pending[:cfg.parallel], pending[cfg.parallel:]
            indices = [i for i, _ in batch]
            batch_caps = dict(batch)
            jobs = {}
            rows_by_index = {}
            try:
                envelope.reserve_batch({str(i): batch_caps[i] for i in indices})
            except AdmissionDenied:
                manifest['stop_reason'] = 'resource_envelope_exhausted'
                break
            manifest['resource_envelope'] = envelope.snapshot()
            for i in indices:
                directory = output / f'candidate-{i}'
                directory.mkdir()
                row = dict(index=i, allocation=batch_caps[i], strategy=STRATEGIES[i], status='started')
                rows_by_index[i] = row
                manifest['candidates'].append(row)
                manifest['allocated_started'] += batch_caps[i]
            _json(report, manifest)  # persist intent before launching potentially billed calls
            with concurrent.futures.ThreadPoolExecutor(max_workers=cfg.parallel) as pool:
                for i in indices:
                    jobs[i] = pool.submit(generate, cfg, base, i, batch_caps[i], output / f'candidate-{i}')
                # Deterministic ordering regardless of worker completion order.
                for i in indices:
                    row = rows_by_index[i]
                    directory = output / f'candidate-{i}'
                    accounting_failed = False
                    try:
                        proposal = jobs[i].result()
                        tokens = proposal.get('tokens')
                        execution = proposal.get('execution', {})
                        row.update(tokens=tokens, execution=execution,
                                   author_status=proposal.get('status'))
                        # Pipeline reports are not authoritative provider receipts.
                        # Retain the full allocation, and charge any reported overrun.
                        reported = tokens if type(tokens) is int and tokens >= 0 else None
                        try:
                            envelope.settle(str(i), reported)
                        except Exception:
                            accounting_failed = True
                            raise
                        if (execution.get('returncode') != 0 or execution.get('timeout')
                                or proposal.get('accepted') is not True or proposal.get('status') != 'succeeded'):
                            row['status'] = 'author_rejected'
                            continue
                        if type(tokens) is not int or not 0 <= tokens <= batch_caps[i]:
                            row['status'] = 'usage_unverified'
                            continue
                        patch = proposal.get('diff')
                        if not isinstance(patch, str):
                            raise ValueError('missing patch')
                        grade = directory / 'grade'
                        _clone(repo, base, grade)
                        tree, canonical, count = _patch_tree(grade, patch.encode(), cfg.allowed)
                        row.update(tree=tree.decode(), files=count, patch_bytes=len(canonical),
                                   patch_sha256=hashlib.sha256(canonical).hexdigest())
                        _atomic(directory / 'candidate.patch', canonical)
                        if tree in seen and not cfg.matrix_training:
                            row.update(status='duplicate', duplicate_of=seen[tree])
                            continue
                        seen[tree] = i
                        ok, checks = _checks(grade, cfg.checks, directory, cfg.timeout,
                                             baseline=False, tree=tree)
                        row.update(status='verified' if ok else 'verification_rejected', checks=checks)
                        if ok:
                            eligible.append(row)
                        if memory is not None:
                            _remember_outcome(memory, scope, manifest, row, canonical)
                    except Exception as exc:
                        row.update(status='error', error=f'{type(exc).__name__}: {exc}'[:2000])
                        if accounting_failed:
                            raise  # fail closed: do not admit another batch
                    finally:
                        # If a worker raised before returning a report, its claim stays
                        # pending (conservatively charged in full, never recycled).
                        manifest['resource_envelope'] = envelope.snapshot()
                        _json(report, manifest)
            if eligible and not cfg.exhaustive:
                break
            # Only independently observed failures justify conditional replay.
            # An author error, duplicate, missing receipt or previous success is
            # not evidence that a semantic hypothesis is false.
            for i, cap in batch:
                if rows_by_index[i]['status'] == 'verification_rejected':
                    checks = rows_by_index[i].get('checks', [])
                    if checks and all(c['intact'] and not c['timeout'] and not c['error']
                                      and c['returncode'] in (0, 1) for c in checks):
                        failures.append((i, cap))
                        continue
                conditioning_valid = False
        if eligible:
            winner = min(eligible, key=lambda x: (x['files'], x['patch_bytes'], x['tokens'], x['index']))
            data = (output / f"candidate-{winner['index']}" / 'candidate.patch').read_bytes()
            if hashlib.sha256(data).hexdigest() != winner['patch_sha256']:
                raise RuntimeError('winner patch integrity check failed')
            manifest['evidence_vm'] = portfolio_receipt(manifest, winner)
            _atomic(output / 'winner.patch', data)
            manifest.update(status='verified', winner=winner['index'])
        else:
            manifest['status'] = 'no_verified_candidate'
        return manifest
    except BaseException as exc:
        manifest.update(status='interrupted' if isinstance(exc, KeyboardInterrupt) else 'error',
                        error=f'{type(exc).__name__}: {exc}'[:2000])
        raise
    finally:
        # Sum only valid reported usage; unknown/failed provider billing is not inferred.
        rows = manifest['candidates']
        known = [r['tokens'] for r in rows
                 if type(r.get('tokens')) is int and 0 <= r['tokens'] <= r['allocation']]
        manifest['reported_tokens_sum'] = sum(known)
        manifest['reported_usage_complete'] = len(known) == len(rows)
        try:
            manifest['resource_envelope'] = envelope.snapshot()
            if memory is not None:
                try:
                    manifest['memory']['after'] = memory.summary(scope)
                except (sqlite3.Error, ValueError) as exc:
                    manifest['memory']['errors'].append(type(exc).__name__)
            _json(report, manifest)
        finally:
            try:
                if memory is not None:
                    memory.close()
            finally:
                envelope.close()


def reverify(repo: Path, report: Path, output: Path, *, timeout: int = 300) -> dict:
    """Replay a trusted report's checks at its pinned base, without a model.

    Callers must trust both the report (contains executable argv) and the
    repository. The CLI requires explicit opt-in for this reason.
    """
    repo, report, output = repo.resolve(), report.resolve(), output.resolve()
    if report.stat().st_size > 16 * MAX_PATCH:
        raise ValueError('oversized report')
    previous = json.loads(report.read_bytes())
    if previous.get('schema') != 'gf-portfolio-v1' or previous.get('status') != 'verified':
        raise ValueError('report does not contain a verified winner')
    winner = previous.get('winner')
    if type(winner) is not int or winner < 0:
        raise ValueError('invalid winner index')
    rows = [r for r in previous['candidates'] if r.get('index') == winner]
    if len(rows) != 1 or rows[0].get('status') != 'verified':
        raise ValueError('missing verified winner receipt')
    receipt = rows[0]
    if 'evidence_vm' in previous and previous['evidence_vm'] != portfolio_receipt(previous, receipt):
        raise ValueError('EVM acceptance receipt mismatch')
    patch_path = report.parent / 'winner.patch'
    if patch_path.stat().st_size > MAX_PATCH:
        raise ValueError('oversized winner patch')
    patch = patch_path.read_bytes()
    digest = hashlib.sha256(patch).hexdigest()
    if digest != receipt.get('patch_sha256'):
        raise ValueError('winner patch integrity check failed')
    base = previous['base']
    if (not isinstance(base, str) or len(base) not in (40, 64)
            or any(c not in '0123456789abcdef' for c in base)):
        raise ValueError('invalid pinned commit')
    checks = tuple(Check(tuple(c['argv']), c['witness']) for c in previous['checks'])
    cfg = Config(repo, output, previous['task'], 1, 1, 1,
                 tuple(previous['allowed']), checks, timeout)
    _validate(cfg)
    output.mkdir(parents=True, exist_ok=False)
    result = dict(schema='gf-portfolio-reverify-v1', base=base, winner=winner,
                  patch_sha256=digest, status='running', model_calls=0)
    target = output / 'reverify.json'
    _json(target, result)
    try:
        baseline, grade = output / 'baseline', output / 'grade'
        _clone(repo, base, baseline)
        ok, records = _checks(baseline, checks, output, timeout, baseline=True,
                              tree=_git(baseline, 'write-tree').strip())
        result['baseline'] = records
        if not ok:
            result['status'] = 'baseline_rejected'
            return result
        _clone(repo, base, grade)
        tree, canonical, _ = _patch_tree(grade, patch, cfg.allowed)
        if tree.decode() != receipt.get('tree') or canonical != patch:
            raise ValueError('winner tree or canonical patch mismatch')
        grade_logs = output / 'grade-logs'
        grade_logs.mkdir()
        ok, records = _checks(grade, checks, grade_logs, timeout, baseline=False, tree=tree)
        if ok:
            result['evidence_vm'] = portfolio_receipt(previous, receipt, timeout=timeout,
                                                      baseline=result['baseline'], candidate=records)
        result.update(status='verified' if ok else 'verification_rejected', checks=records,
                      tree=tree.decode())
        return result
    except BaseException as exc:
        result.update(status='interrupted' if isinstance(exc, KeyboardInterrupt) else 'error',
                      error=f'{type(exc).__name__}: {exc}'[:2000])
        raise
    finally:
        _json(target, result)


def _reverify_cli(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(description='Replay a trusted portfolio winner with zero model calls.')
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--timeout', type=int, default=300)
    parser.add_argument('--trust-report-checks', action='store_true', required=True,
                        help='explicitly authorize executing check argv stored in this report')
    args = parser.parse_args(argv)
    try:
        result = reverify(args.repo, args.report, args.out, timeout=args.timeout)
    except (ValueError, KeyError, TypeError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print(f'reverify: {exc}', file=sys.stderr)
        return 2
    print(json.dumps({'status': result['status'], 'report': str(args.out / 'reverify.json')}))
    return 0 if result['status'] == 'verified' else 1


def main(argv: Sequence[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == 'publish':
        from gigaforge.transactions import main as transaction_main
        return transaction_main(['portfolio', *argv[1:], '--publish'])
    if argv and argv[0] == 'reverify':
        return _reverify_cli(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__,
                                     epilog='Use reverify --help for replay or publish --help for explicit proposal publication.')
    parser.add_argument('task')
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True, help='new directory outside repo')
    parser.add_argument('--budget', type=int, required=True)
    parser.add_argument('--candidates', type=int, default=3)
    parser.add_argument('--parallel', type=int, default=1)
    parser.add_argument('--allow', action='append', required=True, help='source path or directory, repeatable')
    parser.add_argument('--check', action='append', required=True, help='trusted JSON argv; baseline and candidate exit 0')
    parser.add_argument('--witness', action='append', default=[], help='trusted JSON argv; baseline exits 1, candidate exits 0')
    parser.add_argument('--timeout', type=int, default=300)
    parser.add_argument('--exhaustive', action='store_true')
    parser.add_argument('--scheduler', choices=('fixed', 'shadow', 'adaptive'), default='fixed')
    parser.add_argument('--scheduler-history', type=Path, help='trusted paired training outcome matrix')
    parser.add_argument('--scheduler-context', help='explicit environment and task-class identity')
    parser.add_argument('--scheduler-task-id', help='current task identity; must not appear in training history')
    parser.add_argument('--matrix-training', action='store_true',
                        help='fixed exhaustive training; independently verify duplicate trees')
    parser.add_argument('--memory-mode', choices=('off', 'shadow', 'replay'), default='off')
    parser.add_argument('--memory-db', type=Path, help='private local evidence DB outside repo/output')
    parser.add_argument('--memory-context', help='explicit verification environment identity')
    args = parser.parse_args(argv)
    try:
        def parse(value: str, witness: bool) -> Check:
            data = json.loads(value)
            if not isinstance(data, list):
                raise ValueError('check must be JSON array')
            return Check(tuple(data), witness)
        checks = tuple(parse(c, False) for c in args.check) + tuple(parse(c, True) for c in args.witness)
        if args.scheduler_history and not args.scheduler_context:
            raise ValueError('scheduler history requires an explicit context')
        history = (History.load(args.scheduler_history, context=args.scheduler_context,
                                strategies=strategy_digest(STRATEGIES)) if args.scheduler_history else None)
        result = run(Config(args.repo, args.out, args.task, args.budget, args.candidates,
                            args.parallel, tuple(args.allow), checks, args.timeout, args.exhaustive,
                            args.scheduler, history, args.scheduler_task_id,
                            args.scheduler_context, args.matrix_training, args.memory_mode,
                            args.memory_db, args.memory_context))
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print(f'portfolio: {exc}', file=sys.stderr)
        return 2
    print(json.dumps({'status': result['status'], 'winner': result['winner'],
                      'report': str(args.out / 'portfolio.json')}, ensure_ascii=False))
    return 0 if result['status'] == 'verified' else 1


if __name__ == '__main__':
    raise SystemExit(main())
