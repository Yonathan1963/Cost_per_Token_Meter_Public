"""F-01 source routing. Selection never proves completeness or permits invoicing.

Supply the full policy history for the requested window. Resolve scope IDs
through usage_scope with exact app, deployment, key and tier matching first.
Use authenticated producer IDs, never a caller-provided source label.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from .usage_resolution import UsageHold


def _positive(value: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _label(value: str) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _utc(value: datetime) -> None:
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ValueError("UTC required")


@dataclass(frozen=True, slots=True)
class Scope:
    tenant_id: str
    scope_id: int

    def __post_init__(self) -> None:
        if not _label(self.tenant_id) or not _positive(self.scope_id):
            raise ValueError("Invalid scope")


@dataclass(frozen=True, slots=True)
class SourcePolicy:
    scope: Scope
    policy_id: int
    revision: int
    valid_from: datetime
    valid_to: datetime | None
    mode: Literal["single_source", "event_identity"]
    primary_producer: str
    feeds: tuple[tuple[str, str], ...] = ()
    event_namespace: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.scope, Scope) or not _positive(self.policy_id) or not _positive(self.revision):
            raise ValueError("Invalid policy identity")
        _utc(self.valid_from)
        if self.valid_to is not None:
            _utc(self.valid_to)
            if self.valid_to <= self.valid_from:
                raise ValueError("Empty policy interval")
        if self.mode == "single_source" and self.event_namespace is None:
            kind = "mirror"
        elif self.mode == "event_identity" and _label(self.event_namespace):
            kind = "required"
        else:
            raise ValueError("Invalid mode or namespace")
        if not _label(self.primary_producer) or not isinstance(self.feeds, tuple):
            raise ValueError("Invalid source configuration")
        seen = {self.primary_producer}
        for feed in self.feeds:
            if not isinstance(feed, tuple) or len(feed) != 2:
                raise ValueError("Invalid feed")
            producer, role = feed
            if not _label(producer) or producer in seen or role != kind:
                raise ValueError("Duplicate or incompatible feed")
            seen.add(producer)

    @property
    def required_producers(self) -> frozenset[str]:
        return frozenset([self.primary_producer] + [p for p, role in self.feeds if role == "required"])

    def route(self, producer: str, *, namespace: str | None = None) -> Literal["owner", "mirror", "event"]:
        if producer != self.primary_producer and not any(p == producer for p, _ in self.feeds):
            raise UsageHold("UNAUTHORIZED_PRODUCER")
        if self.mode == "event_identity":
            if namespace != self.event_namespace:
                raise UsageHold("NAMESPACE_MISMATCH")
            return "event"
        if namespace is not None:
            raise UsageHold("NAMESPACE_MISMATCH")
        return "owner" if producer == self.primary_producer else "mirror"


def select_policy(
    policies: Iterable[SourcePolicy], scope: Scope, start: datetime, end: datetime | None = None
) -> SourcePolicy:
    """Resolve an event instant or a complete half-open aggregate interval.

    Refuse to infer membership across a policy boundary. The caller must
    obtain exact slices and evaluate each one independently.
    """
    _utc(start)
    if end is not None:
        _utc(end)
        if end <= start:
            raise ValueError("Empty usage interval")
    active = []
    boundary = False
    for policy in policies:
        if policy.scope != scope or (policy.valid_to is not None and policy.valid_to <= start):
            continue
        if policy.valid_from <= start:
            active.append(policy)
        elif end is not None and policy.valid_from < end:
            boundary = True
    if not active:
        raise UsageHold("POLICY_GAP")
    if len(active) != 1:
        raise UsageHold("POLICY_CONFLICT")
    current = active[0]
    if boundary or (end is not None and current.valid_to is not None and end > current.valid_to):
        raise UsageHold("AMBIGUOUS_INTERVAL")
    return current
