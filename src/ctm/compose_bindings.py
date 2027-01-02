"""Structural provenance within one frozen, independently inventoried input set.

Decision: identify an assignment by source, document and key/entry node.
Equal values can belong to independent declarations. Multiple reference
paths can reach one declaration. Keep positions as evidence and retain
every use in order. Never store connection values in these records.

Source labels must be checked against trusted inventory by the caller.
Document numbers and positions start at one, graph node IDs at zero.
IDs are local to the snapshot. No precedence or effective login is inferred.
"""

import re
from dataclasses import dataclass, field

from .compose_graph import SourceGraph, VisitBudget


class BindingError(ValueError):
    """Fixed diagnostic independent of the supplied configuration."""


def _position(line: int, column: int) -> None:
    if type(line) is not int or type(column) is not int or min(line, column) < 1:
        raise BindingError("POSITION")


def _records(items: tuple, kind: type) -> None:
    if type(items) is not tuple or any(type(item) is not kind for item in items):
        raise BindingError("RECORDS")


@dataclass(frozen=True, slots=True)
class Origin:
    source: str = field(repr=False)
    document: int
    node: int

    def __post_init__(self) -> None:
        if type(self.source) is not str or not re.fullmatch("[a-z][a-z0-9_]{0,62}", self.source):
            raise BindingError("SOURCE")
        if type(self.document) is not int or self.document < 1:
            raise BindingError("DOCUMENT")
        if type(self.node) is not int or self.node < 0:
            raise BindingError("NODE")


@dataclass(frozen=True, slots=True)
class Declaration:
    origin: Origin
    key: str = field(repr=False)
    line: int
    column: int
    has_dollar: bool

    def __post_init__(self) -> None:
        if type(self.origin) is not Origin:
            raise BindingError("ORIGIN")
        if type(self.key) is not str or not re.fullmatch("[A-Za-z_][A-Za-z0-9_]*", self.key):
            raise BindingError("KEY")
        _position(self.line, self.column)
        if type(self.has_dollar) is not bool:
            raise BindingError("DOLLAR_FLAG")


@dataclass(frozen=True, slots=True)
class ReferenceStep:
    """One alias edge in the declaration's document, from use to definition."""

    scope: str
    line: int
    column: int
    anchor_line: int
    anchor_column: int

    def __post_init__(self) -> None:
        if type(self.scope) is not str or self.scope not in ("service", "environment"):
            raise BindingError("SCOPE")
        _position(self.line, self.column)
        _position(self.anchor_line, self.anchor_column)
        if (self.anchor_line, self.anchor_column) >= (self.line, self.column):
            raise BindingError("REFERENCE_ORDER")


@dataclass(frozen=True, slots=True)
class BindingUse:
    service: str = field(repr=False)
    origin: Origin
    path: tuple[ReferenceStep, ...]
    overlap: bool = False

    def __post_init__(self) -> None:
        if type(self.service) is not str or not re.fullmatch(r"[a-zA-Z0-9._-]+", self.service):
            raise BindingError("SERVICE")
        if type(self.origin) is not Origin:
            raise BindingError("ORIGIN")
        _records(self.path, ReferenceStep)
        if type(self.overlap) is not bool:
            raise BindingError("OVERLAP")


@dataclass(frozen=True, slots=True)
class BindingInventory:
    """A declaration may be unused. Every use requires a known origin."""

    declarations: tuple[Declaration, ...]
    uses: tuple[BindingUse, ...]

    def __post_init__(self) -> None:
        _records(self.declarations, Declaration)
        _records(self.uses, BindingUse)
        origins = {d.origin for d in self.declarations}
        if len(origins) != len(self.declarations):
            raise BindingError("DUPLICATE_ORIGIN")
        if any(use.origin not in origins for use in self.uses):
            raise BindingError("UNKNOWN_ORIGIN")


def extract_environment(
    graph: SourceGraph, node: int, *, source: str, document: int, budget: VisitBudget
) -> tuple[Declaration, ...]:
    """Collect direct CTM_DATABASE_URL assignments from one environment node.

    The caller supplies the graph's shared budget and trusted source label.
    Preserve repeated list entries. The key node identifies mapping origins,
    the complete item node identifies sequence origins. Never expand values.
    Reject unresolved graph references until the path traversal stage.
    """
    Origin(source, document, node)
    if node >= len(graph.nodes):
        raise BindingError("NODE")

    def read(index):
        budget.visit()
        return graph.nodes[index]

    return _direct(read, read(node), source, document)


