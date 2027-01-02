"""Offline unit controls for the proposed classifier, no service fixtures."""

import unittest
from dataclasses import fields, replace
from itertools import combinations

from ctm import bootstrap_models as m
from ctm.bootstrap_provisioning import Review, assess_provisioning

Y, N, U, M = m.Fact.YES, m.Fact.NO, m.Fact.UNKNOWN, m.Fact.MISSING
P = m.Provision


def label(value):
    return m.Label(value=value)


class ProvisioningTests(unittest.TestCase):
    def setUp(self):
        scope = m.Scope(
            cluster=label("cl"),
            database=label("db"),
            schema=label("schema"),
            volume=label("disk"),
            installation=label("install"),
            expected_revision=0,
        )
        b = m.Binding(
            scope=scope,
            operation=m.OperationId(value="op"),
            approval=m.ApprovalId(value="grant"),
            executor=label("login"),
            purpose=m.Purpose.PROVISION,
        )
        self.r = Review(
            attempt=m.RequestId(value="attempt"),
            issuer=label("issuer"),
            role=label("role"),
            continuity=Y,
            complete=Y,
        )
        self.f = m.Evidence(
            request=m.Request(attempt=self.r.attempt, binding=b),
            authority=m.Authority(
                binding=b, issuer=label("issuer"), origin_verified=Y, start=10, end=20
            ),
            inventory=m.Inventory(
                observed=scope,
                fresh_attested=Y,
                legacy=N,
                prior_initialization=N,
                lockout=N,
                marker_present=N,
            ),
            execution=m.Execution(
                login=label("login"),
                effective_role=label("role"),
                authenticated=Y,
                correct_duty=Y,
                current_writer=Y,
                coherent_history=Y,
                current_fence=Y,
                ledger_compatible=Y,
                exclusive_control=Y,
                approval_unused=Y,
                operation_unused=Y,
                outcome_resolved=Y,
                inputs_unchanged=Y,
            ),
            policy=m.Policy(
                reviewed=Y,
                issuer_allowed=Y,
                executor_allowed=Y,
                not_revoked=Y,
                clock_trusted=Y,
                earliest=10,
                latest=19,
                limits_present=Y,
                within_limits=Y,
            ),
        )

    def check(self, expected, **changes):
        f = self.f
        for part, values in changes.items():
            f = replace(f, **{part: replace(getattr(f, part), **values)})
        self.assertIs(assess_provisioning(f, self.r), expected)

    def test_clean(self):
        self.check(P.P9)
        self.assertEqual(P.P9.value, "CHECK_RESERVATION")

    def test_gaps(self):
        for gap in m.Gap:
            for part, result in (
                ("execution", P.P1),
                ("inventory", P.P4),
                ("policy", P.P4),
                ("authority", P.P5),
            ):
                self.assertIs(
                    assess_provisioning(replace(self.f, **{part: gap}), self.r), result
                )
        self.assertIs(assess_provisioning(None, self.r), P.P1)
        self.assertIs(assess_provisioning(self.f, None), P.P2)

    def test_each_fact(self):
        groups = {
            P.P1: "authenticated correct_duty",
            P.P2: "current_writer coherent_history current_fence ledger_compatible continuity",
            P.P3: "marker_present prior_initialization lockout legacy",
            P.P4: "fresh_attested exclusive_control reviewed limits_present complete",
            P.P5: "origin_verified issuer_allowed executor_allowed inputs_unchanged",
            P.P6: "not_revoked",
            P.P7: "clock_trusted within_limits",
            P.P8: "operation_unused approval_unused outcome_resolved",
        }
        expected = {k: v for v, keys in groups.items() for k in keys.split()}
        seen = set()
        for part in ("inventory", "authority", "execution", "policy", "review"):
            obj = self.r if part == "review" else getattr(self.f, part)
            for field in fields(obj):
                if field.type is not m.Fact:
                    continue
                key = field.name
                seen.add(key)
                for value in (U, M, Y if expected[key] is P.P3 else N):
                    with self.subTest(key=key, value=value):
                        code = expected[key]
                        if code is P.P3 and value is not Y:
                            code = P.P4
                        if part == "review":
                            self.assertIs(
                                assess_provisioning(
                                    self.f, replace(obj, **{key: value})
                                ),
                                code,
                            )
                        else:
                            self.check(code, **{part: {key: value}})
        self.assertEqual(seen, set(expected))

    def test_pairs_both_orders(self):
        faults = [
            (P.P1, "execution", "correct_duty", N),
            (P.P2, "execution", "current_writer", U),
            (P.P3, "inventory", "marker_present", Y),
            (P.P4, "policy", "reviewed", M),
            (P.P5, "authority", "origin_verified", N),
            (P.P6, "policy", "not_revoked", U),
            (P.P7, "policy", "latest", 20),
            (P.P8, "execution", "approval_unused", N),
        ]
        for a, b in combinations(faults, 2):
            for order in ((a, b), (b, a)):
                f = self.f
                for _, part, k, v in order:
                    f = replace(f, **{part: replace(getattr(f, part), **{k: v})})
                self.assertIs(assess_provisioning(f, self.r), a[0])

    def test_time(self):
        for lo, hi in [(10, 10), (19, 19), (10, 19)]:
            self.check(P.P9, policy={"earliest": lo, "latest": hi})
        for lo, hi in [
            (9, 10),
            (10, 20),
            (20, 21),
            (11, 10),
            (m.Gap.UNKNOWN, 12),
            (12, m.Gap.MISSING),
        ]:
            self.check(P.P7, policy={"earliest": lo, "latest": hi})
        for end in (9, 10):
            self.check(P.P7, authority={"end": end})

    def test_scope(self):
        scope = self.f.inventory.observed
        for field in fields(scope):
            value = 1 if field.name == "expected_revision" else label("other")
            self.check(
                P.P5, inventory={"observed": replace(scope, **{field.name: value})}
            )

    def test_binding(self):
        b = self.f.request.binding
        for change in (
            {"operation": m.OperationId(value="changed")},
            {"approval": m.ApprovalId(value="changed")},
            {"purpose": m.Purpose.LOOKUP},
            {"executor": label("other")},
            {"scope": replace(b.scope, expected_revision=1)},
        ):
            self.check(P.P5, authority={"binding": replace(b, **change)})
        wrong = replace(b, purpose=m.Purpose.INITIALIZE)
        self.check(P.P5, request={"binding": wrong}, authority={"binding": wrong})
        self.check(P.P5, execution={"login": label("wrong")})
        self.check(P.P5, execution={"effective_role": label("owner")})
        self.check(P.P5, authority={"issuer": label("other")})

    def test_attempt_change(self):
        attempt = m.RequestId(value="second")
        self.check(P.P5, request={"attempt": attempt})
        f = replace(
            self.f,
            request=replace(self.f.request, attempt=attempt),
            execution=replace(self.f.execution, operation_unused=N),
        )
        self.assertIs(assess_provisioning(f, replace(self.r, attempt=attempt)), P.P8)

    def test_residual(self):
        self.check(P.P6, inventory={"marker_present": U}, policy={"not_revoked": M})
        self.check(P.P8, inventory={"lockout": M}, execution={"operation_unused": U})
        self.check(P.P4, inventory={"legacy": U})

    def test_marker_before_approval(self):
        f = replace(
            self.f,
            inventory=replace(self.f.inventory, marker_present=Y),
            policy=m.Gap.MISSING,
            authority=m.Gap.MISSING,
        )
        self.assertIs(assess_provisioning(f, self.r), P.P3)
        self.assertIs(assess_provisioning(f, replace(self.r, continuity=U)), P.P2)

    def test_recheck(self):
        self.check(P.P9)
        self.check(P.P2, execution={"ledger_compatible": M})
        self.check(P.P6, policy={"not_revoked": N})
        self.check(P.P9)
