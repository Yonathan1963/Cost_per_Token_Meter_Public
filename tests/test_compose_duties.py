import hashlib
import json
import unittest
from dataclasses import FrozenInstanceError, replace
from unittest.mock import patch

from ctm import compose_duties, compose_identity, compose_scope
from ctm.compose_bindings import BindingError, BindingInventory, consolidate_bindings, trace_bindings
from ctm.compose_decision import DecisionError, FindingBudget
from ctm.compose_duties import (
    MAX_BYTES,
    MAX_ENTRIES,
    MAX_PROFILES,
    DutyError,
    DutyTarget,
    ObservedConsumer,
    check_duty_alignment,
    parse_duty_inventory,
)
from ctm.compose_graph import GraphError, VisitBudget, build_graph
from ctm.compose_identity import CatalogIdentity, IdentityExpectation, PathExpectation, ResolvedIdentity
from ctm.compose_scope import ExpectedReplica, ExpectedScope, ScopeError


def encode(obj):
    return json.dumps(obj, separators=(",", ":")).encode()


class DutyTests(unittest.TestCase):
    def setUp(self):
        self.entry = dict(kind="service", consumer="api", command="api", duty="runtime", enabled=True,
                          need="required", paths=["pool"], identity_ref="PrivateLabel")
        self.obj = dict(version=1, revision=3, source_revision="a" * 40, profiles=["demo"],
                        target=dict(environment="lab", cluster="test", database="db", schema="app"),
                        entries=[self.entry])
        self.budget = VisitBudget()

    def parse(self, raw=None, revision=3, pin=None):
        raw = encode(self.obj) if raw is None else raw
        return parse_duty_inventory(raw, expected_digest=hashlib.sha256(raw).hexdigest() if pin is None else pin,
                                    expected_revision=revision, budget=self.budget)

    def reject(self, raw=None, **options):
        with self.assertRaises(DutyError) as error:
            self.parse(raw, **options)
        self.assertEqual(error.exception.code, "DUTY_INVENTORY_DRIFT")
        self.assertNotIn("PrivateLabel", str(error.exception))
        return error.exception.reason

    def test_round_trip(self):
        inv = self.parse()
        self.assertEqual(inv, self.parse())
        self.assertEqual((inv.target.schema, inv.profiles, inv.entries[0].paths), ("app", ("demo",), ("pool",)))

    def test_frozen(self):
        inv = self.parse()
        for item, name in ((inv, "entries"), (inv.target, "cluster"), (inv.entries[0], "enabled")):
            with self.assertRaises(FrozenInstanceError):
                setattr(item, name, None)
        with self.assertRaises(DutyError):
            replace(inv, profiles=[])
        with self.assertRaises(DutyError):
            replace(inv.entries[0], paths=["pool"])

    def test_pin_first(self):
        raw = encode(self.obj)
        pin = hashlib.sha256(raw).hexdigest()
        for changed in (raw + b"\n", b"PrivateLabel", b"\xff"):
            self.assertEqual(self.reject(changed, pin=pin), "PIN")
        for bad in (pin.upper(), pin[:-1], True, b"x"):
            self.assertEqual(self.reject(pin=bad), "PIN")

    def test_revision(self):
        for rev in (1, 4, True, 0, -1, "3"):
            self.reject(revision=rev)
        for field in ("version", "revision"):
            for value in (True, 0, -1, 1.0, "1", None, 4):
                self.reject(encode(dict(self.obj, **{field: value})))

    def test_commit(self):
        for value in ("0" * 40, "a" * 39, "A" * 40, "g" * 40, None):
            self.reject(encode(dict(self.obj, source_revision=value)))

    def test_encoding(self):
        for data in (b"", b"\xff", b"\xef\xbb\xbf" + encode(self.obj), b"[]", b"{}{}", b"[" * 4000,
                     b"NaN", b"Infinity", b"-Infinity", b"1e5", b"null"):
            self.reject(data)
        self.reject(bytearray(encode(self.obj)))

    def test_duplicate_keys(self):
        raw = encode(self.obj)
        for key in (b"version", b"cluster", b"paths"):
            marker = b'"' + key + b'":'
            self.assertEqual(self.reject(raw.replace(marker, marker + b'0,' + marker)), "DUPLICATE_KEY")
        self.assertEqual(self.reject(br'{"kind":1,"k\u0069nd":2}'), "DUPLICATE_KEY")

    def test_exact_fields(self):
        for obj in (self.obj, self.obj["target"], self.entry):
            obj["PrivateLabel"] = "x"
            self.reject()
            del obj["PrivateLabel"]
            for key in tuple(obj):
                value = obj.pop(key)
                self.reject()
                obj[key] = value

    def test_target(self):
        for schema in ("pg_lab", "public", "information_schema", "A", "a" * 64, 42):
            self.obj["target"]["schema"] = schema
            self.reject()

    def test_profiles(self):
        for bad in (None, {}, "demo", ["a", "a"], [False], [""]):
            self.reject(encode(dict(self.obj, profiles=bad)))
        self.obj["profiles"] = []
        self.assertEqual(self.parse().profiles, ())
        self.obj["profiles"] = [f"p{i}" for i in range(MAX_PROFILES)]
        self.parse()
        self.obj["profiles"].append("extra")
        self.reject()

    def test_entry_shape(self):
        for field, value in (("kind", "other"), ("consumer", "bad name"), ("enabled", 1),
                             ("command", "api --help"), ("duty", []), ("need", "optional"),
                             ("identity_ref", "PrivateLabel://x"), ("paths", "pool")):
            self.reject(encode(dict(self.obj, entries=[dict(self.entry, **{field: value})])))

    def test_required(self):
        for paths in ([], ["pool", "pool"], ["raw", "pool", "raw"], ["unknown"], [None]):
            self.entry["paths"] = paths
            self.reject()
        self.entry["paths"] = ["raw", "pool"]
        self.parse()
        self.entry["identity_ref"] = None
        self.reject()

    def test_nonrequired(self):
        for need in ("unresolved", "forbidden"):
            self.entry.update(need=need, paths=[], identity_ref=None)
            self.assertEqual(self.parse().entries[0].need, need)
            self.entry["paths"] = ["raw"]
            self.reject()
            self.entry.update(paths=[], identity_ref="ref")
            self.reject()

    def test_duplicate_entry(self):
        for other in (self.entry, dict(self.entry, enabled=False), dict(self.entry, duty="other")):
            with self.assertRaises(DutyError) as error:
                self.parse(encode(dict(self.obj, entries=[self.entry, other])))
            self.assertEqual(error.exception.code, "AMBIGUOUS_DUTY")

    def test_kind_and_order(self):
        self.obj["entries"].append(dict(self.entry, kind="cli", enabled=False, command="import-workbook"))
        self.assertEqual([e.kind for e in self.parse().entries], ["service", "cli"])

    def test_entries_limit(self):
        for bad in ([], None, {}, [False]):
            self.reject(encode(dict(self.obj, entries=bad)))
        self.obj["entries"] = [dict(self.entry, consumer=f"s{i}") for i in range(MAX_ENTRIES)]
        self.parse()
        self.obj["entries"].append(self.entry)
        self.reject()

    def test_bytes_limit(self):
        raw = encode(self.obj).ljust(MAX_BYTES)
        self.parse(raw)
        self.reject(raw + b" ")

    def test_budget(self):
        for _ in range(100_000 - 5):
            self.budget.visit()
        self.parse()
        self.assertEqual(self.budget.used, 100_000)
        with self.assertRaises(GraphError):
            self.parse()

    def test_redaction(self):
        inv = self.parse()
        self.assertNotIn("PrivateLabel", repr((inv, inv.target, inv.entries)))
        self.reject(b'{"PrivateLabel":')


