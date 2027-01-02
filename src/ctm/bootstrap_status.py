"""Offline status projection. Verify independent read access before record lookup.

The read binding targets the original scope and operation. Its executor and
approval belong to the reader. Never pass a mutation grant as read authority.
"""

from dataclasses import dataclass
from enum import Enum

from .bootstrap_models import (
    Authority,
    Binding,
    Fact,
    Gap,
    Label,
    Policy,
    Purpose,
    _Record,
)
from .bootstrap_provisioning import _valid_time


class Outcome(Enum):
    COMPLETED = "COMPLETED"
    ABORTED = "ABORTED"
    UNRESOLVED = "UNRESOLVED"


class Refusal(Enum):
    DENIED = "DENIED"


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class ReadAccess(_Record):
    grant: Authority
    policy: Policy
    reader: Label
    issuer: Label
    authenticated: Fact
    reader_duty: Fact
    scope_verified: Fact
    inputs_match: Fact


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class Record(_Record):
    original: Binding
    verified: Fact
    outcome: Outcome
    historical_revision: int | Gap
    current_revision: int


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class Status(_Record):
    outcome: Outcome
    historical_revision: int | Gap
    current_revision: int


def may_lookup(target: Binding, access: ReadAccess) -> bool:
    """Call before fetching any record. Facts must be current for this grant."""
    if type(target) is not Binding or type(access) is not ReadAccess:
        return False
    a, p = access.grant, access.policy
    b = a.binding
    return (
        b.purpose is Purpose.LOOKUP
        and target.purpose in (Purpose.PROVISION, Purpose.INITIALIZE)
        and b.approval != target.approval
        and b.scope == target.scope
        and b.operation == target.operation
        and b.executor == access.reader
        and a.issuer == access.issuer
        and _valid_time(a, p)
        and all(
            f is Fact.YES
            for f in (
                access.authenticated,
                access.reader_duty,
                access.scope_verified,
                access.inputs_match,
                a.origin_verified,
                p.reviewed,
                p.issuer_allowed,
                p.executor_allowed,
                p.limits_present,
                p.not_revoked,
            )
        )
    )


def project_status(
    target: Binding, access: ReadAccess, record: Record | Gap
) -> Status | Refusal:
    if not may_lookup(target, access) or type(record) is not Record:
        return Refusal.DENIED
    h, c = record.historical_revision, record.current_revision
    if (
        record.verified is not Fact.YES
        or record.original != target
        or c < target.scope.expected_revision
    ):
        return Refusal.DENIED
    if type(h) is int:
        if not target.scope.expected_revision <= h <= c:
            return Refusal.DENIED
    elif record.outcome is not Outcome.UNRESOLVED or h is not Gap.UNKNOWN:
        return Refusal.DENIED
    return Status(outcome=record.outcome, historical_revision=h, current_revision=c)
