"""Validate persisted observation chains before policy and coverage checks.

Supply complete histories across scopes and windows, including all unresolved
conflict references. A structural tip is not approval for billing or adjustment.
Revalidate affected scopes and windows from every revision after a correction.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from .usage_policy import _positive
from .usage_replay import Delivery
from .usage_resolution import UsageHold


@dataclass(frozen=True, slots=True)
class Observation:
    observation_id: int
    delivery: Delivery

    def __post_init__(self) -> None:
        if not _positive(self.observation_id) or not isinstance(self.delivery, Delivery):
            raise ValueError("Invalid persisted observation")


def correction_chains(
    observations: Iterable[Observation], *, unresolved_ids: Iterable[int]
) -> tuple[tuple[Observation, ...], ...]:
    """Return each lineage from root to tip. Never infer links from revision alone.

    Migration 0003 requires predecessor IDs to be smaller. Within a record,
    require strictly increasing revisions but allow gaps in producer numbering.
    """
    by_id: dict[int, Observation] = {}
    for row in observations:
        if by_id.setdefault(row.observation_id, row) != row:
            raise UsageHold("OBSERVATION_CONFLICT")
    if tuple(unresolved_ids):
        raise UsageHold("DELIVERY_CONFLICT")
    if not by_id:
        raise UsageHold("MISSING_OBSERVATION")
    chains: dict[tuple[str, str, str], list[Observation]] = {}
    for oid in sorted(by_id):
        row = by_id[oid]
        delivery = row.delivery
        key = delivery.key[:3]
        chain = chains.setdefault(key, [])
        previous = delivery.supersedes
        if previous is None:
            if chain:
                raise UsageHold("MULTIPLE_ROOTS")
        else:
            if previous >= oid or previous not in by_id:
                raise UsageHold("INVALID_PREDECESSOR")
            if by_id[previous].delivery.key[:3] != key:
                raise UsageHold("UNRELATED_PREDECESSOR")
            if not chain or previous != chain[-1].observation_id:
                raise UsageHold("CORRECTION_FORK")
            if delivery.revision <= chain[-1].delivery.revision:
                raise UsageHold("INVALID_REVISION")
        chain.append(row)
    return tuple(tuple(chains[key]) for key in sorted(chains))
