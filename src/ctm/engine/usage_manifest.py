"""Reconcile one nonempty event observation before cross-feed deduplication.

Supply independent authoritative rows for exactly this observation and an
approved outcome mapping. Authentication, replay and coverage are separate.
An empty manifest never proves zero usage.
"""

from collections.abc import Iterable, Mapping
from dataclasses import fields
from datetime import datetime

from .usage_policy import SourcePolicy, _positive, select_policy
from .usage_resolution import EventClaim, EventKey, TokenCounts, UsageEvent, UsageHold


def _members(rows: Iterable[UsageEvent]) -> dict[EventKey, UsageEvent]:
    members = {}
    for row in rows:
        if not isinstance(row, UsageEvent):
            raise UsageHold("MISSING_MEMBERSHIP")
        if row.key in members:
            raise UsageHold("DUPLICATE_MEMBER")
        members[row.key] = row
    if not members:
        raise UsageHold("MISSING_MEMBERSHIP")
    return members


def reconcile_manifest(
    submitted: Iterable[UsageEvent],
    authoritative: Iterable[UsageEvent],
    *,
    observation_id: int,
    policy: SourcePolicy,
    producer: str,
    start: datetime,
    end: datetime,
    tokens: TokenCounts,
    requests: int,
    failed_requests: int,
    failed_by_outcome: Mapping[str, bool],
) -> tuple[EventClaim, ...]:
    """Use a previously selected policy and one normalized request per event."""
    if not _positive(observation_id) or not isinstance(tokens, TokenCounts):
        raise ValueError("Invalid observation")
    if not isinstance(failed_requests, int) or isinstance(failed_requests, bool):
        raise ValueError("Invalid failure count")
    if not _positive(requests) or not 0 <= failed_requests <= requests:
        raise ValueError("Invalid request counts")
    if policy.mode != "event_identity":
        raise UsageHold("EVENT_POLICY_REQUIRED")
    if end is None:
        raise ValueError("Missing interval end")
    select_policy((policy,), policy.scope, start, end)
    policy.route(producer, namespace=policy.event_namespace)
    actual = _members(submitted)
    expected = _members(authoritative)
    if actual.keys() != expected.keys():
        raise UsageHold("MEMBERSHIP_MISMATCH")
    if actual != expected:
        raise UsageHold("EVENT_CONFLICT")
    failures = 0
    for event in actual.values():
        if (event.tenant_id != policy.scope.tenant_id or event.scope_id != policy.scope.scope_id
                or event.event_namespace != policy.event_namespace or not start <= event.occurred_at < end):
            raise UsageHold("EVENT_CONTEXT_MISMATCH")
        failed = failed_by_outcome.get(event.outcome)
        if not isinstance(failed, bool):
            raise UsageHold("UNKNOWN_OUTCOME")
        failures += int(failed)
    if len(actual) != requests or failures != failed_requests:
        raise UsageHold("REQUEST_MISMATCH")
    for field in fields(TokenCounts):
        if sum(getattr(row.tokens, field.name) for row in actual.values()) != getattr(tokens, field.name):
            raise UsageHold("TOKEN_MISMATCH")
    return tuple(EventClaim(observation_id, actual[key]) for key in sorted(actual))
