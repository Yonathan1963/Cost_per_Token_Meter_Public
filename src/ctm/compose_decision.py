"""Offline duty findings only. Structural failures propagate outside this model.

The caller supplies supported findings and independently establishes coverage.
Opaque indices must be stable across permutations and assigned by the reviewer.
No deployment authority is represented here.
"""

from dataclasses import InitVar, dataclass

from .compose_graph import VisitBudget

PRIORITY = (
    "DUTY_INVENTORY_DRIFT",
    "UNKNOWN_DUTY",
    "AMBIGUOUS_DUTY",
    "UNEXPECTED_DATABASE_BINDING",
    "MISSING_DATABASE_BINDING",
    "CROSS_DUTY_LOGIN",
    "UNRESOLVED_SOURCE",
)
MAX_FINDINGS = 4096


class DecisionError(ValueError):
    """Fixed diagnostic for invalid model input."""


@dataclass(frozen=True, slots=True, repr=False)
class DutyFinding:
    """Zero denotes absent coordinates. Consumer and source are opaque indices."""

    code: str
    kind: str = "global"
    consumer: int = 0
    source: int = 0
    line: int = 0
    column: int = 0
    path: str = ""
    replica: int = 0

    def __post_init__(self):
        if type(self.code) is not str or self.code not in PRIORITY:
            raise DecisionError("CODE")
        if type(self.kind) is not str or self.kind not in ("global", "cli", "service"):
            raise DecisionError("KIND")
        if type(self.path) is not str or self.path not in ("", "pool", "raw"):
            raise DecisionError("PATH")
        for value in (self.consumer, self.source, self.line, self.column, self.replica):
            if type(value) is not int or not 0 <= value <= 2_147_483_647:
                raise DecisionError("INDEX")
        if (self.kind == "global") != (self.consumer == 0):
            raise DecisionError("CONSUMER")
        if not self.consumer and (self.path or self.replica):
            raise DecisionError("SCOPE")
        if bool(self.line) != bool(self.column) or (self.line and not self.source):
            raise DecisionError("POSITION")

    def _key(self):
        return (PRIORITY.index(self.code), self.kind, self.consumer, self.source,
                self.line, self.column, self.path, self.replica)


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class DutyDecision:
    """Keep repeated observations. Coverage indicates input completeness only."""

    findings: tuple[DutyFinding, ...]
    complete: bool
    budget: InitVar[VisitBudget]

    def __post_init__(self, budget):
        if type(budget) is not VisitBudget:
            raise DecisionError("BUDGET")
        if type(self.complete) is not bool or type(self.findings) is not tuple:
            raise DecisionError("INPUT")
        if len(self.findings) > MAX_FINDINGS:
            raise DecisionError("LIMIT")
        budget.visit()
        for item in self.findings:
            budget.visit()
            if type(item) is not DutyFinding:
                raise DecisionError("FINDING")
        ordered = tuple(sorted(self.findings, key=DutyFinding._key))
        object.__setattr__(self, "findings", ordered)

    @property
    def primary(self) -> str | None:
        if self.findings:
            return self.findings[0].code
        return None if self.complete else "UNRESOLVED_SOURCE"

    @property
    def status(self) -> str:
        return "REJECT" if self.primary else "OFFLINE_PASS"


def evaluate_duty_findings(
    findings: tuple[DutyFinding, ...], *, budget: VisitBudget, complete: bool = False
) -> DutyDecision:
    """One visit for evaluation plus one per supplied finding, including repeats.

    Incomplete coverage blocks success even without a specific finding.
    Keep the coverage flag separate to avoid inventing a source location.
    """
    return DutyDecision(findings=findings, complete=complete, budget=budget)


class FindingBudget:
    """Reserve each finding once per evaluation, before recording it.

    A pending record already owns its reservation. Materializing, sorting
    or forwarding it must not reserve again. Repeats count separately.
    """

    __slots__ = ("_used",)

    def __init__(self) -> None:
        self._used = 0

    @property
    def used(self) -> int:
        return self._used

    def reserve(self) -> None:
        if self._used >= MAX_FINDINGS:
            raise DecisionError("LIMIT")
        self._used += 1
