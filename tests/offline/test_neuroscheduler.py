import json
from dataclasses import replace

import pytest

from gigaforge.neuroscheduler import History, decide, strategy_digest, SCHEMA
from gigaforge.portfolio import STRATEGIES

DIGEST = strategy_digest(STRATEGIES)


def matrix(cells, n=16, **overrides):
    data = dict(schema=SCHEMA, context='test-v1', strategy_digest=DIGEST,
                tasks=[f'train-{i}' for i in range(n)],
                cells=[dict(strategy=a, budget=b, verified=[i in success for i in range(n)])
                       for (a, b), success in cells.items()])
    data.update(overrides)
    return json.dumps(data).encode()


def hist(cells, n=16):
    return History.parse(matrix(cells, n), context='test-v1', strategies=DIGEST)


def test_cold_start_and_unsupported_baseline():
    base = [(0, 100), (1, 100)]
    assert decide(base, remaining=200, parallel=1, exhaustive=False, history=None).plan == tuple(base)
    h = hist({(0, 100): set(range(8)), (1, 50): {1}})
    d = decide(base, remaining=200, parallel=1, exhaustive=False, history=h)
    assert d.reason == 'unsupported_baseline_or_failure' and d.plan == tuple(base)


def test_reordering_uses_joint_outcomes_not_marginal_independence():
    h = hist({(0, 100): set(range(4)), (1, 100): set(range(12)), (2, 100): set(range(8, 16))})
    d = decide([(0, 100), (1, 100), (2, 100)], remaining=300, parallel=1,
               exhaustive=False, history=h)
    assert d.plan == ((1, 100), (2, 100), (0, 100))
    assert d.estimate.solved == d.baseline.solved == 16
    assert d.estimate.reserved_sum < d.baseline.reserved_sum


def test_budget_reallocation_with_coverage_guard():
    h = hist({(0, 100): {0}, (0, 50): {0}, (1, 100): set(range(8)),
              (1, 150): set(range(16)), (1, 50): set()})
    d = decide([(0, 100), (1, 100)], remaining=200, parallel=1, exhaustive=False, history=h)
    assert d.plan == ((1, 150), (0, 50))
    assert d.estimate.solved == 16 and d.baseline.solved == 8
    assert sum(b for _, b in d.plan) <= 200


def test_conditional_replay_changes_plan_on_definite_failure():
    h = hist({(0, 100): set(range(8)), (1, 100): set(range(8)), (2, 100): set(range(8, 14)),
              (1, 50): set(range(8)), (2, 150): set(range(8, 16))})
    d = decide([(1, 100), (2, 100)], remaining=200, parallel=1, exhaustive=False,
               history=h, failures=[(0, 100)])
    assert d.comparable_tasks == 8
    assert d.plan == ((2, 150), (1, 50))
    assert d.estimate.solved == 8


def test_insufficient_conditional_support():
    h = hist({(0, 100): set(range(12)), (1, 100): set(range(16)), (1, 50): set(range(16))})
    d = decide([(1, 100)], remaining=100, parallel=1, exhaustive=False, history=h, failures=[(0, 100)])
    assert d.reason == 'insufficient_conditional_support' and d.plan == ((1, 100),)


def test_parallel_reservations_and_exhaustive():
    h = hist({(0, 100): set(range(16)), (1, 100): set(range(16)), (2, 100): set(range(16))})
    base = [(0, 100), (1, 100), (2, 100)]
    for parallel, exhaustive, mean in [(1, False, 100), (2, False, 200), (2, True, 300)]:
        d = decide(base, remaining=300, parallel=parallel, exhaustive=exhaustive, history=h)
        assert d.estimate.report()['mean_reserved_tokens'] == mean
        assert d.plan == tuple(base)


def test_unaffordable_baseline_not_recycled():
    h = hist({(0, 100): set(range(16)), (0, 50): set(range(16))})
    d = decide([(0, 100)], remaining=99, parallel=1, exhaustive=False, history=h)
    assert d.reason == 'baseline_unaffordable' and d.plan == ((0, 100),)


