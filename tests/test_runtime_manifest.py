"""Synthetic offline checks for the v1 runtime login manifest."""

import json
import unittest

from ctm.runtime_manifest import ManifestError, check_offline_candidate, parse_manifest

EXAMPLE = b"""

{
  "version": 1,
  "environment": "role_lab",
  "cluster": "lab_primary",
  "database": "ctm_role_validation",
  "schema": "ctm_p03_install",
  "login": "ctm_runtime_login",
  "capability": "ctm_runtime",
  "executor": "ctm_exec_authentication",
  "function": "ctm_authenticate_principal(text)",
  "template_revision": "lookup_v1"
}
"""
PIN = "15f730f337bc138c439c866388fd07b85e1ac2a73f0199c997628dae9d4ee412"


def changed(**values):
    return json.dumps(json.loads(EXAMPLE) | values).encode()


class TestManifest(unittest.TestCase):
    def reject(self, raw, code=None):
        with self.assertRaises(ManifestError) as caught:
            parse_manifest(raw)
        if code:
            self.assertEqual(str(caught.exception), code)
        self.assertNotIn("sensitive", str(caught.exception))

    def test_reference(self):
        result = check_offline_candidate((EXAMPLE,), expected_digest=PIN)
        self.assertEqual(result.login, "ctm_runtime_login")

    def test_order(self):
        reordered = dict(reversed(json.loads(EXAMPLE).items()))
        self.assertEqual(parse_manifest(json.dumps(reordered).encode()).digest(), PIN)

    def test_limits(self):
        self.assertEqual(parse_manifest(EXAMPLE.ljust(4096)).digest(), PIN)
        self.reject(EXAMPLE.ljust(4097))

    def test_encoding(self):
        for raw in (b"", bytes([255]), bytes.fromhex("efbbbf") + EXAMPLE, EXAMPLE * 2):
            self.reject(raw)

    def test_shape(self):
        for raw in (b"[]", b"null", b"1", b"[" * 1500 + b"]" * 1500):
            self.reject(raw)

    def test_versions(self):
        for value in (True, False, None, "1", 1.0, 0, 2, float("nan"), float("inf")):
            self.reject(changed(version=value))

    def test_required(self):
        for key in json.loads(EXAMPLE):
            values = json.loads(EXAMPLE)
            del values[key]
            self.reject(json.dumps(values).encode(), "FIELD/MISSING_FIELD")

    def test_unknown(self):
        self.reject(changed(sensitive="sensitive"), "FIELD/UNKNOWN_FIELD")

    def test_duplicate(self):
        for key in (b"login", br"lo\u0067in"):
            for value in (b"ctm_runtime_login", b"sensitive"):
                raw = b'{"' + key + b'":"' + value + b'",' + EXAMPLE.split(b"{", 1)[1]
                self.reject(raw, "FORMAT/DUPLICATE_KEY")

    def test_identifiers(self):
        self.assertEqual(parse_manifest(changed(login="a" * 63)).login, "a" * 63)
        for value in ("a" * 64, "", " x", "x ", "x\n", "A", "1a", "a.b", "\u00e4", "a-b"):
            self.reject(changed(login=value))

    def test_types(self):
        for value in ([], {}, 1, None, False):
            self.reject(changed(database=value))

    def test_reserved(self):
        for schema in ("pg_catalog", "pg_temp", "pg_other", "public", "information_schema"):
            self.reject(changed(schema=schema), "FIELD/RESERVED_SCHEMA")

    def test_constants(self):
        for key in ("executor", "capability", "function"):
            self.reject(changed(**{key: "other"}), "FIELD/INVALID_CONSTANT")

    def test_sources(self):
        for items in ((), (EXAMPLE, EXAMPLE), (EXAMPLE, changed(login="other"))):
            with self.assertRaisesRegex(ManifestError, "^SOURCE/"):
                check_offline_candidate(items, expected_digest=PIN)

    def test_drift(self):
        for key in ("environment", "cluster", "database", "schema", "login", "template_revision"):
            with self.assertRaisesRegex(ManifestError, "APPROVAL/DIGEST_MISMATCH"):
                check_offline_candidate((changed(**{key: "other"}),), expected_digest=PIN)

    def test_bad_pin(self):
        for pin in ("", PIN.upper(), PIN + " ", "0" * 64):
            with self.assertRaisesRegex(ManifestError, "APPROVAL/DIGEST_MISMATCH"):
                check_offline_candidate((EXAMPLE,), expected_digest=pin)
