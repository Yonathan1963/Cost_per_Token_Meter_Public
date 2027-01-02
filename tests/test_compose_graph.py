import unittest
from dataclasses import FrozenInstanceError
from unittest.mock import patch

from ctm.compose_graph import GraphError, Reference, VisitBudget, build_graph, build_graphs
from ctm.compose_source import SourceError, scan_source


class GraphTests(unittest.TestCase):
    def reject(self, raw, code):
        with self.assertRaises(GraphError) as caught:
            build_graph(raw)
        self.assertEqual(str(caught.exception), code)
        self.assertEqual(caught.exception.code, code)
        return caught.exception.positions

    def test_root(self):
        graph = build_graph(b"{}")
        self.assertEqual(len(graph.nodes), 1)
        self.assertEqual(graph.nodes[0].children, ())
        self.assertEqual((graph.anchors, graph.references), ((), ()))

    def test_order(self):
        nodes = build_graph(b"z: [a, a]\na: {y: b}").nodes
        self.assertEqual([n.id for n in nodes], list(range(9)))
        self.assertEqual(nodes[0].children, (1, 2, 5, 6))
        self.assertEqual(nodes[2].children, (3, 4))
        self.assertEqual(nodes[6].children, (7, 8))
        self.assertEqual([n.event.value for n in nodes if n.event.key], ["z", "a", "y"])

    def test_reuse(self):
        g = build_graph(b"a: &a {}\nb: *a\nc: *a")
        self.assertEqual(g.anchors, (2,))
        self.assertEqual(g.references, (Reference(4, 2), Reference(6, 2)))
        self.assertEqual((g.nodes[4].event.line, g.nodes[4].event.column), (2, 4))

    def test_nested(self):
        g = build_graph(b"x: &a {env: &b {k: v}}\ny: {<<: *a, env: {<<: *b}}")
        self.assertEqual(g.anchors, (2, 4))
        self.assertEqual([r.target for r in g.references], [2, 4])
        self.assertEqual(sum(n.event.merge for n in g.nodes), 2)

    def test_scalar_sequence_and_key_anchors(self):
        g = build_graph(b"&k a: &s 'x'\nb: &q [*k, *s]\nc: *q")
        self.assertEqual(g.anchors, (1, 2, 4))
        self.assertEqual([r.target for r in g.references], [1, 2, 4])
        self.assertEqual(g.nodes[2].event.style, "'")

    def test_duplicate(self):
        pos = self.reject(b"a: &x 1\nb: &x 2", "DUPLICATE_ANCHOR")
        self.assertEqual(pos, ((1, 4), (2, 4)))

    def test_unknown(self):
        build_graph(b"a: &x {}")
        self.assertEqual(self.reject(b"a: *x", "UNKNOWN_ALIAS"), ((1, 4),))

    def test_forward(self):
        self.reject(b"a: *x\nb: &x {}", "FORWARD_ALIAS")

    def test_cycles(self):
        self.reject(b"a: &a [*a]", "CYCLIC_ALIAS")
        self.reject(b"a: &a {b: &b {c: *a}}", "CYCLIC_ALIAS")

    def test_non_expansion(self):
        raw = b"a: &a [1, 2]\nb: [" + b"*a," * 1000 + b"]"
        g = build_graph(raw)
        self.assertEqual((len(g.nodes), len(g.references)), (1007, 1000))
        self.assertTrue(all(r.target == 2 and not g.nodes[r.use].children for r in g.references))

    def test_immutable(self):
        g = build_graph(b"a: &a {}\nb: *a")
        for value in (g.nodes, g.anchors, g.references, g.nodes[0].children):
            self.assertIsInstance(value, tuple)
        for obj, attr in ((g, "nodes"), (g.nodes[0], "id"), (g.references[0], "target")):
            with self.assertRaises(FrozenInstanceError):
                setattr(obj, attr, None)

    def test_repeat(self):
        raw = b"a: &x {b: c}\nd: *x"
        a = build_graph(raw)
        self.assertEqual(a, build_graph(raw))
        self.assertNotEqual(a, build_graph(raw.replace(b"b: c", b"b: z")))

    def test_redaction(self):
        graph = build_graph(b"private: &private private\nb: *private")
        self.assertNotIn("private", repr(graph))
        self.reject(b"a: *private", "UNKNOWN_ALIAS")

    def test_scanner_contract(self):
        with self.assertRaises(SourceError) as caught:
            build_graph(b"x: 1\nx: 2")
        self.assertEqual(caught.exception.code, "DUPLICATE_KEY")

    def test_merge_style(self):
        g = build_graph(b"a: &a {}\nb: {<<: *a, '<<': x}")
        self.assertEqual([n.event.merge for n in g.nodes if n.event.value == "<<"], [True, False])


