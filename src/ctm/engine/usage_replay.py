"""Classify normalized deliveries before resolving active revisions.

Use authenticated producer IDs and the entire relevant delivery history.
The writer must persist conflicting evidence separately. A distinct revision
still requires correction-chain validation before it can replace any record.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from .usage_policy import Scope, _label, _positive, _utc
from .usage_resolution import TokenCounts, UsageEvent, UsageHold

DeliveryKey = tuple[str, str, str, int]


@dataclass(frozen=True, slots=True)
class Delivery:
    scope: Scope
    producer_id: str
    record_id: str
    revision: int
    start: datetime
    end: datetime
    tokens: TokenCounts
    requests: int
    failed_requests: int
    supersedes: int | None = None
    members: tuple[UsageEvent, ...] | None = None

    @property
    def key(self) -> DeliveryKey:
        return self.scope.tenant_id, self.producer_id, self.record_id, self.revision

    def __post_init__(self) -> None:
        if not isinstance(self.scope, Scope) or not _label(self.producer_id) or not _label(self.record_id):
            raise ValueError("Invalid delivery identity")
        if not _positive(self.revision) or (self.supersedes is not None and not _positive(self.supersedes)):
            raise ValueError("Invalid revision or predecessor")
        _utc(self.start)
        _utc(self.end)
        if self.end <= self.start or not isinstance(self.tokens, TokenCounts):
            raise ValueError("Invalid interval or token vector")
        for count in (self.requests, self.failed_requests):
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise ValueError("Invalid request count")
        if self.failed_requests > self.requests:
            raise ValueError("Failures exceed requests")
        if self.members is not None:
            if not isinstance(self.members, tuple) or not all(isinstance(e, UsageEvent) for e in self.members):
                raise ValueError("Expected immutable event rows")
            if len({event.key for event in self.members}) != len(self.members):
                raise UsageHold("DUPLICATE_MEMBER")
            object.__setattr__(self, "members", tuple(sorted(self.members, key=lambda event: event.key)))


def unique_deliveries(rows: Iterable[Delivery]) -> tuple[Delivery, ...]:
    """Collapse exact retries only. Output is evidence, never a billable sum."""
    seen: dict[DeliveryKey, Delivery] = {}
    for row in rows:
        if seen.setdefault(row.key, row) != row:
            raise UsageHold("DELIVERY_CONFLICT")
    return tuple(seen[key] for key in sorted(seen))
