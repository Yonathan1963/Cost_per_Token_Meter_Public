import unittest
from dataclasses import fields, replace

from ctm import bootstrap_models as m
from ctm.bootstrap_initialization import Pending
from ctm.bootstrap_provisioning import Review
from ctm.bootstrap_readiness import Profile
from ctm.bootstrap_retry import Abort, Retry, assess_retry

Y, N, U, M = m.Fact.YES, m.Fact.NO, m.Fact.UNKNOWN, m.Fact.MISSING


def label(value):
    return m.Label(value=value)


class RetryTests(unittest.TestCase):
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

        scope = replace(scope, expected_revision=1)
        init = replace(
            b,
            scope=scope,
            approval=m.ApprovalId(value="init"),
            purpose=m.Purpose.INITIALIZE,
        )
        self.data = replace(
            self.f,
            request=replace(self.f.request, binding=init),
            authority=replace(self.f.authority, binding=init),
            inventory=replace(
                self.f.inventory, observed=scope, marker_present=Y, fresh_attested=N
            ),
        )
        profile = Profile(
            projections=frozenset({1}),
            schemas=frozenset({1}),
            lifecycles=frozenset({1}),
            generation=1,
            reconciled=Y,
            initialized_verified=N,
        )
        snapshot = m.Projection(
            projection_version=1,
            schema_version=1,
            generation=1,
            history_coherent=Y,
            writer_current=Y,
            status_current=Y,
            revision_consistent=Y,
            marker=m.Present(lifecycle_version=1, revision=1, state=m.State.PENDING),
        )
        self.pending = Pending(
            snapshot=snapshot,
            scope=scope,
            profile=profile,
            provisioning_approval=b.approval,
            scope_verified=Y,
            initializer_duty=Y,
            no_conflicting_account=Y,
            original_storage_verified=Y,
        )
        self.abort = Abort(
            original=b,
            confirmed_noncommit=Y,
            no_consumption=Y,
            no_success_event=Y,
            reconciled=Y,
            retry_permitted=Y,
            revalidated=Y,
            remaining=1,
            deadline=20,
        )

    def stop(self, abort):
        self.assertIs(assess_retry(self.f, self.r, abort, m.Gap.MISSING), Retry.STOP)

    def test_preconditions(self):
        for f in fields(Abort):
            if f.type is m.Fact:
                for v in (N, U, M):
                    self.stop(replace(self.abort, **{f.name: v}))
        self.assertIs(
            assess_retry(self.f, self.r, self.abort, m.Gap.MISSING),
            Retry.RECHECK_UNDER_LOCK,
        )

    def test_limits(self):
        for v in (0, -1):
            self.stop(replace(self.abort, remaining=v))
        self.stop(replace(self.abort, deadline=19))
        with self.assertRaises(m.ModelError):
            replace(self.abort, remaining=True)

    def test_drift(self):
        self.stop(replace(self.abort, original=self.data.request.binding))
        for k in (
            "current_fence",
            "current_writer",
            "approval_unused",
            "inputs_unchanged",
            "operation_unused",
            "outcome_resolved",
        ):
            f = replace(self.f, execution=replace(self.f.execution, **{k: U}))
            self.assertIs(
                assess_retry(f, self.r, self.abort, m.Gap.MISSING), Retry.STOP
            )

    def test_pending(self):
        a = replace(self.abort, original=self.data.request.binding)
        self.assertIs(
            assess_retry(self.data, self.r, a, self.pending), Retry.RECHECK_UNDER_LOCK
        )
        for v in m.Gap:
            self.assertIs(assess_retry(self.data, self.r, a, v), Retry.STOP)
        self.assertIs(
            assess_retry(self.f, self.r, self.abort, self.pending), Retry.STOP
        )

    def test_revocation(self):
        for data, pending in ((self.f, m.Gap.MISSING), (self.data, self.pending)):
            for change in ({"latest": 20}, {"not_revoked": N}):
                f = replace(data, policy=replace(data.policy, **change))
                a = replace(self.abort, original=data.request.binding, deadline=30)
                self.assertIs(assess_retry(f, self.r, a, pending), Retry.STOP)
