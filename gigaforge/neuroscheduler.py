"""NeuroScheduler: paired-evidence compute allocation for bounded portfolios.

Training data must be a trusted, complete outcome matrix, not selected online
successes. The planner makes no provider-billing or out-of-sample guarantees.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from itertools import permutations, product
import json
from pathlib import Path
from typing import Sequence

SCHEMA = 'gf-neuroscheduler-history-v1'
MIN_TASKS = 8
MAX_TASKS = 512
MAX_TIERS = 4
MAX_ARMS = 4
MAX_UNITS = 2**63 - 1
MAX_HISTORY_BYTES = 2 * 1024 * 1024


def strategy_digest(strategies: Sequence[str]) -> str:
    return sha256(json.dumps(list(strategies), ensure_ascii=False,
                             separators=(',', ':')).encode()).hexdigest()


@dataclass(frozen=True)
class Cell:
    arm: int
    budget: int
    wins: int  # bitset of training tasks with independently verified results


@dataclass(frozen=True)
class History:
    context: str
    strategies: str
    tasks: tuple[str, ...]
    cells: tuple[Cell, ...]
    digest: str

    @classmethod
    def parse(cls, raw: bytes, *, context: str, strategies: str) -> History:
        if len(raw) > MAX_HISTORY_BYTES:
            raise ValueError('oversized scheduler history')
        data = json.loads(raw)
        required = {'schema', 'context', 'strategy_digest', 'tasks', 'cells'}
        if not isinstance(data, dict) or not required <= set(data) <= required | {'source_sha256'}:
            raise ValueError('invalid scheduler history fields')
        if 'source_sha256' in data:
            sources = data['source_sha256']
            if (not isinstance(sources, list) or not 1 <= len(sources) <= MAX_TASKS * MAX_ARMS * MAX_TIERS
                    or any(not isinstance(x, str) or len(x) != 64 or any(c not in '0123456789abcdef' for c in x) for x in sources)
                    or len(set(sources)) != len(sources)):
                raise ValueError('invalid training source digests')
        if (data['schema'] != SCHEMA or data['context'] != context
                or data['strategy_digest'] != strategies or not isinstance(context, str)
                or not context.strip() or len(context) > 512
                or not isinstance(strategies, str) or len(strategies) != 64
                or any(c not in '0123456789abcdef' for c in strategies)):
            raise ValueError('scheduler history context or strategy version mismatch')
        tasks = data['tasks']
        if (not isinstance(tasks, list) or not MIN_TASKS <= len(tasks) <= MAX_TASKS
                or any(not isinstance(t, str) or not t.strip() or len(t) > 512 for t in tasks)
                or len(set(tasks)) != len(tasks)):
            raise ValueError('scheduler history needs 8–512 unique training task identifiers')
        records = data['cells']
        if not isinstance(records, list) or not 1 <= len(records) <= MAX_ARMS * MAX_TIERS:
            raise ValueError('invalid scheduler cell count')
        cells = []
        seen = set()
        for row in records:
            if not isinstance(row, dict) or set(row) != {'strategy', 'budget', 'verified'}:
                raise ValueError('invalid scheduler cell')
            arm, budget, labels = row['strategy'], row['budget'], row['verified']
            if (type(arm) is not int or not 0 <= arm < MAX_ARMS or type(budget) is not int
                    or not 1 <= budget <= MAX_UNITS or not isinstance(labels, list)
                    or len(labels) != len(tasks) or any(type(x) is not bool for x in labels)):
                raise ValueError('invalid or incomplete scheduler outcome matrix')
            if (arm, budget) in seen:
                raise ValueError('duplicate scheduler cell')
            seen.add((arm, budget))
            cells.append(Cell(arm, budget, sum(1 << i for i, win in enumerate(labels) if win)))
        if any(sum(c.arm == arm for c in cells) > MAX_TIERS for arm in range(MAX_ARMS)):
            raise ValueError('too many budget tiers per strategy')
        return cls(context, strategies, tuple(tasks), tuple(sorted(cells, key=lambda c: (c.arm, c.budget))),
                   sha256(raw).hexdigest())

    @classmethod
    def load(cls, path: Path, *, context: str, strategies: str) -> History:
        with path.open('rb') as f:
            return cls.parse(f.read(MAX_HISTORY_BYTES + 1), context=context, strategies=strategies)


Allocation = tuple[int, int]  # strategy ID, reserved tokens


@dataclass(frozen=True)
class Estimate:
    solved: int
    tasks: int
    reserved_sum: int

    def report(self) -> dict:
        return {'solved': self.solved, 'tasks': self.tasks,
                'mean_reserved_tokens': self.reserved_sum / self.tasks}


@dataclass(frozen=True)
class Decision:
    plan: tuple[Allocation, ...]
    reason: str
    comparable_tasks: int
    baseline: Estimate | None = None
    estimate: Estimate | None = None
    evaluated_plans: int = 0

    def report(self) -> dict:
        return {'plan': [{'strategy': a, 'budget': b} for a, b in self.plan],
                'reason': self.reason, 'comparable_tasks': self.comparable_tasks,
                'baseline': self.baseline.report() if self.baseline else None,
                'estimate': self.estimate.report() if self.estimate else None,
                'evaluated_plans': self.evaluated_plans}


def _estimate(plan: tuple[Allocation, ...], wins: dict[Allocation, int], mask: int,
              parallel: int, exhaustive: bool) -> Estimate:
    remaining, charged = mask, 0
    for start in range(0, len(plan), parallel):
        batch = plan[start:start + parallel]
        charged += (mask if exhaustive else remaining).bit_count() * sum(b for _, b in batch)
        for cell in batch:
            remaining &= ~wins[cell]
    return Estimate(mask.bit_count() - remaining.bit_count(), mask.bit_count(), charged)


def decide(fallback: Sequence[Allocation], *, remaining: int, parallel: int,
           exhaustive: bool, history: History | None,
           failures: Sequence[Allocation] = ()) -> Decision:
    """Search exact bounded plans on paired outcomes, conditioned on known failures.

    Preserve empirical coverage relative to fallback; among such plans maximize
    coverage minus 0.1 * mean reserved tokens / remaining budget. Never recycle
    reported savings: the caller passes the actual durable envelope remainder.
    No unsupported tiers, no assumed independence, no model self-scores.
    """
    base = tuple(fallback)
    if (type(remaining) is not int or remaining < 0 or type(parallel) is not int
            or not 1 <= parallel <= MAX_ARMS or not base or len(base) > MAX_ARMS
            or len({a for a, _ in base}) != len(base)
            or any(type(a) is not int or not 0 <= a < MAX_ARMS or type(b) is not int
                   or not 1 <= b <= MAX_UNITS for a, b in base)
            or any(a in {x for x, _ in base} for a, _ in failures)):
        raise ValueError('invalid scheduler request')
    if history is None:
        return Decision(base, 'no_training_history', 0)
    wins = {(c.arm, c.budget): c.wins for c in history.cells}
    if any(cell not in wins for cell in (*base, *failures)):
        return Decision(base, 'unsupported_baseline_or_failure', 0)
    mask = (1 << len(history.tasks)) - 1
    for cell in failures:
        mask &= ~wins[cell]
    n = mask.bit_count()
    if n < MIN_TASKS:
        return Decision(base, 'insufficient_conditional_support', n)
    baseline = _estimate(base, wins, mask, parallel, exhaustive)
    if sum(b for _, b in base) > remaining:
        # Do not silently relax the coverage constraint or retry an uncertain call.
        return Decision(base, 'baseline_unaffordable', n, baseline)
    arms = tuple(a for a, _ in base)
    tiers = {a: tuple(sorted(b for arm, b in wins if arm == a and b <= remaining)) for a in arms}
    best, best_est, evaluated = base, baseline, 0

    def score(est: Estimate) -> int:
        # Integer arithmetic avoids numerical instability and rounding-dependent ties.
        return 10 * remaining * est.solved - est.reserved_sum

    for budgets in product(*(tiers[a] for a in arms)):
        if sum(budgets) > remaining:
            continue
        for plan in permutations(tuple(zip(arms, budgets))):
            est = _estimate(plan, wins, mask, parallel, exhaustive)
            evaluated += 1
            if est.solved < baseline.solved:
                continue
            if score(est) > score(best_est):
                best, best_est = plan, est
    return Decision(best, 'paired_plan_improved' if best != base else 'baseline_retained',
                    n, baseline, best_est, evaluated)


def _check_outcome(records: list, checks: list, *, baseline: bool) -> bool:
    """Reject infrastructure failures and incomplete or contradictory receipts."""
    if not isinstance(records, list) or not 1 <= len(records) <= len(checks):
        raise ValueError('missing check evidence')
    for i, record in enumerate(records):
        witness = checks[i]['witness']
        expected = 1 if baseline and witness else 0
        rc = record['returncode']
        if (type(witness) is not bool or type(rc) is not int or rc not in (0, 1)
                or record['witness'] is not witness or record['expected'] != expected
                or record['intact'] is not True or record['timeout'] is not False or record['error'] != ''
                or record['passed'] is not (rc == expected)):
            raise ValueError('indeterminate or inconsistent check evidence')
        if rc != expected:
            if i != len(records) - 1:
                raise ValueError('unexpected checks after failure')
            return False
    if len(records) != len(checks):
        raise ValueError('incomplete successful checks')
    return True


def build_history(reports: Sequence[bytes], *, context: str, strategies: str) -> bytes:
    """Build a complete paired matrix from trusted fixed/exhaustive training reports.

    No missing cells are imputed, no failed trials are silently dropped. Reports
    are not signed; trust in evaluator, task identity and environment is external.
    """
    if not 1 <= len(reports) <= MAX_TASKS * MAX_ARMS * MAX_TIERS:
        raise ValueError('invalid report count')
    tasks: dict[str, tuple] = {}
    outcomes: dict[Allocation, dict[str, bool]] = {}
    sources = set()
    for raw in reports:
        if len(raw) > 32 * 1024 * 1024:
            raise ValueError('oversized portfolio report')
        digest = sha256(raw).hexdigest()
        if digest in sources:
            raise ValueError('duplicate portfolio report')
        sources.add(digest)
        try:
            report = json.loads(raw)
            scheduler = report['scheduler']
            task = scheduler['task_id']
            if (report['schema'] != 'gf-portfolio-v1' or report['status'] not in ('verified', 'no_verified_candidate')
                    or report['exhaustive'] is not True or scheduler['mode'] != 'fixed'
                    or scheduler['matrix_training'] is not True or scheduler['context'] != context
                    or scheduler['strategy_digest'] != strategies or scheduler['history_sha256'] is not None
                    or not isinstance(task, str) or not task.strip()):
                raise ValueError('not a comparable fixed exhaustive training report')
            checks = report['checks']
            if not isinstance(checks, list) or not any(c['witness'] is True for c in checks):
                raise ValueError('training requires a bug witness')
            if not _check_outcome(report['baseline'], checks, baseline=True):
                raise ValueError('training baseline rejected')
            signature = (report['base'], report['task'], report['allowed'], checks,
                         report['timeout_per_process'], report['parallel'])
            if task in tasks and tasks[task] != signature:
                raise ValueError('task identity reused with different source or checks')
            tasks[task] = signature
            if len(tasks) > MAX_TASKS:
                raise ValueError('too many training tasks')
            caps = report['allocations']
            rows = report['candidates']
            if (not isinstance(caps, list) or not 1 <= len(caps) <= MAX_ARMS
                    or not isinstance(rows, list) or len(rows) != len(caps)
                    or any(type(b) is not int or not 1 <= b <= MAX_UNITS for b in caps)
                    or report['allocated_started'] != sum(caps) or report['budget'] != sum(caps)):
                raise ValueError('incomplete training portfolio')
            seen_arms = set()
            any_win = False
            for row in rows:
                arm, budget, tokens = row['index'], row['allocation'], row['tokens']
                if (type(arm) is not int or not 0 <= arm < len(caps) or arm in seen_arms
                        or type(budget) is not int or budget != caps[arm]
                        or type(tokens) is not int or not 0 <= tokens <= budget
                        or row['status'] not in ('verified', 'verification_rejected')
                        or row['execution']['returncode'] != 0 or row['execution']['timeout'] is not False):
                    raise ValueError('indeterminate or incomplete candidate outcome')
                seen_arms.add(arm)
                win = _check_outcome(row['checks'], checks, baseline=False)
                if win != (row['status'] == 'verified'):
                    raise ValueError('candidate status disagrees with check evidence')
                any_win |= win
                cell = outcomes.setdefault((arm, budget), {})
                if task in cell:
                    raise ValueError('duplicate task/strategy/budget trial')
                cell[task] = win
            if any_win != (report['status'] == 'verified'):
                raise ValueError('portfolio status disagrees with independent outcomes')
        except (KeyError, TypeError, IndexError, AttributeError) as exc:
            raise ValueError('malformed training portfolio report') from exc
    ids = sorted(tasks)
    if not MIN_TASKS <= len(ids) <= MAX_TASKS or any(set(results) != set(ids) for results in outcomes.values()):
        raise ValueError('incomplete paired training matrix; every cell needs the same 8–512 tasks')
    data = dict(schema=SCHEMA, context=context, strategy_digest=strategies, tasks=ids,
                cells=[dict(strategy=a, budget=b, verified=[results[t] for t in ids])
                       for (a, b), results in sorted(outcomes.items())],
                source_sha256=sorted(sources))
    raw = (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode()
    History.parse(raw, context=context, strategies=strategies)
    return raw


def main(argv: Sequence[str] | None = None) -> int:
    import argparse
    import sys
    from gigaforge.portfolio import STRATEGIES, allocations
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='command', required=True)
    subs.add_parser('strategy-digest', help='print current strategy version fingerprint')
    build = subs.add_parser('build-history', help='build complete paired history from trusted reports')
    build.add_argument('--context', required=True)
    build.add_argument('--out', type=Path, required=True)
    build.add_argument('reports', nargs='+', type=Path)
    preview = subs.add_parser('preview', help='inspect proposed plan without calling a model')
    preview.add_argument('--history', required=True, type=Path)
    preview.add_argument('--context', required=True)
    preview.add_argument('--budget', required=True, type=int)
    preview.add_argument('--candidates', default=3, type=int, choices=range(1, MAX_ARMS + 1))
    preview.add_argument('--parallel', default=1, type=int, choices=range(1, MAX_ARMS + 1))
    preview.add_argument('--exhaustive', action='store_true')
    args = parser.parse_args(argv)
    digest = strategy_digest(STRATEGIES)
    try:
        if args.command == 'strategy-digest':
            print(digest)
        elif args.command == 'build-history':
            if len(args.reports) > MAX_TASKS * MAX_ARMS * MAX_TIERS:
                raise ValueError('too many training reports')
            # Bound total CLI input; this is a local trusted-data utility.
            if sum(p.stat().st_size for p in args.reports) > 128 * 1024 * 1024:
                raise ValueError('training reports exceed 128 MiB input limit')
            raw = build_history([p.read_bytes() for p in args.reports], context=args.context, strategies=digest)
            with args.out.open('xb') as f:
                f.write(raw)
            print(json.dumps({'history': str(args.out), 'sha256': sha256(raw).hexdigest()}))
        else:
            if args.parallel > args.candidates:
                raise ValueError('parallelism exceeds candidates')
            history = History.load(args.history, context=args.context, strategies=digest)
            base = tuple(enumerate(allocations(args.budget, args.candidates)))
            print(json.dumps(decide(base, remaining=args.budget, parallel=args.parallel,
                                    exhaustive=args.exhaustive, history=history).report(), indent=2))
    except (ValueError, OSError, TypeError) as exc:
        print(f'neuroscheduler: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
