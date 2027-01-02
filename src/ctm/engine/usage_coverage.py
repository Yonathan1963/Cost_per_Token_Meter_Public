"""Check one independently scheduled window against immutable coverage history.

The caller supplies complete histories and a trusted verifier that reconciles
the exact policy, producer, window and revision against actual contributions,
including explicit zero. This check alone never authorizes billing.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from .usage_policy import Scope, SourcePolicy, _label, _positive, _utc, select_policy
from .usage_resolution import UsageHold


@dataclass(frozen=True, slots=True)
class Coverage:
    scope: Scope
    policy_id: int
    producer_id: str
    start: datetime
    end: datetime
    revision: int
    state: Literal["pending", "complete", "invalidated"]
    evidence_ref: str | None = None

    def __post_init__(self) -> None:
        _utc(self.start)
        _utc(self.end)
        if self.end <= self.start or not _positive(self.revision):
            raise ValueError("Invalid coverage window or revision")
        if not isinstance(self.scope, Scope) or not _positive(self.policy_id) or not _label(self.producer_id):
            raise ValueError("Invalid coverage identity")
        if self.state not in ("pending", "complete", "invalidated"):
            raise ValueError("Invalid coverage state")
        if self.state == "complete" and not _label(self.evidence_ref):
            raise ValueError("Missing completion evidence")


def require_coverage(
    policies: Iterable[SourcePolicy],
    scope: Scope,
    start: datetime,
    end: datetime,
    history: Iterable[Coverage],
    *,
    verify: Callable[[SourcePolicy, Coverage], bool],
) -> tuple[Coverage, ...]:
    """Return the latest verified revision per required producer in stable order.

    Never stitch partial windows or borrow proof from a wider window.
    Revision numbers are independent for each producer and exact window.
    """
    _utc(end)
    policy = select_policy(policies, scope, start, end)
    required = policy.required_producers
    latest: dict[str, Coverage] = {}
    seen: dict[tuple[str, int], Coverage] = {}
    for row in history:
        if row.scope != scope or row.policy_id != policy.policy_id or row.producer_id not in required:
            continue
        if row.start != start or row.end != end:
            continue
        key = (row.producer_id, row.revision)
        if seen.setdefault(key, row) != row:
            raise UsageHold("COVERAGE_CONFLICT")
        if row.producer_id not in latest or row.revision > latest[row.producer_id].revision:
            latest[row.producer_id] = row
    if latest.keys() != required or any(row.state != "complete" for row in latest.values()):
        raise UsageHold("OWNER_INCOMPLETE" if policy.mode == "single_source" else "FEED_INCOMPLETE")
    result = tuple(latest[name] for name in sorted(required))
    if any(verify(policy, row) is not True for row in result):
        raise UsageHold("UNVERIFIED_COVERAGE")
    return result
