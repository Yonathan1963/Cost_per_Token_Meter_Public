import unittest
from dataclasses import fields, replace

from ctm import bootstrap_models as m
from ctm.bootstrap_initialization import Initialization, Pending, assess_initialization
from ctm.bootstrap_provisioning import Review
from ctm.bootstrap_readiness import Profile

Y, N, U, M = m.Fact.YES, m.Fact.NO, m.Fact.UNKNOWN, m.Fact.MISSING


def label(value):
    return m.Label(value=value)


class InitializationTests(unittest.TestCase):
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

    def deny(self, **changes):
        self.assertIs(
            assess_initialization(replace(self.data, **changes), self.r, self.pending),
            Initialization.DENY,
        )

    def test_grant(self):
        self.assertIs(
            assess_initialization(self.data, self.r, self.pending),
            Initialization.CHECK_TRANSACTION,
        )
        for a in (
            m.Gap.MISSING,
            m.Gap.UNKNOWN,
            self.f.authority,
            replace(self.data.authority, end=19),
        ):
            self.deny(authority=a)
        self.assertIs(
            assess_initialization(self.f, self.r, self.pending), Initialization.DENY
        )

    def test_marker(self):
        s = self.pending.snapshot
        for marker in (
            *m.NoMarker,
            replace(s.marker, revision=2),
            replace(s.marker, state=m.State.INITIALIZED),
        ):
            pending = replace(self.pending, snapshot=replace(s, marker=marker))
            self.assertIs(
                assess_initialization(self.data, self.r, pending), Initialization.DENY
            )

    def test_pending_facts(self):
        for f in fields(Pending):
            if f.type is m.Fact:
                for v in (N, U, M):
                    self.assertIs(
                        assess_initialization(
                            self.data, self.r, replace(self.pending, **{f.name: v})
                        ),
                        Initialization.DENY,
                    )

    def test_scope_and_grant_reuse(self):
        for pending in (
            replace(
                self.pending,
                scope=replace(self.pending.scope, installation=label("clone")),
            ),
            replace(
                self.pending, provisioning_approval=self.data.request.binding.approval
            ),
            replace(self.pending, profile=replace(self.pending.profile, generation=2)),
        ):
            self.assertIs(
                assess_initialization(self.data, self.r, pending), Initialization.DENY
            )

    def test_unknown_execution(self):
        for f in fields(m.Execution):
            if f.type is m.Fact:
                self.deny(execution=replace(self.data.execution, **{f.name: U}))
        self.deny(policy=replace(self.data.policy, not_revoked=N))
        self.deny(inventory=replace(self.data.inventory, lockout=Y))
