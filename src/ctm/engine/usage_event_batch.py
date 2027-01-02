"""Reconcile trusted resolver outputs before grouping by scope or hour.

Supply an independent schedule and all competing resolved windows for the
affected identities. Never accept caller-created windows as proof. Persistence
must recheck revisions and detect competing claims outside the loaded set.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from .usage_event_window import EventWindow
from .usage_policy import Scope, SourcePolicy, select_policy
from .usage_resolution import EventClaim, MergedEvent, UsageHold, merge_event_claims

WindowKey = tuple[str, int, datetime, datetime]


@dataclass(frozen=True, slots=True)
class ExpectedWindow:
    policy: SourcePolicy
    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.policy.mode != "event_identity" or self.end is None:
            raise ValueError("Expected a bounded event window")
        select_policy((self.policy,), self.policy.scope, self.start, self.end)

    @property
    def key(self) -> WindowKey:
        scope = self.policy.scope
        return scope.tenant_id, scope.scope_id, self.start, self.end


def reconcile_event_batch(
    schedule: Iterable[ExpectedWindow], windows: Iterable[EventWindow]
) -> tuple[MergedEvent, ...]:
    """Fail the entire batch on schedule gaps, ambiguous provenance or event conflicts."""
    expected: dict[WindowKey, SourcePolicy] = {}
    for entry in schedule:
        if entry.key in expected:
            raise UsageHold("DUPLICATE_EXPECTATION")
        expected[entry.key] = entry.policy
    if not expected:
        raise UsageHold("MISSING_SCHEDULE")
    ends: dict[Scope, datetime] = {}
    for key in sorted(expected):
        scope = expected[key].scope
        if scope in ends and key[2] < ends[scope]:
            raise UsageHold("OVERLAPPING_WINDOWS")
        ends[scope] = key[3]

    origins: dict[int, WindowKey] = {}
    claims: list[EventClaim] = []
    for window in windows:
        if not window.receipts:
            raise UsageHold("FEED_INCOMPLETE")
        policy = window.policy
        scope = policy.scope
        first = window.receipts[0]
        key = (scope.tenant_id, scope.scope_id, first.start, first.end)
        if key not in expected:
            raise UsageHold("UNEXPECTED_WINDOW")
        if expected.pop(key) != policy:
            raise UsageHold("STALE_POLICY")
        required = set(policy.required_producers)
        for proof in window.receipts:
            if (proof.scope != scope or proof.policy_id != policy.policy_id or proof.state != "complete"
                    or proof.start != first.start or proof.end != first.end or proof.producer_id not in required):
                raise UsageHold("INVALID_COVERAGE")
            required.remove(proof.producer_id)
        if required:
            raise UsageHold("FEED_INCOMPLETE")
        for claim in window.claims:
            event = claim.event
            if (event.tenant_id != scope.tenant_id or event.scope_id != scope.scope_id
                    or event.event_namespace != policy.event_namespace
                    or not first.start <= event.occurred_at < first.end):
                raise UsageHold("EVENT_CONTEXT_MISMATCH")
            if origins.setdefault(claim.observation_id, key) != key:
                raise UsageHold("AMBIGUOUS_OBSERVATION")
        if window.events != (merge_event_claims(window.claims) if window.claims else ()):
            raise UsageHold("INCONSISTENT_WINDOW")
        claims.extend(window.claims)
    if expected:
        raise UsageHold("MISSING_WINDOW")
    return merge_event_claims(claims) if claims else ()
