"""Plan required windows independently of observations and receipts.

The caller supplies the complete active scope inventory for the requested
period, full policies and all additional contractual boundaries per scope.
Planning never splits an observation or proves coverage.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from .usage_event_batch import ExpectedWindow
from .usage_policy import Scope, SourcePolicy, _utc, select_policy
from .usage_resolution import UsageHold


@dataclass(frozen=True, slots=True)
class ScopePeriod:
    scope: Scope
    start: datetime
    end: datetime
    boundaries: tuple[datetime, ...] = ()

    def __post_init__(self) -> None:
        _utc(self.start)
        _utc(self.end)
        if not isinstance(self.scope, Scope) or self.start >= self.end:
            raise ValueError("Invalid scope period")
        if not isinstance(self.boundaries, tuple):
            raise ValueError("Expected immutable boundaries")
        for point in self.boundaries:
            _utc(point)
            if not self.start <= point <= self.end:
                raise ValueError("Boundary outside period")


@dataclass(frozen=True, slots=True)
class PlannedWindow:
    policy: SourcePolicy
    start: datetime
    end: datetime

    def as_event_window(self) -> ExpectedWindow:
        return ExpectedWindow(self.policy, self.start, self.end)


def plan_usage_windows(
    periods: Iterable[ScopePeriod], policies: Iterable[SourcePolicy]
) -> tuple[PlannedWindow, ...]:
    """Partition each required period at UTC hours, policy changes and supplied cuts."""
    inventory = sorted(periods, key=lambda p: (p.scope.tenant_id, p.scope.scope_id, p.start))
    if not inventory:
        raise UsageHold("MISSING_SCHEDULE")
    histories: dict[Scope, list[SourcePolicy]] = {}
    for policy in policies:
        histories.setdefault(policy.scope, []).append(policy)
    result: list[PlannedWindow] = []
    for period in inventory:
        scope, start, end = period.scope, period.start, period.end
        if result and result[-1].policy.scope == scope and result[-1].end > start:
            raise UsageHold("OVERLAPPING_WINDOWS")
        history = histories.get(scope, [])
        cuts = {start, end, *period.boundaries}
        for policy in history:
            for point in (policy.valid_from, policy.valid_to):
                if point is not None and start < point < end:
                    cuts.add(point)
        hour = start.replace(minute=0, second=0, microsecond=0)
        while end - hour > timedelta(hours=1):
            hour += timedelta(hours=1)
            cuts.add(hour)
        points = sorted(cuts)
        for left, right in zip(points[:-1], points[1:], strict=True):
            selected = select_policy(history, scope, left, right)
            result.append(PlannedWindow(selected, left, right))
    return tuple(result)
