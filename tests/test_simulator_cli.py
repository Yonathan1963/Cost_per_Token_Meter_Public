"""Fresh interpreter checks for CLI dispatch. No database or live listeners."""

import contextlib
import io
import logging
import os
import subprocess
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


def _probe(mode):
    src = Path(__file__).resolve().parents[1] / "src"
    sys.path.insert(0, str(src))
    events = []
    reads = []
    check = unittest.TestCase()
    original = os.getenv

    def lookup(key, *args, **kwargs):
        if key.startswith("CTM_"):
            reads.append(key)
        return original(key, *args, **kwargs)

    def serve():
        events.append("serve")
        if mode == "interrupt":
            raise InterruptedError

    api = mode.startswith("api")
    if mode in ("pool-min", "pool-max", "api-invalid"):
        os.environ["CTM_POOL_MAX" if mode == "pool-max" else "CTM_POOL_MIN"] = "invalid"
    if mode == "sentinel":
        os.environ.update(CTM_DATABASE_URL="synthetic", CTM_BOOTSTRAP_TOKEN="synthetic")
    levels = {"warning": "WARNING", "lower": "debug", "invalid": "INVALID_LEVEL"}
    if mode in levels:
        os.environ["CTM_LOG_LEVEL"] = levels[mode]

    server = types.ModuleType("ctm.sim.server")
    server.serve = serve
    sys.modules[server.__name__] = server
    if api:
        uvicorn = types.ModuleType("uvicorn")
        uvicorn.run = lambda *a, **kw: events.append("api")
        db = types.ModuleType("ctm.db")
        db.close_pool = lambda: events.append("close")
        sys.modules.update({"uvicorn": uvicorn, "ctm.db": db})

    with patch.object(os, "getenv", lookup):
        from ctm import cli

        check.assertTrue(Path(cli.__file__).samefile(src / "ctm" / "cli.py"))
        check.assertNotIn("ctm.config", sys.modules)
        if mode == "help":
            with contextlib.redirect_stdout(io.StringIO()), check.assertRaises(SystemExit) as exc:
                cli.main(["simulator", "--help"])
            check.assertEqual(exc.exception.code, 0)
        elif mode in ("lower", "invalid", "api-invalid"):
            with check.assertRaises(ValueError):
                cli.main(["api" if api else "simulator"])
        elif mode == "interrupt":
            with check.assertRaises(InterruptedError):
                cli.main(["simulator"])
        else:
            check.assertEqual(cli.main(["api" if api else "simulator"]), 0)
            expected = logging.WARNING if mode == "warning" else logging.INFO
            check.assertEqual(logging.getLogger().level, expected)

    if api:
        check.assertIn("CTM_POOL_MIN", reads)
        check.assertEqual(events, [] if mode == "api-invalid" else ["api", "close"])
    else:
        check.assertNotIn("ctm.config", sys.modules)
        check.assertNotIn("ctm.db", sys.modules)
        check.assertEqual(reads, [] if mode == "help" else ["CTM_LOG_LEVEL"])
        check.assertEqual(events, [] if mode in ("lower", "invalid", "help") else ["serve"])


class SimulatorCliTests(unittest.TestCase):
    def run_case(self, mode):
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-S", str(Path(__file__).resolve()), "--probe", mode],
            capture_output=True,
            env=env,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, (mode, result.stderr))
        self.assertEqual(result.stdout.strip(), b"OK")

    def test_default(self):
        self.run_case("default")

    def test_warning(self):
        self.run_case("warning")

    def test_lowercase(self):
        self.run_case("lower")

    def test_invalid_level(self):
        self.run_case("invalid")

    def test_pool_min(self):
        self.run_case("pool-min")

    def test_pool_max(self):
        self.run_case("pool-max")

    def test_synthetic_credentials(self):
        self.run_case("sentinel")

    def test_help(self):
        self.run_case("help")

    def test_interrupt(self):
        self.run_case("interrupt")

    def test_api_cleanup(self):
        self.run_case("api")

    def test_api_invalid_pool(self):
        self.run_case("api-invalid")


if __name__ == "__main__" and sys.argv[1:2] == ["--probe"]:
    _probe(sys.argv[2])
    print("OK")
