"""Live-only UI acknowledgement. Never derives task success or permissions.

The transcript is a rolling 250-row view; replaying it is not a new event.
A separate monotonic generation prevents a report animation from replaying
on model/delegate rebuilds and does not lose it when a long task trims rows.
"""
from collections.abc import Mapping


class TempoActivity:
    def __init__(self) -> None:
        self.task_revision = 0
        self.report_revision = 0
        self._acknowledged = False

    def begin(self) -> None:
        self.task_revision += 1
        self._acknowledged = False

    def accept(self, row: Mapping, *, running: bool) -> bool:
        data = row.get("data")
        if (
            not running
            or not self.task_revision
            or self._acknowledged
            or row.get("kind") != "say"
            or not isinstance(data, Mapping)
            or data.get("completion_report") is not True
            or str(data.get("task_mode") or "").lower() not in {"agent", "goal"}
        ):
            return False
        self._acknowledged = True
        self.report_revision += 1
        return True
