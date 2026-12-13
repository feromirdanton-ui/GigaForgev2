from gigaforge.desktop.tempo_activity import TempoActivity


def report(mode="goal", **fields):
    return {"kind": "say", "data": {"completion_report": True, "task_mode": mode, **fields}}


def test_only_live_completion_event_is_acknowledged():
    a = TempoActivity()
    assert not a.accept(report(), running=True)
    a.begin()
    assert not a.accept(report(), running=False)
    assert not a.accept(report("chat"), running=True)
    assert not a.accept({"kind": "step", "data": {"completion_report": True}}, running=True)
    assert not a.accept({"kind": "say", "data": []}, running=True)
    assert a.accept(report(verification_status="failed"), running=True)
    assert (a.task_revision, a.report_revision) == (1, 1)
    assert not a.accept(report(verification_status="failed"), running=True)
    assert a.report_revision == 1


def test_long_task_rolling_buffer_does_not_lose_arrival():
    a = TempoActivity()
    a.begin()
    for i in range(1200):
        assert not a.accept({"kind": "step", "data": {"event": "agent.action", "i": i}}, running=True)
    assert a.accept(report("agent"), running=True)
    a.begin()
    assert not a.accept(report("agent"), running=False)
    assert a.accept(report("agent"), running=True)
    assert (a.task_revision, a.report_revision) == (2, 2)
