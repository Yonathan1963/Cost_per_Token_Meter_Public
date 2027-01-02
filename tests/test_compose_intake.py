import io
import json
import unittest
from unittest.mock import patch

from ctm import compose_intake as intake
from ctm.compose_framing import FramingError


def line(tag, **fields):
    return json.dumps(dict(type=tag, **fields)).encode() + b"\n"


HEADER = line("header", version=1)
TARGET = dict(environment="lab", cluster="alpha", database="db", schema="app")
SCOPE = dict(target=TARGET, kind="service", consumer="worker", duty="jobs", replica="r1",
             revision=3, inventory_digest="a" * 64, capture="t1")
BEGIN = line("bundle_begin", scope=SCOPE)
RES = line("resolved", origin="cfg", identity_ref="ref", login="jobs")
CAT = line("catalog", origin="db", cluster_id="c", login="jobs", login_oid=1,
           capability="writer", capability_oid=2)
END = line("bundle_end")


def session(i):
    return line("session", origin="tcp", cluster_id="c", path="pool", session_id=str(i),
                session_user="jobs", session_oid=1, current_user="writer", current_oid=2)


def footer(b, s):
    return line("footer", bundles=b, sessions=s)


def stream(n):
    rows = [HEADER]
    for base in range(0, n, 256):
        rows.extend([BEGIN, RES])
        rows.extend(session(i) for i in range(base, min(n, base + 256)))
        rows.append(END)
    return b"".join(rows) + footer((n + 255) // 256, n)


class IntakeTests(unittest.TestCase):
    def denied(self, payload, code):
        with self.assertRaises(intake.IntakeError) as caught:
            intake.parse_evidence(payload)
        self.assertEqual(caught.exception.args, (code,))
        self.assertIsNone(caught.exception.__context__)

    def test_empty(self):
        self.assertEqual(intake.parse_evidence(HEADER + footer(0, 0)), ())

    def test_complete(self):
        data = HEADER + BEGIN + RES + CAT + session(1) + END + footer(1, 1)
        item, = intake.parse_evidence(io.BytesIO(data))
        self.assertEqual(item.sessions[0].target, item.resolved.target)
        self.assertEqual(item.sessions[0].origin, "tcp")
        self.assertEqual(item.catalog.login_oid, 1)

    def test_missing_preserved(self):
        item, = intake.parse_evidence(HEADER + BEGIN + RES + END + footer(1, 0))
        self.assertEqual((item.catalog, item.sessions), (None, ()))

    def test_duplicate(self):
        self.denied(br'{"type":"header","version":1,"v\u0065rsion":1}' + b"\n", "DUPLICATE_KEY")
        self.denied(HEADER + BEGIN.replace(b'"lab"', b'"lab","environment":"lab"'), "DUPLICATE_KEY")

    def test_depth(self):
        with patch.object(intake.json, "loads", side_effect=AssertionError):
            self.denied(b"{{{{\n", "DEPTH")
            self.denied(b"[[]]\n", "JSON")

    def test_quotes(self):
        self.denied(line("header", version='a"{{{{[]'), "HEADER")

    def test_numbers(self):
        for v in (None, True, 1.0, float("inf"), float("nan")):
            self.denied(line("header", version=v), "JSON")

    def test_syntax(self):
        self.denied(b'{"secret":\n', "JSON")
        self.denied(b"{} {}\n", "JSON")

    def test_schema(self):
        self.denied(line("header", version=1, fixture="x"), "SCHEMA")
        self.denied(HEADER + line("bundle_begin", scope={}), "SCOPE")
        self.denied(HEADER + line("bundle_begin", scope=dict(SCOPE, target={})), "TARGET")

    def test_field(self):
        for name in ("secret!", "\ud800", "\u00f6"):
            self.denied(HEADER + BEGIN + line("resolved", login=name, origin="a", identity_ref="b"), "FIELD")

    def test_revision(self):
        self.denied(HEADER + line("bundle_begin", scope=dict(SCOPE, revision=0)) + RES, "FIELD")
        begin = line("bundle_begin", scope=dict(SCOPE, revision=2**40))
        item, = intake.parse_evidence(HEADER + begin + RES + END + footer(1, 0))
        self.assertEqual(item.resolved.revision, 2**40)

    def test_order(self):
        for rows in (END, BEGIN + BEGIN, BEGIN + END, BEGIN + RES + CAT + CAT, BEGIN + RES + session(1) + CAT):
            self.denied(HEADER + rows, "ORDER")

    def test_eof(self):
        for data in (b"", HEADER, HEADER + BEGIN + RES + END):
            self.denied(data, "INCOMPLETE")
        self.denied(HEADER + footer(0, 0) + HEADER, "TRAILING")

    def test_counts(self):
        self.denied(HEADER + footer(1, 0), "TOTALS")
        self.denied(HEADER + footer(0, 1), "TOTALS")

    def test_duplicate_session(self):
        self.denied(HEADER + BEGIN + RES + session(1) * 2 + END, "FIELD")

    def test_framing(self):
        with self.assertRaises(FramingError):
            intake.parse_evidence(HEADER + footer(0, 0) + b"x" * 2049)

    def counted(self, data, name, limit, code):
        original = getattr(intake, name)
        calls = 0

        def count(**kwargs):
            nonlocal calls
            calls += 1
            return original(**kwargs)

        with patch.object(intake, name, count):
            self.denied(io.BytesIO(data), code)
        self.assertEqual(calls, limit)

    def test_bundles(self):
        data = HEADER + (BEGIN + RES + END) * 4096
        self.assertEqual(len(intake.parse_evidence(data + footer(4096, 0))), 4096)
        self.counted(data + BEGIN, "DutyTarget", 4096, "BUNDLE_LIMIT")

    def test_local(self):
        self.assertEqual(len(intake.parse_evidence(stream(256))[0].sessions), 256)
        self.counted(HEADER + BEGIN + RES + session(1) * 257, "SessionIdentity", 256, "SESSION_LIMIT")

    def test_aggregate(self):
        for n in (12287, 12288):
            self.assertEqual(sum(len(x.sessions) for x in intake.parse_evidence(stream(n))), n)
        self.counted(stream(12289), "SessionIdentity", 12288, "TOTAL_SESSION_LIMIT")
        self.assertEqual(len(intake.parse_evidence(stream(1))), 1)
