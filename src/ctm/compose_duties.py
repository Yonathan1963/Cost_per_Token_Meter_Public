"""Offline v1 duty inventory. Parsing never authorizes a deployment.

Supply the pin and current revision independently. The next stage must
compare target, source commit, profiles, commands and observed consumers.
"""

import hashlib
import json
import re
from dataclasses import dataclass, fields

from .compose_bindings import BindingInventory, check_structure
from .compose_decision import DutyFinding, FindingBudget
from .compose_graph import VisitBudget

MAX_BYTES = 65536
MAX_ENTRIES = 128
MAX_PROFILES = 64
DRIFT = "DUTY_INVENTORY_DRIFT"


class DutyError(ValueError):
    """Report only a fixed decision code and a fixed diagnostic reason."""

    def __init__(self, reason: str, code: str = DRIFT):
        self.code = code
        self.reason = reason
        super().__init__(f"{code}/{reason}")


def _require(ok, reason):
    if not ok:
        raise DutyError(reason)


def _label(value, pattern=r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}"):
    return type(value) is str and re.fullmatch(pattern, value) is not None


@dataclass(frozen=True, slots=True, repr=False)
class DutyTarget:
    environment: str
    cluster: str
    database: str
    schema: str

    def __post_init__(self):
        for value in (self.environment, self.cluster, self.database, self.schema):
            _require(_label(value, "[a-z][a-z0-9_]{0,62}"), "TARGET")
        _require(self.schema not in ("public", "information_schema") and not self.schema.startswith("pg_"),
                 "RESERVED_SCHEMA")


@dataclass(frozen=True, slots=True, repr=False)
class DutyEntry:
    kind: str
    consumer: str
    command: str
    duty: str
    enabled: bool
    need: str
    paths: tuple[str, ...]
    identity_ref: str | None

    def __post_init__(self):
        _require(type(self.kind) is str and self.kind in ("service", "cli"), "KIND")
        _require(all(_label(x) for x in (self.consumer, self.command, self.duty)), "LABEL")
        _require(type(self.enabled) is bool, "ENABLED")
        _require(type(self.need) is str and self.need in ("required", "forbidden", "unresolved"), "NEED")
        _require(type(self.paths) is tuple and len(self.paths) <= 2, "PATHS")
        _require(all(type(x) is str and x in ("pool", "raw") for x in self.paths), "PATHS")
        _require(len(set(self.paths)) == len(self.paths), "PATHS")
        if self.need == "required":
            _require(self.paths and _label(self.identity_ref), "REQUIRED_ACCESS")
        else:
            _require(not self.paths and self.identity_ref is None, "NO_ACCESS")


@dataclass(frozen=True, slots=True, repr=False)
class DutyInventory:
    version: int
    revision: int
    target: DutyTarget
    profiles: tuple[str, ...]
    source_revision: str
    entries: tuple[DutyEntry, ...]

    def __post_init__(self):
        _require(type(self.version) is int and self.version == 1, "VERSION")
        _require(type(self.revision) is int and self.revision > 0, "REVISION")
        _require(type(self.target) is DutyTarget, "TARGET")
        _require(type(self.profiles) is tuple and len(self.profiles) <= MAX_PROFILES, "PROFILES")
        _require(all(_label(x) for x in self.profiles), "PROFILES")
        _require(len(set(self.profiles)) == len(self.profiles), "PROFILES")
        _require(_label(self.source_revision, "[0-9a-f]{40}") and self.source_revision != "0" * 40,
                 "SOURCE_REVISION")
        _require(type(self.entries) is tuple and 1 <= len(self.entries) <= MAX_ENTRIES, "ENTRIES")
        _require(all(type(e) is DutyEntry for e in self.entries), "ENTRIES")
        if len({(e.kind, e.consumer) for e in self.entries}) != len(self.entries):
            raise DutyError("DUPLICATE_ENTRY", "AMBIGUOUS_DUTY")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, "DUPLICATE_KEY")
        result[key] = value
    return result


def _invalid(_):
    raise DutyError("NUMBER")


def _shape(obj, model):
    _require(type(obj) is dict and obj.keys() == {f.name for f in fields(model)}, "FIELDS")


