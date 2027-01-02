"""Offline evidence records. No trust, freshness or activation decision.

One bundle per consumer replica and capture. Use opaque, non-secret labels
from controlled inputs. A capture groups records, but cannot prove who
collected them. Compare against independent deployment evidence separately.
"""

import re
from dataclasses import dataclass

from .compose_decision import DecisionError as DecisionError
from .compose_decision import DutyFinding, FindingBudget
from .compose_duties import DutyTarget
from .compose_graph import VisitBudget

MAX_SESSIONS = 256
MAX_EVIDENCE_BUNDLES = 4096


class IdentityError(ValueError):
    """Fixed structural diagnostics only."""


def _check(ok, code):
    if not ok:
        raise IdentityError(code)


def _check_evidence_count(evidence: tuple) -> None:
    """Check only the raw tuple size, before filtering or grouping.

    Count repeated references separately. Element and coverage checks
    belong to the caller. This guard does not inspect individual bundles.
    """
    _check(type(evidence) is tuple, "EVIDENCE")
    _check(len(evidence) <= MAX_EVIDENCE_BUNDLES, "EVIDENCE_LIMIT")


def _label(value, pattern=r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}"):
    return type(value) is str and re.fullmatch(pattern, value) is not None


def _role(name):
    _check(_label(name, "[a-z][a-z0-9_]{0,62}"), "ROLE_NAME")


def _oid(value):
    _check(type(value) is int and 1 <= value <= 4294967295, "ROLE_OID")


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class _Record:
    target: DutyTarget
    kind: str
    consumer: str
    duty: str
    replica: str
    revision: int
    inventory_digest: str
    capture: str
    origin: str

    def __post_init__(self):
        _check(type(self.target) is DutyTarget, "TARGET")
        _check(type(self.kind) is str and self.kind in ("service", "cli"), "KIND")
        _check(all(_label(x) for x in (self.consumer, self.duty, self.replica, self.capture, self.origin)), "LABEL")
        _check(type(self.revision) is int and self.revision > 0, "REVISION")
        _check(_label(self.inventory_digest, "[0-9a-f]{64}"), "INVENTORY_DIGEST")

    def _scope(self):
        return (self.target, self.kind, self.consumer, self.duty, self.replica,
                self.revision, self.inventory_digest, self.capture)


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class ResolvedIdentity(_Record):
    identity_ref: str
    login: str

    def __post_init__(self):
        _Record.__post_init__(self)
        _check(_label(self.identity_ref), "IDENTITY_REF")
        _role(self.login)


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class CatalogIdentity(_Record):
    cluster_id: str
    login: str
    login_oid: int
    capability: str
    capability_oid: int

    def __post_init__(self):
        _Record.__post_init__(self)
        _check(_label(self.cluster_id), "CLUSTER_ID")
        _role(self.login)
        _role(self.capability)
        _oid(self.login_oid)
        _oid(self.capability_oid)
        _check(self.login != self.capability and self.login_oid != self.capability_oid, "ROLE_COLLISION")


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class SessionIdentity(_Record):
    cluster_id: str
    path: str
    session_id: str
    session_user: str
    session_oid: int
    current_user: str
    current_oid: int

    def __post_init__(self):
        _Record.__post_init__(self)
        _check(_label(self.cluster_id), "CLUSTER_ID")
        _check(type(self.path) is str and self.path in ("pool", "raw"), "PATH")
        _check(_label(self.session_id), "SESSION_ID")
        _role(self.session_user)
        _role(self.current_user)
        _oid(self.session_oid)
        _oid(self.current_oid)
        _check((self.session_user == self.current_user) == (self.session_oid == self.current_oid),
               "SESSION_ROLE_CONTRADICTION")


