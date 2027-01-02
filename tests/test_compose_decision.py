import unittest
from dataclasses import FrozenInstanceError, replace
from itertools import permutations

from ctm.compose_decision import (
    MAX_FINDINGS,
    PRIORITY,
    DecisionError,
    DutyDecision,
    DutyFinding,
    FindingBudget,
    evaluate_duty_findings,
)
from ctm.compose_graph import GraphError, VisitBudget

CODES = (
    "DUTY_INVENTORY_DRIFT", "UNKNOWN_DUTY", "AMBIGUOUS_DUTY", "UNEXPECTED_DATABASE_BINDING",
    "MISSING_DATABASE_BINDING", "CROSS_DUTY_LOGIN", "UNRESOLVED_SOURCE",
)


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.b = VisitBudget()
        self.a = DutyFinding(CODES[5], "service", 2, 1, 4, 5, "pool", 1)

    def decide(self, *items, complete=False):
        return evaluate_duty_findings(items, budget=self.b, complete=complete)

    def test_contract(self):
        self.assertEqual(PRIORITY, CODES)

    def test_default(self):
        result = evaluate_duty_findings((), budget=self.b)
        self.assertEqual((result.status, result.primary), ("REJECT", CODES[6]))

    def test_complete(self):
        result = self.decide(complete=True)
        self.assertEqual((result.status, result.primary), ("OFFLINE_PASS", None))
        self.assertFalse(hasattr(result, "activate"))

    def test_every_code(self):
        for code in CODES:
            result = self.decide(DutyFinding(code), complete=True)
            self.assertEqual((result.status, result.primary), ("REJECT", code))

    def test_permutations(self):
        items = tuple(map(DutyFinding, CODES))
        for order in permutations(items):
            result = self.decide(*order)
            self.assertEqual(result.primary, CODES[0])
            self.assertEqual(result.findings, items)

    def test_incomplete_collision(self):
        result = self.decide(self.a, DutyFinding(CODES[6]))
        self.assertEqual(result.primary, CODES[5])
        self.assertFalse(result.complete)
        self.assertEqual(len(result.findings), 2)

    def test_duplicates(self):
        self.assertEqual(self.decide(self.a, self.a).findings, (self.a, self.a))
        self.assertEqual(self.b.used, 3)

    def test_conflict(self):
        items = tuple(replace(self.a, code=c) for c in CODES[3:5])
        self.assertEqual(self.decide(*reversed(items)).findings, items)

    def test_location(self):
        a = self.a
        items = (replace(a, kind="cli"), replace(a, consumer=1), a, replace(a, replica=2),
                 replace(a, path="raw"), replace(a, column=6), replace(a, line=7), replace(a, source=2))
        self.assertEqual(self.decide(*reversed(items)).findings, items)

    def test_frozen_finding(self):
        with self.assertRaises(FrozenInstanceError):
            self.a.consumer = 9

    def test_frozen_result(self):
        result = self.decide(self.a)
        with self.assertRaises(FrozenInstanceError):
            result.complete = True

    def test_code(self):
        for code in ("PASS", "GRAPH_VISIT_LIMIT", "unknown", None, [], True):
            with self.assertRaises(DecisionError):
                DutyFinding(code)

    def test_redaction(self):
        secret = "postgres://private:secret@invalid"
        for field in ("consumer", "source", "kind", "path", "code", "replica"):
            with self.assertRaises(DecisionError) as raised:
                replace(self.a, **{field: secret})
            self.assertNotIn(secret, repr(raised.exception))

    def test_kind(self):
        with self.assertRaises(DecisionError):
            replace(self.a, kind="global")

    def test_consumer(self):
        with self.assertRaises(DecisionError):
            replace(self.a, consumer=0)

    def test_global(self):
        with self.assertRaises(DecisionError):
            DutyFinding(CODES[0], path="pool")

    def test_position(self):
        for field in ("source", "line", "column"):
            with self.assertRaises(DecisionError):
                replace(self.a, **{field: 0})

    def test_bounds(self):
        for value in (-1, 2**31, True, 1.0, None):
            with self.assertRaises(DecisionError):
                replace(self.a, replica=value)

    def test_complete_type(self):
        with self.assertRaises(DecisionError):
            self.decide(complete=1)

    def test_tuple(self):
        with self.assertRaises(DecisionError):
            evaluate_duty_findings([], budget=self.b)

    def test_item(self):
        with self.assertRaises(DecisionError):
            self.decide(None)

    def test_direct(self):
        with self.assertRaises(DecisionError):
            DutyDecision(findings=(False,), complete=True, budget=self.b)

    def test_limit(self):
        self.decide(*((self.a,) * MAX_FINDINGS))
        with self.assertRaisesRegex(DecisionError, "^LIMIT$"):
            self.decide(*((self.a,) * (MAX_FINDINGS + 1)))

    def test_budget_type(self):
        with self.assertRaises(DecisionError):
            evaluate_duty_findings((), budget=None)

    def test_budget_boundary(self):
        for _ in range(100_000 - 3):
            self.b.visit()
        self.decide(self.a, self.a)
        self.assertEqual(self.b.used, 100_000)
        with self.assertRaises(GraphError) as raised:
            self.decide()
        self.assertEqual(raised.exception.code, "GRAPH_VISIT_LIMIT")

    def test_partial(self):
        for _ in range(100_000 - 2):
            self.b.visit()
        with self.assertRaises(GraphError):
            self.decide(self.a, self.a)
        self.assertEqual(evaluate_duty_findings((), budget=VisitBudget()).status, "REJECT")


