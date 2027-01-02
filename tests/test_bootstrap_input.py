"""Offline unit controls for the proposed classifier, no service fixtures."""

import unittest
from dataclasses import replace

from ctm import bootstrap_models as m
from ctm.bootstrap_input import assess_input, parse_request
from ctm.bootstrap_provisioning import Review

Y, N, U, M = m.Fact.YES, m.Fact.NO, m.Fact.UNKNOWN, m.Fact.MISSING
P = m.Provision


def label(value):
    return m.Label(value=value)


class InputTests(unittest.TestCase):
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

        self.raw = tuple(dict(
            request="attempt", operation="op", approval="grant", purpose="PROVISION",
            executor="login", cluster="cl", database="db", schema="schema",
            volume="disk", installation="install", revision=0,
        ).items())
        self.args = dict(
            review=self.r, execution=self.f.execution, inventory=self.f.inventory,
            policy=self.f.policy, grant=b, issuer=self.r.issuer, origin=Y,
            binding_verified=Y, start=10, end=20,
        )

    def check(self, code, **changes):
        self.assertIs(assess_input(self.raw, **{**self.args, **changes}), code)

    def test_roundtrip(self):
        self.assertEqual(parse_request(self.raw[::-1]), self.f.request)
        self.check(P.P9)

    def test_absence(self):
        for j in range(len(self.raw)):
            pairs = self.raw[:j] + self.raw[j+1:]
            self.assertIs(assess_input(pairs, **self.args), P.P1)

    def test_duplicate(self):
        for pair in (self.raw[0], ("request", "other"), ("extra", "x")):
            self.assertIs(assess_input(self.raw[:-1] + (pair,), **self.args), P.P1)
            self.assertIs(assess_input(self.raw + (pair,), **self.args), P.P1)

    def test_types(self):
        for v in (True, False, -1, 0.0, "0", None):
            self.assertIsNone(parse_request(self.raw[:-1] + (("revision", v),)))
        for v in ("", "a" * 64, "!", m.Gap.UNKNOWN, 9):
            self.assertIsNone(parse_request((("request", v),) + self.raw[1:]))

    def test_combined(self):
        self.check(P.P2, execution=replace(self.f.execution, current_writer=U), issuer=None)
        self.check(P.P3, inventory=replace(self.f.inventory, lockout=Y), end=None)
        self.check(P.P4, policy=replace(self.f.policy, reviewed=M), grant=None)
        self.check(P.P5, binding_verified=U, end=None)
        self.check(P.P6, policy=replace(self.f.policy, not_revoked=N), start=None)

    def test_gaps(self):
        for gap in m.Gap:
            self.check(P.P5, issuer=gap)
            self.check(P.P5, grant=gap)
            self.check(P.P7, start=gap)
            self.check(P.P7, end=gap)
        for fact in (M, U, N, True):
            self.check(P.P5, binding_verified=fact)

    def test_time(self):
        self.check(P.P7, start=True)
        self.check(P.P7, end=19)
        self.check(P.P7, start=11)
        self.check(P.P8, execution=replace(self.f.execution, operation_unused=U))

    def test_priority(self):
        self.assertIs(assess_input((), **{**self.args, "review": None}), P.P1)
        self.check(P.P5, issuer=label("wrong"), policy=replace(self.f.policy, not_revoked=N))
        self.check(P.P7, execution=replace(self.f.execution, approval_unused=N), end=False)

        retry = (("request", "second"),) + self.raw[1:]
        args = {**self.args, "execution": replace(self.f.execution, operation_unused=N)}
        self.assertIs(assess_input(retry, **args), P.P5)
        args["review"] = replace(self.r, attempt=m.RequestId(value="second"))
        self.assertIs(assess_input(retry, **args), P.P8)
