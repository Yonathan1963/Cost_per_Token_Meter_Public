import unittest
from dataclasses import FrozenInstanceError, fields, replace

from ctm.compose_bindings import (
    BindingError,
    BindingInventory,
    BindingUse,
    Declaration,
    Origin,
    ReferenceStep,
    check_structure,
    classify_overlaps,
    consolidate_bindings,
    extract_environment,
    trace_bindings,
)
from ctm.compose_graph import GraphError, VisitBudget, build_graph


class BindingTests(unittest.TestCase):
    def setUp(self):
        self.origin = Origin("compose_base", 1, 17)
        self.decl = Declaration(self.origin, "CTM_DATABASE_URL", 11, 5, True)
        self.step = ReferenceStep("service", 55, 9, 7, 8)
        self.use = BindingUse("worker", self.origin, (self.step,), True)

    def test_b01_origin(self):
        self.assertEqual(self.origin, Origin("compose_base", 1, 17))
        self.assertEqual(Origin("a", 1, 0).node, 0)

    def test_b02_source(self):
        for label in ("", "A", "a-b", "a\n", "a" * 64, None, 1):
            with self.assertRaisesRegex(BindingError, "^SOURCE$"):
                Origin(label, 1, 0)

    def test_b03_document(self):
        for number in (True, 0, -1, 1.0, "1"):
            with self.assertRaisesRegex(BindingError, "^DOCUMENT$"):
                Origin("a", number, 0)

    def test_b04_node(self):
        for node in (False, -1, 1.0, None):
            with self.assertRaisesRegex(BindingError, "^NODE$"):
                Origin("a", 1, node)

    def test_b05_positions(self):
        for obj, attr in ((self.decl, "line"), (self.step, "anchor_line"), (self.step, "column")):
            for number in (0, -1, True):
                with self.assertRaisesRegex(BindingError, "^POSITION$"):
                    replace(obj, **{attr: number})
        with self.assertRaisesRegex(BindingError, "^REFERENCE_ORDER$"):
            replace(self.step, anchor_line=56)

    def test_b06_frozen(self):
        inv = BindingInventory((self.decl,), (self.use,))
        for obj in (self.origin, self.decl, self.use, inv):
            with self.assertRaises(FrozenInstanceError):
                setattr(obj, fields(obj)[0].name, None)

    def test_b07_path(self):
        with self.assertRaises(FrozenInstanceError):
            self.step.line = 2
        for path in ([self.step], ([],), None):
            with self.assertRaises(BindingError):
                replace(self.use, path=path)
        with self.assertRaises(BindingError):
            BindingInventory([self.decl], ())

    def test_b08_shared_origin(self):
        second = replace(self.use, path=(ReferenceStep("environment", 59, 11, 10, 16),), overlap=False)
        inv = BindingInventory((self.decl,), (self.use, second))
        self.assertEqual(len({u.origin for u in inv.uses}), 1)
        self.assertNotEqual(inv.uses[0].path, inv.uses[1].path)

    def test_b09_sources(self):
        for origin in (Origin("other", 1, 17), Origin("compose_base", 2, 17)):
            other = replace(self.decl, origin=origin)
            self.assertEqual(len(BindingInventory((self.decl, other), ()).declarations), 2)

    def test_b10_nodes(self):
        other = replace(self.decl, origin=replace(self.origin, node=18))
        self.assertEqual(len(BindingInventory((self.decl, other), ()).declarations), 2)

    def test_b11_order(self):
        step = ReferenceStep("environment", 25, 4, 10, 16)
        use = replace(self.use, path=(self.step, step))
        self.assertEqual(tuple(s.line for s in use.path), (55, 25))

    def test_b12_services(self):
        uses = (self.use, replace(self.use, service="api"))
        self.assertEqual(BindingInventory((self.decl,), uses).uses, uses)

    def test_b13_unknown(self):
        with self.assertRaisesRegex(BindingError, "^UNKNOWN_ORIGIN$"):
            BindingInventory((), (self.use,))

    def test_b14_duplicate(self):
        for d in (self.decl, replace(self.decl, line=12, has_dollar=False)):
            with self.assertRaisesRegex(BindingError, "^DUPLICATE_ORIGIN$"):
                BindingInventory((self.decl, d), ())

    def test_b15_redaction(self):
        origin = Origin("private", 1, 0)
        inv = BindingInventory((Declaration(origin, "private", 1, 1, False),),
                               (BindingUse("private", origin, ()),))
        self.assertNotIn("private", repr(inv))
        with self.assertRaisesRegex(BindingError, "^KEY$"):
            replace(self.decl, key="private=value")

    def test_b16_determinism(self):
        inv = BindingInventory((self.decl,), (self.use,))
        other = BindingInventory((replace(self.decl),), (replace(self.use),))
        self.assertEqual(inv, other)
        self.assertEqual(hash(inv), hash(other))

    def test_b17_structure_only(self):
        for cls in (BindingInventory, BindingUse, Declaration, Origin, ReferenceStep):
            self.assertFalse({"value", "login", "effective", "url"} & {f.name for f in fields(cls)})
        with self.assertRaises(BindingError):
            replace(self.use, overlap=1)

    def test_b18_inventory(self):
        services = {"migrate": 33, "seed": 40, "api": 48, "worker": 55, "collector": 65, "simulator": 74}
        extra = {"worker": 59, "simulator": 80}
        uses = []
        for name, line in services.items():
            path = (ReferenceStep("service", line, 9, 7, 8),)
            uses.append(BindingUse(name, self.origin, path, name in extra))
        for name, line in extra.items():
            uses.append(BindingUse(name, self.origin, (ReferenceStep("environment", line, 11, 10, 16),)))
        inv = BindingInventory((self.decl,), tuple(uses))
        self.assertEqual((len(inv.declarations), len(inv.uses), len({u.service for u in inv.uses})), (1, 8, 6))
        self.assertEqual({u.service for u in inv.uses if u.overlap}, set(extra))


