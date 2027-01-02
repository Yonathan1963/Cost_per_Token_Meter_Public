"""Pure offline assessment of a fresh provisioning request.

Trusted adapters must supply independently verified, same-generation facts.
Reject malformed or duplicate envelope fields before building Evidence (P1).
No result authorizes a write, a lookup, a retry or initialization. Discard
results on reconnect or writer change and recheck under the reservation lock.
"""

from dataclasses import dataclass

from .bootstrap_models import (
    Authority,
    Evidence,
    Execution,
    Fact,
    Inventory,
    Label,
    Policy,
    Provision,
    Purpose,
    RequestId,
    _Record,
)


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Review(_Record):
    """Independent expectations, never copied from the submitted grant.

    attempt refers to this envelope, not to the original operation.
    continuity includes generation, promotion, clone and restore reconciliation.
    complete covers any remaining mandatory profile prerequisites.
    """

    attempt: RequestId
    issuer: Label
    role: Label
    continuity: Fact
    complete: Fact


def _yes(*facts: Fact) -> bool:
    return all(f is Fact.YES for f in facts)


def _valid_time(a: Authority, p: Policy) -> bool:
    return (
        _yes(p.clock_trusted, p.within_limits)
        and type(p.earliest) is int
        and type(p.latest) is int
        and a.start <= p.earliest <= p.latest < a.end
    )


def assess_provisioning(evidence: Evidence, review: Review) -> Provision:
    """Apply the proposed P1-P9 order to constructed 9Q records only."""
    if type(evidence) is not Evidence:
        return Provision.P1
    e = evidence.execution
    if type(e) is not Execution or not _yes(e.authenticated, e.correct_duty):
        return Provision.P1
    if type(review) is not Review or not _yes(
        e.current_writer,
        e.coherent_history,
        e.current_fence,
        e.ledger_compatible,
        review.continuity,
    ):
        return Provision.P2

    i = evidence.inventory
    if type(i) is not Inventory:
        return Provision.P4
    existing = (i.marker_present, i.legacy, i.prior_initialization, i.lockout)
    if any(f is Fact.YES for f in existing):
        return Provision.P3

    p = evidence.policy
    if type(p) is not Policy or not _yes(
        i.fresh_attested, e.exclusive_control, p.reviewed, p.limits_present
    ):
        return Provision.P4

    a = evidence.authority
    request = evidence.request
    b = request.binding
    if (
        type(a) is not Authority
        or not _yes(
            a.origin_verified, p.issuer_allowed, p.executor_allowed, e.inputs_unchanged
        )
        or b.purpose is not Purpose.PROVISION
        or b != a.binding
        or b.scope != i.observed
        or b.executor != e.login
        or e.effective_role != review.role
        or a.issuer != review.issuer
        or request.attempt != review.attempt
    ):
        return Provision.P5
    if p.not_revoked is not Fact.YES:
        return Provision.P6
    if not _valid_time(a, p):
        return Provision.P7
    if not _yes(e.approval_unused, e.operation_unused, e.outcome_resolved):
        return Provision.P8

    # Residual unknowns cannot preempt a specific denial above.
    if review.complete is Fact.YES and all(f is Fact.NO for f in existing):
        return Provision.P9
    return Provision.P4
