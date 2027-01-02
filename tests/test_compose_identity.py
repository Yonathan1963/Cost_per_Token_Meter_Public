import unittest
from dataclasses import FrozenInstanceError, replace
from unittest.mock import patch

from ctm import compose_duties, compose_identity
from ctm.compose_decision import DecisionError, FindingBudget
from ctm.compose_duties import DutyTarget
from ctm.compose_graph import GraphError, VisitBudget
from ctm.compose_identity import (
    MAX_SESSIONS,
    CatalogIdentity,
    IdentityError,
    IdentityEvidence,
    IdentityExpectation,
    PathExpectation,
    ResolvedIdentity,
    SessionIdentity,
    check_cross_duty,
    check_identity,
)


class _Fixture(unittest.TestCase):
    def setUp(self):
        self.target = DutyTarget("lab", "alpha", "db", "app")
        common = dict(target=self.target, kind="service", consumer="worker", duty="jobs", replica="r1",
                      revision=2, inventory_digest="a" * 64, capture="capture1")
        self.r = ResolvedIdentity(**common, identity_ref="PrivateLabel", login="jobs_login", origin="config")
        self.c = CatalogIdentity(**common, cluster_id="cluster1", login="jobs_login", login_oid=101,
                                 capability="jobs_role", capability_oid=102, origin="catalog")
        self.s = SessionIdentity(**common, cluster_id="cluster1", path="pool", session_id="s1",
                                 session_user="jobs_login", session_oid=101, current_user="jobs_login",
                                 current_oid=101, origin="probe")
        self.e = IdentityEvidence(self.r, self.c, (self.s,))
        self.b = VisitBudget()

    def bad(self, obj, field, values):
        for value in values:
            with self.assertRaises(IdentityError):
                replace(obj, **{field: value})