class MergeTests(unittest.TestCase):
    def reject(self, raw, code):
        with self.assertRaises(GraphError) as caught:
            build_graph(raw)
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(str(caught.exception), code)
        return caught.exception.positions

    def test_m01_mapping(self):
        g = build_graph(b"x: {<<: {k: 1}}")
        self.assertEqual(sum(n.event.merge for n in g.nodes), 1)

    def test_m02_mapping_alias(self):
        g = build_graph(b"a: &a {}\nx: {<<: *a}")
        self.assertEqual(g.references[0].target, g.anchors[0])

    def test_m03_mappings(self):
        g = build_graph(b"x: {<<: [{k: 1}, {k: 2}]}")
        self.assertEqual([n.event.value for n in g.nodes if n.event.value in ("1", "2")], ["1", "2"])

    def test_m04_alias_list(self):
        g = build_graph(b"a: &a {}\nb: &b {}\nx: {<<: [*b, *a]}")
        self.assertEqual(tuple(r.target for r in g.references), g.anchors[::-1])

    def test_m05_nested(self):
        g = build_graph(b"a: &a {<<: {b: 1}}\nx: {<<: *a}")
        self.assertEqual(sum(n.event.merge for n in g.nodes), 2)
        self.reject(b"x: {<<: {<<: private}}", "MERGE_OPERAND")

    def test_m06_scalar(self):
        pos = self.reject(b"x:\n  <<: private", "MERGE_OPERAND")
        self.assertEqual(pos, ((2, 3), (2, 7)))

    def test_m07_null(self):
        for value in (b"", b"null", b"~", b"''"):
            self.reject(b"<<: " + value, "MERGE_OPERAND")

    def test_m08_scalar_alias(self):
        self.reject(b"x: &a private\ny: {<<: *a}", "MERGE_OPERAND")

    def test_m09_mixed(self):
        self.reject(b"x: {<<: [{}, private]}", "MERGE_ELEMENT")
        self.reject(b"x: &a 1\ny: {<<: [*a, {}]}", "MERGE_ELEMENT")
        build_graph(b"x: &a {}\ny: {<<: [*a, {}]}")

    def test_m10_empty(self):
        self.reject(b"<<: []", "EMPTY_MERGE")
        self.reject(b"x: &s []\ny: {<<: *s}", "EMPTY_MERGE")

    def test_m11_nested_sequence(self):
        self.reject(b"<<: [[{}]]", "MERGE_ELEMENT")
        self.reject(b"x: &s [{}]\ny: {<<: [*s]}", "MERGE_ELEMENT")

    def test_m12_literal(self):
        g = build_graph(b"'<<': private\nx: {\"<<\": null}")
        self.assertFalse(any(n.event.merge for n in g.nodes))

    def test_m13_reuse(self):
        g = build_graph(b"a: &a {}\nx: {<<: [*a, *a]}\ny: {<<: *a}")
        self.assertEqual([r.target for r in g.references], [g.anchors[0]] * 3)
        self.assertEqual(len({r.use for r in g.references}), 3)

    def test_m14_competing_keys(self):
        g = build_graph(b"a: &a {k: 1}\nb: &b {k: 2}\nx: {<<: [*a, *b], k: 3}")
        keys = [n.event.line for n in g.nodes if n.event.key and n.event.value == "k"]
        self.assertEqual(keys, [1, 2, 3])

    def test_m15_cycles(self):
        self.reject(b"x: &a {<<: *a}", "CYCLIC_ALIAS")
        self.reject(b"x: &a {nested: &b {<<: [*a]}}", "CYCLIC_ALIAS")

    def test_shared_sequence(self):
        g = build_graph(b"s: &s [{k: 1}]\nx: {<<: *s}\ny: {<<: *s}")
        self.assertEqual([r.target for r in g.references], [g.anchors[0]] * 2)
        self.reject(b"s: &s [1]\nx: {<<: *s}", "MERGE_ELEMENT")


