"""Combine independently reviewed scope and offline observations. No activation."""

from . import compose_duties, compose_identity
from .compose_bindings import BindingInventory
from .compose_decision import DecisionError, DutyDecision, DutyFinding, FindingBudget, evaluate_duty_findings
from .compose_duties import DutyTarget, ObservedConsumer
from .compose_graph import VisitBudget
from .compose_identity import IdentityError, IdentityEvidence, IdentityExpectation
from .compose_scope import ExpectedScope, ScopeError


def evaluate_offline_duties(
    raw: bytes, *, scope: ExpectedScope, plans: tuple[IdentityExpectation, ...],
    evidence: tuple[IdentityEvidence, ...], budget: VisitBudget,
    target: DutyTarget, source_revision: str, profiles: tuple[str, ...],
    reviewed: tuple[tuple[str, str, str], ...], observed: tuple[ObservedConsumer, ...],
    services: BindingInventory, cli: BindingInventory,
) -> DutyDecision:
    """Use the caller's traversal budget throughout. Structural exceptions propagate.

    Coverage describes the supplied snapshot only. The caller must independently
    establish provenance of policy, bindings, plans and observations.
    """
    # Preserve the scope and budget type contract. Bound the raw input
    # before duty preparation, filtering, or any per-item validation.
    if type(scope) is not ExpectedScope or type(budget) is not VisitBudget:
        raise ScopeError("INPUT")
    compose_identity._check_evidence_count(evidence)
    allowance = FindingBudget()
    validated, result = compose_duties._prepare_duties(
        raw, scope=scope, plans=plans, budget=budget, target=target,
        source_revision=source_revision, profiles=profiles, reviewed=reviewed,
        observed=observed, services=services, cli=cli, finding_budget=allowance,
    )
    if len(result.findings) != allowance.used:
        raise DecisionError("ACCOUNTING")
    refs = result.identity_refs(budget=budget)
    findings = list(result.findings)

    def add(code, key, path=""):
        budget.visit()
        allowance.reserve()
        findings.append(DutyFinding(code, key[0], refs[key], path=path))

    entries = {}
    required = set()
    for entry in validated.inventory.entries:
        budget.visit()
        key = entry.kind, entry.consumer
        entries[key] = entry
        if entry.enabled and entry.need == "required":
            required.add(key)

    seen = set()
    for item in observed:
        budget.visit()
        key = item.kind, item.consumer
        seen.add(key)
        entry = entries.get(key)
        if entry and not entry.enabled and entry.need == "required":
            for path in item.paths:
                add("UNEXPECTED_DATABASE_BINDING", key, path)
    for kind, inventory in (("service", services), ("cli", cli)):
        for use in inventory.uses:
            budget.visit()
            key = kind, use.service
            entry = entries.get(key)
            if entry and key not in required and (key not in seen or entry.need == "required"):
                add("UNEXPECTED_DATABASE_BINDING", key)

    outside = []
    eligible = []
    for proof in evidence:
        budget.visit()
        if type(proof) is not IdentityEvidence:
            raise IdentityError("EVIDENCE")
        key = proof.resolved.kind, proof.resolved.consumer
        if key in required:
            eligible.append(proof)
        else:
            allowance.reserve()
            outside.append(key)
    for key in sorted(outside):
        budget.visit()
        if key not in refs:
            refs[key] = len(refs) + 1
        # This entry already owns a reservation from the evidence scan.
        budget.visit()
        code = "UNKNOWN_DUTY" if key not in entries else "UNEXPECTED_DATABASE_BINDING"
        findings.append(DutyFinding(code, key[0], refs[key]))

    identity = ()
    if validated.plans:
        identity = compose_identity._collect_identity_findings(
            tuple(eligible), validated.plans, refs=refs, budget=budget, finding_budget=allowance,
        )
    if len(findings) + len(identity) != allowance.used:
        raise DecisionError("ACCOUNTING")
    findings.extend(identity)
    complete = (
        seen == entries.keys() and len(seen) == len(observed)
        and (bool(validated.plans) or scope.confirmed_empty)
        and len(eligible) == len(validated.plans) and not outside
    )
    for finding in findings:
        budget.visit()
        if finding.code not in ("CROSS_DUTY_LOGIN", "UNEXPECTED_DATABASE_BINDING"):
            complete = False
    return evaluate_duty_findings(tuple(findings), budget=budget, complete=complete)