class IdentityTests(_Fixture):
    def test_pool(self):
        self.assertEqual(self.e.missing(("pool",), budget=self.b), ())

    def test_raw(self):
        raw = replace(self.s, path="raw", session_id="s2")
        both = replace(self.e, sessions=(self.s, raw))
        self.assertEqual(both.missing(("raw", "pool"), budget=self.b), ())

    def test_incomplete(self):
        item = IdentityEvidence(self.r, None, ())
        self.assertEqual(item.missing(("raw", "pool"), budget=self.b), ("catalog", "pool", "raw"))
        self.assertEqual(self.e.missing(("raw", "pool"), budget=self.b), ("raw",))

    def test_pool_reuse(self):
        item = replace(self.e, sessions=(self.s, replace(self.s, session_id="s2")))
        self.assertEqual(item.missing(("pool", "raw"), budget=self.b), ("raw",))

    def test_role_change_retained(self):
        changed = replace(self.s, current_user="jobs_role", current_oid=102)
        self.assertEqual(replace(self.e, sessions=(changed,)).sessions[0].session_user, "jobs_login")

    def test_role_contradiction(self):
        self.bad(self.s, "current_oid", [103])
        self.bad(self.s, "current_user", ["other"])

    def test_oid_bounds(self):
        for value in (1, 4294967295):
            self.assertEqual(replace(self.c, login_oid=value).login_oid, value)
        for obj, field in ((self.c, "login_oid"), (self.c, "capability_oid"),
                           (self.s, "session_oid"), (self.s, "current_oid")):
            self.bad(obj, field, [True, False, None, 1.0, "1", 0, -1, 4294967296])

    def test_role_collision(self):
        self.bad(self.c, "capability_oid", [101])
        self.bad(self.c, "capability", ["jobs_login"])

    def test_roles(self):
        self.assertEqual(replace(self.r, login="a" * 63).login, "a" * 63)
        for obj, field in ((self.r, "login"), (self.c, "capability"), (self.s, "current_user")):
            self.bad(obj, field, [None, "a" * 64, "Mixed", "a b", "a.b", "a\n", ""])

    def test_labels(self):
        for field in ("consumer", "duty", "capture", "origin", "replica", "identity_ref"):
            self.bad(self.r, field, ["", [], "a" * 64, "a/b", "x:y", True])
        self.bad(self.s, "session_id", ["", None])
        self.bad(self.c, "cluster_id", ["", None])

    def test_revision(self):
        self.bad(self.r, "revision", [True, 1.0, "1", 0, -1])
        self.bad(self.r, "inventory_digest", ["a" * 63, "A" * 64, "g" * 64, None])

    def test_kind_and_path(self):
        self.bad(self.r, "kind", ["job", None])
        self.bad(self.s, "path", ["pooled", "", None])
        self.assertEqual(replace(self.r, kind="cli").kind, "cli")

    def test_types(self):
        self.bad(self.r, "target", [None, {}])
        self.bad(self.e, "resolved", [None, self.c])
        self.bad(self.e, "catalog", [self.r, {}])
        self.bad(self.e, "sessions", [[self.s], (self.c,), None])

    def test_scope(self):
        for field, value in (("revision", 3), ("inventory_digest", "b" * 64), ("capture", "later"),
                             ("consumer", "api"), ("kind", "cli"), ("replica", "r2"), ("duty", "other"),
                             ("target", replace(self.target, database="other"))):
            self.bad(self.e, "catalog", [replace(self.c, **{field: value})])
            self.bad(self.e, "sessions", [(replace(self.s, **{field: value}),)])

    def test_drift_retained(self):
        other = replace(self.c, login_oid=201, cluster_id="cluster2")
        self.assertEqual(replace(self.e, catalog=other).catalog.login_oid, 201)

    def test_duplicate(self):
        self.bad(self.e, "sessions", [(self.s, self.s), (self.s, replace(self.s, path="raw"))])

    def test_session_limit(self):
        items = tuple(replace(self.s, session_id=f"s{i}") for i in range(MAX_SESSIONS))
        self.assertEqual(len(replace(self.e, sessions=items).sessions), MAX_SESSIONS)
        self.bad(self.e, "sessions", [items + (replace(self.s, session_id="extra"),)])

    def test_frozen(self):
        for obj, field in ((self.r, "login"), (self.c, "login_oid"), (self.s, "path"), (self.e, "catalog")):
            with self.assertRaises(FrozenInstanceError):
                setattr(obj, field, None)
            self.assertFalse(hasattr(obj, "__dict__"))

    def test_redaction(self):
        with self.assertRaises(IdentityError) as error:
            replace(self.r, identity_ref="postgres://PrivateLabel@host")
        self.assertNotIn("PrivateLabel", repr((error.exception, self.r, self.e)))
        self.assertNotIn("jobs_login", repr((self.c, self.s)))

    def test_required_paths(self):
        for paths in ((), ["pool"], ("raw", "raw"), ("bad",), (None,)):
            with self.assertRaises(IdentityError):
                self.e.missing(paths, budget=self.b)

    def test_budget(self):
        for _ in range(100_000 - 3):
            self.b.visit()
        self.assertEqual(self.e.missing(("pool",), budget=self.b), ())
        self.assertEqual(self.b.used, 100_000)
        with self.assertRaises(GraphError):
            self.e.missing(("pool",), budget=self.b)


