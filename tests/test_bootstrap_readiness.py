"""Synthetic readiness controls, independent of production configuration."""

import unittest
from dataclasses import replace
from itertools import product
from unittest.mock import patch

from ctm import bootstrap_models as m
from ctm.bootstrap_readiness import Profile, assess_readiness, is_live

Y, N, U, M = m.Fact.YES, m.Fact.NO, m.Fact.UNKNOWN, m.Fact.MISSING
S = m.Serving


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.profile = Profile(
            projections=frozenset({1, 3}),
            schemas=frozenset({4}),
            lifecycles=frozenset({2}),
            generation=7,
            reconciled=Y,
            initialized_verified=Y,
        )
        self.marker = m.Present(
            lifecycle_version=2, revision=1, state=m.State.INITIALIZED
        )
        self.p = m.Projection(
            projection_version=1,
            schema_version=4,
            generation=7,
            history_coherent=Y,
            writer_current=Y,
            status_current=Y,
            revision_consistent=Y,
            marker=self.marker,
        )
        self.good = m.Probe(
            projection=self.p, dependencies_healthy=Y, process_healthy=Y, responsive=Y
        )

    def evaluate(self, **changes):
        return assess_readiness(replace(self.good, **changes), self.profile)

    def check(self, expected, **changes):
        result = self.evaluate(projection=replace(self.p, **changes))
        self.assertIs(result.lifecycle, expected)
        self.assertTrue(result.live)
        self.assertEqual(result.ready, expected is S.S5)

    def test_query_failure(self):
        for gap in m.Gap:
            self.assertIs(self.evaluate(projection=gap).lifecycle, S.S1)
        self.assertFalse(assess_readiness(None, self.profile).ready)

    def test_malformed(self):
        for v in (None, True, "1"):
            with self.assertRaises(m.ModelError):
                replace(self.p, schema_version=v)
        with self.assertRaises(m.ModelError):
            replace(self.p, marker="UNKNOWN")
        with self.assertRaises(TypeError):
            replace(self.p, extra="sentinel")

    def test_versions(self):
        self.check(S.S5, projection_version=3)
        self.check(S.S2, projection_version=2)
        self.check(S.S2, schema_version=5)
        self.check(S.S2, marker=replace(self.marker, lifecycle_version=3))

    def test_bad_profile(self):
        for versions in (frozenset(), frozenset({True}), frozenset({"1"}), {1}):
            with self.assertRaises(m.ModelError):
                replace(self.profile, schemas=versions)
        self.assertIs(assess_readiness(self.good, None).lifecycle, S.S1)

    def test_order(self):
        self.check(S.S1, schema_version=8, writer_current=M)
        self.check(S.S2, schema_version=8, writer_current=N)
        self.check(S.S3, writer_current=U, marker=m.NoMarker.UNKNOWN)
        self.check(S.S3, marker=m.NoMarker.ABSENT, history_coherent=N)
        self.check(
            S.S3, marker=replace(self.marker, state=m.State.PENDING), status_current=N
        )

    def test_continuity(self):
        for k in (
            "history_coherent",
            "writer_current",
            "status_current",
            "revision_consistent",
        ):
            self.check(S.S1, **{k: M})
            for f in (N, U):
                self.check(S.S3, **{k: f})
        self.check(S.S3, generation=6)
        self.check(S.S3, generation=8)
        for f in (N, U, M):
            profile = replace(self.profile, reconciled=f)
            self.assertIs(assess_readiness(self.good, profile).lifecycle, S.S3)
        self.check(S.S5)

    def test_marker_tags(self):
        for marker in (*m.NoMarker, replace(self.marker, state=m.State.PENDING)):
            self.check(S.S4, marker=marker)
            self.check(S.S2, marker=marker, projection_version=5)

    def test_independent_health(self):
        for f in (M, N, U):
            r = self.evaluate(dependencies_healthy=f)
            self.assertIs(r.lifecycle, S.S6)
            self.assertTrue(r.live)
            self.assertFalse(r.ready)
            profile = replace(self.profile, initialized_verified=f)
            self.assertIs(assess_readiness(self.good, profile).lifecycle, S.S6)

    def test_process_matrix(self):
        for process, reply in product(m.Fact, repeat=2):
            r = self.evaluate(process_healthy=process, responsive=reply)
            self.assertIs(r.lifecycle, S.S5)
            self.assertEqual(r.live, process is Y)
            self.assertEqual(r.can_reply, reply is Y)
            self.assertEqual(r.ready, process is Y and reply is Y)
            if process is not Y:
                self.assertEqual(r.reason, "PROCESS_UNHEALTHY")
        self.assertFalse(is_live(True))

    def test_reason_priority(self):
        for p, code in [
            (m.Gap.MISSING, S.S1),
            (replace(self.p, schema_version=0), S.S2),
            (replace(self.p, writer_current=N), S.S3),
            (replace(self.p, marker=m.NoMarker.UNKNOWN), S.S4),
            (self.p, S.S6),
        ]:
            for process in m.Fact:
                r = self.evaluate(
                    projection=p, process_healthy=process, dependencies_healthy=N
                )
                self.assertEqual(r.reason, code.value)
                self.assertEqual(r.live, process is Y)
                self.assertFalse(r.ready)

    def test_replicas(self):
        for alternate, code in [
            (m.Gap.UNKNOWN, S.S1),
            (replace(self.p, marker=replace(self.marker, state=m.State.PENDING)), S.S4),
        ]:
            probes = (self.good, replace(self.good, projection=alternate))
            for order in [(0, 1, 0), (1, 0, 1)]:
                for index in order:
                    r = assess_readiness(probes[index], self.profile)
                    self.assertIs(r.lifecycle, (S.S5, code)[index])
                    self.assertTrue(r.live)
                    self.assertEqual(r.ready, index == 0)
            self.assertIs(self.good.projection, self.p)

    def test_isolated_calls(self):
        before = hash((self.good, self.profile))

        def forbidden(*args, **kwargs):
            raise AssertionError("unexpected external action")

        with (
            patch("builtins.open", forbidden),
            patch("os.open", forbidden),
            patch("socket.socket", forbidden),
            patch("subprocess.Popen", forbidden),
            patch("ctm.bootstrap_provisioning.assess_provisioning", forbidden),
        ):
            self.check(S.S5)
            self.check(S.S3, writer_current=U)
            self.check(S.S4, marker=m.NoMarker.UNKNOWN)
            self.assertFalse(self.evaluate(projection=m.Gap.MISSING).ready)
        self.assertEqual(hash((self.good, self.profile)), before)