class EnvironmentTests(unittest.TestCase):
    def collect(self, body):
        budget = VisitBudget()
        graph = build_graph(b"environment: " + body, budget=budget)
        return extract_environment(graph, 2, source="base", document=1, budget=budget)

    def reject(self, body, code):
        with self.assertRaises(BindingError) as caught:
            self.collect(body)
        self.assertEqual(caught.exception.args, (code,))

    def test_e01_mapping(self):
        d, = self.collect(b"{CTM_DATABASE_URL: db}")
        self.assertEqual(d.key, "CTM_DATABASE_URL")
        self.assertFalse(d.has_dollar)

    def test_e02_sequence(self):
        d, = self.collect(b"[CTM_DATABASE_URL=db]")
        self.assertEqual(d.origin, Origin("base", 1, 3))

    def test_e03_equals(self):
        d, = self.collect(b"[CTM_DATABASE_URL=a=b=$VAR]")
        self.assertTrue(d.has_dollar)
        self.assertEqual(len(self.collect(b"[CTM_DATABASE_URL==]")), 1)

    def test_e04_identical(self):
        a, b = self.collect(b"[CTM_DATABASE_URL=x, CTM_DATABASE_URL=x]")
        self.assertNotEqual(a.origin, b.origin)

    def test_e05_different(self):
        rows = self.collect(b"[CTM_DATABASE_URL=x, CTM_DATABASE_URL=$B]")
        self.assertEqual([(r.origin.node, r.has_dollar) for r in rows], [(3, False), (4, True)])

    def test_e06_empty(self):
        for body in (b"[CTM_DATABASE_URL=]", b"{CTM_DATABASE_URL: ''}", b"['CTM_DATABASE_URL= ']"):
            self.reject(body, "EMPTY_VALUE")

    def test_e07_bare(self):
        self.reject(b"[CTM_DATABASE_URL]", "IMPLICIT_VALUE")

    def test_e08_null(self):
        for token in (b"", b"~", b"null", b"Null", b"NULL"):
            self.reject(b"{CTM_DATABASE_URL: " + token + b"}", "NULL_VALUE")
        self.assertEqual(len(self.collect(b"{CTM_DATABASE_URL: 'null'}")), 1)

    def test_e09_dynamic(self):
        self.reject(b"['\x24{NAME}=x']", "KEY")
        self.reject(b"{'$NAME': x}", "KEY")

    def test_e10_invalid(self):
        for body in (b"[=db]", b"[1NAME=x]", b"[BAD-NAME=x]", b"[' NAME=x']"):
            self.reject(body, "KEY")

    def test_e11_mapping_value(self):
        self.reject(b"{CTM_DATABASE_URL: {x: 1}}", "VALUE_SHAPE")

    def test_e12_list_value(self):
        self.reject(b"{CTM_DATABASE_URL: [a]}", "VALUE_SHAPE")

    def test_e13_bad_entry(self):
        self.reject(b"[{x: y}]", "ENTRY_SHAPE")
        self.reject(b"scalar", "ENVIRONMENT_SHAPE")

    def test_e14_candidate(self):
        d, = self.collect(b"{CTM_DATABASE_URL: '\x24{NAME}'}")
        self.assertTrue(d.has_dollar)

    def test_e15_unrelated(self):
        self.assertEqual(self.collect(b"[MODE=test]"), ())
        self.assertEqual(len(self.collect(b"{MODE: test, CTM_DATABASE_URL: db}")), 1)

    def test_e16_redaction(self):
        self.assertNotIn("private", repr(self.collect(b"[CTM_DATABASE_URL=private]")))
        self.reject(b"[private]", "IMPLICIT_VALUE")

    def test_e17_position(self):
        d, = self.collect(b"\n  MODE: test\n  CTM_DATABASE_URL: x")
        self.assertEqual((d.origin.node, d.line, d.column), (5, 3, 3))
        d, = self.collect(b"\n  - MODE=test\n  - CTM_DATABASE_URL=x")
        self.assertEqual((d.origin.node, d.line, d.column), (4, 3, 5))

    def test_e18_repeat(self):
        data = b"[CTM_DATABASE_URL=a, CTM_DATABASE_URL=b]"
        self.assertEqual(self.collect(data), self.collect(data))

    def test_e19_visits(self):
        for raw, cost in ((b"{CTM_DATABASE_URL: x}", 3), (b"[CTM_DATABASE_URL=x]", 2)):
            budget = VisitBudget()
            graph = build_graph(b"environment: " + raw, budget=budget)
            before = budget.used
            extract_environment(graph, 2, source="base", document=1, budget=budget)
            self.assertEqual(budget.used, before + cost)

    def test_e20_limit(self):
        budget = VisitBudget()
        graph = build_graph(b"environment: [CTM_DATABASE_URL=x]", budget=budget)
        for _ in range(99999 - budget.used):
            budget.visit()
        with self.assertRaisesRegex(GraphError, "^GRAPH_VISIT_LIMIT$"):
            extract_environment(graph, 2, source="base", document=1, budget=budget)
        self.assertEqual(budget.used, 100000)

    def test_references_deferred(self):
        self.reject(b"{<<: {CTM_DATABASE_URL: x}}", "REFERENCE_REQUIRED")
        self.reject(b"{MODE: &a x, CTM_DATABASE_URL: *a}", "REFERENCE_REQUIRED")

    def test_bad_node(self):
        graph = build_graph(b"{}")
        for node in (-1, True, 1):
            with self.assertRaisesRegex(BindingError, "^NODE$"):
                extract_environment(graph, node, source="base", document=1, budget=VisitBudget())


