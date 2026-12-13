"""Exercise the actual dependency-free decision policy, not a replacement."""
import importlib.util
import sys
from pathlib import Path

import pytest

path = Path(__file__).resolve().parents[2] / 'gigaforge/agents/adaptive_policy.py'
spec = importlib.util.spec_from_file_location('gf_offline_adaptive', path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)


def decide(steps=(), **kwargs):
    defaults = dict(mode='active', contract_retries=0, step_idx=len(steps),
                    remaining=100_000, estimated_input=2000, output_ceiling=8000,
                    phase_input_remaining=40_000, phase_output_remaining=6000)
    defaults.update(kwargs)
    return module.decide_probe(steps, **defaults)


def read(i, obs='same', action='read_file', arg='a.py', **kwargs):
    return dict(step_idx=i, action=action, action_input=arg, observation=obs, ok=True, **kwargs)


def failed(i):
    return dict(step_idx=i, ok=False, error='parse_failed')


def test_progress_does_not_escalate_by_length():
    assert not decide([read(i, str(i)) for i in range(100)]).recommend


def test_two_parse_failures_trigger_probe():
    d = decide([failed(0), failed(1)])
    assert d.recommend and d.reason == 'consecutive_failures'


def test_only_trailing_failures_count():
    assert not decide([failed(0), failed(1), read(2)]).recommend


def test_same_read_and_observation():
    assert decide([read(0), read(1)]).reason == 'repeated_read_observation'
    assert not decide([read(0), read(1, arg='b.py')]).recommend
    assert not decide([read(0), read(1, obs='new')]).recommend


def test_repeated_writes_not_progress_proxy():
    assert not decide([read(0, action='write_file'), read(1, action='write_file')]).recommend


def test_blocked_and_error_observations():
    assert decide([dict(step_idx=0, blocked=True), read(1, obs='ERROR: failed')]).recommend


def test_contract_is_a_new_event_not_permanent_flag():
    initial = decide(contract_retries=1)
    assert initial.recommend
    assert not decide([read(0, adaptive=initial.to_dict())], contract_retries=1, step_idx=2).recommend


@pytest.mark.parametrize('budget', [dict(remaining=3023), dict(phase_input_remaining=1999),
                                    dict(phase_output_remaining=1023), dict(output_ceiling=0)])
def test_budget_pressure(budget):
    assert decide([failed(0), failed(1)], **budget).reason == 'budget_pressure'


def test_phase_output_need_not_equal_full_step_cap():
    assert decide([failed(0), failed(1)], phase_output_remaining=1024).recommend


def test_cooldown_and_max_probes():
    steps = [failed(0), failed(1)]
    probe = decide(steps).to_dict()
    steps.append(dict(failed(2), adaptive=probe))
    assert decide(steps).reason == 'cooldown'
    steps.append(failed(3))
    probe2 = decide(steps)
    assert probe2.recommend
    steps.append(dict(failed(4), adaptive=probe2.to_dict()))
    steps.append(failed(5))
    assert decide(steps).reason == 'probe_limit'


def test_shadow_is_counterfactual_off_is_disabled():
    steps = [failed(0), failed(1)]
    assert decide(steps, mode='shadow').recommend
    assert decide(steps, mode='off').reason == 'disabled'
    assert module.parse_mode(None) == 'shadow'
    with pytest.raises(ValueError):
        module.parse_mode('typo')