@pytest.mark.parametrize('alter', [
    lambda d: d.update(context='wrong'),
    lambda d: d.update(strategy_digest='0'*64),
    lambda d: d.update(tasks=['same']*16),
    lambda d: d['cells'][0].update(verified=[True]*15),
    lambda d: d['cells'][0].update(verified=[1]*16),
    lambda d: d['cells'][0].update(budget=True),
    lambda d: d['cells'][0].update(strategy=4),
    lambda d: d['cells'].append(d['cells'][0]),
    lambda d: d['cells'].extend([dict(strategy=0,budget=i,verified=[True]*16) for i in range(1,5)]),
])
def test_invalid_history_fails_closed(alter):
    data = json.loads(matrix({(0, 100): set(range(8))}))
    alter(data)
    with pytest.raises(ValueError):
        History.parse(json.dumps(data).encode(), context='test-v1', strategies=DIGEST)


def test_determinism_and_no_unobserved_tiers():
    h = hist({(a, b): set(range((a+b)%17)) for a in range(4) for b in (50, 100, 150, 200)})
    base = [(a, 100) for a in range(4)]
    d = decide(base, remaining=400, parallel=2, exhaustive=False, history=h)
    assert d == decide(base, remaining=400, parallel=2, exhaustive=False, history=h)
    assert len({a for a, _ in d.plan}) == 4
    assert sum(b for _, b in d.plan) <= 400
    assert d.evaluated_plans <= 4**4 * 24
    assert d.estimate.solved >= d.baseline.solved
    assert all((a,b) in {(c.arm,c.budget) for c in h.cells} for a,b in d.plan)


def training_report(i, budget=100):
    checks = [{'argv':['test'], 'witness':False},{'argv':['witness'], 'witness':True}]
    def receipt(witness, rc, expected):
        return dict(witness=witness, returncode=rc, expected=expected, intact=True,
                    timeout=False, error='', passed=rc==expected)
    rows=[]
    for arm in (0,1):
        win=(i+arm)%3 != 0
        rows.append(dict(index=arm, allocation=budget, tokens=10,
                         status='verified' if win else 'verification_rejected',
                         execution={'returncode':0,'timeout':False},
                         checks=[receipt(False,0,0),receipt(True,0 if win else 1,0)]))
    return dict(schema='gf-portfolio-v1',status='verified',exhaustive=True,
                scheduler=dict(task_id=f'train-{i}',mode='fixed',matrix_training=True,
                               context='test-v1',strategy_digest=DIGEST,history_sha256=None),
                checks=checks,baseline=[receipt(False,0,0),receipt(True,1,1)],
                base='base',task=f'problem {i}',allowed=['src'],timeout_per_process=30,parallel=1,
                budget=2*budget,allocations=[budget,budget],allocated_started=2*budget,candidates=rows)


def build(reports):
    from gigaforge.neuroscheduler import build_history
    return build_history([json.dumps(r).encode() for r in reports],context='test-v1',strategies=DIGEST)


def test_build_paired_matrix_with_source_provenance():
    reports=[training_report(i,b) for i in range(8) for b in (50,100)]
    raw=build(reports)
    data=json.loads(raw)
    assert len(data['source_sha256'])==16
    assert len(data['cells'])==4 and len(data['tasks'])==8
    h=History.parse(raw,context='test-v1',strategies=DIGEST)
    assert h.cells[0].wins.bit_count()==5
    assert raw==build(list(reversed(reports)))


@pytest.mark.parametrize('alter',[
    lambda r: r['scheduler'].update(mode='adaptive'),
    lambda r: r['scheduler'].update(matrix_training=False),
    lambda r: r['scheduler'].update(context='wrong'),
    lambda r: r['candidates'][0].update(status='duplicate'),
    lambda r: r['candidates'][0]['checks'][-1].update(timeout=True),
    lambda r: r['candidates'][0]['checks'][-1].update(intact=False),
    lambda r: r['candidates'][0]['checks'][-1].update(returncode=2),
    lambda r: r['candidates'][0].update(tokens=999),
    lambda r: r['candidates'].pop(),
    lambda r: r['baseline'][-1].update(passed=False),
])
def test_matrix_builder_rejects_bad_evidence(alter):
    reports=[training_report(i) for i in range(8)]
    alter(reports[0])
    with pytest.raises(ValueError):
        build(reports)


def test_matrix_builder_rejects_missing_cell_and_duplicate_trials():
    reports=[training_report(i) for i in range(8)]
    with pytest.raises(ValueError,match='incomplete paired'):
        build(reports+[training_report(0,50)])
    with pytest.raises(ValueError,match='duplicate'):
        build(reports+[reports[0]])
    another=training_report(0,50)
    another['base']='different'
    with pytest.raises(ValueError,match='task identity reused'):
        build(reports+[another])
