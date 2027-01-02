"""Offline v1 evidence adapter. The caller supplies independent review inputs."""

from .compose_bindings import BindingInventory
from .compose_decision import DutyDecision
from .compose_duties import DutyTarget, ObservedConsumer
from .compose_graph import VisitBudget
from .compose_identity import IdentityExpectation
from .compose_intake import parse_evidence
from .compose_orchestration import evaluate_offline_duties
from .compose_scope import ExpectedScope, ScopeError


def evaluate_evidence_stream(
    raw: bytes, *, source, scope: ExpectedScope, plans: tuple[IdentityExpectation, ...],
    budget: VisitBudget, target: DutyTarget, source_revision: str, profiles: tuple[str, ...],
    reviewed: tuple[tuple[str, str, str], ...], observed: tuple[ObservedConsumer, ...],
    services: BindingInventory, cli: BindingInventory,
) -> DutyDecision:
    """Parse through EOF before evaluation. No login, trust establishment or activation."""
    if type(scope) is not ExpectedScope or type(budget) is not VisitBudget:
        raise ScopeError("INPUT")
    budget.ensure_available()
    evidence = parse_evidence(source)
    return evaluate_offline_duties(
        raw, scope=scope, plans=plans, evidence=evidence, budget=budget, target=target,
        source_revision=source_revision, profiles=profiles, reviewed=reviewed,
        observed=observed, services=services, cli=cli,
    )