def _array(items, limit, budget):
    _require(type(items) is list and len(items) <= limit, "ARRAY")
    for _ in items:
        budget.visit()
    return tuple(items)


def parse_duty_inventory(
    raw: bytes, *, expected_digest: str, expected_revision: int, budget: VisitBudget
) -> DutyInventory:
    """Check exact bytes before decoding. Charge root, target and each array item.

    JSON processing has a separate byte ceiling. Duplicate fields anywhere
    fail before shape checks. Keep unresolved needs visible for later review.
    """
    _require(type(budget) is VisitBudget, "BUDGET")
    budget.visit()
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, "INPUT")
    _require(_label(expected_digest, "[0-9a-f]{64}") and hashlib.sha256(raw).hexdigest() == expected_digest,
             "PIN")
    _require(type(expected_revision) is int and expected_revision > 0, "EXPECTED_REVISION")
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                         parse_constant=_invalid, parse_float=_invalid)
    except DutyError:
        raise
    except (ValueError, RecursionError):
        raise DutyError("JSON") from None
    _shape(obj, DutyInventory)
    _require(type(obj["revision"]) is int and obj["revision"] == expected_revision, "REVISION")
    budget.visit()
    _shape(obj["target"], DutyTarget)
    target = DutyTarget(**obj["target"])
    profiles = _array(obj["profiles"], MAX_PROFILES, budget)
    entries = []
    for item in _array(obj["entries"], MAX_ENTRIES, budget):
        _shape(item, DutyEntry)
        item["paths"] = _array(item["paths"], 2, budget)
        entries.append(DutyEntry(**item))
    return DutyInventory(obj["version"], obj["revision"], target, profiles, obj["source_revision"], tuple(entries))


@dataclass(frozen=True, slots=True, repr=False)
class ObservedConsumer:
    """One consumer definition, independent of binding discovery and replica count."""

    kind: str
    consumer: str
    command: str
    enabled: bool
    paths: tuple[str, ...]
    entrypoint_verified: bool

    def __post_init__(self):
        _require(type(self.kind) is str and self.kind in ("service", "cli"), "OBSERVED_KIND")
        _require(_label(self.consumer) and _label(self.command), "OBSERVED_LABEL")
        _require(type(self.enabled) is bool and type(self.entrypoint_verified) is bool, "OBSERVED_FLAGS")
        _require(type(self.paths) is tuple and len(self.paths) <= 2, "OBSERVED_PATHS")
        _require(all(type(p) is str and p in ("pool", "raw") for p in self.paths), "OBSERVED_PATHS")
        _require(len(set(self.paths)) == len(self.paths), "OBSERVED_PATHS")


_PRIORITY = (DRIFT, "UNKNOWN_DUTY", "AMBIGUOUS_DUTY", "UNEXPECTED_DATABASE_BINDING",
             "MISSING_DATABASE_BINDING", "UNRESOLVED_SOURCE")


def _bound_consumers(kind, bindings, budget):
    """Check all assignments before filtering by duty, including orphan uses."""
    _require(type(bindings) is BindingInventory, "BINDINGS")
    keys = {}
    locations = {}
    for d in bindings.declarations:
        budget.visit()
        keys[d.origin] = d
    pairs = set()
    for use in bindings.uses:
        budget.visit()
        declaration = keys[use.origin]
        pairs.add((use.service, declaration.key))
        locations[kind, use.service] = declaration
    if pairs:
        check_structure(bindings, expected=tuple(pairs), budget=budget)
    for _, key in pairs:
        budget.visit()
        _require(key == "CTM_DATABASE_URL", "UNSUPPORTED_INPUT")
    return locations


def _collect_duty_findings(
    raw: bytes, *, expected_digest: str, expected_revision: int, budget: VisitBudget,
    target: DutyTarget, source_revision: str, profiles: tuple[str, ...],
    reviewed: tuple[tuple[str, str, str], ...], observed: tuple[ObservedConsumer, ...],
    services: BindingInventory, cli: BindingInventory,
    finding_budget: FindingBudget | None = None,
) -> tuple[DutyFinding, ...]:
    """Offline comparison only. No login or activation decision.

    Supply independent reviewed (kind, command, duty) triples and an exhaustive
    observation including disabled consumers. Use separate service and CLI
    namespaces. The caller verifies entrypoints against approved evidence.
    Only CTM_DATABASE_URL is covered. Never infer duties from consumer names.
    """
    inv = parse_duty_inventory(raw, expected_digest=expected_digest,
                               expected_revision=expected_revision, budget=budget)
    return _process_inventory(
        inv, target=target, source_revision=source_revision, profiles=profiles, reviewed=reviewed,
        observed=observed, services=services, cli=cli, budget=budget,
        finding_budget=finding_budget,
    ).findings


