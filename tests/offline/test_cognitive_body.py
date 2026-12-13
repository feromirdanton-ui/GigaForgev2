"""Pure host telemetry; no LLM, external packages or tool execution."""
import hashlib
import json

import pytest

from gigaforge.cognitive_body import (
    CACHEABLE_TOOLS, READ_ONLY_TOOLS, Effect, attach_frame, body_mode,
    build_frame, effect_for, outcome, workflow_frame,
)


def make(**changes):
    args = dict(tools=["read_file", "write_file", "web_search", "repl", "finish", "think", "custom"],
                allow_writes=False, step=1, max_steps=4, task_remaining=5000,
                phase_input=3000, phase_output=1000, output_ceiling=500, steps=[])
    args.update(changes)
    return build_frame(**args)


def data(frame):
    return json.loads(frame.text.splitlines()[1])


def test_read_only_matches_admission():
    f = data(make())
    allowed = {n for names in f["allowed_by_episode"].values() for n in names}
    assert allowed == {"read_file", "web_search", "finish"}
    assert set(f["parallel_members"]) == {"read_file", "web_search"}
    assert f["steps_left_including_this"] == 3


def test_typed_effects_do_not_cache_external_operations():
    assert CACHEABLE_TOOLS <= READ_ONLY_TOOLS
    assert effect_for("run_tests") == Effect.EXECUTE
    assert effect_for("web_search") == Effect.NETWORK
    assert "web_search" not in CACHEABLE_TOOLS
    assert effect_for("unregistered") == Effect.UNKNOWN


def test_active_manifest_reports_unknown_effect_without_parallel_permission():
    f = data(make(allow_writes=True))
    assert f["allowed_by_episode"]["unknown"] == ["custom"]
    assert f["allowed_by_episode"]["workspace_write"] == ["write_file"]
    assert "custom" not in f["parallel_members"]


def test_frame_is_deterministic_and_ephemeral():
    f = make()
    assert f.digest == hashlib.sha256(f.text.encode()).hexdigest()
    assert make(tools=list(reversed(["read_file", "write_file", "web_search", "repl", "finish", "think", "custom"]))) == f
    h = [{"role": "user", "content": "task"}]
    wire = attach_frame(h, f)
    assert len(h) == 1 and len(wire) == 2
    assert wire[-1]["content"] == f.text
    assert attach_frame(h, None) == h
    assert make(step=2).digest != f.digest


@pytest.mark.parametrize("step,status", [
    ({"blocked": True, "ok": True}, "blocked"),
    ({"error": "parse_failed"}, "parse_error"),
    ({"error": "unknown_tool"}, "unknown_tool"),
    ({"ok": False}, "failed"),
    ({"ok": True, "observation": "success"}, "observed"),
    ({"ok": True}, "unconfirmed"),
])
def test_outcome_never_confuses_observed_with_verified(step, status):
    assert outcome(step) == status


def test_no_raw_payload_paths_or_model_thought_in_telemetry():
    raw = "SECRET_PROMPT_INJECTION /absolute/host/path"
    f = make(steps=[{"action": "read_file", "ok": True, "observation": raw,
                     "thought": raw, "action_input": raw, "cached": True}],
             tools=[raw, "read_file"], model=raw, actor_role="subagent")
    assert raw not in f.text
    assert data(f)["actor"] == "subagent"
    assert data(f)["recent"] == [{"tool": "read_file", "status": "observed", "cached": True}]
    assert data(f)["requested_model"] == "unknown"


def test_workflow_never_advertises_react_tools():
    f = data(workflow_frame(phase="code", node="act", actor_role="subagent",
            task_remaining=900, phase_remaining={"tokens": None, "calls": 2}, attempt=0, contract_unmet=1))
    assert f["interface"] == "phase_response" and f["actor"] == "subagent"
    assert f["phase_calls_remaining"] == 2 and f["contract_unmet_count"] == 1
    assert f["tokens_remaining_before_request"]["phase"] is None
    assert "allowed_by_episode" not in f


def test_configuration_and_bounded_manifest():
    assert body_mode(None) == "off"
    assert body_mode(" shadow ") == "shadow"
    with pytest.raises(ValueError):
        body_mode("yes")
    with pytest.raises(ValueError, match="manifest exceeds"):
        make(tools=["custom_"+str(i)+"x"*45 for i in range(100)], allow_writes=True)
