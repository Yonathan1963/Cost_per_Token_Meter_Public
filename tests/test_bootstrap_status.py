import unittest
from dataclasses import fields, replace

from ctm import bootstrap_models as m
from ctm.bootstrap_provisioning import Review
from ctm.bootstrap_status import (
    Outcome,
    ReadAccess,
    Record,
    Refusal,
    may_lookup,
    project_status,
)

Y, N, U, M = m.Fact.YES, m.Fact.NO, m.Fact.UNKNOWN, m.Fact.MISSING


def label(value):
    return m.Label(value=value)


class StatusTests(unittest.TestCase):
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

        self.target = b
        read = replace(
            b,
            purpose=m.Purpose.LOOKUP,
            approval=m.ApprovalId(value="read"),
            executor=label("reader"),
        )
        self.access = ReadAccess(
            grant=replace(self.f.authority, binding=read),
            policy=self.f.policy,
            reader=read.executor,
            issuer=self.r.issuer,
            authenticated=Y,
            reader_duty=Y,
            scope_verified=Y,
            inputs_match=Y,
        )
        self.row = Record(
            original=b,
            verified=Y,
            outcome=Outcome.COMPLETED,
            historical_revision=1,
            current_revision=4,
        )

    def denied(self, access):
        self.assertFalse(may_lookup(self.target, access))
        for row in (self.row, *m.Gap):
            self.assertIs(project_status(self.target, access, row), Refusal.DENIED)

    def test_bounded(self):
        result = project_status(self.target, self.access, self.row)
        self.assertEqual(
            [f.name for f in fields(result)],
            ["outcome", "historical_revision", "current_revision"],
        )
        self.assertEqual((result.historical_revision, result.current_revision), (1, 4))

    def test_read_authority(self):
        for f in fields(ReadAccess):
            if f.type is m.Fact:
                for v in (N, U, M):
                    self.denied(replace(self.access, **{f.name: v}))
        self.denied(replace(self.access, grant=self.f.authority))
        self.denied(replace(self.access, reader=label("other")))

    def test_mismatch(self):
        a = self.access.grant
        for b in (
            replace(
                a.binding, scope=replace(self.target.scope, database=label("wrong"))
            ),
            replace(a.binding, operation=m.OperationId(value="wrong")),
            replace(a.binding, approval=self.target.approval),
        ):
            self.denied(replace(self.access, grant=replace(a, binding=b)))

    def test_read_expiry_independent(self):
        self.denied(replace(self.access, policy=replace(self.access.policy, latest=20)))
        later = replace(
            self.access,
            grant=replace(self.access.grant, end=40),
            policy=replace(self.access.policy, earliest=25, latest=30),
        )
        self.assertTrue(may_lookup(self.target, later))

    def test_history(self):
        for row in (
            replace(self.row, verified=U),
            replace(self.row, current_revision=0),
            replace(self.row, original=self.access.grant.binding),
            m.Gap.MISSING,
        ):
            self.assertIs(project_status(self.target, self.access, row), Refusal.DENIED)
        row = replace(
            self.row, outcome=Outcome.UNRESOLVED, historical_revision=m.Gap.UNKNOWN
        )
        self.assertIs(
            project_status(self.target, self.access, row).outcome, Outcome.UNRESOLVED
        )
