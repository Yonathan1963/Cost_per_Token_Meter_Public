import hashlib
import json
import unittest
from dataclasses import FrozenInstanceError, asdict, replace
from unittest.mock import patch

from ctm import compose_duties, compose_identity, compose_orchestration, compose_scope
from ctm.compose_bindings import BindingError, BindingInventory, consolidate_bindings, trace_bindings
from ctm.compose_decision import DecisionError, DutyFinding, FindingBudget
from ctm.compose_duties import DutyEntry, DutyError, DutyInventory, DutyTarget, ObservedConsumer
from ctm.compose_graph import GraphError, VisitBudget, build_graph
from ctm.compose_identity import (
    CatalogIdentity,
    IdentityEvidence,
    IdentityExpectation,
    PathExpectation,
    ResolvedIdentity,
    SessionIdentity,
)
from ctm.compose_orchestration import evaluate_offline_duties
from ctm.compose_scope import ExpectedReplica, ExpectedScope, ScopeError


class OrchestrationTests(unittest.TestCase):
    def setUp(self):
        self.b = VisitBudget()
        self.empty = BindingInventory((), ())
        self.configure()

    def bind(self, names, duplicate=False):
        values = "CTM_DATABASE_URL=x" + (", CTM_DATABASE_URL=y" if duplicate else "")
        body = ", ".join(n + ": {environment: [" + values + "]}" for n in names)
        graph = build_graph(("services: {" + body + "}").encode(), budget=self.b)
        pairs = trace_bindings(graph, source="base", document=1, budget=self.b)
        return consolidate_bindings(pairs, budget=self.b)

    def configure(self, count=1, enabled=True, forbidden=False, collision=False):
        target = DutyTarget("lab", "alpha", "db", "app")
        paths = () if forbidden else ("pool", "raw")
        names = tuple("worker" + str(i) for i in range(count))
        entries = tuple(DutyEntry("service", n, n, "jobs" + str(i), enabled,
                                  "forbidden" if forbidden else "required", paths,
                                  None if forbidden else "Private" + str(i)) for i, n in enumerate(names))
        inv = DutyInventory(1, 3, target, ("demo",), "a" * 40, entries)
        raw = json.dumps(asdict(inv)).encode()
        digest = hashlib.sha256(raw).hexdigest()
        active = enabled and not forbidden
        slots = tuple(ExpectedReplica("service", n, "r1") for n in names if active)
        scope = ExpectedScope(reviewed=inv, inventory_digest=digest, capture="capture1",
                              cluster_id="cluster1", replicas=slots, confirmed_empty=not active)
        plans = []
        proofs = []
        for i, slot in enumerate(slots):
            oid = 1 if collision else i + 1
            login = "login_" + str(oid)
            args = dict(target=target, kind="service", consumer=slot.consumer, duty=entries[i].duty,
                        replica="r1", revision=3, inventory_digest=digest, capture="capture1")
            r = ResolvedIdentity(**args, origin="config", login=login, identity_ref=entries[i].identity_ref)
            c = CatalogIdentity(**args, origin="catalog", cluster_id="cluster1", login=login, login_oid=oid,
                                capability="role_" + str(i), capability_oid=201 + i)
            rules = tuple(PathExpectation(path=p, origin="probe", current_user=login, current_oid=oid)
                          for p in paths)
            plans.append(IdentityExpectation(resolved=r, catalog=c, paths=rules))
            sessions = tuple(SessionIdentity(**args, origin="probe", path=p, cluster_id="cluster1",
                                             session_id=p + str(i), session_user=login, session_oid=oid,
                                             current_user=login, current_oid=oid) for p in paths)
            proofs.append(IdentityEvidence(r, c, sessions))
        self.args = dict(raw=raw, scope=scope, plans=tuple(plans), evidence=tuple(proofs), budget=self.b,
                         target=target, source_revision=inv.source_revision, profiles=inv.profiles,
                         reviewed=tuple((e.kind, e.command, e.duty) for e in entries),
                         observed=tuple(ObservedConsumer("service", n, n, enabled, paths if active else (), True)
                                        for n in names),
                         services=self.bind(names) if active else self.empty, cli=self.empty)
        self.item = self.args["observed"][0]
        self.scope = scope
        if proofs:
            self.proof = proofs[0]

    def evaluate(self, **kw):
        return evaluate_offline_duties(**(self.args | kw))

    def reject(self, code, **kw):
        result = self.evaluate(**kw)
        self.assertEqual((result.status, result.primary), ("REJECT", code))
        return result

    def test_o01_valid(self):
        self.assertEqual(self.evaluate().status, "OFFLINE_PASS")

    def test_o02_missing(self):
        self.reject("MISSING_DATABASE_BINDING", observed=(), services=self.empty)

    def test_o03_unknown(self):
        self.reject("UNKNOWN_DUTY", observed=(self.item, replace(self.item, consumer="extra")))
        other = replace(self.proof.resolved, consumer="extra")
        self.reject("UNKNOWN_DUTY", evidence=(self.proof, IdentityEvidence(other, None, ())))

    def test_o04_duplicate(self):
        self.reject("AMBIGUOUS_DUTY", observed=(self.item, self.item))

    def test_o05_unplanned(self):
        self.configure(enabled=False)
        self.reject("UNEXPECTED_DATABASE_BINDING", observed=(replace(self.item, paths=("pool",)),))
        self.reject("UNEXPECTED_DATABASE_BINDING", services=self.bind(("worker0",)))

    def test_o06_binding(self):
        self.reject("MISSING_DATABASE_BINDING", services=self.empty)

    def test_o07_missing_replica(self):
        self.assertFalse(self.reject("UNRESOLVED_SOURCE", evidence=()).complete)

    def test_o08_extra(self):
        other = replace(self.proof.resolved, replica="r2")
        self.reject("UNRESOLVED_SOURCE", evidence=(self.proof, IdentityEvidence(other, None, ())))

    def test_o09_catalog(self):
        self.reject("UNRESOLVED_SOURCE", evidence=(replace(self.proof, catalog=None),))

    def test_o10_pool(self):
        self.reject("UNRESOLVED_SOURCE", evidence=(replace(self.proof, sessions=self.proof.sessions[1:]),))

    def test_o11_raw(self):
        self.reject("UNRESOLVED_SOURCE", evidence=(replace(self.proof, sessions=self.proof.sessions[:1]),))

    def test_o12_collision(self):
        self.configure(2, collision=True)
        self.reject("CROSS_DUTY_LOGIN")

    def test_o13_combined(self):
        self.configure(3, collision=True)
        result = self.reject("CROSS_DUTY_LOGIN", evidence=self.args["evidence"][:2])
        self.assertIn("UNRESOLVED_SOURCE", [f.code for f in result.findings])

    def test_o14_contradiction(self):
        self.reject("UNRESOLVED_SOURCE", evidence=(self.proof, self.proof))
        c = replace(self.proof.catalog, login_oid=88)
        self.reject("UNRESOLVED_SOURCE", evidence=(replace(self.proof, catalog=c),))

    def test_o15_revision(self):
        with self.assertRaises(DutyError):
            self.evaluate(scope=replace(self.scope, reviewed=replace(self.scope.reviewed, revision=4)))

    def test_o16_digest(self):
        with self.assertRaises(DutyError):
            self.evaluate(raw=self.args["raw"] + b" ")

    def test_o17_target(self):
        with self.assertRaisesRegex(DutyError, "TARGET_DRIFT"):
            self.evaluate(target=replace(self.args["target"], database="other"))

    def test_o18_observation(self):
        self.reject("DUTY_INVENTORY_DRIFT", observed=())

    def test_o19_forbidden(self):
        proof = self.proof
        self.configure(forbidden=True)
        self.reject("UNEXPECTED_DATABASE_BINDING", services=self.bind(("worker0",)))
        self.reject("UNEXPECTED_DATABASE_BINDING", evidence=(proof,))

    def test_o20_disabled(self):
        self.configure(enabled=False)
        self.reject("DUTY_INVENTORY_DRIFT", observed=(replace(self.item, enabled=True),))

    def test_o21_empty(self):
        self.configure(forbidden=True)
        self.assertEqual(self.evaluate().status, "OFFLINE_PASS")

    def test_o22_unconfirmed(self):
        self.configure(enabled=False)
        with self.assertRaises(ScopeError):
            self.evaluate(scope=replace(self.scope, confirmed_empty=False))

    def test_o23_order(self):
        self.configure(2, collision=True)
        first = self.evaluate()
        self.assertEqual(first, self.evaluate(**{k: self.args[k][::-1] for k in ("observed", "plans", "evidence")}))

    def test_o24_priorities(self):
        result = self.reject("AMBIGUOUS_DUTY", observed=(self.item, self.item), evidence=(), services=self.empty)
        self.assertEqual(result.findings[-1].code, "UNRESOLVED_SOURCE")

    def test_o25_scope(self):
        with self.assertRaises(ScopeError):
            self.evaluate(plans=())

    def test_o26_limit(self):
        with patch("ctm.compose_graph.MAX_GRAPH_VISITS", self.b.used + 2), self.assertRaises(GraphError):
            self.evaluate()

    def test_o27_cap(self):
        self.configure(forbidden=True)
        with self.assertRaisesRegex(DecisionError, "LIMIT"):
            self.evaluate(evidence=(self.proof,) * 4096, services=self.bind(("worker0",)))

    def test_o28_redaction(self):
        result = self.evaluate(evidence=())
        for value in ("worker0", "Private0", "login_1", "capture1"):
            self.assertNotIn(value, repr((result, result.findings)))

    def test_o29_frozen(self):
        with self.assertRaises(FrozenInstanceError):
            self.evaluate().complete = False

    def test_o30_override(self):
        with self.assertRaises(TypeError):
            self.evaluate(complete=True)

    def test_o31_parse_once(self):
        with patch.object(compose_scope, "parse_duty_inventory", wraps=compose_scope.parse_duty_inventory) as parse:
            with patch.object(compose_duties, "parse_duty_inventory", side_effect=AssertionError):
                self.evaluate()
        parse.assert_called_once()
        self.assertIs(parse.call_args.kwargs["budget"], self.b)

    def test_o32_refs(self):
        collect = compose_identity._collect_identity_findings
        with patch.object(compose_identity, "_collect_identity_findings", wraps=collect) as spy:
            result = self.evaluate(evidence=(), services=self.empty)
        self.assertIs(spy.call_args.kwargs["budget"], self.b)
        self.assertEqual(spy.call_args.kwargs["refs"], {("service", "worker0"): 1})
        self.assertEqual([f.consumer for f in result.findings], [1, 1])

    def test_o33_structure(self):
        with self.assertRaisesRegex(BindingError, "MULTIPLE_BINDINGS"):
            self.evaluate(services=self.bind(("worker0",), duplicate=True))

    def test_o34_legacy(self):
        args = {k: v for k, v in self.args.items() if k not in ("scope", "plans", "evidence")}
        compose_duties.check_duty_alignment(**args, expected_digest=self.scope.inventory_digest, expected_revision=3)
        compose_identity.check_cross_duty(self.args["evidence"], self.args["plans"], budget=self.b)

    def outside(self, name="outside"):
        def other(item):
            return replace(item, consumer=name)

        p = self.proof
        return replace(p, resolved=other(p.resolved), catalog=other(p.catalog),
                       sessions=tuple(map(other, p.sessions)))

    def counted(self, **kw):
        allowance = FindingBudget()
        with patch.object(compose_orchestration, "FindingBudget", return_value=allowance) as factory:
            result = self.evaluate(**kw)
        factory.assert_called_once_with()
        self.assertEqual(len(result.findings), allowance.used)
        return result

    def test_so01_one(self):
        self.assertEqual(self.counted().status, "OFFLINE_PASS")

    def test_so02_duty(self):
        prepare = compose_duties._prepare_duties
        with patch.object(compose_duties, "_prepare_duties", wraps=prepare) as spy:
            self.counted(observed=(self.item,) * 2)
        self.assertEqual(spy.call_args.kwargs["finding_budget"].used, 1)

    def test_so03_identity(self):
        collect = compose_identity._collect_identity_findings
        with patch.object(compose_identity, "_collect_identity_findings", wraps=collect) as spy:
            self.counted(evidence=())
        self.assertEqual(spy.call_args.kwargs["finding_budget"].used, 1)

    def test_so04_same(self):
        with (
            patch.object(compose_duties, "_prepare_duties", wraps=compose_duties._prepare_duties) as duty,
            patch.object(compose_identity, "_collect_identity_findings",
                         wraps=compose_identity._collect_identity_findings) as identity,
        ):
            self.evaluate()
        self.assertIs(duty.call_args.kwargs["finding_budget"], identity.call_args.kwargs["finding_budget"])

    def test_so05_outside(self):
        result = self.counted(evidence=(self.proof, self.outside()))
        self.assertEqual([f.code for f in result.findings], ["UNKNOWN_DUTY"])

    def test_so06_repeats(self):
        result = self.counted(evidence=(self.proof,) + (self.outside(),) * 3)
        self.assertEqual(len(result.findings), 3)
        self.assertEqual(len(set(result.findings)), 1)

    def test_so07_disabled(self):
        self.configure(enabled=False)
        result = self.counted(observed=(replace(self.item, paths=("pool",)),))
        self.assertIn("UNEXPECTED_DATABASE_BINDING", [f.code for f in result.findings])

    def test_so08_forbidden(self):
        proof = self.proof
        self.configure(forbidden=True)
        self.assertEqual(self.counted(evidence=(proof,)).primary, "UNEXPECTED_DATABASE_BINDING")

    def test_so09_below(self):
        result = self.counted(evidence=(self.outside(),) * 4094)
        self.assertEqual((len(result.findings), result.status), (4095, "REJECT"))

    def test_so10_exact(self):
        result = self.counted(observed=(self.item,) * 2, evidence=(self.outside(),) * 4094)
        self.assertEqual((len(result.findings), result.status), (4096, "REJECT"))

    def test_so11_identity_overflow(self):
        with (
            patch.object(compose_identity, "DutyFinding", side_effect=AssertionError) as ctor,
            patch.object(compose_orchestration, "evaluate_duty_findings", side_effect=AssertionError) as final,
            self.assertRaisesRegex(DecisionError, "^LIMIT$"),
        ):
            self.evaluate(evidence=(self.outside(),) * 4096)
        ctor.assert_not_called()
        final.assert_not_called()

    def test_so12_outside_overflow(self):
        with (
            patch.object(compose_orchestration, "DutyFinding", side_effect=AssertionError) as ctor,
            self.assertRaisesRegex(DecisionError, "^LIMIT$"),
        ):
            self.evaluate(observed=(self.item,) * 2, evidence=(self.outside(),) * 4096)
        ctor.assert_not_called()

    def test_so13_last_outside(self):
        self.configure(forbidden=True)
        result = self.counted(evidence=(self.outside(),) * 4096)
        self.assertEqual(len(set(result.findings)), 1)
        self.assertEqual(len(result.findings), 4096)

    def test_so14_order(self):
        items = self.outside("zeta"), self.outside("alpha")
        self.assertEqual(self.counted(evidence=items), self.counted(evidence=items[::-1]))

    def test_so15_priority(self):
        result = self.counted(observed=(self.item,) * 2, evidence=(self.outside(),))
        self.assertEqual([x.code for x in result.findings],
                         ["UNKNOWN_DUTY", "AMBIGUOUS_DUTY", "UNRESOLVED_SOURCE"])

    def test_so16_visit_first(self):
        with patch("ctm.compose_graph.MAX_GRAPH_VISITS", self.b.used), self.assertRaises(GraphError):
            self.evaluate(evidence=(self.outside(),) * 4096)

    def test_so17_unreserved(self):
        with (
            patch.object(compose_identity, "_collect_identity_findings",
                         return_value=(DutyFinding("UNRESOLVED_SOURCE"),)),
            self.assertRaisesRegex(DecisionError, "^ACCOUNTING$"),
        ):
            self.evaluate()

    def test_so18_lost(self):
        def lose(*args, finding_budget, **kwargs):
            finding_budget.reserve()
            return ()

        with (
            patch.object(compose_identity, "_collect_identity_findings", side_effect=lose),
            self.assertRaisesRegex(DecisionError, "^ACCOUNTING$"),
        ):
            self.evaluate()

    def test_so19_recovery(self):
        with self.assertRaisesRegex(DecisionError, "^LIMIT$"):
            self.evaluate(evidence=(self.outside(),) * 4096)
        self.assertEqual(self.evaluate(budget=VisitBudget()).status, "OFFLINE_PASS")

    def test_so20_isolation(self):
        prepare = compose_duties._prepare_duties
        with patch.object(compose_duties, "_prepare_duties", wraps=prepare) as spy:
            self.evaluate(evidence=())
            self.evaluate()
        a, b = [call.kwargs["finding_budget"] for call in spy.call_args_list]
        self.assertIsNot(a, b)
        self.assertEqual((a.used, b.used), (1, 0))

    def deny_count(self, evidence, **kw):
        start = self.b.used
        with (
            patch.object(compose_duties, "_prepare_duties", side_effect=AssertionError),
            patch.object(compose_orchestration, "FindingBudget", side_effect=AssertionError),
            patch.object(compose_orchestration, "evaluate_duty_findings", side_effect=AssertionError),
            self.assertRaisesRegex(compose_identity.IdentityError, "^EVIDENCE_LIMIT$"),
        ):
            self.evaluate(evidence=evidence, **kw)
        self.assertEqual(self.b.used, start)

    def test_intake_repeated(self):
        self.deny_count((self.proof,) * 4097)

    def test_intake_equal(self):
        self.deny_count(tuple(replace(self.proof) for _ in range(4097)))

    def test_intake_distinct(self):
        self.deny_count(tuple(self.outside(f"extra{i}") for i in range(4097)))

    def test_intake_before_filter(self):
        self.deny_count((self.proof,) + (self.outside(),) * 4096)

    def test_intake_before_item(self):
        self.deny_count((None,) * 4097)

    def test_intake_before_coverage(self):
        self.deny_count((self.proof,) * 4097, plans=())

    def test_intake_no_plans(self):
        self.configure(forbidden=True)
        self.deny_count((self.outside(),) * 4097)

    def test_intake_container(self):
        with self.assertRaisesRegex(compose_identity.IdentityError, "^EVIDENCE$"):
            self.evaluate(evidence=[self.proof] * 4097)

    def test_intake_input_types(self):
        for key in ("budget", "scope"):
            with self.assertRaisesRegex(ScopeError, "^INPUT$"):
                self.evaluate(evidence=(self.proof,) * 4097, **{key: None})

    def test_intake_exhausted(self):
        with patch("ctm.compose_graph.MAX_GRAPH_VISITS", self.b.used):
            self.deny_count((self.proof,) * 4097)

    def test_intake_exact_mixed(self):
        result = self.counted(evidence=(self.proof,) + (self.outside(),) * 4095)
        self.assertEqual((result.primary, len(result.findings)), ("UNKNOWN_DUTY", 4095))

    def test_intake_recovery(self):
        self.deny_count((self.proof,) * 4097)
        self.assertEqual(self.evaluate().status, "OFFLINE_PASS")