def _direct(read, container, source, document, *, follow_merges=False):
    kind = container.event.kind
    if kind not in ("MappingStartEvent", "SequenceStartEvent"):
        raise BindingError("ENVIRONMENT_SHAPE")
    mapping = kind == "MappingStartEvent"
    children = container.children
    result = []
    for offset in range(0, len(children), 2 if mapping else 1):
        item = read(children[offset])
        event = item.event
        if event.merge and follow_merges:
            continue
        if event.merge or event.kind == "AliasEvent":
            raise BindingError("REFERENCE_REQUIRED")
        if event.kind != "ScalarEvent":
            raise BindingError("ENTRY_SHAPE")
        if mapping:
            key = event.value
            val = read(children[offset + 1]).event
            if val.kind == "AliasEvent":
                raise BindingError("REFERENCE_REQUIRED")
            if val.kind != "ScalarEvent":
                raise BindingError("VALUE_SHAPE")
            value = val.value
            if val.style is None and value in ("", "~", "null", "Null", "NULL"):
                raise BindingError("NULL_VALUE")
        else:
            key, separator, value = event.value.partition("=")
            if not separator:
                raise BindingError("IMPLICIT_VALUE")
        if not re.fullmatch("[A-Za-z_][A-Za-z0-9_]*", key):
            raise BindingError("KEY")
        if key != "CTM_DATABASE_URL":
            continue
        if not value.strip():
            raise BindingError("EMPTY_VALUE")
        origin = Origin(source, document, item.id)
        result.append(Declaration(origin, key, event.line, event.column, "$" in value))
    return tuple(result)


def trace_bindings(
    graph: SourceGraph, *, source: str, document: int, budget: VisitBudget
) -> tuple[tuple[Declaration, BindingUse], ...]:
    """Trace service environments on a validated graph using its build budget.

    Return every occurrence in traversal order. Overlap marks a service
    merge alongside a local environment. It does not select a winner.
    Sequence merge operands and environment lists have different roles.
    """
    Origin(source, document, 0)
    targets = {}
    for ref in graph.references:
        budget.visit()
        targets[ref.use] = ref.target

    def read(index):
        budget.visit()
        return graph.nodes[index]

    def pairs(node):
        if node.event.kind != "MappingStartEvent":
            raise BindingError("MAPPING_REQUIRED")
        for i in range(0, len(node.children), 2):
            yield read(node.children[i]).event, node.children[i + 1]

    pending = []
    for key, value in pairs(read(0)):
        if key.merge:
            raise BindingError("ROOT_MERGE")
        if key.value != "services":
            continue
        for name, body in pairs(read(value)):
            if name.merge or not re.fullmatch(r"[a-zA-Z0-9._-]+", name.value):
                raise BindingError("SERVICE")
            pending.append((body, name.value, "service", (), False, False))
    pending.reverse()
    found = []
    while pending:
        index, service, scope, path, overlap, merge = pending.pop()
        node = read(index)
        event = node.event
        if event.kind == "AliasEvent":
            node = read(targets[index])
            anchor = node.event
            for _ in path:
                budget.visit()
            path = (*path, ReferenceStep(scope, event.line, event.column, anchor.line, anchor.column))
        if merge and node.event.kind == "SequenceStartEvent":
            for child in reversed(node.children):
                budget.visit()
                pending.append((child, service, scope, path, overlap, True))
            continue
        if scope == "environment":
            for decl in _direct(read, node, source, document, follow_merges=True):
                for _ in path:
                    budget.visit()
                found.append((decl, BindingUse(service, decl.origin, path, overlap)))
            if node.event.kind == "SequenceStartEvent":
                continue
        fields = list(pairs(node))
        local = scope == "service" and any(k.value == "environment" for k, _ in fields)
        for key, child in reversed(fields):
            if key.merge:
                pending.append((child, service, scope, path, overlap or local, True))
            elif scope == "service" and key.value == "environment":
                pending.append((child, service, "environment", path, overlap, False))
    return tuple(found)