@dataclass(frozen=True, slots=True, repr=False)
class IdentityEvidence:
    """Retain incomplete observations and role changes for subsequent checks.

    A resolution is the required scope anchor. Missing catalog or sessions
    remain explicit. Compare observed login, cluster and OID drift later.
    """

    resolved: ResolvedIdentity
    catalog: CatalogIdentity | None
    sessions: tuple[SessionIdentity, ...]

    def __post_init__(self):
        _check(type(self.resolved) is ResolvedIdentity, "RESOLUTION")
        scope = self.resolved._scope()
        if self.catalog is not None:
            _check(type(self.catalog) is CatalogIdentity, "CATALOG")
            _check(self.catalog._scope() == scope, "SCOPE")
        _check(type(self.sessions) is tuple and len(self.sessions) <= MAX_SESSIONS, "SESSIONS")
        seen = set()
        for session in self.sessions:
            _check(type(session) is SessionIdentity, "SESSION")
            _check(session._scope() == scope, "SCOPE")
            _check(session.session_id not in seen, "DUPLICATE_SESSION")
            seen.add(session.session_id)

    def missing(self, paths: tuple[str, ...], *, budget: VisitBudget) -> tuple[str, ...]:
        """Presence only. Call with independently required paths for this replica."""
        _check(type(budget) is VisitBudget, "BUDGET")
        _check(type(paths) is tuple and 1 <= len(paths) <= 2, "PATHS")
        budget.visit()
        for path in paths:
            budget.visit()
            _check(type(path) is str and path in ("pool", "raw"), "PATHS")
        _check(len(set(paths)) == len(paths), "PATHS")
        present = set()
        for session in self.sessions:
            budget.visit()
            present.add(session.path)
        absent = ["catalog"] if self.catalog is None else []
        absent.extend(sorted(set(paths) - present))
        return tuple(absent)


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class PathExpectation:
    path: str
    origin: str
    current_user: str
    current_oid: int

    def __post_init__(self):
        _check(type(self.path) is str and self.path in ("pool", "raw"), "PATH")
        _check(_label(self.origin), "LABEL")
        _role(self.current_user)
        _oid(self.current_oid)


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class IdentityExpectation:
    """Supply independently pinned records for one required duty and replica.

    Labels identify expected sources. Their authenticity, membership and
    permission to transition roles must be verified outside this comparison.
    """

    resolved: ResolvedIdentity
    catalog: CatalogIdentity
    paths: tuple[PathExpectation, ...]

    def __post_init__(self):
        r, c = self.resolved, self.catalog
        _check(type(r) is ResolvedIdentity and type(c) is CatalogIdentity, "EXPECTED")
        _check(r._scope() == c._scope() and r.login == c.login, "EXPECTED_SCOPE")
        _check(r.origin != c.origin, "EXPECTED_ORIGIN")
        _check(type(self.paths) is tuple and 1 <= len(self.paths) <= 2, "PATHS")
        allowed = ((c.login, c.login_oid), (c.capability, c.capability_oid))
        for rule in self.paths:
            _check(type(rule) is PathExpectation, "EXPECTED_PATH")
            _check(rule.origin not in (r.origin, c.origin), "EXPECTED_ORIGIN")
            _check((rule.current_user, rule.current_oid) in allowed, "EXPECTED_ROLE")
        _check(len({rule.path for rule in self.paths}) == len(self.paths), "PATHS")


def check_identity(evidence: IdentityEvidence, expected: IdentityExpectation, *, budget: VisitBudget) -> None:
    """Compare one bundle offline. Success carries no activation authority."""
    _check(type(budget) is VisitBudget, "BUDGET")
    _check(type(expected) is IdentityExpectation and type(evidence) is IdentityEvidence, "INPUT")
    errors = set()
    for code, _ in _identity_issues(evidence, expected, budget):
        if code in ("RESOLUTION_MISMATCH", "MISSING_CATALOG", "CATALOG_MISMATCH"):
            raise IdentityError(code)
        errors.add(code)
    for code in ("UNEXPECTED_PATH", "SESSION_SOURCE", "SESSION_LOGIN", "CURRENT_ROLE", "MISSING_PATH"):
        _check(code not in errors, code)


def _identity_issues(evidence, expected, budget):
    budget.visit()
    if evidence.resolved != expected.resolved:
        yield "RESOLUTION_MISMATCH", ""
    budget.visit()
    catalog = expected.catalog
    if evidence.catalog is None:
        yield "MISSING_CATALOG", ""
    elif evidence.catalog != catalog:
        yield "CATALOG_MISMATCH", ""
    rules = {}
    for rule in expected.paths:
        budget.visit()
        rules[rule.path] = rule
    seen = set()
    for session in evidence.sessions:
        budget.visit()
        rule = rules.get(session.path)
        if rule is None:
            yield "UNEXPECTED_PATH", session.path
            continue
        seen.add(session.path)
        if session.origin != rule.origin or session.cluster_id != catalog.cluster_id:
            yield "SESSION_SOURCE", session.path
        if (session.session_user, session.session_oid) != (catalog.login, catalog.login_oid):
            yield "SESSION_LOGIN", session.path
        if (session.current_user, session.current_oid) != (rule.current_user, rule.current_oid):
            yield "CURRENT_ROLE", session.path
    for path in sorted(rules.keys() - seen):
        yield "MISSING_PATH", path


def _slot(record):
    return record.target, record.kind, record.consumer, record.replica


def _consistent(index, key, value):
    return index.setdefault(key, value) == value


def check_cross_duty(
    evidence: tuple[IdentityEvidence, ...],
    expected: tuple[IdentityExpectation, ...],
    *,
    budget: VisitBudget,
) -> None:
    """Compare required replicas against an independently reviewed, complete roster.

    One capture and inventory per target. Compare roles across databases
    using the pinned cluster ID. Only exact individual matches contribute
    to a collision. This check neither discovers consumers nor grants access.
    """
    plans, observed, duplicates = _index_evidence(evidence, expected, budget)
    unresolved, collision = _compare_slots(plans, observed, duplicates, budget)
    _check(not collision, "CROSS_DUTY_LOGIN")
    _check(not unresolved, "UNRESOLVED_SOURCE")


