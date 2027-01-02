"""Reconcile trusted event claims before scope grouping or hourly aggregation.

Call with the complete active claim set, including competing scopes. The caller
must verify producer authority, manifests, policy windows and coverage separately.
A successful union alone never authorizes billing.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

EventKey = tuple[str, str, str]


@dataclass(frozen=True, slots=True)
class TokenCounts:
    input_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0

    def __post_init__(self) -> None:
        for count in (self.input_tokens, self.cache_write_tokens, self.cache_read_tokens,
                      self.output_tokens, self.reasoning_tokens):
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise ValueError("Invalid token count")


@dataclass(frozen=True, slots=True)
class UsageEvent:
    tenant_id: str
    event_namespace: str
    event_id: str
    scope_id: int
    occurred_at: datetime
    outcome: str
    tokens: TokenCounts

    @property
    def key(self) -> EventKey:
        return self.tenant_id, self.event_namespace, self.event_id

    def __post_init__(self) -> None:
        if any(not isinstance(s, str) or not s.strip() for s in (*self.key, self.outcome)):
            raise ValueError("Missing identity or outcome")
        if isinstance(self.scope_id, bool) or not isinstance(self.scope_id, int) or self.scope_id <= 0:
            raise ValueError("Invalid scope")
        if not isinstance(self.occurred_at, datetime) or self.occurred_at.utcoffset() != timedelta(0):
            raise ValueError("Expected UTC occurrence time")
        if not isinstance(self.tokens, TokenCounts):
            raise ValueError("Missing token vector")


@dataclass(frozen=True, slots=True)
class EventClaim:
    observation_id: int
    event: UsageEvent

    def __post_init__(self) -> None:
        oid = self.observation_id
        if isinstance(oid, bool) or not isinstance(oid, int) or oid <= 0:
            raise ValueError("Invalid observation")
        if not isinstance(self.event, UsageEvent):
            raise ValueError("Missing event")


@dataclass(frozen=True, slots=True)
class MergedEvent:
    event: UsageEvent
    observation_ids: tuple[int, ...]


class UsageHold(Exception):
    """Abort the whole input batch. Never expose a partial union."""

    def __init__(self, reason: str, conflicts: tuple[EventKey, ...] = ()) -> None:
        super().__init__(reason)
        self.reason = reason
        self.conflicts = conflicts


def merge_event_claims(claims: Iterable[EventClaim]) -> tuple[MergedEvent, ...]:
    """Merge validated claims, preserving every contributing observation ID.

    An exact repeat of a persisted claim is harmless. Reject duplicate manifest
    entries at ingestion, before creating these claims. Confirmed zero coverage
    is handled by the coverage resolver outside this function.
    """
    events: dict[EventKey, UsageEvent] = {}
    origins: dict[EventKey, set[int]] = {}
    conflicts: set[EventKey] = set()
    for claim in claims:
        event = claim.event
        key = event.key
        if events.setdefault(key, event) != event:
            conflicts.add(key)
        origins.setdefault(key, set()).add(claim.observation_id)
    if conflicts:
        raise UsageHold("EVENT_CONFLICT", tuple(sorted(conflicts)))
    if not events:
        raise UsageHold("MISSING_MEMBERSHIP")
    return tuple(MergedEvent(events[key], tuple(sorted(origins[key]))) for key in sorted(events))
