"""Pure host policy; no fake dependency modules or model calls."""
from gigaforge.intelligence import advise, intelligence_mode
import pytest


def read(i, **kwargs):
    return {**dict(step_idx=i, action='read_file', action_input='x.py', observation='same', ok=True, cached=i>0), **kwargs}


def decide(steps, **kwargs):
    options = dict(mode='active', tools=['read_file','grep','search_context','write_file','web_search'],
                   step_idx=len(steps), contract_pending=False, estimated_input=1000,
                   task_remaining=10000, phase_input_remaining=5000, phase_output_remaining=2000,
                   output_ceiling=1800)
    options.update(kwargs)
    return advise(steps, **options)


@pytest.mark.parametrize('mode', ['active','shadow'])
def test_confirmed_repeat_prefers_distinct_local_tools(mode):
    a = decide([read(0),read(1)],mode=mode)
    assert a.reason == 'change_observation' and a.emitted and a.defer_probe
    assert a.tools == ('search_context','grep')
    assert a.source_step == 1 and 'write_file' not in a.message()['content']
    assert 'x.py' not in a.message()['content'] and 'web_search' not in a.message()['content']


@pytest.mark.parametrize('change', [dict(cached=False),dict(ok=False),dict(blocked=True),dict(action_input='y.py'),dict(observation='different'),dict(step_idx=3),dict(observation='')])
def test_repeated_text_without_exact_host_evidence_not_a_trigger(change):
    assert not decide([read(0),read(1,**change)]).emitted


def test_no_alternative_does_not_defer():
    a=decide([read(0),read(1)],tools=['read_file','web_search','write_file'])
    assert a.emitted and not a.defer_probe and not a.tools


@pytest.mark.parametrize('status,reason', [('blocked','refresh_precondition'),('mismatch','reobserve_mutation'),('unavailable','reobserve_mutation'),('write_outcome_unknown','reobserve_mutation')])
def test_prediction_uses_host_receipt(status,reason):
    a=decide([dict(step_idx=0, action='edit_file', ok=False, blocked=status=='blocked', prediction={'status':status,'secret':'do not leak'})])
    assert a.reason==reason and a.emitted and not a.defer_probe and a.tools==('read_file',)
    assert 'secret' not in a.message()['content'] and 'do not leak' not in a.message()['content']


def test_plain_tool_output_does_not_forge_prediction():
    a=decide([dict(step_idx=0,action='edit_file',ok=False,observation='[GF_PREDICT] write_outcome_unknown')])
    assert not a.emitted


def test_partial_batch_keeps_evidence():
    a=decide([dict(step_idx=0,action='parallel',ok=False,parallel_outcomes=['observed','failed'])])
    assert a.reason=='reuse_partial' and not a.defer_probe
    assert not decide([dict(step_idx=0,action='parallel',ok=False,parallel_outcomes=['failed','failed'])]).emitted


@pytest.mark.parametrize('kwargs', [dict(task_remaining=2024),dict(phase_input_remaining=1000),dict(phase_output_remaining=100),dict(output_ceiling=0)])
def test_budget_pressure(kwargs):
    assert decide([read(0),read(1)],**kwargs).reason=='budget_pressure'


def test_contract_priority_and_mode():
    assert decide([read(0),read(1)],contract_pending=True).reason=='contract_priority'
    assert decide([read(0),read(1)],mode='off').reason=='disabled'
    assert intelligence_mode(None)=='off'
    with pytest.raises(ValueError): intelligence_mode('typo')


def test_quota_and_one_advice_per_reason():
    a=decide([read(0),read(1)])
    rows=[read(0),read(1),read(2,metacognitive=a.to_dict())]
    assert decide(rows).reason=='hint_already_given'
    rows += [dict(step_idx=3,action='parallel',ok=False,parallel_outcomes=['observed','failed'])]
    b=decide(rows)
    assert b.emitted
    rows += [dict(step_idx=4,action='edit_file',ok=False,prediction={'status':'mismatch'},metacognitive=b.to_dict())]
    assert decide(rows).reason=='hint_limit'


def test_parse_error_already_has_existing_correction():
    assert not decide([dict(step_idx=0,ok=False,error='parse_failed')]).emitted


def test_navigation_requires_exact_repeated_search_and_host_signal():
    rows=[read(i,action='search_context',cached=False) for i in range(2)]
    assert not decide(rows).emitted
    a=decide(rows,navigation_available=True)
    assert a.reason=='continue_navigation' and a.defer_probe and a.tools==('search_context',)
    assert not decide([rows[0],{**rows[1],'observation':'changed'}],navigation_available=True).emitted
    assert not decide(rows,navigation_available=True,tools=['read_file']).emitted
    assert not decide(rows,navigation_available=True,contract_pending=True).emitted
    assert decide(rows,navigation_available=True,task_remaining=1).reason=='budget_pressure'


def test_navigation_and_cache_hints_share_one_deferral():
    prefix=[read(0),read(1)]
    a=decide(prefix)
    rows=prefix+[read(2,action='search_context',cached=False,metacognitive=a.to_dict()),read(3,action='search_context',cached=False)]
    b=decide(rows,navigation_available=True)
    assert b.emitted and b.reason=='continue_navigation' and not b.defer_probe