class ComparisonTests(_Fixture):
    def setUp(self):
        super().setUp()
        self.pool = PathExpectation(path="pool", origin="probe", current_user="jobs_login", current_oid=101)
        self.raw = PathExpectation(path="raw", origin="lease", current_user="jobs_role", current_oid=102)
        self.plan = IdentityExpectation(resolved=self.r, catalog=self.c, paths=(self.pool,))
        self.both = replace(self.plan, paths=(self.pool, self.raw))
        self.lease = replace(self.s, path="raw", origin="lease", session_id="s2",
                             current_user="jobs_role", current_oid=102)

    def verify(self, *sessions, plan=None):
        check_identity(replace(self.e, sessions=sessions), plan or self.plan, budget=self.b)

    def reject(self, code, **changes):
        with self.assertRaisesRegex(IdentityError, "^" + code + "$"):
            check_identity(replace(self.e, **changes), self.plan, budget=self.b)

    def test_exact(self):
        self.assertIsNone(check_identity(self.e, self.plan, budget=self.b))
        self.assertEqual(self.b.used, 4)

    def test_both(self):
        self.verify(self.lease, self.s, plan=self.both)
        self.verify(self.s, self.lease, plan=replace(self.both, paths=(self.raw, self.pool)))

    def test_raw_only(self):
        self.verify(self.lease, plan=replace(self.plan, paths=(self.raw,)))

    def test_no_catalog(self):
        self.reject("MISSING_CATALOG", catalog=None)

    def test_no_sessions(self):
        self.reject("MISSING_PATH", sessions=())

    def test_missing_raw(self):
        with self.assertRaisesRegex(IdentityError, "MISSING_PATH"):
            self.verify(self.s, plan=self.both)

    def test_extra(self):
        self.reject("UNEXPECTED_PATH", sessions=(self.s, self.lease))

    def test_many(self):
        self.verify(self.s, replace(self.s, session_id="s3"))

    def test_late_conflict(self):
        other = replace(self.s, session_id="s3", current_user="jobs_role", current_oid=102)
        for items in ((self.s, other), (other, self.s)):
            self.reject("CURRENT_ROLE", sessions=items)

    def test_raw_conflict(self):
        with self.assertRaisesRegex(IdentityError, "CURRENT_ROLE"):
            self.verify(self.s, replace(self.lease, current_oid=103), plan=self.both)

    def test_scope(self):
        for key, value in dict(kind="cli", consumer="other", replica="r2", revision=3, duty="other",
                               target=replace(self.target, database="other"), capture="other",
                               inventory_digest="b" * 64).items():
            delta = {key: value}
            self.reject("RESOLUTION_MISMATCH", resolved=replace(self.r, **delta), catalog=replace(self.c, **delta),
                        sessions=(replace(self.s, **delta),))

    def test_resolution(self):
        for key in ("origin", "identity_ref", "login"):
            self.reject("RESOLUTION_MISMATCH", resolved=replace(self.r, **{key: "other"}))

    def test_catalog(self):
        for key in ("cluster_id", "origin", "login", "capability", "login_oid", "capability_oid"):
            self.reject("CATALOG_MISMATCH", catalog=replace(self.c, **{key: 999 if key.endswith("oid") else "other"}))

    def test_coherent_drift(self):
        self.reject("CATALOG_MISMATCH", catalog=replace(self.c, login_oid=103),
                    sessions=(replace(self.s, session_oid=103, current_oid=103),))

    def test_sources(self):
        for key in ("cluster_id", "origin"):
            self.reject("SESSION_SOURCE", sessions=(replace(self.s, **{key: "other"}),))

    def test_login(self):
        self.reject("SESSION_LOGIN", sessions=(replace(self.s, session_user="other", session_oid=104),))

    def test_session_oid(self):
        with self.assertRaisesRegex(IdentityError, "SESSION_LOGIN"):
            self.verify(self.s, replace(self.lease, session_oid=104), plan=self.both)

    def test_priority(self):
        other = replace(self.s, origin="other")
        for pair in ((other, self.lease), (self.lease, other)):
            self.reject("UNEXPECTED_PATH", sessions=pair)

    def test_plan_paths(self):
        self.bad(self.plan, "paths", [(), [], (None,), (self.pool, self.pool)])
        self.bad(self.pool, "path", ["tcp", None])
        self.bad(self.pool, "current_oid", [True, 0])

    def test_plan_scope(self):
        self.bad(self.plan, "catalog", [None, replace(self.c, login="other"), replace(self.c, replica="r2")])

    def test_plan_origins(self):
        self.bad(self.plan, "catalog", [replace(self.c, origin="config")])
        self.bad(self.plan, "paths", [(replace(self.pool, origin=name),) for name in ("config", "catalog")])

    def test_plan_role(self):
        self.bad(self.plan, "paths", [(replace(self.pool, current_oid=102),),
                                      (replace(self.pool, current_user="other", current_oid=103),)])

    def test_hidden(self):
        self.assertNotIn("PrivateLabel", repr(self.plan))
        with self.assertRaises(FrozenInstanceError):
            self.plan.paths = ()

    def test_inputs(self):
        for args in ((None, self.plan, self.b), (self.e, None, self.b), (self.e, self.plan, None)):
            with self.assertRaises(IdentityError):
                check_identity(*args[:2], budget=args[2])

    def test_shared_budget(self):
        for _ in range(100_000 - 4):
            self.b.visit()
        with self.assertRaises(GraphError):
            self.verify(self.s, replace(self.s, session_id="s3"))
        check_identity(self.e, self.plan, budget=VisitBudget())