class AlignmentTests(unittest.TestCase):
    def setUp(self):
        self.b = VisitBudget()
        self.entry = dict(kind="service", consumer="api", command="api", duty="runtime", enabled=True,
                          need="required", paths=["pool"], identity_ref="PrivateLabel")
        self.item = ObservedConsumer("service", "api", "api", True, ("pool",), True)
        self.obj = dict(version=1, revision=3, source_revision="a" * 40, profiles=["demo", "local"],
                        target=dict(environment="lab", cluster="test", database="db", schema="app"),
                        entries=[self.entry])
        self.empty = BindingInventory((), ())
        self.args = dict(target=DutyTarget(**self.obj["target"]), profiles=("local", "demo"),
                         source_revision="a" * 40, reviewed=(("service", "api", "runtime"),),
                         observed=(self.item,), services=self.bind(b"api: {environment: [CTM_DATABASE_URL=x]}"),
                         cli=self.empty, expected_revision=3, budget=self.b)

    def bind(self, body):
        graph = build_graph(b"services: {" + body + b"}", budget=self.b)
        pairs = trace_bindings(graph, source="base", document=1, budget=self.b)
        return consolidate_bindings(pairs, budget=self.b)

    def run_check(self, **kw):
        raw = encode(self.obj)
        args = dict(self.args, **kw)
        args.setdefault("expected_digest", hashlib.sha256(raw).hexdigest())
        check_duty_alignment(raw, **args)

    def reject(self, code, **kw):
        with self.assertRaises(DutyError) as caught:
            self.run_check(**kw)
        self.assertEqual(caught.exception.code, code)
        self.assertNotIn("PrivateLabel", str(caught.exception))
        return caught.exception

    def test_alignment(self):
        self.run_check()
        self.run_check(profiles=("demo", "local"))

    def test_target(self):
        self.reject("DUTY_INVENTORY_DRIFT", target=replace(self.args["target"], cluster="other"))

    def test_revision(self):
        for kw in (dict(source_revision="b" * 40), dict(expected_revision=4), dict(expected_digest="0" * 64)):
            self.reject("DUTY_INVENTORY_DRIFT", **kw)

    def test_profile(self):
        for value in (("local", "local"), (), ("demo", "other"), ["demo", "local"]):
            self.reject("DUTY_INVENTORY_DRIFT", profiles=value)

    def test_command(self):
        for item in (replace(self.item, command="seed"), replace(self.item, entrypoint_verified=False)):
            self.reject("DUTY_INVENTORY_DRIFT", observed=(item,))

    def test_disabled(self):
        self.entry["enabled"] = False
        self.reject("DUTY_INVENTORY_DRIFT")
        self.run_check(observed=(replace(self.item, enabled=False, paths=()),), services=self.empty)

    def test_unknown_without_binding(self):
        self.reject("UNKNOWN_DUTY", observed=(self.item, replace(self.item, consumer="PrivateLabel", paths=())))

    def test_unknown_duty(self):
        self.entry["duty"] = "unreviewed"
        self.reject("UNKNOWN_DUTY")

    def test_ambiguous(self):
        self.reject("AMBIGUOUS_DUTY", observed=(self.item, self.item))

    def test_missing(self):
        self.reject("MISSING_DATABASE_BINDING", services=self.empty)
        self.reject("MISSING_DATABASE_BINDING", observed=(), services=self.empty)

    def test_orphan(self):
        self.reject("UNKNOWN_DUTY", services=self.bind(b"other: {environment: [CTM_DATABASE_URL=x]}"))
        self.reject("DUTY_INVENTORY_DRIFT", observed=())

    def test_forbidden(self):
        self.entry.update(need="forbidden", paths=[], identity_ref=None)
        obs = (replace(self.item, paths=()),)
        self.reject("UNEXPECTED_DATABASE_BINDING", observed=obs)
        self.reject("UNEXPECTED_DATABASE_BINDING", services=self.empty)
        self.run_check(services=self.empty, observed=obs)

    def test_unresolved(self):
        self.entry.update(need="unresolved", paths=[], identity_ref=None)
        self.reject("UNRESOLVED_SOURCE")
        self.reject("UNRESOLVED_SOURCE", services=self.empty, observed=(replace(self.item, paths=()),))

    def test_paths(self):
        self.reject("UNEXPECTED_DATABASE_BINDING", observed=(replace(self.item, paths=("pool", "raw")),))
        self.entry["paths"].append("raw")
        self.reject("UNRESOLVED_SOURCE")
        self.run_check(observed=(replace(self.item, paths=("raw", "pool")),))

    def test_priority(self):
        extra = replace(self.item, consumer="other")
        for group in ((extra, self.item), (self.item, extra)):
            error = self.reject("UNKNOWN_DUTY", observed=group, services=self.empty)
            self.assertEqual(error.findings, ("UNKNOWN_DUTY", "MISSING_DATABASE_BINDING"))
            self.reject("DUTY_INVENTORY_DRIFT", observed=group + (replace(self.item, enabled=False),))

    def test_cli_namespace(self):
        self.obj["entries"].append(dict(self.entry, kind="cli", command="allocate", duty="allocation"))
        self.args["reviewed"] += (("cli", "allocate", "allocation"),)
        self.args["observed"] += (replace(self.item, kind="cli", command="allocate"),)
        self.reject("MISSING_DATABASE_BINDING")
        self.run_check(cli=self.args["services"])

    def test_structural_conflict(self):
        inv = self.bind(b"api: {environment: [CTM_DATABASE_URL=x, CTM_DATABASE_URL=x]}")
        with self.assertRaisesRegex(BindingError, "MULTIPLE_BINDINGS"):
            self.run_check(services=inv)

    def test_alias_overlap(self):
        graph = build_graph(b"x: &s {environment: &e {CTM_DATABASE_URL: x}}\n"
                            b"services: {api: {<<: *s, environment: *e}}", budget=self.b)
        pairs = trace_bindings(graph, source="base", document=1, budget=self.b)
        self.run_check(services=consolidate_bindings(pairs, budget=self.b))

    def test_malformed(self):
        for kw in (dict(reviewed=()), dict(observed=[self.item]), dict(cli=None), dict(observed=(None,))):
            self.reject("DUTY_INVENTORY_DRIFT", **kw)
        with self.assertRaises(DutyError):
            replace(self.item, enabled=1)

    def test_budget(self):
        start = self.b.used
        self.run_check()
        cost = self.b.used - start
        for _ in range(100_000 - self.b.used - cost):
            self.b.visit()
        self.run_check()
        self.assertEqual(self.b.used, 100_000)
        with self.assertRaises(GraphError):
            self.run_check()

    def collect(self, **kw):
        raw = encode(self.obj)
        args = dict(self.args, **kw)
        args.setdefault("expected_digest", hashlib.sha256(raw).hexdigest())
        return compose_duties._collect_duty_findings(raw, **args)

    def test_collect_valid(self):
        self.assertEqual(self.collect(), ())
        self.assertIsNone(self.run_check())

    def test_collect_unknown(self):
        a = replace(self.item, consumer="aaa")
        z = replace(self.item, consumer="zzz")
        group = (z, self.item, a)
        result = self.collect(observed=group)
        self.assertEqual(result, self.collect(observed=group[::-1]))
        self.assertEqual([(f.code, f.consumer) for f in result], [("UNKNOWN_DUTY", 2), ("UNKNOWN_DUTY", 3)])

    def test_collect_reviewed_first(self):
        before = self.collect(services=self.empty)
        extra = replace(self.item, consumer="aaa")
        after = self.collect(services=self.empty, observed=(extra, self.item))
        self.assertEqual(after[-1:], before)
        self.assertEqual(before[0].consumer, 1)

    def test_collect_namespace(self):
        extra = replace(self.item, kind="cli")
        result = self.collect(observed=(extra, self.item), services=self.empty)
        self.assertEqual([(f.kind, f.consumer) for f in result], [("cli", 2), ("service", 1)])

    def test_collect_inventory_order(self):
        self.obj["entries"].append(dict(self.entry, consumer="worker"))
        first = self.collect(observed=(), services=self.empty)
        self.obj["entries"].reverse()
        self.assertEqual(first, self.collect(observed=(), services=self.empty))
        self.assertEqual([f.consumer for f in first], [1, 2])

    def test_collect_duplicates(self):
        group = (self.item,) * 3
        result = self.collect(observed=group)
        self.assertEqual([f.code for f in result], ["AMBIGUOUS_DUTY"] * 2)
        self.assertEqual(self.reject("AMBIGUOUS_DUTY", observed=group).findings, ("AMBIGUOUS_DUTY",))

    def test_collect_paths(self):
        result = self.collect(observed=(replace(self.item, paths=("raw",)),))
        self.assertEqual([(f.code, f.path) for f in result],
                         [("UNEXPECTED_DATABASE_BINDING", "raw"), ("UNRESOLVED_SOURCE", "pool")])

    def test_collect_missing_both(self):
        self.entry["paths"].append("raw")
        result = self.collect(observed=(replace(self.item, paths=()),))
        self.assertEqual([f.path for f in result], ["pool", "raw"])

    def test_collect_forbidden(self):
        self.entry.update(need="forbidden", paths=[], identity_ref=None)
        result = self.collect(observed=(replace(self.item, paths=("raw", "pool")),))
        self.assertEqual([f.path for f in result], ["pool", "raw", ""])
        d = self.args["services"].declarations[0]
        self.assertEqual((result[-1].source, result[-1].line, result[-1].column), (1, d.line, d.column))

    def test_collect_orphan(self):
        result = self.collect(services=self.bind(b"hidden: {environment: [CTM_DATABASE_URL=x]}"))
        self.assertEqual(result[0].code, "UNKNOWN_DUTY")
        self.assertGreater(result[0].line, 0)
        self.assertEqual(result[1].source, 0)

    def test_collect_legacy(self):
        kw = dict(services=self.empty, observed=(replace(self.item, enabled=False, paths=("raw",)),))
        result = self.collect(**kw)
        error = self.reject("DUTY_INVENTORY_DRIFT", **kw)
        self.assertEqual(tuple(f.code for f in result), error.findings)
        self.assertEqual(len(result), 4)

    def test_collect_unresolved(self):
        self.entry.update(need="unresolved", paths=[], identity_ref=None)
        self.assertEqual(self.collect()[0].code, "UNRESOLVED_SOURCE")

    def test_collect_pin(self):
        with self.assertRaises(DutyError):
            self.collect(expected_digest="0" * 64)

    def test_collect_structure(self):
        inv = self.bind(b"api: {environment: [CTM_DATABASE_URL=x, CTM_DATABASE_URL=x]}")
        with self.assertRaisesRegex(BindingError, "MULTIPLE_BINDINGS"):
            self.collect(services=inv)

    def test_collect_redaction(self):
        item = replace(self.item, consumer="PrivateLabel")
        findings = self.collect(observed=(item,))
        for f in findings:
            self.assertNotIn("PrivateLabel", repr((f, f._key())))

    def test_collect_frozen(self):
        result = self.collect(services=self.empty)
        self.assertIsInstance(result, tuple)
        with self.assertRaises(FrozenInstanceError):
            result[0].consumer = 4

    def test_collect_budget(self):
        start = self.b.used
        self.collect(services=self.empty)
        cost = self.b.used - start
        for _ in range(100_001 - cost - self.b.used):
            self.b.visit()
        with self.assertRaisesRegex(GraphError, "GRAPH_VISIT_LIMIT"):
            self.collect(services=self.empty)

    def shared_inputs(self):
        raw = encode(self.obj)
        digest = hashlib.sha256(raw).hexdigest()
        inv = parse_duty_inventory(raw, expected_digest=digest, expected_revision=3, budget=VisitBudget())
        slot = ExpectedReplica("service", "api", "r1")
        scope = ExpectedScope(reviewed=inv, inventory_digest=digest, cluster_id="cluster1",
                              capture="capture1", replicas=(slot,))
        common = dict(target=inv.target, kind="service", consumer="api", duty="runtime", replica="r1",
                      revision=3, inventory_digest=digest, capture="capture1")
        r = ResolvedIdentity(**common, identity_ref="PrivateLabel", login="api_login", origin="config")
        c = CatalogIdentity(**common, cluster_id="cluster1", login=r.login, login_oid=1,
                            capability="api_role", capability_oid=2, origin="catalog")
        path = PathExpectation(path="pool", origin="probe", current_user=r.login, current_oid=1)
        plan = IdentityExpectation(resolved=r, catalog=c, paths=(path,))
        args = dict(self.args, raw=raw, scope=scope, plans=(plan,))
        del args["expected_revision"]
        return args

    def shared(self, **kw):
        return compose_duties._prepare_duties(**(self.shared_inputs() | kw))

    def test_shared_once(self):
        args = self.shared_inputs()
        process = compose_duties._process_inventory
        with (
            patch.object(compose_scope, "parse_duty_inventory", wraps=parse_duty_inventory) as parser,
            patch.object(compose_duties, "parse_duty_inventory", side_effect=AssertionError),
            patch.object(compose_duties, "_process_inventory", wraps=process) as core,
            patch.object(compose_duties, "_consumer_refs", wraps=compose_duties._consumer_refs) as refs,
        ):
            validated, result = compose_duties._prepare_duties(**args)
            self.assertEqual(result.findings, ())
            parser.assert_called_once()
            core.assert_called_once()
            refs.assert_called_once()
            self.assertIs(core.call_args.args[0], validated.inventory)
            self.assertIs(parser.call_args.kwargs["budget"], self.b)
            self.assertIs(core.call_args.kwargs["budget"], self.b)
            self.assertIs(refs.call_args.args[-1], self.b)

    def test_shared_reject_inventory(self):
        args = self.shared_inputs()
        with self.assertRaises(ScopeError):
            self.shared(scope=args["scope"].reviewed)
        with self.assertRaises(DutyError):
            self.shared(raw=args["scope"].reviewed)

    def test_shared_pin(self):
        with patch.object(compose_duties, "_process_inventory") as core:
            with self.assertRaises(DutyError):
                self.shared(raw=encode(self.obj) + b" ")
            core.assert_not_called()

    def test_shared_missing_plan(self):
        with self.assertRaisesRegex(ScopeError, "^PLAN_COVERAGE$"):
            self.shared(plans=())

    def test_shared_drift(self):
        for kw in (dict(target=replace(self.args["target"], cluster="other")),
                   dict(source_revision="b" * 40), dict(profiles=())):
            with self.assertRaises(DutyError):
                self.shared(**kw)

    def test_shared_detached(self):
        _, result = self.shared()
        refs = result.identity_refs(budget=self.b)
        refs.clear()
        self.assertEqual(result.identity_refs(budget=self.b), {("service", "api"): 1})
        with self.assertRaises(FrozenInstanceError):
            result.findings = ()

    def test_shared_unknown(self):
        items = (replace(self.item, consumer="zzz"), replace(self.item, consumer="aaa"), self.item)
        first = self.shared(observed=items)[1]
        second = self.shared(observed=items[::-1])[1]
        self.assertEqual(first, second)
        self.assertEqual(first.identity_refs(budget=self.b),
                         {("service", "api"): 1, ("service", "aaa"): 2, ("service", "zzz"): 3})

    def test_shared_namespace(self):
        _, result = self.shared(observed=(self.item, replace(self.item, kind="cli")))
        self.assertEqual(result.identity_refs(budget=self.b), {("service", "api"): 1, ("cli", "api"): 2})

    def test_shared_identity(self):
        validated, result = self.shared(services=self.empty)
        issues = compose_identity._collect_identity_findings(
            (), validated.plans, refs=result.identity_refs(budget=self.b), budget=self.b,
        )
        self.assertEqual(result.findings[0].code, "MISSING_DATABASE_BINDING")
        self.assertEqual(issues[0].code, "UNRESOLVED_SOURCE")
        self.assertEqual(issues[0].consumer, result.findings[0].consumer)

    def test_shared_equivalence(self):
        for kw in (dict(services=self.empty), dict(observed=(replace(self.item, paths=("raw",)),)),
                   dict(observed=(self.item, self.item)), dict(observed=())):
            self.assertEqual(self.shared(**kw)[1].findings, self.collect(**kw))

    def test_shared_structure(self):
        inv = self.bind(b"api: {environment: [CTM_DATABASE_URL=x, CTM_DATABASE_URL=x]}")
        with self.assertRaisesRegex(BindingError, "MULTIPLE_BINDINGS"):
            self.shared(services=inv)

    def test_shared_redaction(self):
        result = self.shared(observed=(replace(self.item, consumer="PrivateLabel"),))
        self.assertNotIn("PrivateLabel", repr(result))
        self.assertNotIn("api_login", repr(result))

    def test_shared_budget(self):
        start = self.b.used
        self.shared()[1].identity_refs(budget=self.b)
        cost = self.b.used - start
        for _ in range(100_000 - self.b.used - cost):
            self.b.visit()
        self.shared()[1].identity_refs(budget=self.b)
        self.assertEqual(self.b.used, 100_000)
        with self.assertRaises(GraphError):
            self.shared()

    def test_shared_reference_budget(self):
        _, result = self.shared()
        for _ in range(100_000 - self.b.used):
            self.b.visit()
        with self.assertRaises(GraphError):
            result.identity_refs(budget=self.b)

    @staticmethod
    def allowance(remaining):
        limits = FindingBudget()
        for _ in range(4096 - remaining):
            limits.reserve()
        return limits

    def test_fb_one(self):
        limits = FindingBudget()
        result = self.collect(finding_budget=limits, observed=(self.item,) * 2)
        self.assertEqual((len(result), limits.used), (1, 1))

    def test_fb_repeated(self):
        limits = self.allowance(2)
        result = self.collect(finding_budget=limits, observed=(self.item,) * 3)
        self.assertEqual([x.code for x in result], ["AMBIGUOUS_DUTY"] * 2)
        self.assertEqual(limits.used, 4096)

    def test_fb_last(self):
        limits = self.allowance(1)
        _, result = self.shared(finding_budget=limits, observed=(self.item,) * 2)
        result.identity_refs(budget=self.b)
        self.assertEqual((len(result.findings), limits.used), (1, 4096))

    def test_fb_before_materialization(self):
        limits = self.allowance(1)
        with patch.object(compose_duties, "DutyFinding", side_effect=AssertionError) as constructor:
            with self.assertRaisesRegex(DecisionError, "^LIMIT$"):
                self.shared(finding_budget=limits, observed=(self.item,) * 3)
            constructor.assert_not_called()
        self.assertEqual(limits.used, 4096)

    def test_fb_full_clean(self):
        limits = self.allowance(0)
        self.assertEqual(self.collect(finding_budget=limits), ())
        self.assertEqual(self.shared(finding_budget=limits)[1].findings, ())
        self.assertEqual(limits.used, 4096)

    def test_fb_full_reject(self):
        limits = self.allowance(0)
        with self.assertRaisesRegex(DecisionError, "^LIMIT$"):
            self.collect(finding_budget=limits, observed=(self.item,) * 2)

    def test_fb_shared(self):
        limits = self.allowance(1)
        self.collect(finding_budget=limits, observed=(self.item,) * 2)
        with self.assertRaisesRegex(DecisionError, "^LIMIT$"):
            self.shared(finding_budget=limits, observed=(self.item,) * 2)

    def test_fb_recovery(self):
        args = dict(observed=(self.item,) * 2)
        with self.assertRaises(DecisionError):
            self.collect(finding_budget=self.allowance(0), **args)
        fresh = FindingBudget()
        self.assertEqual(self.collect(finding_budget=fresh, **args), self.collect(**args))
        self.assertEqual(fresh.used, 1)

    def test_fb_order(self):
        items = (replace(self.item, consumer="zzz"), self.item, replace(self.item, consumer="aaa"))
        limits = FindingBudget()
        self.assertEqual(self.collect(observed=items), self.collect(observed=items[::-1], finding_budget=limits))
        self.assertEqual(limits.used, 2)

    def test_fb_visits(self):
        first, second = VisitBudget(), VisitBudget()
        args = dict(observed=(self.item,) * 2)
        self.collect(budget=first, **args)
        self.collect(budget=second, finding_budget=FindingBudget(), **args)
        self.assertEqual(first.used, second.used)

    def test_fb_visit_precedence(self):
        limits = FindingBudget()
        for _ in range(100000 - self.b.used):
            self.b.visit()
        with self.assertRaises(GraphError):
            self.collect(finding_budget=limits, observed=(self.item,) * 2)
        self.assertEqual(limits.used, 0)

    def test_fb_invalid(self):
        with self.assertRaises(DutyError):
            self.collect(finding_budget=False)
