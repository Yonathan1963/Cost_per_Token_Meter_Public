"""One document, one graph. Alias edges never copy their targets.

This stage records syntax, not effective configuration. Merge operands
are checked without flattening declarations. Treat all scalar and anchor data as private.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from .compose_source import Event, scan_source


class GraphError(ValueError):
    def __init__(self, code: str, *positions: tuple[int, int]):
        self.code = code
        self.positions = positions
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class Node:
    """IDs are tuple indices. Mapping children alternate key and value IDs."""

    id: int
    event: Event = field(repr=False)
    children: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Reference:
    use: int
    target: int


@dataclass(frozen=True, slots=True)
class SourceGraph:
    """Root ID is zero. Anchors are definition IDs in source order."""

    nodes: tuple[Node, ...]
    anchors: tuple[int, ...]
    references: tuple[Reference, ...]


MAX_GRAPH_VISITS = 100_000


class VisitBudget:
    """One counter per validation invocation, shared across its documents.

    Charge each node on construction and on the merge scan, each alias
    target link, each mapping key inspection, each resolved merge operand
    and each inspected sequence member. Freezing records and indexing IDs
    do not traverse graph edges. The scanner has separate per-file limits.
    """

    __slots__ = ("_used",)

    def __init__(self) -> None:
        self._used = 0

    @property
    def used(self) -> int:
        return self._used

    def ensure_available(self) -> None:
        """Reject exhausted budgets without consuming a visit."""
        if self._used >= MAX_GRAPH_VISITS:
            raise GraphError("GRAPH_VISIT_LIMIT")

    def visit(self) -> None:
        self.ensure_available()
        self._used += 1


def build_graph(raw: bytes, *, budget: VisitBudget | None = None) -> SourceGraph:
    """Scan once and link each alias to an earlier, complete definition.

    SourceError propagates unchanged. No caller-supplied event stream can
    bypass the scanner limits. Collections are closed in stack order.
    """
    if budget is None:
        budget = VisitBudget()
    budget.ensure_available()
    events = scan_source(raw)
    declared = {e.anchor for e in events if e.anchor is not None and e.kind != "AliasEvent"}
    definitions: dict[str, int] = {}
    starts: list[Event] = []
    children: list[list[int]] = []
    references = []
    stack = []
    active = set()
    for e in events:
        if e.kind in ("MappingEndEvent", "SequenceEndEvent"):
            active.remove(stack.pop())
            continue
        if e.kind not in ("ScalarEvent", "MappingStartEvent", "SequenceStartEvent", "AliasEvent"):
            continue
        budget.visit()
        index = len(starts)
        starts.append(e)
        children.append([])
        if stack:
            children[stack[-1]].append(index)
        name = e.anchor
        pos = e.line, e.column
        if e.kind == "AliasEvent":
            if name not in definitions:
                raise GraphError("FORWARD_ALIAS" if name in declared else "UNKNOWN_ALIAS", pos)
            budget.visit()
            target = definitions[name]
            if target in active:
                raise GraphError("CYCLIC_ALIAS", pos)
            references.append(Reference(index, target))
        elif name is not None:
            if name in definitions:
                first = starts[definitions[name]]
                raise GraphError("DUPLICATE_ANCHOR", (first.line, first.column), pos)
            definitions[name] = index
        if e.kind in ("MappingStartEvent", "SequenceStartEvent"):
            stack.append(index)
            active.add(index)
    nodes = tuple(Node(i, event, tuple(children[i])) for i, event in enumerate(starts))
    graph = SourceGraph(nodes, tuple(definitions.values()), tuple(references))
    _validate_merges(graph, budget)
    return graph


def _validate_merges(graph: SourceGraph, budget: VisitBudget) -> None:
    """Require a mapping or a nonempty sequence of mappings after alias lookup.

    Check every physical merge once, including nested and unused definitions.
    A sequence may be shared across merge sites. Validate its members once.
    No precedence decisions or expansion occur here.
    """
    nodes = graph.nodes
    targets = {ref.use: ref.target for ref in graph.references}
    checked: set[int] = set()
    for node in nodes:
        budget.visit()
        if node.event.kind != "MappingStartEvent":
            continue
        ids = node.children
        for offset in range(0, len(ids), 2):
            budget.visit()
            key = nodes[ids[offset]].event
            if not key.merge:
                continue
            use = ids[offset + 1]
            budget.visit()
            operand = nodes[targets.get(use, use)]
            if operand.event.kind == "MappingStartEvent":
                continue
            site = (key.line, key.column)
            event = nodes[use].event
            if operand.event.kind != "SequenceStartEvent":
                raise GraphError("MERGE_OPERAND", site, (event.line, event.column))
            if not operand.children:
                raise GraphError("EMPTY_MERGE", site, (event.line, event.column))
            if operand.id in checked:
                continue
            for item in operand.children:
                budget.visit()
                if nodes[targets.get(item, item)].event.kind != "MappingStartEvent":
                    bad = nodes[item].event
                    raise GraphError("MERGE_ELEMENT", site, (bad.line, bad.column))
            checked.add(operand.id)


def build_graphs(
    documents: Iterable[bytes], *, budget: VisitBudget | None = None
) -> tuple[SourceGraph, ...]:
    """Build all documents with one budget and document-local anchor scopes."""
    if budget is None:
        budget = VisitBudget()
    return tuple(build_graph(raw, budget=budget) for raw in documents)