class TraceTests(unittest.TestCase):
    def trace(self, raw, budget=None):
        budget = budget or VisitBudget()
        graph = build_graph(raw, budget=budget)
        return trace_bindings(graph, source="base", document=2, budget=budget)

    def test_direct(self):
        ((d, u),) = self.trace(b"services: {api: {environment: {CTM_DATABASE_URL: x}}}")
        self.assertEqual((d.origin.document, u.origin, u.path), (2, d.origin, ()))

    def test_list_alias(self):
        raw = b"x: &e [CTM_DATABASE_URL=x, CTM_DATABASE_URL=y]\nservices: {a: {environment: *e}}"
        first, second = self.trace(raw)
        self.assertNotEqual(first[0].origin, second[0].origin)
        self.assertEqual(first[1].path[0].scope, "environment")

    def test_nested(self):
        raw = (b"x: &e {CTM_DATABASE_URL: $PRIVATE}\ny: &s {environment: {<<: *e}}\n"
               b"z: &t {<<: *s}\nservices: {api: *t}")
        ((d, u),) = result = self.trace(raw)
        self.assertEqual([r.anchor_line for r in u.path], [3, 2, 1])
        self.assertTrue(d.has_dollar)
        self.assertNotIn("PRIVATE", repr(result))

    def test_merge_sequence(self):
        raw = (b"x: &e {CTM_DATABASE_URL: x}\ny: &l [*e, *e]\n"
               b"services: {api: {environment: {<<: *l}}}")
        a, b = self.trace(raw)
        self.assertEqual(a[0], b[0])
        self.assertEqual(len(a[1].path), 2)
        self.assertNotEqual(a[1].path, b[1].path)

    def test_overlap(self):
        raw = (b"x: &s {environment: &e {CTM_DATABASE_URL: x}}\n"
               b"services: {api: {<<: *s, environment: {<<: *e}}}")
        a, b = self.trace(raw)
        self.assertEqual(a[0], b[0])
        self.assertEqual((a[1].overlap, b[1].overlap), (True, False))

    def test_inline(self):
        raw = b"services: {a: {<<: [{environment: {<<: {CTM_DATABASE_URL: x}}}]}}"
        self.assertEqual(len(self.trace(raw)), 1)

    def test_service_order(self):
        raw = b"x: &s {environment: [CTM_DATABASE_URL=x]}\nservices: {b: *s, a: *s}"
        self.assertEqual([u.service for _, u in self.trace(raw)], ["b", "a"])

    def test_invalid(self):
        for raw in (b"services: []", b"services: {a: x}", b"<<: {services: {}}",
                    b"services: {a: {environment: [CTM_DATABASE_URL]}}"):
            with self.assertRaises(BindingError):
                self.trace(raw)

    def test_unused(self):
        self.assertEqual(self.trace(b"x: &e {CTM_DATABASE_URL: x}\nservices: {a: {}}"), ())

    def test_budget(self):
        raw = b"x: &e {CTM_DATABASE_URL: x}\nservices: {a: {environment: *e}}"
        budget = VisitBudget()
        expected = self.trace(raw, budget)
        for _ in range(100_000 - 2 * budget.used):
            budget.visit()
        self.assertEqual(self.trace(raw, budget), expected)
        self.assertEqual(budget.used, 100_000)
        with self.assertRaises(GraphError):
            budget.visit()
        self.assertEqual(self.trace(raw), expected)

    def test_repeated_merge_budget(self):
        raw = b"x: &e0 {CTM_DATABASE_URL: x}\n"
        for i in range(1, 17):
            raw += f"x{i}: &e{i} {{<<: [*e{i-1}, *e{i-1}]}}\n".encode()
        with self.assertRaisesRegex(GraphError, "GRAPH_VISIT_LIMIT"):
            self.trace(raw + b"services: {a: {environment: *e16}}")


