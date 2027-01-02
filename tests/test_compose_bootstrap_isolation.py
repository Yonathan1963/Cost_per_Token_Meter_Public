"""Offline checks for the repository Compose document, without interpolation."""

import unittest
from collections import Counter
from pathlib import Path

import yaml

from ctm.compose_bindings import check_structure, consolidate_bindings, trace_bindings
from ctm.compose_graph import VisitBudget, build_graph

DB = "CTM_DATABASE_URL"
BOOT = "CTM_BOOTSTRAP_TOKEN"
AUTHORIZED = {"api", "migrate", "seed"}
RUNTIME = {"worker", "collector"}


def bootstrap_paths(raw, service):
    root = yaml.compose(raw, Loader=yaml.SafeLoader)
    services = next(v for k, v in root.value if k.value == "services")
    node = next(v for k, v in services.value if k.value == service)

    def visit(value, depth):
        if depth > 16:
            raise ValueError("merge depth")
        if isinstance(value, yaml.SequenceNode):
            return sum(visit(item, depth + 1) for item in value.value)
        if not isinstance(value, yaml.MappingNode):
            return 0
        return sum(
            1 if k.value == BOOT else visit(v, depth + 1)
            for k, v in value.value
            if k.value in (BOOT, "<<", "environment")
        )

    return visit(node, 0)


class BootstrapIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (Path(__file__).resolve().parents[1] / "docker-compose.yml").read_bytes()
        cls.services = yaml.safe_load(cls.raw)["services"]

    def test_worker(self):
        self.assertNotIn(BOOT, self.services["worker"]["environment"].keys())
        self.assertEqual(bootstrap_paths(self.raw, "worker"), 0)

    def test_collector(self):
        self.assertNotIn(BOOT, self.services["collector"]["environment"].keys())
        self.assertEqual(bootstrap_paths(self.raw, "collector"), 0)

    def test_runtime_environment(self):
        for service in RUNTIME:
            spec = self.services[service]
            self.assertTrue({DB, "CTM_LOG_LEVEL"} <= set(spec["environment"]))
            self.assertFalse({"env_file", "secrets", "extends"} & set(spec))

    def test_existing_bootstrap_consumers(self):
        for service in AUTHORIZED:
            self.assertTrue(BOOT in self.services[service]["environment"])
            self.assertEqual(bootstrap_paths(self.raw, service), 1)

    def test_simulator(self):
        expected = {"CTM_LOG_LEVEL", "CTM_SIM_API_URL", "CTM_SIM_INGEST_TOKEN"}
        self.assertEqual(set(self.services["simulator"]["environment"]), expected)
        self.assertEqual(bootstrap_paths(self.raw, "simulator"), 0)

    def test_binding_structure(self):
        budget = VisitBudget()
        graph = build_graph(self.raw, budget=budget)
        pairs = trace_bindings(graph, source="base", document=1, budget=budget)
        inv = consolidate_bindings(pairs, budget=budget)
        expected = Counter(AUTHORIZED | RUNTIME)
        self.assertEqual(len(inv.declarations), 4)  # owner, api, worker, collector (F-10)
        self.assertEqual(Counter(u.service for u in inv.uses), expected)
        self.assertEqual([u.service for u in inv.uses if u.overlap], [])
        check_structure(inv, expected=tuple((s, DB) for s in sorted(expected)), budget=budget)

    def test_hidden_service_merge(self):
        raw = b"x: &a {environment: {CTM_BOOTSTRAP_TOKEN: fake}}\n"
        raw += b"services: {worker: {<<: *a, environment: {SAFE: ok}}}\n"
        self.assertTrue(BOOT not in yaml.safe_load(raw)["services"]["worker"]["environment"])
        self.assertEqual(bootstrap_paths(raw, "worker"), 1)

    def test_hidden_environment_merge(self):
        raw = b"x: &a {CTM_BOOTSTRAP_TOKEN: fake}\n"
        raw += b"services: {collector: {environment: {<<: *a, CTM_BOOTSTRAP_TOKEN: null}}}\n"
        self.assertEqual(bootstrap_paths(raw, "collector"), 2)