class VisitTests(unittest.TestCase):
    def count(self, raw):
        budget = VisitBudget()
        build_graph(raw, budget=budget)
        return budget.used

    def boundary(self, aliases):
        # Two sequences with one mapping pair each, 25,000 and 24,999 nodes.
        def sequence(size, alias):
            end = b"*v" if alias else b"x"
            return b"k: [&v x," + b"x," * (size - 5) + end + b"]"

        return sequence(25000, aliases > 0), sequence(24999, aliases > 1)

    def test_v01_empty(self):
        self.assertEqual(self.count(b"{}"), 2)

    def test_v02_small(self):
        self.assertEqual(self.count(b"a: &a {}\nb: *a"), 13)

    def test_v03_below(self):
        a, b = self.boundary(0)
        b = b.replace(b"x,x]", b"*v]")
        budget = VisitBudget()
        build_graphs((a, b), budget=budget)
        self.assertEqual(budget.used, 99999)

    def test_v04_exact(self):
        budget = VisitBudget()
        self.assertEqual(len(build_graphs(self.boundary(0), budget=budget)), 2)
        self.assertEqual(budget.used, 100000)

    def test_v05_above(self):
        budget = VisitBudget()
        with self.assertRaisesRegex(GraphError, "^GRAPH_VISIT_LIMIT$"):
            build_graphs(self.boundary(1), budget=budget)
        self.assertEqual(budget.used, 100000)
        with self.assertRaises(GraphError):
            budget.visit()

    def test_v06_references(self):
        raw = b"a: &a [1, 2]\nb: [" + b"*a," * 1000 + b"]"
        self.assertEqual(self.count(raw), 2 * 1007 + 1000 + 2)

    def test_v07_nested(self):
        self.assertEqual(self.count(b"<<: {<<: {}}"), 2 * 5 + 2 + 2)

    def test_v08_shared(self):
        raw = b"s: &s [{}, {}]\nx: {<<: *s}\ny: {<<: *s}"
        self.assertEqual(self.count(raw), 2 * 13 + 2 + 5 + 2 + 2)

    def test_v09_cumulative(self):
        budget = VisitBudget()
        build_graph(b"{}", budget=budget)
        build_graphs([b"{}", b"{}"], budget=budget)
        self.assertEqual(budget.used, 6)
        with self.assertRaisesRegex(GraphError, "UNKNOWN_ALIAS"):
            build_graphs([b"x: &a {}", b"x: *a"], budget=budget)

    def test_v10_independent(self):
        a, b = VisitBudget(), VisitBudget()
        build_graph(b"{}", budget=a)
        self.assertEqual((a.used, b.used), (2, 0))

    def test_v11_repeat(self):
        self.assertEqual({self.count(b"<<: [{}, {}]") for _ in range(10)}, {14})

    def test_v12_redaction(self):
        budget = VisitBudget()
        for _ in range(100000):
            budget.visit()
        with self.assertRaises(GraphError) as caught:
            build_graph(b"private: private", budget=budget)
        self.assertEqual(caught.exception.args, ("GRAPH_VISIT_LIMIT",))

    def test_v13_recovery(self):
        with self.assertRaisesRegex(GraphError, "GRAPH_VISIT_LIMIT"):
            build_graphs(self.boundary(1))
        self.assertEqual(len(build_graphs([b"{}"])), 1)

    def test_single_document_limit(self):
        # 19,999 pairs give 39,999 nodes. Four alias links exceed the cap.
        data = b"root: &r x\n" + b"".join(b"k%d: x\n" % i for i in range(19994))
        data += b"a: *r\nb: *r\nc: *r\nd: "
        self.assertEqual(self.count(data + b"x"), 100000)
        with self.assertRaisesRegex(GraphError, "GRAPH_VISIT_LIMIT"):
            build_graph(data + b"*r")