class CrossDutyTests(_Fixture):
    def pair(self, login="jobs_login", oid=101, cluster="cluster1", path="pool", **scope):
        resolved = replace(self.r, login=login, **scope)
        catalog = replace(self.c, login=login, login_oid=oid, cluster_id=cluster, **scope)
        rule = PathExpectation(path=path, origin="probe", current_user=login, current_oid=oid)
        session = replace(self.s, cluster_id=cluster, path=path, session_user=login, session_oid=oid,
                          current_user=login, current_oid=oid, **scope)
        return IdentityExpectation(resolved=resolved, catalog=catalog, paths=(rule,)), IdentityEvidence(
            resolved, catalog, (session,)
        )

    def compare(self, *pairs):
        check_cross_duty(tuple(e for p, e in pairs), tuple(p for p, e in pairs), budget=self.b)

    def rejected(self, code, *pairs):
        for order in (pairs, pairs[::-1]):
            with self.assertRaisesRegex(IdentityError, "^" + code + "$"):
                self.compare(*order)

    def test_replica(self):
        self.compare(self.pair(), self.pair(replica="r2"))

    def test_distinct(self):
        self.compare(self.pair(), self.pair("api_login", 103, consumer="api", duty="runtime"))

    def test_collision(self):
        self.rejected("CROSS_DUTY_LOGIN", self.pair(), self.pair(consumer="api", duty="runtime"))

    def test_raw(self):
        self.rejected("CROSS_DUTY_LOGIN", self.pair(), self.pair(consumer="lease", duty="lease", path="raw"))

    def test_cli(self):
        self.rejected("CROSS_DUTY_LOGIN", self.pair(), self.pair(kind="cli", duty="admin"))

    def test_different_references(self):
        p, e = self.pair(consumer="api", duty="runtime")
        r = replace(e.resolved, identity_ref="OtherLabel", origin="other")
        self.rejected("CROSS_DUTY_LOGIN", self.pair(), (replace(p, resolved=r), replace(e, resolved=r)))

    def test_name_conflict(self):
        self.rejected("UNRESOLVED_SOURCE", self.pair(), self.pair(oid=103, replica="r2"))

    def test_oid_conflict(self):
        self.rejected("UNRESOLVED_SOURCE", self.pair(), self.pair(login="other", replica="r2"))

    def test_capability_conflict(self):
        p, e = self.pair(replica="r2")
        c = replace(e.catalog, capability_oid=107)
        self.rejected("UNRESOLVED_SOURCE", self.pair(), (replace(p, catalog=c), replace(e, catalog=c)))

    def test_clusters(self):
        target = replace(self.target, cluster="beta")
        self.compare(self.pair(), self.pair(target=target, cluster="cluster2", duty="runtime"))

    def test_cluster_alias(self):
        target = replace(self.target, cluster="beta")
        self.rejected("CROSS_DUTY_LOGIN", self.pair(), self.pair(target=target, duty="runtime"))

    def test_database(self):
        target = replace(self.target, database="other")
        self.rejected("CROSS_DUTY_LOGIN", self.pair(), self.pair(target=target, duty="runtime"))

    def test_cluster_drift(self):
        self.rejected("ROSTER", self.pair(), self.pair(cluster="other", replica="r2"))

    def test_capture_drift(self):
        self.rejected("ROSTER", self.pair(), self.pair(capture="other", replica="r2"))

    def test_inventory_drift(self):
        self.rejected("ROSTER", self.pair(), self.pair(inventory_digest="b" * 64, replica="r2"))

    def test_assignment(self):
        self.rejected("ROSTER", self.pair(), self.pair(duty="other", replica="r2"))

    def test_duplicate_plan(self):
        self.rejected("ROSTER", self.pair(), self.pair())

    def test_coverage(self):
        p, e = self.pair()
        q, f = self.pair(replica="r2")
        for actual, expected in (((), (p,)), ((e,), (p, q)), ((e, f), (p,)), ((f,), (p,)), ((e, e), (p,))):
            with self.assertRaisesRegex(IdentityError, "^UNRESOLVED_SOURCE$"):
                check_cross_duty(actual, expected, budget=self.b)

    def test_independent_order(self):
        p, e = self.pair()
        q, f = self.pair(replica="r2")
        check_cross_duty((f, e), (p, q), budget=self.b)

    def test_unverified(self):
        p, e = self.pair(consumer="api", duty="runtime")
        self.rejected("UNRESOLVED_SOURCE", self.pair(), (p, replace(e, sessions=())))

    def test_priority(self):
        p, e = self.pair(replica="r2")
        self.rejected("CROSS_DUTY_LOGIN", self.pair(), self.pair(consumer="api", duty="runtime"),
                      (p, replace(e, catalog=None)))

    def test_types(self):
        p, e = self.pair()
        for actual, expected in (((), ()), ((e,), [p]), ([e], (p,)), ((None,), (p,)), ((e,), (None,))):
            with self.assertRaises(IdentityError):
                check_cross_duty(actual, expected, budget=self.b)

    def test_boundary(self):
        for _ in range(100_000 - 9):
            self.b.visit()
        self.compare(self.pair())
        self.assertEqual(self.b.used, 100_000)
        with self.assertRaises(GraphError):
            self.compare(self.pair())

    def test_inner_limit(self):
        for _ in range(100_000 - 6):
            self.b.visit()
        with self.assertRaises(GraphError):
            self.compare(self.pair())

    def test_conflicting_names_across_duties(self):
        self.rejected("UNRESOLVED_SOURCE", self.pair(), self.pair("other", consumer="api", duty="runtime"))

    def collect(self, *pairs, refs=None):
        if refs is None:
            refs = {("service", "worker"): 8, ("service", "api"): 1, ("service", "collector"): 4}
        return compose_identity._collect_identity_findings(
            tuple(e for p, e in pairs), tuple(p for p, e in pairs), refs=refs, budget=self.b,
        )

    def test_collection_clean(self):
        self.assertEqual(self.collect(self.pair(), self.pair(replica="r2")), ())

    def test_collection_shared_map(self):
        keys = {("service", "worker"): None, ("service", "api"): None, ("cli", "other"): None}
        refs = compose_duties._consumer_refs(keys, set(), {}, self.b)
        result = self.collect(self.pair(), self.pair(consumer="api", duty="runtime"), refs=refs)
        self.assertEqual([x.consumer for x in result], [2, 3])
        self.assertEqual([x.code for x in result], ["CROSS_DUTY_LOGIN"] * 2)

    def test_collection_three(self):
        group = (self.pair(), self.pair(consumer="api", duty="runtime"),
                 self.pair(consumer="collector", duty="lease", path="raw"))
        result = self.collect(*group)
        self.assertEqual(result, self.collect(*reversed(group)))
        self.assertEqual([f.consumer for f in result], [1, 4, 8])
        self.assertTrue(all(f.code == "CROSS_DUTY_LOGIN" for f in result))

    def test_collection_mixed(self):
        p, e = self.pair(consumer="collector", duty="lease")
        raw = replace(p.paths[0], path="raw")
        incomplete = replace(p, paths=p.paths + (raw,)), e
        result = self.collect(self.pair(), self.pair(consumer="api", duty="runtime"), incomplete)
        self.assertEqual([(x.consumer, x.code, x.path) for x in result], [
            (1, "CROSS_DUTY_LOGIN", ""), (8, "CROSS_DUTY_LOGIN", ""), (4, "UNRESOLVED_SOURCE", "raw"),
        ])

    def test_collection_absent_catalog(self):
        p, e = self.pair(consumer="api", duty="runtime")
        result = self.collect(self.pair(), (p, replace(e, catalog=None)))
        self.assertEqual([(x.consumer, x.code) for x in result], [(1, "UNRESOLVED_SOURCE")])

    def test_collection_missing_paths(self):
        p, e = self.pair()
        p = replace(p, paths=p.paths + (replace(p.paths[0], path="raw"),))
        result = self.collect((p, replace(e, sessions=())))
        self.assertEqual([f.path for f in result], ["pool", "raw"])

    def test_collection_extra_path(self):
        p, e = self.pair()
        extra = replace(self.s, path="raw", session_id="s2")
        result = self.collect((p, replace(e, sessions=(self.s, extra))))
        self.assertEqual([(x.code, x.path) for x in result], [("UNEXPECTED_DATABASE_BINDING", "raw")])

    def test_collection_bad_session(self):
        p, e = self.pair()
        bad = replace(self.s, origin="other", current_user="other", current_oid=900)
        result = self.collect((p, replace(e, sessions=(bad,))))
        self.assertEqual([(x.code, x.path) for x in result], [("UNRESOLVED_SOURCE", "pool")] * 2)

    def test_collection_missing_replica(self):
        p, e = self.pair()
        q, _ = self.pair(replica="r2")
        result = compose_identity._collect_identity_findings(
            (e,), (q, p), refs={("service", "worker"): 7}, budget=self.b,
        )
        self.assertEqual([(x.consumer, x.replica) for x in result], [(7, 2)])

    def test_collection_extra_replica(self):
        p, e = self.pair()
        _, extra = self.pair(replica="a")
        result = compose_identity._collect_identity_findings(
            (extra, e), (p,), refs={("service", "worker"): 7}, budget=self.b,
        )
        self.assertEqual([(x.consumer, x.replica) for x in result], [(7, 2)])

    def test_collection_duplicates(self):
        p, e = self.pair()
        result = compose_identity._collect_identity_findings(
            (e, e), (p,), refs={("service", "worker"): 7}, budget=self.b,
        )
        self.assertEqual([x.code for x in result], ["UNRESOLVED_SOURCE"])

    def test_collection_clusters(self):
        other = self.pair(target=replace(self.target, cluster="beta"), cluster="two", duty="other")
        self.assertEqual(self.collect(other, self.pair()), ())

    def test_collection_contradiction(self):
        group = self.pair(), self.pair("other", consumer="api", duty="runtime")
        result = self.collect(*group)
        self.assertEqual(result, self.collect(*reversed(group)))
        self.assertEqual([x.code for x in result], ["UNRESOLVED_SOURCE"] * 2)

    def test_collection_contested_login(self):
        group = (self.pair(), self.pair(consumer="api", duty="runtime"),
                 self.pair(oid=103, consumer="collector", duty="lease"))
        self.assertEqual([x.code for x in self.collect(*group)], ["UNRESOLVED_SOURCE"] * 3)

    def test_collection_refs(self):
        key = ("service", "worker")
        for refs in ({}, [], {key: 0}, {key: True}, {key: 2**31}, {key: 2, ("cli", "api"): 2}, {"bad": 1}):
            with self.assertRaisesRegex(IdentityError, "^REFERENCES$"):
                self.collect(self.pair(), refs=refs)

    def test_collection_redaction(self):
        p, e = self.pair()
        result = self.collect((p, replace(e, catalog=None)))
        for value in ("PrivateLabel", "jobs_login", "worker", "cluster1"):
            self.assertNotIn(value, repr((result, result[0]._key())))

    def test_collection_roster(self):
        with self.assertRaisesRegex(IdentityError, "^ROSTER$"):
            self.collect(self.pair(), self.pair())

    def test_collection_budget(self):
        pair = self.pair()
        start = self.b.used
        self.collect(pair)
        cost = self.b.used - start
        for _ in range(100_001 - cost - self.b.used):
            self.b.visit()
        with self.assertRaises(GraphError):
            self.collect(pair)

    def test_collection_limit(self):
        sessions = tuple(replace(self.s, origin="wrong", session_id=f"s{i}") for i in range(256))
        group = []
        for i in range(17):
            p, e = self.pair(replica=f"r{i}")
            group.append((p, replace(e, sessions=tuple(replace(s, replica=f"r{i}") for s in sessions))))
        with self.assertRaisesRegex(compose_identity.DecisionError, "^LIMIT$"):
            self.collect(*group)

    def reserved(self, limits, *pairs, visits=None):
        return compose_identity._collect_identity_findings(
            tuple(e for _, e in pairs), tuple(p for p, _ in pairs),
            refs={("service", "worker"): 8, ("service", "api"): 1, ("service", "collector"): 4},
            budget=self.b if visits is None else visits, finding_budget=limits,
        )

    @staticmethod
    def allowance(left):
        limits = FindingBudget()
        for _ in range(4096 - left):
            limits.reserve()
        return limits

    def missing(self):
        plan, proof = self.pair()
        return plan, replace(proof, sessions=())

    def test_fb_clean(self):
        limits = FindingBudget()
        self.assertEqual(self.reserved(limits, self.pair()), ())
        self.assertEqual(limits.used, 0)

    def test_fb_single(self):
        limits = FindingBudget()
        findings = self.reserved(limits, self.missing())
        self.assertEqual([(x.code, x.path) for x in findings], [("UNRESOLVED_SOURCE", "pool")])
        self.assertEqual(limits.used, 1)

    def test_fb_collision(self):
        limits = FindingBudget()
        findings = self.reserved(limits, self.pair(), self.pair(consumer="api", duty="runtime"))
        self.assertEqual([x.code for x in findings], ["CROSS_DUTY_LOGIN"] * 2)
        self.assertEqual(limits.used, 2)

    def test_fb_repeated(self):
        limits = FindingBudget()
        p, e = self.pair()
        bad = replace(self.s, origin="other", current_user="other", current_oid=900)
        findings = self.reserved(limits, (p, replace(e, sessions=(bad,))))
        self.assertEqual(len(findings), 2)
        self.assertEqual(findings[0], findings[1])
        self.assertEqual(limits.used, 2)

    def test_fb_partial(self):
        limits = self.allowance(3)
        self.reserved(limits, self.pair(), self.pair("other", consumer="api", duty="runtime"))
        self.assertEqual(limits.used, 4095)

    def test_fb_last(self):
        limits = self.allowance(1)
        self.assertEqual(len(self.reserved(limits, self.missing())), 1)
        self.assertEqual(limits.used, 4096)

    def test_fb_before_construction(self):
        limits = self.allowance(1)
        with patch.object(compose_identity, "DutyFinding", wraps=compose_identity.DutyFinding) as ctor:
            with self.assertRaisesRegex(DecisionError, "^LIMIT$"):
                self.reserved(limits, self.pair(), self.pair(consumer="api", duty="runtime"))
            ctor.assert_called_once()
        self.assertEqual(limits.used, 4096)

    def test_fb_full_clean(self):
        limits = self.allowance(0)
        self.assertEqual(self.reserved(limits, self.pair()), ())
        self.assertEqual(limits.used, 4096)

    def test_fb_shared(self):
        limits = self.allowance(1)
        self.reserved(limits, self.missing())
        with self.assertRaisesRegex(DecisionError, "^LIMIT$"):
            self.reserved(limits, self.missing())
        self.assertEqual(limits.used, 4096)

    def test_fb_order(self):
        group = self.pair(), self.pair(consumer="api", duty="runtime")
        self.assertEqual(self.collect(*group), self.reserved(FindingBudget(), *reversed(group)))

    def test_fb_visit_precedence(self):
        limits = self.allowance(0)
        with self.assertRaises(DecisionError):
            self.reserved(limits, self.missing())
        b = VisitBudget()
        for _ in range(100001 - self.b.used):
            b.visit()
        with self.assertRaises(GraphError):
            self.reserved(limits, self.missing(), visits=b)
        self.assertEqual((b.used, limits.used), (100000, 4096))

    def test_fb_visits(self):
        group = self.pair(), self.pair(replica="r2")
        self.collect(*group)
        b = VisitBudget()
        self.reserved(FindingBudget(), *group, visits=b)
        self.assertEqual(self.b.used, b.used)

    def test_fb_recovery(self):
        with self.assertRaises(DecisionError):
            self.reserved(self.allowance(0), self.missing())
        self.assertEqual(self.reserved(FindingBudget(), self.missing()), self.collect(self.missing()))

    def test_fb_invalid(self):
        with self.assertRaisesRegex(IdentityError, "^FINDING_BUDGET$"):
            self.reserved(False, self.pair())

    def test_fb_unplanned_and_missing(self):
        plan, _ = self.pair()
        _, extra = self.pair(replica="r2")
        limits = self.allowance(2)
        findings = self.reserved(limits, (plan, extra))
        self.assertEqual([f.replica for f in findings], [1, 2])
        self.assertEqual(limits.used, 4096)


