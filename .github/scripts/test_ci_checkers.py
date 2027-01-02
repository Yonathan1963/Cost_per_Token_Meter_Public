"""Offline regression tests for the three packaging checks. Run with python -I -B."""

import base64
import hashlib
import importlib.util
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from packaging.version import Version


def load(name):
    path = Path(__file__).resolve().with_name(name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


pkg = load("check_packaging")
install = load("check_installation")
parser = load("check_yaml")

EDGE = b'Requires-Dist: PyYAML>=6.0.5,<7; extra == "validation"\n'
META = b"""Metadata-Version: 2.4
Name: cost-per-token-meter
Version: 0.1.1
Requires-Python: >=3.11
Provides-Extra: dev
Provides-Extra: validation
Requires-Dist: fastapi>=0.110
Requires-Dist: uvicorn[standard]>=0.29
Requires-Dist: psycopg[binary]>=3.1
Requires-Dist: psycopg-pool>=3.2
Requires-Dist: openpyxl>=3.1
Requires-Dist: httpx>=0.27
Requires-Dist: prometheus-client>=0.20
Requires-Dist: python-multipart>=0.0.9
Requires-Dist: pytest>=8; extra == "dev"
Requires-Dist: ruff>=0.4; extra == "dev"
""" + EDGE
VERSION = Version("0.1.1")


class MetadataTests(unittest.TestCase):
    def reject(self, before, after, code):
        self.assertIn(before, META)
        with self.assertRaisesRegex(pkg.ContractError, "^" + code + "$"):
            pkg.check_metadata(META.replace(before, after), VERSION)

    def test_valid(self):
        edges = pkg.check_metadata(META, VERSION)
        self.assertEqual(len(edges), 11)
        pkg.negative_control(edges)

    def test_missing(self):
        self.reject(EDGE, b"", "DIRECT_COUNT")

    def test_duplicate(self):
        self.reject(EDGE, EDGE * 2, "DIRECT_COUNT")

    def test_bounds(self):
        for spec in (b">=6.0.4,<7", b">=6.0.5", b">=6.0.5,<8"):
            with self.subTest(spec=spec):
                self.reject(b">=6.0.5,<7", spec, "DIRECT_SPEC")

    def test_markers(self):
        for edge in (EDGE.split(b";")[0] + b"\n", EDGE.replace(b"validation", b"dev")):
            with self.subTest(edge=edge):
                self.reject(EDGE, edge, "DIRECT_MARKER")

    def test_extra(self):
        self.reject(b"Provides-Extra: dev", b"Provides-Extra: Validation", "EXTRA_COUNT")

    def test_base(self):
        self.reject(b"uvicorn[standard]", b"uvicorn", "DEPENDENCIES")

    def test_dev(self):
        self.reject(b"pytest>=8", b"pytest>=7", "DEPENDENCIES")

    def test_version(self):
        self.reject(b"0.1.1", b"0.1.2", "VERSION")

    def test_ambiguous_metadata(self):
        with tempfile.TemporaryDirectory() as work:
            wheel = Path(work) / "cost_per_token_meter-0.1.1-py3-none-any.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                for name in ("cost_per_token_meter", "other"):
                    archive.writestr(name + "-0.1.1.dist-info/METADATA", META)
            with self.assertRaisesRegex(pkg.ContractError, "^METADATA_PATH$"):
                pkg.read_wheel(wheel, VERSION)


class InstallationTests(unittest.TestCase):
    def setUp(self):
        self.wheel = Path("synthetic package.whl").resolve()
        self.packages = {"pip": SimpleNamespace(version="24.0"),
                         install.PROJECT: SimpleNamespace(version="0.1.1")}
        self.link = {"url": self.wheel.as_uri(), "archive_info": {"hashes": {"sha256": "a" * 64}}}
        self.item = {"metadata": {"name": install.PROJECT, "version": "0.1.1"},
                     "requested": True, "requested_extras": ["validation"], "download_info": self.link}
        self.report = {"version": "1", "pip_version": "24.0", "install": [self.item]}

    def verify(self, profile="validation"):
        return install.verify_report(self.report, self.packages, self.wheel, "a" * 64, profile)

    def test_profiles(self):
        self.assertEqual(self.verify(), 1)
        del self.item["requested_extras"]
        self.assertEqual(self.verify("base"), 1)

    def test_wrong_profile(self):
        with self.assertRaisesRegex(SystemExit, "^STOP: REQUESTED_EXTRAS$"):
            self.verify("base")

    def test_hash(self):
        self.link["archive_info"]["hashes"]["sha256"] = "b" * 64
        with self.assertRaisesRegex(SystemExit, "^STOP: WHEEL_HASH$"):
            self.verify()

    def test_source(self):
        self.link["url"] = "https://example.invalid/synthetic.whl"
        with self.assertRaisesRegex(SystemExit, "^STOP: WHEEL_SOURCE$"):
            self.verify()

    def test_duplicate(self):
        self.report["install"].append(self.item)
        with self.assertRaisesRegex(SystemExit, "^STOP: REPORT_PACKAGE$"):
            self.verify()

    def test_inventory(self):
        self.packages["unexpected"] = SimpleNamespace(version="1")
        with self.assertRaisesRegex(SystemExit, "^STOP: UNREPORTED_PACKAGE$"):
            self.verify()

    def test_origin(self):
        with self.assertRaisesRegex(SystemExit, "^STOP: MODULE_ORIGIN$"):
            install.verify_origin("hashlib", "synthetic", {})

    def test_record(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            data = root / "example.py"
            data.write_bytes(b"good")
            digest = base64.urlsafe_b64encode(hashlib.sha256(b"good").digest()).rstrip(b"=").decode()
            entry = SimpleNamespace(hash=SimpleNamespace(mode="sha256", value=digest), size=4)
            dist = SimpleNamespace(name="demo", files=[entry], locate_file=lambda f: root if f == "" else data)
            with patch.object(install.sysconfig, "get_path", return_value=str(root)), patch.object(
                install.metadata, "distributions", return_value=[dist]
            ):
                self.assertEqual(install.inventory(root)[1], {data: "demo"})
                data.write_bytes(b"fail")
                with self.assertRaisesRegex(SystemExit, "^STOP: RECORD_HASH$"):
                    install.inventory(root)


class YamlTests(unittest.TestCase):
    def test_versions(self):
        for value, mode in (("6.0.5", "minimum"), ("6.0.5", "ordinary"), ("6.1", "ordinary")):
            self.assertEqual(parser.check_version(value, mode), Version(value))

    def test_range(self):
        for value in ("6.0.4", "7.0"):
            with self.assertRaisesRegex(SystemExit, "^STOP: YAML_RANGE$"):
                parser.check_version(value, "ordinary")

    def test_minimum(self):
        with self.assertRaisesRegex(SystemExit, "^STOP: YAML_MINIMUM$"):
            parser.check_version("6.1", "minimum")

    def probe(self, setup="", failure=None):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c", setup + "\n" + parser.PROBE, sys.prefix],
            capture_output=True, timeout=60, check=False,
        )
        if failure is None:
            self.assertEqual(result.returncode, 0)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stderr.decode().strip(), failure)

    def test_real_events(self):
        self.probe()

    def test_missing_alias(self):
        self.probe("""import yaml
original = yaml.parse
yaml.parse = lambda *a, **k: (e for e in original(*a, **k) if not isinstance(e, yaml.events.AliasEvent))
""", "ALIAS_EVENT")

    def test_lost_position(self):
        self.probe("""import yaml
original = yaml.parse
def altered(*args, **kwargs):
    for event in original(*args, **kwargs):
        if getattr(event, 'value', None) == 'key':
            event.start_mark.line = 0
        yield event
yaml.parse = altered
""", "KEY_MARKS")

    def test_invalid_accepted(self):
        self.probe("""import yaml
original = yaml.parse
yaml.parse = lambda text, **kw: iter(()) if text.startswith('items:') else original(text, **kw)
""", "SYNTAX_ACCEPTED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
