"""Synthetic source evidence only. No deployment files or credentials."""

import json
import unittest
from dataclasses import replace

from ctm.runtime_manifest import ManifestError
from ctm.runtime_sources import Source, check_sources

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
BASE = Source("base", (EXAMPLE,), resolved=True)
API = Source("api", references=("base", "base"), resolved=True)
CLI = Source("cli", resolved=True)
LAYERS = (BASE, API, CLI)
ORIGINS = ("base", "api", "cli")
BINDING = ("role_lab", "lab_primary", "ctm_role_validation", "ctm_p03_install", "ctm_runtime_login")


def check(layers=LAYERS, origins=ORIGINS, binding=BINDING, pin=PIN):
    return check_sources(layers, expected_origins=origins, effective_binding=binding,
                         expected_digest=pin)


class TestSources(unittest.TestCase):
    def reject(self, reason, **kwargs):
        with self.assertRaises(ManifestError) as error:
            check(**kwargs)
        self.assertEqual(str(error.exception), "SOURCE/" + reason)

    def test_replica_references(self):
        self.assertEqual(check().digest(), PIN)

    def test_order(self):
        self.assertEqual(check(tuple(reversed(LAYERS))), check())

    def test_missing(self):
        self.reject("MISSING_BINDING", layers=(replace(BASE, declarations=()), API, CLI))

    def test_duplicate_in_layer(self):
        layer = replace(BASE, declarations=(EXAMPLE, EXAMPLE))
        self.reject("MULTIPLE_BINDINGS", layers=(layer, API, CLI))

    def test_overrides(self):
        other = json.dumps(json.loads(EXAMPLE) | {"login": "other"}).encode()
        for raw in (EXAMPLE, other, b""):
            override = replace(CLI, declarations=(raw,))
            for layers in ((BASE, API, override), (override, API, BASE)):
                self.reject("MULTIPLE_BINDINGS", layers=layers)

    def test_inventory(self):
        for origins in ((), ("base", "base"), ("bad label",), None):
            self.reject("INVALID_INVENTORY", origins=origins)

    def test_unknown_or_missing(self):
        for layers in ((BASE, API), (*LAYERS, Source("extra", resolved=True))):
            self.reject("INVENTORY_MISMATCH", layers=layers)

    def test_duplicate_origin(self):
        self.reject("DUPLICATE_ORIGIN", layers=(*LAYERS, CLI))

    def test_unresolved(self):
        for value in (False, None, 1, "true"):
            self.reject("UNRESOLVED", layers=(BASE, API, replace(CLI, resolved=value)))

    def test_reference(self):
        for name in ("missing", "cli", "api"):
            self.reject("UNRESOLVED_REFERENCE", layers=(BASE, replace(API, references=(name,)), CLI))

    def test_binding(self):
        for i in range(len(BINDING)):
            self.reject("EFFECTIVE_MISMATCH", binding=(*BINDING[:i], "different", *BINDING[i + 1:]))
        self.reject("EFFECTIVE_MISMATCH", binding=None)

    def test_input_shape(self):
        self.reject("INVALID_SOURCES", layers={})
        self.reject("INVALID_LAYER", layers=(BASE, API, replace(CLI, references="base")))
        self.reject("INVALID_ORIGIN", layers=(BASE, API, replace(CLI, origin="")))

    def test_pin(self):
        with self.assertRaisesRegex(ManifestError, "^APPROVAL/DIGEST_MISMATCH$"):
            check(pin="0" * 64)

    def test_redaction(self):
        layer = replace(BASE, declarations=(b'{"sensitive":1}',))
        self.assertNotIn("sensitive", repr(layer))
        with self.assertRaisesRegex(ManifestError, "^FIELD/UNKNOWN_FIELD$"):
            check((layer, API, CLI))
