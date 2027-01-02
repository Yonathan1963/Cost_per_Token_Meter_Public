"""Resolve a single event-identity window from active observation rows.

Pass authenticated, correction-resolved observations. Independently validate
each receipt against all active rows for that producer, including zero.
Before publication reconcile competing claims across scopes and windows.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

from .usage_corrections import Observation
from .usage_coverage import Coverage, require_coverage
from .usage_manifest import reconcile_manifest
from .usage_policy import Scope, SourcePolicy, select_policy
from .usage_replay import unique_deliveries
from .usage_resolution import EventClaim, MergedEvent, UsageEvent, UsageHold, merge_event_claims


@dataclass(frozen=True, slots=True)
class EventWindow:
    policy: SourcePolicy
    receipts: tuple[Coverage, ...]
    claims: tuple[EventClaim, ...]
    events: tuple[MergedEvent, ...]


def resolve_event_window(
    policies: Iterable[SourcePolicy],
    scope: Scope,
    start: datetime,
    end: datetime,
    observations: Iterable[Observation],
    history: Iterable[Coverage],
    *,
    verify_feed: Callable[[SourcePolicy, Coverage, tuple[Observation, ...]], bool],
    authority: Callable[[SourcePolicy, Observation], Iterable[UsageEvent]],
    failed_by_outcome: Mapping[str, bool],
) -> EventWindow:
    """Keep provenance for retries and shared events. Never infer zero from missing data."""
    if end is None:
        raise ValueError("Missing window end")
    policies = tuple(policies)
    policy = select_policy(policies, scope, start, end)
    if policy.mode != "event_identity":
        raise UsageHold("EVENT_POLICY_REQUIRED")
    by_id: dict[int, Observation] = {}
    for item in observations:
        if by_id.setdefault(item.observation_id, item) != item:
            raise UsageHold("OBSERVATION_CONFLICT")
    rows = tuple(by_id[i] for i in sorted(by_id))
    deliveries = unique_deliveries(item.delivery for item in rows)
    if len(deliveries) != len(rows):
        raise UsageHold("DUPLICATE_OBSERVATION")
    if len({row.key[:3] for row in deliveries}) != len(rows):
        raise UsageHold("MULTIPLE_ACTIVE_REVISIONS")
    claims: list[EventClaim] = []
    for item in rows:
        row = item.delivery
        if row.scope != scope:
            raise UsageHold("SCOPE_MISMATCH")
        if row.start < start or row.end > end:
            raise UsageHold("AMBIGUOUS_INTERVAL")
        policy.route(row.producer_id, namespace=policy.event_namespace)
        if not row.members:
            raise UsageHold("MISSING_MEMBERSHIP")
        claims.extend(reconcile_manifest(
            row.members, authority(policy, item), observation_id=item.observation_id,
            policy=policy, producer=row.producer_id, start=row.start, end=row.end,
            tokens=row.tokens, requests=row.requests, failed_requests=row.failed_requests,
            failed_by_outcome=failed_by_outcome,
        ))

    def verify(selected: SourcePolicy, receipt: Coverage) -> bool:
        feed = tuple(item for item in rows if item.delivery.producer_id == receipt.producer_id)
        return verify_feed(selected, receipt, feed)

    receipts = require_coverage(policies, scope, start, end, history, verify=verify)
    events = merge_event_claims(claims) if claims else ()
    return EventWindow(policy, receipts, tuple(claims), events)