class EvidenceCountTests(unittest.TestCase):
    def admit(self, items):
        self.assertIsNone(compose_identity._check_evidence_count(items))

    def deny(self, items, code="EVIDENCE_LIMIT"):
        with self.assertRaisesRegex(IdentityError, "^" + code + "$"):
            compose_identity._check_evidence_count(items)

    def test_constant(self):
        self.assertEqual(compose_identity.MAX_EVIDENCE_BUNDLES, 4096)

    def test_empty(self):
        self.admit(())

    def test_below(self):
        self.admit((object(),) * 4095)

    def test_exact(self):
        self.admit((object(),) * 4096)

    def test_repeated(self):
        self.deny((object(),) * 4097)

    def test_distinct(self):
        self.deny(tuple(object() for _ in range(4097)))

    def test_equal(self):
        self.deny(tuple([] for _ in range(4097)))

    def test_container(self):
        for value in (None, [], {}, "private", iter(())):
            self.deny(value, "EVIDENCE")

    def test_type_before_length(self):
        class Trap(tuple):
            def __len__(self):
                raise AssertionError

        self.deny(Trap(), "EVIDENCE")

    def test_no_element_access(self):
        class Trap:
            def __getattribute__(self, name):
                raise AssertionError

            def __hash__(self):
                raise AssertionError

            def __eq__(self, other):
                raise AssertionError

        values = tuple(Trap() for _ in range(4097))
        self.deny(values)
        self.admit(values[:-1])


