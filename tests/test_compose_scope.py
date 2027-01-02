import hashlib
import json
import unittest
from dataclasses import FrozenInstanceError, asdict, replace
from unittest.mock import patch

from ctm import compose_scope
from ctm.compose_duties import DutyEntry, DutyError, DutyInventory, DutyTarget
from ctm.compose_graph import GraphError, VisitBudget
from ctm.compose_identity import CatalogIdentity, IdentityExpectation, PathExpectation, ResolvedIdentity
from ctm.compose_scope import (
    MAX_REPLICAS,
    ExpectedReplica,
    ExpectedScope,
    ScopeError,
    validate_expected_scope,
)


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.b = VisitBudget()
        self.target = DutyTarget("lab", "alpha", "db", "app")
        self.entry = DutyEntry("service", "worker", "worker", "jobs", True, "required", ("pool", "raw"), "Private")
        self.inv = DutyInventory(1, 3, self.target, ("a", "b"), "a" * 40, (self.entry,))
        self.slots = tuple(ExpectedReplica("service", "worker", r) for r in ("r1", "r2"))
        self.configure(self.inv, self.slots)
        self.plans = tuple(self.plan(r.replica) for r in self.slots)

    def configure(self, inv, slots, empty=False):
        self.raw = json.dumps(asdict(inv)).encode()
        self.scope = ExpectedScope(reviewed=inv, inventory_digest=hashlib.sha256(self.raw).hexdigest(),
                                   capture="capture1", cluster_id="cluster1", replicas=slots, confirmed_empty=empty)

    def plan(self, replica, **changes):
        args = dict(target=self.target, kind="service", consumer="worker", duty="jobs", replica=replica,
                    revision=3, inventory_digest=self.scope.inventory_digest, capture="capture1")
        args.update(changes)
        r = ResolvedIdentity(**args, origin="config", login="jobs_login", identity_ref="Private")
        c = CatalogIdentity(**args, origin="catalog", cluster_id="cluster1", login=r.login, login_oid=1,
                            capability="jobs_role", capability_oid=2)
        paths = tuple(PathExpectation(path=p, origin="probe", current_user=r.login, current_oid=1)
                      for p in ("pool", "raw"))
        return IdentityExpectation(resolved=r, catalog=c, paths=paths)

    def validate(self, plans=None, **changes):
        return validate_expected_scope(self.raw, scope=replace(self.scope, **changes),
                                       plans=self.plans if plans is None else plans, budget=self.b)

    def reject(self, code, plans=None, **changes):
        with self.assertRaisesRegex(ScopeError, "^" + code + "$"):
            self.validate(plans, **changes)

    def changed(self, **kw):
        return self.plans[0], self.plan("r2", **kw)

    def test_s01_valid(self):
        result = self.validate()
        self.assertEqual((result.inventory, result.plans), (self.inv, self.plans))

    def test_s02_target(self):
        with self.assertRaises(DutyError):
            replace(self.inv, target=None)

    def test_s03_cluster(self):
        self.reject("TARGET", cluster_id="other")

    def test_s04_database_schema(self):
        for key in ("database", "schema", "environment", "cluster"):
            target = replace(self.target, **{key: "other"})
            self.reject("TARGET", reviewed=replace(self.inv, target=target))

    def test_s05_revision(self):
        with self.assertRaises(DutyError):
            self.validate(reviewed=replace(self.inv, revision=4))

    def test_s06_digest(self):
        with self.assertRaises(DutyError):
            self.validate(inventory_digest="b" * 64)

    def test_s07_source(self):
        self.reject("SOURCE_REVISION", reviewed=replace(self.inv, source_revision="b" * 40))

    def test_s08_profiles(self):
        self.reject("PROFILES", reviewed=replace(self.inv, profiles=("a",)))

    def test_s09_missing(self):
        extra = replace(self.entry, consumer="missing")
        self.reject("CONSUMERS", reviewed=replace(self.inv, entries=(self.entry, extra)))

    def test_s10_extra(self):
        extra = replace(self.entry, consumer="extra")
        self.configure(replace(self.inv, entries=(self.entry, extra)), self.slots)
        self.reject("CONSUMERS", reviewed=self.inv)

    def test_s11_missing_replica(self):
        self.reject("PLAN_COVERAGE", self.plans[:1])
        self.reject("REPLICA_COVERAGE", replicas=())

    def test_s12_extra_replica(self):
        self.reject("PLAN_COVERAGE", self.plans + (self.plan("r3"),))
        self.reject("PLAN_COVERAGE", (self.plans[0], self.plan("r3")))

    def test_s13_duplicates(self):
        self.reject("DUPLICATE_REPLICA", replicas=self.slots * 2)
        self.reject("DUPLICATE_PLAN", self.plans * 2)

    def test_s14_duty(self):
        self.reject("ASSIGNMENT", self.changed(duty="other"))

    def test_s15_reference(self):
        p, q = self.plans
        self.reject("ASSIGNMENT", (p, replace(q, resolved=replace(q.resolved, identity_ref="other"))))

    def test_s16_missing_path(self):
        p, q = self.plans
        self.reject("PATHS", (p, replace(q, paths=q.paths[:1])))

    def test_s17_extra_path(self):
        self.configure(replace(self.inv, entries=(replace(self.entry, paths=("pool",)),)), self.slots)
        self.reject("PATHS", (self.plan("r1"), self.plan("r2")))

    def test_s18_capture(self):
        self.reject("CAPTURE", self.changed(capture="other"))

    def test_s19_mixed_revision(self):
        self.reject("INVENTORY", self.changed(revision=4))

    def test_s20_mixed_pin(self):
        self.reject("INVENTORY", self.changed(inventory_digest="b" * 64))

    def test_s21_mixed_target(self):
        self.reject("TARGET", self.changed(target=replace(self.target, database="other")))

    def test_s22_disabled(self):
        self.configure(replace(self.inv, entries=(replace(self.entry, enabled=False),)), (), True)
        self.reject("PLAN_COVERAGE")
        self.assertFalse(self.validate(()).plans)

    def test_s23_forbidden(self):
        entry = replace(self.entry, need="forbidden", paths=(), identity_ref=None)
        self.configure(replace(self.inv, entries=(entry,)), self.slots)
        self.reject("REPLICA_COVERAGE")

    def test_s24_unresolved(self):
        entry = replace(self.entry, need="unresolved", paths=(), identity_ref=None)
        self.configure(replace(self.inv, entries=(entry,)), (), True)
        self.reject("UNRESOLVED_SOURCE", ())

    def test_s25_empty(self):
        entry = replace(self.entry, need="forbidden", paths=(), identity_ref=None)
        self.configure(replace(self.inv, entries=(entry,)), (), True)
        self.assertEqual(self.validate(()).plans, ())

    def test_s26_unconfirmed(self):
        self.reject("EMPTY_SCOPE", confirmed_empty=True)
        self.configure(replace(self.inv, entries=(replace(self.entry, enabled=False),)), ())
        self.reject("EMPTY_SCOPE", ())

    def test_s27_order(self):
        plans = tuple(replace(p, paths=p.paths[::-1]) for p in self.plans[::-1])
        self.assertEqual(self.validate(), self.validate(plans, replicas=self.slots[::-1],
                                                       reviewed=replace(self.inv, profiles=("b", "a"))))

    def test_s28_redaction(self):
        self.assertNotIn("Private", repr((self.scope, self.validate())))
        with self.assertRaisesRegex(ScopeError, "^CONTEXT$"):
            self.validate(capture="Private://secret")

    def test_s29_budget(self):
        self.reject("REPLICAS", replicas=self.slots * (MAX_REPLICAS // 2 + 1))
        self.validate()
        cost = self.b.used
        for _ in range(100_000 - 2 * cost):
            self.b.visit()
        self.validate()
        self.assertEqual(self.b.used, 100_000)
        with self.assertRaises(GraphError):
            self.validate()

    def test_s30_frozen(self):
        result = self.validate()
        with self.assertRaises(FrozenInstanceError):
            result.capture = "other"
        with self.assertRaises(FrozenInstanceError):
            self.scope.confirmed_empty = True

    def test_parse_once(self):
        with patch.object(compose_scope, "parse_duty_inventory", wraps=compose_scope.parse_duty_inventory) as spy:
            self.validate()
            spy.assert_called_once()
            self.assertIs(spy.call_args.kwargs["budget"], self.b)

    def test_types(self):
        self.reject("PLANS", list(self.plans))
        self.reject("PLAN", (None,))
        self.reject("EMPTY_FLAG", confirmed_empty=1)
        self.reject("REPLICAS", replicas=list(self.slots))
        self.reject("REVIEW", reviewed=None)
        self.reject("DIGEST", inventory_digest="bad")
        self.reject("PLAN_COVERAGE", self.changed(kind="cli"))