class ConsolidationTests(unittest.TestCase):
    def setUp(self):
        self.budget = VisitBudget()
        self.d = Declaration(Origin("base", 1, 4), "CTM_DATABASE_URL", 2, 3, False)
        self.u = BindingUse("api", self.d.origin, ())
        self.marked = (self.d, replace(self.u, overlap=True))

    def collect(self, raw):
        graph = build_graph(raw, budget=self.budget)
        pairs = trace_bindings(graph, source="base", document=1, budget=self.budget)
        return consolidate_bindings(pairs, budget=self.budget)

    def labels(self, inv):
        return classify_overlaps(inv, budget=self.budget)

    def test_empty(self):
        self.assertEqual(self.labels(self.collect(b"services: {}")), ())

    def test_same(self):
        inv = self.collect(b"x: &s {environment: &e {CTM_DATABASE_URL: x}}\n"
                           b"services: {a: {<<: *s, environment: {<<: *e}}}")
        self.assertEqual(len(inv.declarations), 1)
        self.assertEqual(self.labels(inv), ("SAME_ORIGIN", "CANDIDATE"))
        self.assertNotEqual(inv.uses[0].path, inv.uses[1].path)

    def test_equal_values(self):
        inv = self.collect(b"x: &s {environment: {CTM_DATABASE_URL: PRIVATE}}\n"
                           b"services: {a: {environment: {CTM_DATABASE_URL: PRIVATE}, <<: *s}}")
        self.assertEqual(len(inv.declarations), 2)
        self.assertEqual(self.labels(inv), ("CANDIDATE", "DISTINCT_ORIGIN"))
        self.assertNotIn("PRIVATE", repr(inv))

    def test_unrelated_local(self):
        inv = self.collect(b"x: &s {environment: [CTM_DATABASE_URL=x]}\n"
                           b"services: {a: {<<: *s, environment: {OTHER: y}}, b: *s}")
        self.assertEqual(self.labels(inv), ("NO_CANDIDATE", "CANDIDATE"))

    def test_mixed(self):
        inv = self.collect(b"x: &s {environment: &e {CTM_DATABASE_URL: x}}\n"
                           b"services: {a: {<<: *s, environment: {<<: *e, CTM_DATABASE_URL: y}}}")
        self.assertEqual(self.labels(inv), ("MIXED_ORIGINS", "CANDIDATE", "CANDIDATE"))

    def test_list_order(self):
        inv = self.collect(b"services: {a: {environment: [CTM_DATABASE_URL=x, CTM_DATABASE_URL=x]}}")
        self.assertEqual(len(inv.declarations), 2)
        self.assertEqual(tuple(d.origin for d in inv.declarations), tuple(u.origin for u in inv.uses))

    def test_repeat(self):
        pairs = (self.marked, (self.d, self.u), (self.d, self.u))
        inv = consolidate_bindings(pairs, budget=self.budget)
        self.assertEqual(inv.declarations, (self.d,))
        self.assertEqual(inv.uses, tuple(u for _, u in pairs))
        self.assertEqual(self.labels(inv), ("SAME_ORIGIN", "CANDIDATE", "CANDIDATE"))
        self.assertEqual(self.budget.used, 10)

    def test_scope(self):
        for origin in (Origin("other", 1, 4), Origin("base", 2, 4)):
            other = replace(self.d, origin=origin), replace(self.u, origin=origin)
            inv = consolidate_bindings((self.marked, other), budget=self.budget)
            self.assertEqual(self.labels(inv), ("NO_CANDIDATE", "CANDIDATE"))
            self.assertEqual(len(inv.declarations), 2)

    def test_key_scope(self):
        origin = Origin("base", 1, 5)
        other = replace(self.d, origin=origin, key="OTHER"), replace(self.u, origin=origin)
        inv = consolidate_bindings((self.marked, other), budget=self.budget)
        self.assertEqual(self.labels(inv)[0], "NO_CANDIDATE")

    def test_inconsistent(self):
        for d in (replace(self.d, line=7), replace(self.d, key="PRIVATE"), replace(self.d, has_dollar=True)):
            with self.assertRaisesRegex(BindingError, "^INCONSISTENT_DECLARATION$"):
                consolidate_bindings((self.marked, (d, self.u)), budget=self.budget)

    def test_mismatch(self):
        with self.assertRaisesRegex(BindingError, "^ORIGIN_MISMATCH$"):
            consolidate_bindings(((self.d, replace(self.u, origin=Origin("base", 1, 7))),), budget=self.budget)

    def test_shape(self):
        for bad in ([], ((),), ((self.u, self.d),), ([self.d, self.u],)):
            with self.assertRaises(BindingError):
                consolidate_bindings(bad, budget=self.budget)
        with self.assertRaises(BindingError):
            self.labels(None)

    def test_shared_limit(self):
        inv = self.collect(b"services: {a: {environment: [CTM_DATABASE_URL=x]}}")
        for _ in range(100_000 - self.budget.used - 3):
            self.budget.visit()
        self.assertEqual(self.labels(inv), ("CANDIDATE",))
        self.assertEqual(self.budget.used, 100_000)
        with self.assertRaises(GraphError):
            consolidate_bindings((self.marked,), budget=self.budget)
        with self.assertRaises(GraphError):
            self.labels(inv)
        self.assertEqual(classify_overlaps(inv, budget=VisitBudget()), ("CANDIDATE",))


