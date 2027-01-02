"""Structural tests only. No application startup or database fixtures."""

import unittest
from dataclasses import FrozenInstanceError, fields, replace

from ctm import bootstrap_models as m


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.label = m.Label(value="synthetic_opaque")
        self.scope = m.Scope(
            cluster=self.label,
            database=self.label,
            schema=self.label,
            volume=self.label,
            installation=self.label,
            expected_revision=0,
        )
        self.binding = m.Binding(
            scope=self.scope,
            operation=m.OperationId(value="op"),
            approval=m.ApprovalId(value="ap"),
            executor=self.label,
            purpose=m.Purpose.PROVISION,
        )
        self.request = m.Request(attempt=m.RequestId(value="req"), binding=self.binding)
        self.snapshot = m.Projection(
            projection_version=1,
            schema_version=1,
            generation=1,
            history_coherent=m.Fact.YES,
            writer_current=m.Fact.YES,
            status_current=m.Fact.YES,
            revision_consistent=m.Fact.YES,
            marker=m.NoMarker.ABSENT,
        )

    def test_strict_revision(self):
        for v in (True, False, None, "1", 1.0, -1):
            with self.assertRaises(m.ModelError):
                replace(self.scope, expected_revision=v)

    def test_labels(self):
        for v in ("", " a", "a\n", "x" * 64, "a:b", 1, None):
            with self.assertRaises(m.ModelError):
                m.Label(value=v)
        self.assertEqual(len(m.Label(value="a" * 63).value), 63)

    def test_distinct_identifiers(self):
        for v in (self.request.attempt, self.binding.approval, self.label, "op"):
            with self.assertRaises(m.ModelError):
                replace(self.binding, operation=v)

    def test_attempt_independent(self):
        other = replace(self.request, attempt=m.RequestId(value="retry"))
        self.assertNotEqual(other, self.request)
        self.assertEqual(other.binding, self.binding)

    def test_no_truthiness(self):
        for v in (*m.Fact, *m.Gap):
            with self.assertRaises(m.ModelError):
                bool(v)

    def test_missing_unknown(self):
        e = m.Evidence(
            request=self.request,
            authority=m.Gap.MISSING,
            policy=m.Gap.UNKNOWN,
            inventory=m.Gap.MISSING,
            execution=m.Gap.UNKNOWN,
        )
        self.assertNotEqual(e, replace(e, authority=m.Gap.UNKNOWN))
        for v in (None, self.scope, m.Fact.UNKNOWN):
            with self.assertRaises(m.ModelError):
                replace(e, authority=v)

    def test_frozen(self):
        with self.assertRaises(FrozenInstanceError):
            self.request.binding.scope.cluster.value = "changed"
        self.assertFalse(hasattr(self.request.attempt, "__dict__"))

    def test_diagnostics(self):
        self.assertNotIn(self.label.value, repr(self.request))
        self.assertNotIn(self.label.value, repr(self.label))
        with self.assertRaisesRegex(m.ModelError, "^LABEL$"):
            m.Label(value=self.label.value + "!")

    def test_marker(self):
        with self.assertRaises(m.ModelError):
            m.Present(lifecycle_version=1, revision=0, state=m.State.PENDING)
        for v in (None, m.Gap.UNKNOWN, "ABSENT", m.State.PENDING):
            with self.assertRaises(m.ModelError):
                replace(self.snapshot, marker=v)
        marker = m.Present(lifecycle_version=1, revision=1, state=m.State.PENDING)
        self.assertIs(replace(self.snapshot, marker=marker).marker, marker)
        self.assertNotEqual(
            self.snapshot, replace(self.snapshot, marker=m.NoMarker.UNKNOWN)
        )

    def test_probe_separation(self):
        p = m.Probe(
            projection=m.Gap.UNKNOWN,
            dependencies_healthy=m.Fact.YES,
            process_healthy=m.Fact.YES,
            responsive=m.Fact.NO,
        )
        self.assertIs(p.process_healthy, m.Fact.YES)
        with self.assertRaises(m.ModelError):
            replace(p, projection=m.NoMarker.ABSENT)
        with self.assertRaises(m.ModelError):
            m.Deployment(bootstrap_binding_absent=True)

    def test_adapter_types(self):
        for cls in (m.Inventory, m.Execution, m.Policy):
            args = {
                f.name: self.label
                if f.type is m.Label
                else m.Fact.UNKNOWN
                if f.type is m.Fact
                else self.scope
                if f.type is m.Scope
                else m.Gap.MISSING
                for f in fields(cls)
            }
            record = cls(**args)
            for k in args:
                with self.assertRaises(m.ModelError):
                    replace(record, **{k: False})

    def test_interval_is_data(self):
        a = m.Authority(
            binding=self.binding,
            issuer=self.label,
            origin_verified=m.Fact.UNKNOWN,
            start=5,
            end=5,
        )
        self.assertEqual(a.start, a.end)
        with self.assertRaises(m.ModelError):
            replace(a, start=True)

    def test_codes(self):
        self.assertEqual([x.name for x in m.Provision], [f"P{i}" for i in range(1, 10)])
        self.assertEqual([x.name for x in m.Serving], [f"S{i}" for i in range(1, 7)])