@dataclass(frozen=True, slots=True, repr=False)
class _DutyResult:
    """Snapshot-local private keys. Only expose findings in diagnostics."""

    findings: tuple[DutyFinding, ...]
    _references: tuple[tuple[tuple[str, str], int], ...]

    def identity_refs(self, *, budget: VisitBudget):
        """Pass a detached dict to the identity collector without renumbering."""
        _require(type(budget) is VisitBudget, "BUDGET")
        refs = {}
        for key, number in self._references:
            budget.visit()
            refs[key] = number
        return refs


def _prepare_duties(
    raw: bytes, *, scope, plans, budget: VisitBudget,
    target: DutyTarget, source_revision: str, profiles: tuple[str, ...],
    reviewed: tuple[tuple[str, str, str], ...], observed: tuple[ObservedConsumer, ...],
    services: BindingInventory, cli: BindingInventory,
    finding_budget: FindingBudget | None = None,
):
    """Validate independent inputs once and return scope and duty result.

    Only this path supplies the validated scope to the future orchestrator.
    No preconstructed inventory or assertion of completeness is accepted.
    """
    # The scope module depends on this module's inventory parser.
    from .compose_scope import validate_expected_scope

    validated = validate_expected_scope(raw, scope=scope, plans=plans, budget=budget)
    result = _process_inventory(
        validated.inventory, target=target, source_revision=source_revision, profiles=profiles,
        reviewed=reviewed, observed=observed, services=services, cli=cli, budget=budget,
        finding_budget=finding_budget,
    )
    return validated, result