def _index_evidence(evidence, expected, budget):
    _check(type(budget) is VisitBudget, "BUDGET")
    _check(type(expected) is tuple and expected and type(evidence) is tuple, "ROSTER")
    _check_evidence_count(evidence)
    plans, snapshots, clusters, assignments = {}, {}, {}, {}
    for plan in expected:
        budget.visit()
        _check(type(plan) is IdentityExpectation, "ROSTER")
        c = plan.catalog
        target = c.target
        snapshot = c.revision, c.inventory_digest, c.capture
        _check(_consistent(snapshots, target, snapshot), "ROSTER")
        _check(_consistent(clusters, (target.environment, target.cluster), c.cluster_id), "ROSTER")
        _check(_consistent(assignments, (target, c.kind, c.consumer), c.duty), "ROSTER")
        key = _slot(c)
        _check(key not in plans, "ROSTER")
        plans[key] = plan

    observed = {}
    duplicates = set()
    for item in evidence:
        budget.visit()
        _check(type(item) is IdentityEvidence, "EVIDENCE")
        key = _slot(item.resolved)
        if key in observed:
            duplicates.add(key)
        observed[key] = item

    return plans, observed, duplicates


def _compare_slots(plans, observed, duplicates, budget, emit=None):
    """Only matching bundles enter role indexes. Keep legacy visit counts without a sink."""
    unresolved = bool(duplicates) or len(observed) != len(plans)
    names, oids, groups = {}, {}, {}
    clean = {}
    if emit is not None:
        for key in observed:
            budget.visit()
            if key not in plans:
                emit(key, "UNRESOLVED_SOURCE")
    for key, plan in plans.items():
        budget.visit()
        if key in duplicates or key not in observed:
            unresolved = True
            if emit is not None:
                emit(key, "UNRESOLVED_SOURCE")
            continue
        if emit is None:
            try:
                check_identity(observed[key], plan, budget=budget)
            except IdentityError:
                unresolved = True
                continue
        else:
            failed = False
            for reason, path in _identity_issues(observed[key], plan, budget):
                failed = True
                code = "UNEXPECTED_DATABASE_BINDING" if reason == "UNEXPECTED_PATH" else "UNRESOLVED_SOURCE"
                emit(key, code, path)
            if failed:
                unresolved = True
                continue
        c = plan.catalog
        clean[key] = c
        for name, oid in _roles(c):
            budget.visit()
            names.setdefault((c.cluster_id, name), set()).add(oid)
            oids.setdefault((c.cluster_id, oid), set()).add(name)

    eligible = {}
    for key, c in clean.items():
        if emit is not None:
            budget.visit()
        if any(len(names[c.cluster_id, n]) > 1 or len(oids[c.cluster_id, o]) > 1 for n, o in _roles(c)):
            unresolved = True
            if emit is not None:
                emit(key, "UNRESOLVED_SOURCE")
                continue
        eligible[key] = c
        groups.setdefault((c.cluster_id, c.login_oid, c.login), set()).add(c.duty)
    collision = False
    for key, c in eligible.items():
        if emit is not None:
            budget.visit()
        if len(groups[c.cluster_id, c.login_oid, c.login]) > 1:
            collision = True
            if emit is not None:
                emit(key, "CROSS_DUTY_LOGIN")
    return unresolved, collision


def _roles(c):
    return ((c.login, c.login_oid), (c.capability, c.capability_oid))


def _collect_identity_findings(evidence, expected, *, refs, budget, finding_budget: FindingBudget | None = None):
    """Use the caller's full duty map. No inference of trust or roster completeness.

    Replica numbers are local to the reviewed snapshot. Unplanned slots
    follow planned slots. Unmapped consumers block evaluation.
    """
    plans, observed, duplicates = _index_evidence(evidence, expected, budget)
    _check(type(refs) is dict, "REFERENCES")
    mapping = {}
    used = set()
    for pair, number in refs.items():
        budget.visit()
        _check(type(pair) is tuple and len(pair) == 2, "REFERENCES")
        kind, consumer = pair
        _check(type(kind) is str and kind in ("service", "cli") and _label(consumer), "REFERENCES")
        _check(type(number) is int and 1 <= number <= 2_147_483_647 and number not in used, "REFERENCES")
        used.add(number)
        mapping[pair] = number

    def order(key):
        budget.visit()
        target, kind, consumer, replica = key
        _check((kind, consumer) in mapping, "REFERENCES")
        return (target.environment, target.cluster, target.database, target.schema, kind, consumer, replica)

    slots = sorted(plans, key=order) + sorted(observed.keys() - plans.keys(), key=order)
    replicas = {key: i for i, key in enumerate(slots, 1)}
    if finding_budget is None:
        finding_budget = FindingBudget()
    _check(type(finding_budget) is FindingBudget, "FINDING_BUDGET")
    findings = []

    def emit(key, code, path=""):
        budget.visit()
        finding_budget.reserve()
        _, kind, consumer, _ = key
        findings.append(DutyFinding(code, kind, mapping[kind, consumer], path=path, replica=replicas[key]))

    _compare_slots(plans, observed, duplicates, budget, emit)
    return tuple(sorted(findings, key=DutyFinding._key))
