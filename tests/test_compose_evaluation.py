import io
import json
import unittest
from dataclasses import asdict
from unittest.mock import patch

from ctm import compose_evaluation as adapter
from ctm.compose_framing import FramingError
from ctm.compose_graph import MAX_GRAPH_VISITS, GraphError
from ctm.compose_intake import IntakeError
from ctm.compose_scope import ScopeError


def fixture(**options):
    from test_compose_orchestration import OrchestrationTests

    case = OrchestrationTests()
    case.setUp()
    if options:
        case.configure(**options)
    return case


def encode(items):
    rows = [dict(type="header", version=1)]
    count = 0
    for item in items:
        data = asdict(item)
        keys = "target kind consumer duty replica revision inventory_digest capture".split()
        scope = {k: data["resolved"][k] for k in keys}
        rows.append(dict(type="bundle_begin", scope=scope))
        for tag, record in [("resolved", data["resolved"]), ("catalog", data["catalog"])]:
            if record is not None:
                rows.append(dict(type=tag, **{k: v for k, v in record.items() if k not in scope}))
        for session in data["sessions"]:
            count += 1
            rows.append(dict(type="session", **{k: v for k, v in session.items() if k not in scope}))
        rows.append(dict(type="bundle_end"))
    rows.append(dict(type="footer", bundles=len(items), sessions=count))
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.case = fixture()
        self.args = self.case.args.copy()
        self.data = encode(self.args.pop("evidence"))

    def run_stream(self, source, **changes):
        return adapter.evaluate_evidence_stream(source=source, **(self.args | changes))

    def test_equivalent(self):
        reference = fixture()
        expected = reference.evaluate()
        self.assertEqual(self.run_stream(self.data), expected)
        self.assertEqual(self.case.b.used, reference.b.used)
        self.assertEqual(expected.status, "OFFLINE_PASS")

    def test_forward(self):
        source = io.BytesIO(self.data)
        with patch.object(adapter, "evaluate_offline_duties", wraps=adapter.evaluate_offline_duties) as evaluate:
            self.run_stream(source)
            evaluate.assert_called_once()
            self.assertEqual(evaluate.call_args.kwargs["evidence"], self.case.args["evidence"])
            for name in self.args.keys() - {"raw"}:
                self.assertIs(evaluate.call_args.kwargs[name], self.args[name])

    def test_empty_scope(self):
        case = fixture(enabled=False)
        args = case.args.copy()
        data = encode(args.pop("evidence"))
        self.assertEqual(adapter.evaluate_evidence_stream(source=data, **args).status, "OFFLINE_PASS")

    def test_missing(self):
        self.assertEqual(self.run_stream(encode(())).status, "REJECT")

    def test_duplicate(self):
        self.assertEqual(self.run_stream(encode(self.case.args["evidence"] * 2)).status, "REJECT")

    def test_drift(self):
        for old, new in [(b"capture1", b"capture2"), (b"cluster1", b"cluster2")]:
            self.assertIn(old, self.data)
            self.assertEqual(self.run_stream(self.data.replace(old, new)).status, "REJECT")

    def test_collision(self):
        case = fixture(count=2, collision=True)
        args = case.args.copy()
        data = encode(args.pop("evidence"))
        self.assertEqual(adapter.evaluate_evidence_stream(source=data, **args).status, "REJECT")

    def test_abort(self):
        for data, error in [(self.data[:-1], FramingError), (self.data + b"{}\n", IntakeError),
                            (self.data.replace(b'"bundles": 1', b'"bundles": 2'), IntakeError),
                            (b"x" * 2049, FramingError)]:
            with patch.object(adapter, "evaluate_offline_duties") as evaluate:
                with self.assertRaises(error):
                    self.run_stream(data)
                evaluate.assert_not_called()

    def test_recovery(self):
        before = self.case.b.used
        with self.assertRaises(IntakeError):
            self.run_stream(b"")
        self.assertEqual(self.case.b.used, before)
        self.assertEqual(self.run_stream(self.data).status, "OFFLINE_PASS")

    def test_invalid_inputs(self):
        reader = io.BytesIO(self.data)
        for key in ("budget", "scope"):
            with self.assertRaises(ScopeError):
                self.run_stream(reader, **{key: None})
            self.assertEqual(reader.tell(), 0)

    def test_exhausted(self):
        reader = io.BytesIO(self.data)
        while self.case.b.used < MAX_GRAPH_VISITS:
            self.case.b.visit()
        with self.assertRaises(GraphError):
            self.run_stream(reader)
        self.assertEqual(reader.tell(), 0)

    def test_remaining(self):
        while self.case.b.used < MAX_GRAPH_VISITS - 1:
            self.case.b.visit()
        with self.assertRaises(GraphError):
            self.run_stream(self.data)
        self.assertEqual(self.case.b.used, MAX_GRAPH_VISITS)

    def test_failed_eof_read(self):
        class BrokenEOF(io.BytesIO):
            def read(self, size):
                data = super().read(size)
                if not data:
                    raise OSError("private")
                return data

        with patch.object(adapter, "evaluate_offline_duties") as evaluate:
            with self.assertRaisesRegex(FramingError, "^READ$"):
                self.run_stream(BrokenEOF(self.data))
            evaluate.assert_not_called()

    def test_limit_no_decision(self):
        from test_compose_intake import stream

        with patch.object(adapter, "evaluate_offline_duties") as evaluate:
            with self.assertRaisesRegex(IntakeError, "^TOTAL_SESSION_LIMIT$"):
                self.run_stream(stream(12289))
            evaluate.assert_not_called()
