"""Offline retry eligibility. Never schedule, consume, execute or fetch."""

from dataclasses import dataclass
from enum import Enum

from .bootstrap_initialization import Initialization, Pending, assess_initialization
from .bootstrap_models import (
    Binding,
    Evidence,
    Fact,
    Gap,
    Policy,
    Provision,
    Purpose,
    _Record,
)
from .bootstrap_provisioning import Review, assess_provisioning


class Retry(Enum):
    STOP = "STOP"
    RECHECK_UNDER_LOCK = "RECHECK_UNDER_LOCK"


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class Abort(_Record):
    original: Binding
    confirmed_noncommit: Fact
    no_consumption: Fact
    no_success_event: Fact
    reconciled: Fact
    retry_permitted: Fact
    revalidated: Fact
    remaining: int
    deadline: int


def assess_retry(
    data: Evidence, review: Review, abort: Abort, pending: Pending | Gap
) -> Retry:
    """Only a confirmed abort of the identical operation may reach recheck.

    Deadline and budget are independently verified policy inputs in the
    same time domain as the current trusted clock window.
    """
    if (
        type(data) is not Evidence
        or type(abort) is not Abort
        or type(review) is not Review
    ):
        return Retry.STOP
    p = data.policy
    if (
        data.request.binding != abort.original
        or abort.remaining <= 0
        or type(p) is not Policy
        or type(p.latest) is not int
        or p.latest >= abort.deadline
        or not all(
            f is Fact.YES
            for f in (
                abort.confirmed_noncommit,
                abort.no_consumption,
                abort.no_success_event,
                abort.reconciled,
                abort.retry_permitted,
                abort.revalidated,
            )
        )
    ):
        return Retry.STOP
    if (
        abort.original.purpose is Purpose.PROVISION
        and pending is Gap.MISSING
        and assess_provisioning(data, review) is Provision.P9
    ):
        return Retry.RECHECK_UNDER_LOCK
    if (
        abort.original.purpose is Purpose.INITIALIZE
        and type(pending) is Pending
        and assess_initialization(data, review, pending)
        is Initialization.CHECK_TRANSACTION
    ):
        return Retry.RECHECK_UNDER_LOCK
    return Retry.STOP