class StructureTests(unittest.TestCase):
    key = "CTM_DATABASE_URL"
    expected = (("api", key),)

    def setUp(self):
        self.budget = VisitBudget()

    def inventory(self, raw):
        graph = build_graph(raw, budget=self.budget)
        pairs = trace_bindings(graph, source="base", document=1, budget=self.budget)
        return consolidate_bindings(pairs, budget=self.budget)

    def verify(self, inv, expected=expected):
        check_structure(inv, expected=expected, budget=self.budget)

    def reject(self, raw, code):
        inv = self.inventory(raw)
        for uses in (inv.uses, inv.uses[::-1]):
            with self.assertRaisesRegex(BindingError, f"^{code}$"):
                self.verify(replace(inv, uses=uses))

    def test_single(self):
        self.verify(self.inventory(b"services: {api: {environment: [CTM_DATABASE_URL=x]}}"))

    def test_shared_alias(self):
        inv = self.inventory(b"x: &e {CTM_DATABASE_URL: x}\nservices: {api: {environment: {<<: [*e, *e]}}}")
        self.verify(inv)
        self.assertEqual(len(inv.uses), 2)

    def test_same_overlap(self):
        self.verify(self.inventory(b"x: &s {environment: &e {CTM_DATABASE_URL: x}}\n"
                                   b"services: {api: {<<: *s, environment: *e}}"))

    def test_equal_assignments(self):
        self.reject(b"services: {api: {environment: [CTM_DATABASE_URL=x, CTM_DATABASE_URL=x]}}",
                    "MULTIPLE_BINDINGS")

    def test_different_assignments(self):
        self.reject(b"services: {api: {environment: [CTM_DATABASE_URL=x, CTM_DATABASE_URL=y]}}",
                    "MULTIPLE_BINDINGS")

    def test_distinct_overlap(self):
        self.reject(b"x: &s {environment: {CTM_DATABASE_URL: x}}\n"
                    b"services: {api: {<<: *s, environment: {CTM_DATABASE_URL: x}}}", "MULTIPLE_BINDINGS")

    def test_mixed_overlap(self):
        self.reject(b"x: &s {environment: &e {CTM_DATABASE_URL: x}}\n"
                    b"services: {api: {<<: *s, environment: {<<: *e, CTM_DATABASE_URL: y}}}", "MULTIPLE_BINDINGS")

    def test_unresolved(self):
        self.reject(b"x: &s {environment: [CTM_DATABASE_URL=x]}\n"
                    b"services: {api: {<<: *s, environment: {OTHER: y}}}", "UNRESOLVED_OVERLAP")

    def test_missing(self):
        self.reject(b"x: &e {CTM_DATABASE_URL: x}\nservices: {api: {}}", "MISSING_BINDING")

    def test_unexpected(self):
        self.reject(b"services: {private: {environment: [CTM_DATABASE_URL=PRIVATE]}}", "UNEXPECTED_BINDING")

    def test_services(self):
        inv = self.inventory(b"services: {api: {environment: [CTM_DATABASE_URL=x]}, "
                             b"worker: {environment: [CTM_DATABASE_URL=x]}}")
        self.verify(inv, self.expected + (("worker", self.key),))

    def test_keys(self):
        inv = self.inventory(b"services: {api: {environment: [CTM_DATABASE_URL=x]}}")
        origin = Origin("base", 1, 99)
        other = Declaration(origin, "OTHER", 4, 1, False)
        use = BindingUse("api", origin, ())
        self.verify(BindingInventory((*inv.declarations, other), (*inv.uses, use)),
                    self.expected + (("api", "OTHER"),))

    def test_expected_shape(self):
        inv = BindingInventory((), ())
        for bad in ((), [], ([],), self.expected * 2, (("a", "INVALID!"),), (("", self.key),)):
            with self.assertRaisesRegex(BindingError, "^EXPECTED_BINDINGS$"):
                self.verify(inv, bad)

    def test_invalid_inventory(self):
        with self.assertRaisesRegex(BindingError, "^INVENTORY$"):
            self.verify(None)

    def test_budget_boundary(self):
        inv = self.inventory(b"services: {api: {environment: [CTM_DATABASE_URL=x]}}")
        for remaining in (5, 6):
            self.budget = VisitBudget()
            for _ in range(100_000 - remaining):
                self.budget.visit()
            if remaining == 5:
                with self.assertRaisesRegex(GraphError, "GRAPH_VISIT_LIMIT"):
                    self.verify(inv)
            else:
                self.verify(inv)
            self.assertEqual(self.budget.used, 100_000)
