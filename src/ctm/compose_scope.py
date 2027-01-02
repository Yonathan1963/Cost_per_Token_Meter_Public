"""Offline agreement of separately reviewed deployment inputs.

Supply the scope and identity plans from protected sources independent of
observations. This module cannot establish provenance or authorize activation.
"""

import re
from dataclasses import dataclass, replace

from .compose_duties import DutyInventory, parse_duty_inventory
from .compose_graph import VisitBudget
from .compose_identity import IdentityExpectation

MAX_REPLICAS = 4096


class ScopeError(ValueError):
    """Fixed scope diagnostics without raw identifiers."""


def _require(ok, code):
    if not ok:
        raise ScopeError(code)


def _label(value):
    return type(value) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}", value) is not None


@dataclass(frozen=True, slots=True, repr=False, order=True)
class ExpectedReplica:
    """One independently required database identity slot."""

    kind: str
    consumer: str
    replica: str

    def __post_init__(self):
        _require(type(self.kind) is str and self.kind in ("service", "cli"), "KIND")
        _require(_label(self.consumer) and _label(self.replica), "REPLICA")


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class ExpectedScope:
    """Review all consumers, including disabled ones, and pin the exact inventory bytes."""

    reviewed: DutyInventory
    inventory_digest: str
    cluster_id: str
    capture: str
    replicas: tuple[ExpectedReplica, ...]
    confirmed_empty: bool = False

    def __post_init__(self):
        _require(type(self.reviewed) is DutyInventory, "REVIEW")
        pin = self.inventory_digest
        _require(type(pin) is str and re.fullmatch("[0-9a-f]{64}", pin), "DIGEST")
        _require(_label(self.cluster_id) and _label(self.capture), "CONTEXT")
        _require(type(self.confirmed_empty) is bool, "EMPTY_FLAG")
        _require(type(self.replicas) is tuple and len(self.replicas) <= MAX_REPLICAS, "REPLICAS")
        _require(all(type(r) is ExpectedReplica for r in self.replicas), "REPLICA")


@dataclass(frozen=True, slots=True, repr=False, init=False)
class ValidatedScope:
    """Computed summary, never a caller assertion of trust or execution success."""

    inventory: DutyInventory
    inventory_digest: str
    cluster_id: str
    capture: str
    plans: tuple[IdentityExpectation, ...]

    def __init__(self, raw, *, scope, plans, budget):
        inventory, ordered = _validate(raw, scope, plans, budget)
        object.__setattr__(self, "inventory", inventory)
        object.__setattr__(self, "inventory_digest", scope.inventory_digest)
        object.__setattr__(self, "cluster_id", scope.cluster_id)
        object.__setattr__(self, "capture", scope.capture)
        object.__setattr__(self, "plans", ordered)


def _entries(inventory, budget):
    entries = {}
    for entry in inventory.entries:
        budget.visit()
        for _ in entry.paths:
            budget.visit()
        entries[entry.kind, entry.consumer] = replace(entry, paths=tuple(sorted(entry.paths)))
    return entries


def _validate(raw, scope, plans, budget):
    _require(type(scope) is ExpectedScope and type(budget) is VisitBudget, "INPUT")
    _require(type(plans) is tuple and len(plans) <= MAX_REPLICAS, "PLANS")
    reviewed = scope.reviewed
    inv = parse_duty_inventory(raw, expected_digest=scope.inventory_digest,
                               expected_revision=reviewed.revision, budget=budget)
    _require(inv.target == reviewed.target, "TARGET")
    _require(inv.source_revision == reviewed.source_revision, "SOURCE_REVISION")
    for _ in reviewed.profiles:
        budget.visit()
    _require(set(inv.profiles) == set(reviewed.profiles), "PROFILES")
    entries = _entries(inv, budget)
    _require(entries == _entries(reviewed, budget), "CONSUMERS")
    required = {}
    for key, entry in entries.items():
        budget.visit()
        _require(not entry.enabled or entry.need != "unresolved", "UNRESOLVED_SOURCE")
        if entry.enabled and entry.need == "required":
            required[key] = entry
    slots = set()
    covered = set()
    for slot in scope.replicas:
        budget.visit()
        _require(slot not in slots, "DUPLICATE_REPLICA")
        slots.add(slot)
        covered.add((slot.kind, slot.consumer))
    _require(covered == required.keys(), "REPLICA_COVERAGE")
    _require(scope.confirmed_empty == (not required), "EMPTY_SCOPE")
    indexed = {}
    for plan in plans:
        budget.visit()
        _require(type(plan) is IdentityExpectation, "PLAN")
        r = plan.resolved
        slot = ExpectedReplica(r.kind, r.consumer, r.replica)
        _require(slot not in indexed, "DUPLICATE_PLAN")
        indexed[slot] = plan
    _require(indexed.keys() == slots, "PLAN_COVERAGE")
    ordered = []
    for slot in sorted(slots):
        budget.visit()
        plan = indexed[slot]
        r = plan.resolved
        entry = required[slot.kind, slot.consumer]
        _require(r.target == inv.target and plan.catalog.cluster_id == scope.cluster_id, "TARGET")
        _require(r.revision == inv.revision and r.inventory_digest == scope.inventory_digest, "INVENTORY")
        _require(r.capture == scope.capture, "CAPTURE")
        _require(r.duty == entry.duty and r.identity_ref == entry.identity_ref, "ASSIGNMENT")
        for _ in plan.paths:
            budget.visit()
        paths = tuple(sorted(plan.paths, key=lambda rule: rule.path))
        _require(tuple(rule.path for rule in paths) == entry.paths, "PATHS")
        ordered.append(replace(plan, paths=paths))
    return inv, tuple(ordered)


def validate_expected_scope(
    raw: bytes, *, scope: ExpectedScope, plans: tuple[IdentityExpectation, ...], budget: VisitBudget
) -> ValidatedScope:
    """Parse once. Preserve inventory and graph errors. No observations enter this check."""
    return ValidatedScope(raw, scope=scope, plans=plans, budget=budget)