def consolidate_bindings(
    occurrences: tuple[tuple[Declaration, BindingUse], ...], *, budget: VisitBudget
) -> BindingInventory:
    """Group only by assignment identity within one trusted snapshot.

    Preserve first-seen declaration order and all uses, including identical
    occurrences. Charge each input pair once without walking paths again.
    """
    if type(occurrences) is not tuple:
        raise BindingError("OCCURRENCES")
    declarations = {}
    uses = []
    for pair in occurrences:
        budget.visit()
        if type(pair) is not tuple or len(pair) != 2:
            raise BindingError("OCCURRENCE")
        declaration, use = pair
        if type(declaration) is not Declaration or type(use) is not BindingUse:
            raise BindingError("OCCURRENCE")
        origin = declaration.origin
        if use.origin != origin:
            raise BindingError("ORIGIN_MISMATCH")
        if declarations.setdefault(origin, declaration) != declaration:
            raise BindingError("INCONSISTENT_DECLARATION")
        uses.append(use)
    return BindingInventory(tuple(declarations.values()), tuple(uses))


def classify_overlaps(inventory: BindingInventory, *, budget: VisitBudget) -> tuple[str, ...]:
    """One structural label per use in original order, with no precedence.

    Compare overlapping service-merge paths with unmarked candidates for
    the same source, document, service and key. A local environment can
    contain only unrelated settings, leaving no candidate for this key.
    Charge one visit per declaration and two per use.
    """
    if type(inventory) is not BindingInventory:
        raise BindingError("INVENTORY")
    keys = {}
    for declaration in inventory.declarations:
        budget.visit()
        keys[declaration.origin] = declaration.key

    def group(use):
        origin = use.origin
        return origin.source, origin.document, use.service, keys[origin]

    candidates = {}
    for use in inventory.uses:
        budget.visit()
        if not use.overlap:
            candidates.setdefault(group(use), set()).add(use.origin)

    labels = []
    for use in inventory.uses:
        budget.visit()
        origins = candidates.get(group(use))
        if not use.overlap:
            label = "CANDIDATE"
        elif not origins:
            label = "NO_CANDIDATE"
        elif use.origin not in origins:
            label = "DISTINCT_ORIGIN"
        elif len(origins) == 1:
            label = "SAME_ORIGIN"
        else:
            label = "MIXED_ORIGINS"
        labels.append(label)
    return tuple(labels)


def check_structure(
    inventory: BindingInventory,
    *,
    expected: tuple[tuple[str, str], ...],
    budget: VisitBudget,
) -> None:
    """Require one assignment origin per independently expected (service, key).

    Check one snapshot. Recompute overlap evidence internally. Distinct
    origins take priority over unresolved overlaps regardless of input order.
    Unused declarations are not service assignments. Success says nothing
    about interpolation, duty separation or the effective database login.
    """
    if type(expected) is not tuple or not expected:
        raise BindingError("EXPECTED_BINDINGS")
    required = set()
    for pair in expected:
        budget.visit()
        if type(pair) is not tuple or len(pair) != 2:
            raise BindingError("EXPECTED_BINDINGS")
        service, key = pair
        if (
            type(service) is not str
            or not re.fullmatch(r"[a-zA-Z0-9._-]+", service)
            or type(key) is not str
            or not re.fullmatch("[A-Za-z_][A-Za-z0-9_]*", key)
            or pair in required
        ):
            raise BindingError("EXPECTED_BINDINGS")
        required.add(pair)

    labels = classify_overlaps(inventory, budget=budget)
    keys = {}
    for declaration in inventory.declarations:
        budget.visit()
        keys[declaration.origin] = declaration.key
    assignments = {}
    unresolved = False
    multiple = False
    for use, label in zip(inventory.uses, labels, strict=True):
        budget.visit()
        binding = use.service, keys[use.origin]
        if assignments.setdefault(binding, use.origin) != use.origin:
            multiple = True
        if label not in ("CANDIDATE", "SAME_ORIGIN"):
            unresolved = True
    if multiple:
        raise BindingError("MULTIPLE_BINDINGS")
    if unresolved:
        raise BindingError("UNRESOLVED_OVERLAP")
    if assignments.keys() - required:
        raise BindingError("UNEXPECTED_BINDING")
    if required - assignments.keys():
        raise BindingError("MISSING_BINDING")
