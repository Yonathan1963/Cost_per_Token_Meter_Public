"""Resolve one single-source window from active, authenticated deliveries.

Supply complete histories of policies and coverage. Resolve correction chains
before selecting active deliveries. Trusted verifiers must independently
reconcile the owner rows (including explicit zero) and mirror evidence.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime

from .usage_coverage import Coverage, require_coverage
from .usage_policy import Scope, SourcePolicy, select_policy
from .usage_replay import Delivery, unique_deliveries
from .usage_resolution import UsageHold

Rows = tuple[Delivery, ...]


@dataclass(frozen=True, slots=True)
class OwnerWindow:
    policy: SourcePolicy
    receipt: Coverage
    contributions: Rows
    mirrors: Rows


def resolve_single_source(
    policies: Iterable[SourcePolicy],
    scope: Scope,
    start: datetime,
    end: datetime,
    deliveries: Iterable[Delivery],
    history: Iterable[Coverage],
    *,
    verify_owner: Callable[[SourcePolicy, Coverage, Rows], bool],
    verify_mirror: Callable[[SourcePolicy, Rows, Delivery], bool],
) -> OwnerWindow:
    """Return ordered owner intervals and separate, non-additive mirrors."""
    if end is None:
        raise ValueError("Missing window end")
    policies = tuple(policies)
    policy = select_policy(policies, scope, start, end)
    if policy.mode != "single_source":
        raise UsageHold("OWNER_POLICY_REQUIRED")
    owners: list[Delivery] = []
    mirrors: list[Delivery] = []
    records: set[tuple[str, str, str]] = set()
    for row in unique_deliveries(deliveries):
        if row.scope != scope:
            raise UsageHold("SCOPE_MISMATCH")
        if row.start < start or row.end > end:
            raise UsageHold("AMBIGUOUS_INTERVAL")
        if row.key[:3] in records:
            raise UsageHold("MULTIPLE_ACTIVE_REVISIONS")
        records.add(row.key[:3])
        if policy.route(row.producer_id) == "owner":
            owners.append(row)
        else:
            mirrors.append(row)
    ordered = tuple(sorted(owners, key=lambda row: row.start))
    for previous, current in zip(ordered[:-1], ordered[1:], strict=True):
        if current.start < previous.end:
            raise UsageHold("OWNER_OVERLAP")
    (receipt,) = require_coverage(
        policies, scope, start, end, history,
        verify=lambda selected, proof: verify_owner(selected, proof, ordered),
    )
    for mirror in mirrors:
        if verify_mirror(policy, ordered, mirror) is not True:
            raise UsageHold("UNVERIFIED_MIRROR")
    return OwnerWindow(policy, receipt, ordered, tuple(mirrors))
