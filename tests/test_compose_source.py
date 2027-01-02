import subprocess
import sys
import unittest
from pathlib import Path

from ctm.compose_source import SourceError, scan_source


class ComposeSourceTests(unittest.TestCase):
    def reject(self, raw, code):
        with self.assertRaises(SourceError) as caught:
            scan_source(raw)
        error = caught.exception
        self.assertEqual(error.code, code)
        self.assertEqual(str(error), code)
        self.assertIsNone(error.__context__)
        return error

    def test_bytes(self):
        self.reject("x: y", "INPUT_TYPE")
        self.reject(b"x: \xff", "ENCODING")
        self.assertEqual(scan_source("x: \u00fc".encode())[4].value, "\u00fc")

    def test_size(self):
        raw = b"x: 1\n#" + b"a" * (1048576 - 6)
        self.assertTrue(scan_source(raw))
        self.reject(raw + b"a", "BYTE_LIMIT")

    def test_events(self):
        raw = b"k: [" + b"x," * 49991 + b"]"
        self.assertEqual(len(scan_source(raw)), 50000)
        self.reject(raw[:-1] + b"x]", "EVENT_LIMIT")

    def test_depth(self):
        def nested(count):
            return b"k: " + b"[" * count + b"]" * count

        self.assertTrue(scan_source(nested(63)))
        self.reject(nested(64), "DEPTH_LIMIT")

    def test_alias_limit(self):
        raw = b"a: &a 1\nb: [" + b"*a," * 1000 + b"]"
        self.assertTrue(scan_source(raw))
        self.reject(raw[:-1] + b"*a]", "ALIAS_LIMIT")

    def test_duplicate_positions(self):
        err = self.reject(b'a:\n  x: 1\n  "\\x78": 2', "DUPLICATE_KEY")
        self.assertEqual(err.positions, ((2, 3), (3, 3)))

    def test_duplicate_scopes(self):
        self.reject(b"x: 1\nx: 1", "DUPLICATE_KEY")
        self.reject(b"x: [{a: 1, a: 2}]", "DUPLICATE_KEY")
        self.assertTrue(scan_source(b"x: [{a: 1}, {a: 2}]"))

    def test_merge_and_style(self):
        data = scan_source(b"base: &orig {}\nx: {<<: *orig, '<<': 'literal'}")
        keys = [e for e in data if e.key and e.value == "<<"]
        self.assertEqual([(e.merge, e.style) for e in keys], [(True, None), (False, "'")])
        self.assertEqual([(e.kind, e.line, e.column) for e in data if e.anchor == "orig"],
                         [("MappingStartEvent", 1, 7), ("AliasEvent", 2, 9)])
        self.reject(b"x: {<<: {}, <<: {}}", "DUPLICATE_KEY")

    def test_document(self):
        for raw in (b"", b"---", b"[]", b"scalar"):
            self.reject(raw, "ROOT_MAPPING")
        self.reject(b"{}\n---\n{}", "MULTIPLE_DOCUMENTS")
        self.reject(b"%YAML 1.1\n---\n{}", "DIRECTIVE")

    def test_tags(self):
        for tag in (b"!override", b"!reset", b"!!str", b"!!python/object:secret"):
            self.reject(b"x: " + tag + b" value", "TAG")

    def test_complex_keys(self):
        self.reject(b"? [a, b]\n: c", "COMPLEX_KEY")
        self.reject(b"x: &a key\n*a : y", "COMPLEX_KEY")

    def test_redaction(self):
        self.assertNotIn("secret", repr(scan_source(b"secret: &secret secret")))
        for raw, code in ((b"secret: [", "SYNTAX"), (b"secret: \xff", "ENCODING"),
                          (b"secret: x\nsecret: y", "DUPLICATE_KEY")):
            self.assertNotIn("secret", repr(self.reject(raw, code)))

    def test_sequence_evidence(self):
        data = scan_source(b"environment: [A=1, A=2]")
        self.assertEqual([e.value for e in data if e.kind == "ScalarEvent" and not e.key],
                         ["A=1", "A=2"])

    def test_optional_import(self):
        code = """
import sys, types
sys.path.insert(0, sys.argv[1])
sys.modules['yaml'] = None
from ctm import runtime_manifest, runtime_sources, compose_source
for module, expected in [(None, 'YAML_UNAVAILABLE'), (types.ModuleType('yaml'), 'YAML_BROKEN')]:
    sys.modules['yaml'] = module
    try:
        compose_source.scan_source(b'{}')
    except compose_source.SourceError as exc:
        if exc.code != expected:
            sys.exit(1)
    else:
        sys.exit(2)
"""
        src = Path(__file__).resolve().parents[1] / "src"
        subprocess.run([sys.executable, "-I", "-B", "-c", code, str(src)], check=True, timeout=30)
