"""Offline envelope adapter. No transport, authentication or write authority.

Pass the original ordered pairs before any dictionary conversion. Gaps are
typed, never strings. Trusted facts and grant fields come from separate
adapters. Neither parsing nor a P9 result proves that a source is trusted.
"""

from . import bootstrap_models as m
from .bootstrap_provisioning import Review, assess_provisioning

_FIELDS = frozenset(
    "request operation approval purpose executor cluster database schema "
    "volume installation revision".split()
)
_SCOPE = ("cluster", "database", "schema", "volume", "installation")


def parse_request(pairs: tuple) -> m.Request | None:
    """Reject missing, extra and duplicate names before constructing records."""
    if type(pairs) is not tuple or len(pairs) != len(_FIELDS):
        return None
    data = {}
    for item in pairs:
        if type(item) is not tuple or len(item) != 2:
            return None
        name, value = item
        if type(name) is not str or name not in _FIELDS or name in data:
            return None
        if name == "revision":
            if type(value) is not int or value < 0:
                return None
        elif type(value) is not str or len(value) > 63:
            return None
        data[name] = value
    try:
        scope = m.Scope(
            **{k: m.Label(value=data[k]) for k in _SCOPE},
            expected_revision=data["revision"],
        )
        binding = m.Binding(
            scope=scope,
            executor=m.Label(value=data["executor"]),
            operation=m.OperationId(value=data["operation"]),
            approval=m.ApprovalId(value=data["approval"]),
            purpose=m.Purpose[data["purpose"]],
        )
        return m.Request(attempt=m.RequestId(value=data["request"]), binding=binding)
    except (m.ModelError, KeyError):
        return None


def assess_input(
    pairs: tuple,
    *,
    review: Review,
    execution: m.Execution | m.Gap,
    inventory: m.Inventory | m.Gap,
    policy: m.Policy | m.Gap,
    grant: m.Binding | m.Gap,
    issuer: m.Label | m.Gap,
    origin: m.Fact,
    binding_verified: m.Fact,
    start: int | m.Gap,
    end: int | m.Gap,
) -> m.Provision:
    """Apply earlier denials even when no typed Authority can be built."""
    rule = m.Provision
    yes = m.Fact.YES
    request = parse_request(pairs)
    e = execution
    if request is None or type(e) is not m.Execution:
        return rule.P1
    if e.authenticated is not yes or e.correct_duty is not yes:
        return rule.P1
    if type(review) is not Review or any(
        f is not yes
        for f in (
            e.current_writer, e.coherent_history, e.current_fence,
            e.ledger_compatible, review.continuity,
        )
    ):
        return rule.P2
    i = inventory
    if type(i) is not m.Inventory:
        return rule.P4
    if any(f is yes for f in (i.marker_present, i.legacy, i.prior_initialization, i.lockout)):
        return rule.P3
    if type(policy) is not m.Policy or any(
        f is not yes
        for f in (i.fresh_attested, e.exclusive_control, policy.reviewed, policy.limits_present)
    ):
        return rule.P4
    b = request.binding
    if (
        type(grant) is not m.Binding
        or type(issuer) is not m.Label
        or binding_verified is not yes
        or origin is not yes
        or policy.issuer_allowed is not yes
        or policy.executor_allowed is not yes
        or e.inputs_unchanged is not yes
        or b.purpose is not m.Purpose.PROVISION
        or b != grant
        or b.scope != i.observed
        or b.executor != e.login
        or e.effective_role != review.role
        or issuer != review.issuer
        or request.attempt != review.attempt
    ):
        return rule.P5
    if policy.not_revoked is not yes:
        return rule.P6
    if type(start) is not int or type(end) is not int:
        return rule.P7
    authority = m.Authority(
        binding=grant, issuer=issuer, origin_verified=origin, start=start, end=end
    )
    return assess_provisioning(
        m.Evidence(
            request=request, authority=authority, inventory=i, execution=e, policy=policy
        ),
        review,
    )