class AdmissionTests(unittest.TestCase):
    @staticmethod
    def budget(remaining):
        budget = VisitBudget()
        for _ in range(100000 - remaining):
            budget.visit()
        return budget

    def test_k01_01_exhausted(self):
        budget = self.budget(0)
        with patch("ctm.compose_graph.scan_source", wraps=scan_source) as scan:
            with self.assertRaisesRegex(GraphError, "^GRAPH_VISIT_LIMIT$"):
                build_graph(b"{}", budget=budget)
            scan.assert_not_called()
        self.assertEqual(budget.used, 100000)

    def test_k01_02_precedence(self):
        budget = self.budget(0)
        with patch("ctm.compose_graph.scan_source", wraps=scan_source) as scan:
            with self.assertRaisesRegex(GraphError, "^GRAPH_VISIT_LIMIT$"):
                build_graph(b"items: [", budget=budget)
            scan.assert_not_called()

    def test_k01_03_last_visit(self):
        budget = self.budget(1)
        with patch("ctm.compose_graph.scan_source", wraps=scan_source) as scan:
            with self.assertRaisesRegex(GraphError, "^GRAPH_VISIT_LIMIT$"):
                build_graph(b"{}", budget=budget)
            scan.assert_called_once_with(b"{}")
        self.assertEqual(budget.used, 100000)

    def test_k01_04_batch(self):
        budget = self.budget(2)
        with patch("ctm.compose_graph.scan_source", wraps=scan_source) as scan:
            with self.assertRaisesRegex(GraphError, "^GRAPH_VISIT_LIMIT$"):
                build_graphs((b"{}", b"next: value"), budget=budget)
            scan.assert_called_once_with(b"{}")
        self.assertEqual(budget.used, 100000)

    def test_k01_05_counts(self):
        # 91 pairs and two extra sequence nodes give 461 visits.
        raw = b"k: [[1]]\n" + b"".join(b"k%d: v\n" % i for i in range(90))
        single = VisitBudget()
        batch = VisitBudget()
        graph = build_graph(raw, budget=single)
        self.assertEqual(build_graphs((raw, raw), budget=batch), (graph, graph))
        self.assertEqual((single.used, batch.used), (461, 922))

    def test_k01_06_syntax(self):
        budget = VisitBudget()
        with patch("ctm.compose_graph.scan_source", wraps=scan_source) as scan:
            with self.assertRaisesRegex(SourceError, "^SYNTAX$"):
                build_graph(b"items: [", budget=budget)
            scan.assert_called_once_with(b"items: [")
        self.assertEqual(budget.used, 0)

    def test_k01_07_recovery(self):
        exhausted = self.budget(0)
        with self.assertRaisesRegex(GraphError, "^GRAPH_VISIT_LIMIT$"):
            build_graph(b"{}", budget=exhausted)
        fresh = VisitBudget()
        build_graph(b"{}", budget=fresh)
        self.assertEqual((fresh.used, exhausted.used), (2, 100000))

    def test_k01_u01_free(self):
        budget = VisitBudget()
        budget.ensure_available()
        self.assertEqual(budget.used, 0)

    def test_k01_u02_repeat(self):
        budget = self.budget(1)
        for _ in range(10):
            budget.ensure_available()
        self.assertEqual(budget.used, 99999)
        budget.visit()
        self.assertEqual(budget.used, 100000)

    def test_k01_u03_same_error(self):
        budget = self.budget(0)
        for operation in (budget.ensure_available, budget.visit):
            with self.assertRaises(GraphError) as caught:
                operation()
            self.assertEqual(caught.exception.code, "GRAPH_VISIT_LIMIT")
            self.assertEqual(budget.used, 100000)