class IdentityIntakeTests(_Fixture):
    def setUp(self):
        super().setUp()
        self.plan, self.proof = CrossDutyTests.pair(self)
        self.large = (self.proof,) * 4097

    def both(self, evidence, code="EVIDENCE_LIMIT", **kw):
        plans = kw.get("plans", (self.plan,))
        budget = kw.get("budget", self.b)
        limits = FindingBudget()
        with self.assertRaisesRegex(IdentityError, "^" + code + "$"):
            check_cross_duty(evidence, plans, budget=budget)
        with self.assertRaisesRegex(IdentityError, "^" + code + "$"):
            compose_identity._collect_identity_findings(
                evidence, plans, refs={}, budget=budget, finding_budget=limits,
            )
        self.assertEqual((self.b.used, limits.used), (0, 0))

    def test_before_index(self):
        with patch.object(compose_identity, "_slot", side_effect=AssertionError):
            self.both(self.large)

    def test_equal_bundles(self):
        self.both(tuple(replace(self.proof) for _ in range(4097)))

    def test_distinct_slots(self):
        self.both(tuple(CrossDutyTests.pair(self, replica=f"r{j}")[1] for j in range(4097)))

    def test_invalid_element(self):
        self.both((None,) * 4097)

    def test_invalid_plan_element(self):
        self.both(self.large, plans=(None,))

    def test_empty_roster(self):
        self.both(self.large, "ROSTER", plans=())

    def test_container(self):
        self.both(list(self.large), "ROSTER")

    def test_budget_type(self):
        self.both(self.large, "BUDGET", budget=None)

    def test_no_visit(self):
        with patch.object(VisitBudget, "visit", side_effect=AssertionError):
            self.both(self.large)

    def test_exact_duplicate(self):
        with self.assertRaisesRegex(IdentityError, "^UNRESOLVED_SOURCE$"):
            check_cross_duty(self.large[:-1], (self.plan,), budget=self.b)
        self.assertGreater(self.b.used, 4096)

    def test_exact_collector(self):
        result = compose_identity._collect_identity_findings(
            self.large[:-1], (self.plan,), refs={("service", "worker"): 1}, budget=self.b,
        )
        self.assertEqual([x.code for x in result], ["UNRESOLVED_SOURCE"])

    def test_recovery(self):
        self.both(self.large)
        check_cross_duty((self.proof,), (self.plan,), budget=self.b)
