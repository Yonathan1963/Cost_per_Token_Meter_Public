"""Offline precheck only. H.12 must lock and revalidate before any mutation."""

from dataclasses import dataclass
from enum import Enum

from .bootstrap_models import (
    ApprovalId,
    Authority,
    Evidence,
    Execution,
    Fact,
    Inventory,
    Policy,
    Present,
    Projection,
    Purpose,
    Scope,
    Serving,
    State,
    _Record,
)
from .bootstrap_provisioning import Review, _valid_time
from .bootstrap_readiness import Profile, lifecycle


class Initialization(Enum):
    DENY = "DENY"
    CHECK_TRANSACTION = "CHECK_TRANSACTION"


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class Pending(_Record):
    snapshot: Projection
    scope: Scope
    profile: Profile
    provisioning_approval: ApprovalId
    scope_verified: Fact
    initializer_duty: Fact
    no_conflicting_account: Fact
    original_storage_verified: Fact


def assess_initialization(
    data: Evidence, review: Review, pending: Pending
) -> Initialization:
    """Only trusted, same-scope facts for the current writer may be supplied."""
    deny = Initialization.DENY
    if (
        type(data) is not Evidence
        or type(review) is not Review
        or type(pending) is not Pending
    ):
        return deny
    e, i, a, p = data.execution, data.inventory, data.authority, data.policy
    if (
        type(e) is not Execution
        or type(i) is not Inventory
        or type(a) is not Authority
        or type(p) is not Policy
    ):
        return deny
    s = pending.snapshot
    marker = s.marker
    b = data.request.binding
    if (
        type(marker) is not Present
        or marker.state is not State.PENDING
        or lifecycle(s, Fact.UNKNOWN, pending.profile) is not Serving.S4
        or pending.profile.initialized_verified is not Fact.NO
        or pending.scope != b.scope
        or marker.revision != b.scope.expected_revision
        or i.observed != b.scope
        or b.purpose is not Purpose.INITIALIZE
        or a.binding != b
        or pending.provisioning_approval == b.approval
        or b.executor != e.login
        or review.attempt != data.request.attempt
        or review.issuer != a.issuer
        or review.role != e.effective_role
        or not _valid_time(a, p)
    ):
        return deny
    if any(f is not Fact.NO for f in (i.legacy, i.prior_initialization, i.lockout)):
        return deny
    if not all(
        f is Fact.YES
        for f in (
            i.marker_present,
            pending.scope_verified,
            pending.initializer_duty,
            pending.no_conflicting_account,
            pending.original_storage_verified,
            review.complete,
            review.continuity,
            e.authenticated,
            e.correct_duty,
            e.current_writer,
            e.coherent_history,
            e.current_fence,
            e.ledger_compatible,
            e.exclusive_control,
            e.approval_unused,
            e.operation_unused,
            e.outcome_resolved,
            e.inputs_unchanged,
            a.origin_verified,
            p.reviewed,
            p.limits_present,
            p.issuer_allowed,
            p.executor_allowed,
            p.not_revoked,
        )
    ):
        return deny
    return Initialization.CHECK_TRANSACTION
