import hashlib
import json
from copy import deepcopy

import pytest

from gigaforge.cognitive_body import outcome, build_frame
from gigaforge.homeostasis import homeostasis_mode, sensory_view, reflex_snapshot


def history(n=3):
    messages = [{'role': 'user', 'content': 'task'}]
    steps = []
    for i in range(n):
        body = 'source code line\n' * 50
        wire = 'Observation (text):\n' + body
        messages.append({'role': 'assistant', 'content': 'read again'})
        steps.append(dict(step_idx=i, action='read_file', action_input='a.py',
                          observation=body, ok=True, cached=i > 0,
                          observation_index=len(messages),
                          observation_wire_sha256=hashlib.sha256(wire.encode()).hexdigest()))
        messages.append({'role': 'user', 'content': wire})
    return messages, steps


def test_coalesce_preserves_canonical_history_and_last_value():
    m, s = history()
    canonical = deepcopy(m)
    v = sensory_view(m, s)
    assert v.coalesced == 2 and v.saved_chars > 1000
    assert v.saved_chars == sum(len(i['content']) for i in m) - sum(len(i['content']) for i in v.messages)
    assert v.messages[-1] == m[-1] and v.messages[0] == m[0] and m == canonical
    assert all(v.messages[i] == m[i] for i in (1, 3, 5))
    assert reflex_snapshot(s)['signal'] == 'seek_new_evidence'


@pytest.mark.parametrize('change', [
    {'cached': False}, {'ok': False}, {'blocked': True}, {'action': 'web_search'},
    {'action_input': 'different.py'}, {'step_idx': 9}, {'observation_index': 0},
    {'observation_index': 2}, {'observation_wire_sha256': 'wrong'},
    {'observation': 'changed'}, {'observation_index': True},
])
def test_no_coalescing_without_complete_host_evidence(change):
    m, s = history(2)
    s[1].update(change)
    assert sensory_view(m, s).messages == m


def test_altered_message_does_not_match_even_if_step_is_unchanged():
    m, s = history(2)
    m[2]['content'] += 'tampered'
    assert sensory_view(m, s).coalesced == 0


def test_short_observation_not_replaced_by_longer_marker():
    m, s = history(2)
    wire = 'Observation (text):\nx'
    for step in s:
        step['observation'] = 'x'
        step['observation_wire_sha256'] = hashlib.sha256(wire.encode()).hexdigest()
        m[step['observation_index']]['content'] = wire
    assert sensory_view(m, s).coalesced == 0


def test_reflex_failure_clears_after_progress_and_does_not_export_payload():
    steps = [{'ok': False, 'blocked': True, 'action_input': 'SECRET'}, {'ok': False, 'error': 'parse_failed'}]
    assert reflex_snapshot(steps) == dict(signal='reconsider_failed_action', consecutive_failures=2, consecutive_identical_cache_hits=0)
    steps.append({'ok': True, 'observation': 'SECRET'})
    assert reflex_snapshot(steps)['signal'] == 'nominal'
    assert 'SECRET' not in json.dumps(reflex_snapshot(steps))


def test_mode_validation():
    assert homeostasis_mode(None) == 'off'
    assert homeostasis_mode(' ACTIVE ') == 'active'
    with pytest.raises(ValueError):
        homeostasis_mode('auto')


def test_partial_batch_outcome_is_not_full_failure_or_success():
    assert outcome({'action': 'parallel', 'ok': False, 'parallel_outcomes': ['failed', 'observed']}) == 'partial'
    assert outcome({'action': 'parallel', 'ok': False, 'parallel_outcomes': ['failed']}) == 'failed'


def test_frame_only_accepts_bounded_reflex_fields():
    frame = build_frame(tools=['read_file'], allow_writes=False, step=1, max_steps=4,
        task_remaining=5000, phase_input=3000, phase_output=1000, output_ceiling=500, steps=[],
        reflex={'signal': 'SECRET', 'consecutive_failures': 999, 'consecutive_identical_cache_hits': True})
    assert 'SECRET' not in frame.text
    assert json.loads(frame.text.splitlines()[1])['reflex'] == {'signal': 'nominal', 'consecutive_failures': 4, 'consecutive_identical_cache_hits': 0}