class FindingBudgetTests(unittest.TestCase):
    def setUp(self):
        self.budget = FindingBudget()

    def fill(self, count):
        for _ in range(count):
            self.budget.reserve()

    def test_initial(self):
        self.assertEqual(MAX_FINDINGS, 4096)
        self.assertEqual(self.budget.used, 0)

    def test_single(self):
        self.assertIsNone(self.budget.reserve())
        self.assertEqual(self.budget.used, 1)

    def test_below(self):
        self.fill(4095)
        self.assertEqual(self.budget.used, 4095)

    def test_exact(self):
        self.fill(4096)
        self.assertEqual(self.budget.used, 4096)

    def test_overflow(self):
        self.fill(4096)
        with self.assertRaises(DecisionError) as caught:
            self.budget.reserve()
        self.assertEqual(caught.exception.args, ("LIMIT",))
        self.assertEqual(self.budget.used, 4096)

    def test_repeated_denial(self):
        self.fill(4096)
        for _ in range(3):
            with self.assertRaisesRegex(DecisionError, "^LIMIT$"):
                self.budget.reserve()
            self.assertEqual(self.budget.used, 4096)

    def test_isolation(self):
        other = FindingBudget()
        self.fill(4096)
        other.reserve()
        self.assertEqual((self.budget.used, other.used), (4096, 1))

    def test_fresh_after_denial(self):
        self.fill(4096)
        with self.assertRaises(DecisionError):
            self.budget.reserve()
        fresh = FindingBudget()
        self.assertEqual(fresh.used, 0)
        fresh.reserve()
        self.assertEqual((fresh.used, self.budget.used), (1, 4096))

    def test_visit_independence(self):
        visits = VisitBudget()
        self.fill(4096)
        self.assertEqual(visits.used, 0)
        visits.visit()
        self.assertEqual((visits.used, self.budget.used), (1, 4096))

    def test_exhausted_visits_independence(self):
        visits = VisitBudget()
        for _ in range(100000):
            visits.visit()
        with self.assertRaises(GraphError):
            visits.visit()
        self.budget.reserve()
        self.assertEqual((visits.used, self.budget.used), (100000, 1))
