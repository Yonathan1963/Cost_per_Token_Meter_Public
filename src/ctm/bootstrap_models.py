"""Proposed offline bootstrap vocabulary. No verification or execution authority.

Only non-secret labels belong here. Adapters must reject duplicate fields
before construction. Structural validity never authenticates the source.
"""

import re
from dataclasses import dataclass, fields
from enum import Enum, unique


class ModelError(ValueError):
    """Fixed diagnostics without input values."""


@unique
class Fact(Enum):
    MISSING = "missing"
    UNKNOWN = "unknown"
    NO = "no"
    YES = "yes"

    def __bool__(self):
        raise ModelError("EXPLICIT_FACT_REQUIRED")


@unique
class Gap(Enum):
    MISSING = "missing"
    UNKNOWN = "unknown"

    def __bool__(self):
        raise ModelError("EXPLICIT_GAP_REQUIRED")


@unique
class Provision(Enum):
    P1 = "DENY_CALLER"
    P2 = "HOLD_SCOPE"
    P3 = "NO_FRESH_PATH"
    P4 = "DENY_EVIDENCE"
    P5 = "DENY_BINDING"
    P6 = "DENY_REVOCATION"
    P7 = "DENY_TIME"
    P8 = "STATUS_ONLY"
    P9 = "CHECK_RESERVATION"


@unique
class Serving(Enum):
    S1 = "STATUS_UNAVAILABLE"
    S2 = "INCOMPATIBLE"
    S3 = "RECONCILE"
    S4 = "NOT_INITIALIZED"
    S5 = "READY"
    S6 = "UNREADY"


class Purpose(Enum):
    PROVISION = "provision"
    INITIALIZE = "initialize"
    LOOKUP = "lookup"


class State(Enum):
    PENDING = "pending"
    INITIALIZED = "initialized"


class NoMarker(Enum):
    ABSENT = "authoritative_absence"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class _Record:
    def __post_init__(self):
        for field in fields(self):
            allowed = getattr(field.type, "__args__", (field.type,))
            if type(getattr(self, field.name)) not in allowed:
                raise ModelError("FIELD_TYPE")


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Label(_Record):
    value: str

    def __post_init__(self):
        _Record.__post_init__(self)
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}", self.value):
            raise ModelError("LABEL")


class RequestId(Label):
    __slots__ = ()


class OperationId(Label):
    __slots__ = ()


class ApprovalId(Label):
    __slots__ = ()


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Scope(_Record):
    cluster: Label
    database: Label
    schema: Label
    volume: Label
    installation: Label
    expected_revision: int

    def __post_init__(self):
        _Record.__post_init__(self)
        if self.expected_revision < 0:
            raise ModelError("EXPECTED_REVISION")


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Binding(_Record):
    scope: Scope
    operation: OperationId
    approval: ApprovalId
    executor: Label
    purpose: Purpose


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Request(_Record):
    attempt: RequestId
    binding: Binding


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Authority(_Record):
    """Synthetic integer ticks. Interval eligibility belongs to P7."""

    binding: Binding
    issuer: Label
    origin_verified: Fact
    start: int
    end: int


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Inventory(_Record):
    observed: Scope
    fresh_attested: Fact
    legacy: Fact
    prior_initialization: Fact
    lockout: Fact
    marker_present: Fact


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Execution(_Record):
    login: Label
    effective_role: Label
    authenticated: Fact
    correct_duty: Fact
    current_writer: Fact
    coherent_history: Fact
    current_fence: Fact
    ledger_compatible: Fact
    exclusive_control: Fact
    approval_unused: Fact
    operation_unused: Fact
    outcome_resolved: Fact
    inputs_unchanged: Fact


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Policy(_Record):
    reviewed: Fact
    issuer_allowed: Fact
    executor_allowed: Fact
    not_revoked: Fact
    clock_trusted: Fact
    earliest: int | Gap
    latest: int | Gap
    limits_present: Fact
    within_limits: Fact


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Evidence(_Record):
    request: Request
    authority: Authority | Gap
    inventory: Inventory | Gap
    execution: Execution | Gap
    policy: Policy | Gap


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Present(_Record):
    lifecycle_version: int
    revision: int
    state: State

    def __post_init__(self):
        _Record.__post_init__(self)
        if self.revision < 1:
            raise ModelError("MARKER_REVISION")


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Projection(_Record):
    projection_version: int
    schema_version: int
    generation: int
    history_coherent: Fact
    writer_current: Fact
    status_current: Fact
    revision_consistent: Fact
    marker: Present | NoMarker


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Probe(_Record):
    projection: Projection | Gap
    dependencies_healthy: Fact
    process_healthy: Fact
    responsive: Fact


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Deployment(_Record):
    bootstrap_binding_absent: Fact