def _process_inventory(
    inv: DutyInventory, *, budget: VisitBudget,
    target: DutyTarget, source_revision: str, profiles: tuple[str, ...],
    reviewed: tuple[tuple[str, str, str], ...], observed: tuple[ObservedConsumer, ...],
    services: BindingInventory, cli: BindingInventory,
    finding_budget: FindingBudget | None = None,
) -> _DutyResult:
    """Private shared implementation. Call only after inventory validation."""
    _require(type(target) is DutyTarget and target == inv.target, "TARGET_DRIFT")
    _require(type(source_revision) is str and source_revision == inv.source_revision, "SOURCE_DRIFT")
    _require(type(profiles) is tuple and len(profiles) == len(inv.profiles), "PROFILE_DRIFT")
    for profile in profiles:
        budget.visit()
        _require(_label(profile), "PROFILE_DRIFT")
    _require(set(profiles) == set(inv.profiles), "PROFILE_DRIFT")
    _require(type(reviewed) is tuple and 0 < len(reviewed) <= MAX_ENTRIES, "POLICY")
    policy = set()
    for rule in reviewed:
        budget.visit()
        _require(type(rule) is tuple and len(rule) == 3 and all(_label(x) for x in rule), "POLICY")
        _require(rule[0] in ("service", "cli") and rule not in policy, "POLICY")
        policy.add(rule)
    _require(type(observed) is tuple and len(observed) <= MAX_ENTRIES, "OBSERVATIONS")
    bound = _bound_consumers("service", services, budget) | _bound_consumers("cli", cli, budget)
    if finding_budget is None:
        finding_budget = FindingBudget()
    _require(type(finding_budget) is FindingBudget, "FINDING_BUDGET")
    pending = []

    def record(code, key, path="", *, binding=False):
        budget.visit()
        # Reserve once here. Later conversion only adds stable references.
        finding_budget.reserve()
        pending.append((code, key, path, bound.get(key) if binding else None))

    expected = {}
    for entry in inv.entries:
        budget.visit()
        expected[entry.kind, entry.consumer] = entry
        if (entry.kind, entry.command, entry.duty) not in policy:
            record("UNKNOWN_DUTY", (entry.kind, entry.consumer))
    seen = set()
    for item in observed:
        budget.visit()
        _require(type(item) is ObservedConsumer, "OBSERVATION")
        key = item.kind, item.consumer
        if key in seen:
            record("AMBIGUOUS_DUTY", key)
        seen.add(key)
        entry = expected.get(key)
        if entry is None:
            record("UNKNOWN_DUTY", key)
            continue
        if item.command != entry.command or item.enabled != entry.enabled or not item.entrypoint_verified:
            record(DRIFT, key)
        for _ in item.paths:
            budget.visit()
        if entry.need == "unresolved":
            if item.enabled or item.paths or key in bound:
                record("UNRESOLVED_SOURCE", key, binding=True)
        elif entry.need == "forbidden":
            if key in bound:
                record("UNEXPECTED_DATABASE_BINDING", key, binding=True)
            for path in item.paths:
                record("UNEXPECTED_DATABASE_BINDING", key, path)
        else:
            for _ in entry.paths:
                budget.visit()
            for path in set(item.paths) - set(entry.paths):
                record("UNEXPECTED_DATABASE_BINDING", key, path)
            if entry.enabled and key not in bound:
                record("MISSING_DATABASE_BINDING", key)
            if entry.enabled:
                for path in set(entry.paths) - set(item.paths):
                    record("UNRESOLVED_SOURCE", key, path)
    for key in bound:
        budget.visit()
        if key not in expected:
            record("UNKNOWN_DUTY", key, binding=True)
        elif key not in seen:
            record(DRIFT, key, binding=True)
    for key, entry in expected.items():
        budget.visit()
        if key not in seen:
            record("MISSING_DATABASE_BINDING" if entry.enabled and entry.need == "required" else DRIFT, key)

    # Snapshot-local IDs. Unknown keys cannot renumber reviewed consumers.
    refs = _consumer_refs(expected, seen, bound, budget)
    documents = set()
    for declaration in bound.values():
        budget.visit()
        documents.add((declaration.origin.source, declaration.origin.document))
    sources = {doc: i for i, doc in enumerate(sorted(documents), 1)}
    findings = []
    for code, key, path, declaration in pending:
        budget.visit()
        source = line = column = 0
        if declaration is not None:
            source = sources[declaration.origin.source, declaration.origin.document]
            line, column = declaration.line, declaration.column
        findings.append(DutyFinding(code, key[0], refs[key], source, line, column, path))
    return _DutyResult(tuple(sorted(findings, key=DutyFinding._key)), tuple(refs.items()))


def _consumer_refs(expected, seen, bound, budget):
    """Use the same reviewed keys when correlating subsequent identity findings."""
    refs = {}
    for key in sorted(expected):
        budget.visit()
        refs[key] = len(refs) + 1
    for key in sorted((seen | bound.keys()) - expected.keys()):
        budget.visit()
        refs[key] = len(refs) + 1
    return refs


def check_duty_alignment(
    raw: bytes, *, expected_digest: str, expected_revision: int, budget: VisitBudget,
    target: DutyTarget, source_revision: str, profiles: tuple[str, ...],
    reviewed: tuple[tuple[str, str, str], ...], observed: tuple[ObservedConsumer, ...],
    services: BindingInventory, cli: BindingInventory,
) -> None:
    """Offline comparison only. No login or activation decision.

    Supply independent reviewed (kind, command, duty) triples and an exhaustive
    observation including disabled consumers. Use separate service and CLI
    namespaces. The caller verifies entrypoints against approved evidence.
    Only CTM_DATABASE_URL is covered. Never infer duties from consumer names.
    """
    findings = _collect_duty_findings(
        raw, expected_digest=expected_digest, expected_revision=expected_revision, budget=budget,
        target=target, source_revision=source_revision, profiles=profiles, reviewed=reviewed,
        observed=observed, services=services, cli=cli,
    )
    errors = {finding.code for finding in findings}
    for code in _PRIORITY:
        if code in errors:
            error = DutyError("ALIGNMENT", code)
            error.findings = tuple(c for c in _PRIORITY if c in errors)
            raise error
