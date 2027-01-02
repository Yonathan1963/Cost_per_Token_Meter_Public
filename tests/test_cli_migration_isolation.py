"""CLI migration isolation contract. The subprocess uses only synthetic adapters."""

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import types
import unittest
from pathlib import Path


def _probe(token, inventory, fault, repetitions, fresh=False):
    def offline(event, args):
        if event.startswith(("socket.connect", "socket.bind", "socket.getaddrinfo", "subprocess.")):
            raise SystemExit("external operation")

    sys.addaudithook(offline)
    src = Path(__file__).resolve().parents[1] / "src"
    sys.path.insert(0, str(src))
    import ctm

    def adapter(name, **members):
        module = types.ModuleType("ctm." + name)
        vars(module).update(members)
        sys.modules[module.__name__] = module
        setattr(ctm, name, module)

    class RunnerFailure(RuntimeError):
        pass

    error = RunnerFailure(fault) if fault in ("checksum", "missing", "duplicate") else OSError(fault)
    people = dict(inventory)
    traces = []
    cursor = object()

    # Simulated runner state persists across calls in this child only.
    ledger = [] if fresh else [48291]

    def migrate(*args, **kwargs):
        trace.append("runner")
        if fault:
            raise error
        if not ledger:
            ledger.append(48291)
        return ledger[-1] if fresh else 48291 + len(traces)

    @contextlib.contextmanager
    def transaction(*args, **kwargs):
        trace.append("begin")
        try:
            yield cursor
        except BaseException:
            trace.append("rollback")
            raise
        trace.append("commit")

    def catalog(cur):
        if cur is not cursor:
            raise RuntimeError("wrong catalog cursor")
        trace.append("catalog")

    def bootstrap(cur, supplied):
        if cur is not cursor or supplied != token:
            raise RuntimeError("unexpected bootstrap inputs")
        trace.append("bootstrap")
        # A sentinel model, never a database or authentication implementation.
        if supplied:
            trace.append("probe")
            if not any(not disabled for disabled in people.values()):
                trace.append("attempt")
                if "fixed" not in people:
                    people["fixed"] = False
                    trace.append("create")
                trace.append("info")

    def forbidden(*args, **kwargs):
        raise AssertionError("direct identity or demo operation")

    observations = []

    class Settings:
        log_level = "INFO"

        @property
        def bootstrap_token(self):
            observations.append("token-read")
            return token

    class Output(io.StringIO):
        def write(self, text):
            if text.strip():
                observations.append(trace[-1] if trace else "before-runner")
            return super().write(text)

    settings = Settings()
    adapter("config", settings=settings)
    adapter("db", tx=transaction, close_pool=lambda: trace.append("pool"))
    adapter("migrate", migrate=migrate, MigrationIntegrityError=RunnerFailure)
    adapter("seed", seed_catalog=catalog, bootstrap=bootstrap,
            ensure_principal=forbidden, seed_demo=forbidden)
    from ctm import cli

    if not Path(cli.__file__).samefile(src / "ctm" / "cli.py"):
        raise RuntimeError("wrong CLI module")
    for _ in range(repetitions):
        previous = ledger.copy()
        prior = people.copy()
        trace = []
        output = Output()
        with contextlib.redirect_stdout(output):
            try:
                result = cli.main(["migrate"])
            except (RunnerFailure, OSError) as caught:
                if caught is not error:
                    raise RuntimeError("runner exception replaced") from None
                result = "original"
        traces.append([
            trace, result, output.getvalue(), people == prior,
            [previous, ledger.copy()], observations.copy(),
        ])
        observations.clear()
    return traces


class CliMigrationIsolationTests(unittest.TestCase):
    def exercise(self, token="A", inventory=None, fault="", repetitions=1, fresh=False):
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
        proc = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve())],
            input=json.dumps([token, inventory or {}, fault, repetitions, fresh]),
            text=True, capture_output=True, timeout=30, env=env, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-800:])
        rows = json.loads(proc.stdout)
        self.assertEqual(len(rows), repetitions)
        violations = []
        for index, (trace, result, printed, preserved, transition, _) in enumerate(rows):
            if fresh:
                before = [] if index == 0 else [48291]
                self.assertEqual(transition, [before, [48291]], "FRESH_LEDGER")
            if fault:
                self.assertEqual(result, "original")
                self.assertFalse(printed)
                self.assertTrue(preserved)
                self.assertIn(trace, [["runner"], ["runner", "pool"]])
                continue
            self.assertIs(type(result), int)
            self.assertEqual(result, 0)
            self.assertEqual(printed.count("\n"), 1)
            self.assertTrue(printed.endswith("\n"))
            self.assertEqual(re.findall(r"[0-9]+", printed), [str(48291 if fresh else 48291 + index)])
            events = {"bootstrap", "probe", "attempt", "create", "info"}
            self.assertEqual(
                [e for e in trace if e not in events],
                ["runner", "begin", "catalog", "commit", "pool"],
            )
            violations.append(([e for e in trace if e in events], preserved))
        if not fault and violations != [([], True)] * repetitions:
            self.fail("CLI_IDENTITY_DUTY " + json.dumps(violations, separators=(",", ":")))

    def test_o01_fresh_absent(self):
        self.exercise(token=None, fresh=True)

    def test_o02_fresh_empty(self):
        self.exercise(token="", fresh=True)

    def test_o03_fresh_bound(self):
        self.exercise(fresh=True)

    def test_o04_fresh_then_repeat(self):
        self.exercise(fresh=True, repetitions=2)

    def test_o05_absent(self):
        self.exercise(token=None)

    def test_o06_empty(self):
        self.exercise(token="")

    def test_o07_bound(self):
        self.exercise()

    def test_o08_active(self):
        self.exercise(inventory={"live": False})

    def test_o09_mixed(self):
        self.exercise(inventory={"live": False, "old": True})

    def test_o10_disabled_fixed(self):
        self.exercise(inventory={"fixed": True})

    def test_o11_disabled_other(self):
        self.exercise(inventory={"other": True})

    def test_o12_fixed_b(self):
        self.exercise(token="B", inventory={"fixed": True})

    def test_o13_other_b(self):
        self.exercise(token="B", inventory={"other": True})

    def test_o14_both(self):
        self.exercise(inventory={"fixed": True, "other": True})

    def test_o15_repeat(self):
        self.exercise(repetitions=2)

    def test_o16_checksum_absent(self):
        self.exercise(token=None, fault="checksum")

    def test_o17_checksum_bound(self):
        self.exercise(fault="checksum")

    def test_o18_payload(self):
        self.exercise(fault="payload")

    def test_o19_missing(self):
        self.exercise(fault="missing")

    def test_o20_duplicate(self):
        self.exercise(fault="duplicate")

    def test_o21_refused(self):
        self.exercise(fault="runnerRefused")

    def test_o22_lost(self):
        self.exercise(fault="runnerLost")

    def test_o23_version(self):
        self.exercise(fault="versionFault")

    def test_o24_unlock(self):
        self.exercise(fault="unlockFault")

    def test_o25_connection(self):
        self.exercise(fault="connectionFault")


# Package D. The version text is frozen from the reviewed CLI at installation.
_VERSION_LINE = 'schema version @VERSION@\n'


def _outcome_probe(fault, version):
    def offline(event, args):
        if event.startswith(("socket.", "subprocess.", "os.system")):
            raise SystemExit("external operation")

    sys.addaudithook(offline)
    src = Path(__file__).resolve().parents[1] / "src"
    sys.path.insert(0, str(src))
    import ctm

    def adapter(name, **members):
        module = types.ModuleType("ctm." + name)
        vars(module).update(members)
        sys.modules[module.__name__] = module
        setattr(ctm, name, module)

    history = []
    committed = []
    cur = object()
    original = OSError("synthetic-failure")

    def hit(stage):
        history.append(stage)
        if stage == fault:
            raise original

    def run():
        hit("runner")
        return version

    @contextlib.contextmanager
    def transaction(*args, **kwargs):
        hit("begin")
        try:
            yield cur
        except BaseException:
            hit("rollback")
            raise
        hit("commit")
        if fault == "refused":
            hit("abort")
            raise original
        if fault != "lost_before":
            committed.append(1)
        if fault in ("lost_before", "lost_after"):
            hit("unknown")
            raise original
        hit("confirmed")

    def catalog(cursor):
        if cursor is not cur:
            raise AssertionError("cursor")
        hit("first")
        hit("second")

    def identity(*args, **kwargs):
        hit("identity")

    class Output(io.StringIO):
        def write(self, text):
            if text and "output" not in history:
                hit("output")
            return super().write(text)

    adapter("config", settings=types.SimpleNamespace(log_level="INFO", bootstrap_token=None))
    adapter("db", tx=transaction, close_pool=lambda: hit("pool"))
    adapter("migrate", migrate=run, MigrationIntegrityError=RuntimeError)
    adapter("seed", seed_catalog=catalog, bootstrap=identity,
            ensure_principal=identity, seed_demo=identity)
    out, err = Output(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        from ctm import cli

        if not Path(cli.__file__).samefile(src / "ctm" / "cli.py"):
            raise AssertionError("module")
        try:
            result = cli.main(["migrate"])
        except OSError as exc:
            outcome = "original" if exc is original else "substitute"
        else:
            outcome = "ok" if type(result) is int and result == 0 else "wrong-return"
    expected = "" if fault else _VERSION_LINE.replace("@VERSION@", str(version))
    return [history, outcome, len(committed), out.getvalue() == expected, not err.getvalue()]


class CliTransactionOutcomeTests(unittest.TestCase):
    def check_outcome(self, fault, sequence, commits, version=73651):
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
        child = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "outcome"],
            input=json.dumps([fault, version]), capture_output=True,
            text=True, timeout=30, env=env, check=False,
        )
        self.assertEqual(child.returncode, 0, "probe stopped")
        actual = json.loads(child.stdout)
        # Permit one trailing cleanup on transaction errors pending package F.
        if fault not in ("", "output", "pool") and actual[0][-1:] == ["pool"]:
            actual[0].pop()
        expected = [sequence.split(), "original" if fault else "ok", commits, True, True]
        self.assertEqual(actual, expected, "D_CONTRACT")
        self.assertEqual(child.stderr, "", "D_STDERR")

    def test_d_success(self):
        self.check_outcome("", "runner begin first second commit confirmed pool output", 1)

    def test_d_other_version(self):
        self.check_outcome("", "runner begin first second commit confirmed pool output", 1, 83)

    def test_d_runner_failure(self):
        self.check_outcome("runner", "runner", 0)

    def test_d_o26_output_failure(self):
        self.check_outcome("output", "runner begin first second commit confirmed pool output", 1)

    def test_d_o27_begin_failure(self):
        self.check_outcome("begin", "runner begin", 0)

    def test_d_o28_first_failure(self):
        self.check_outcome("first", "runner begin first rollback", 0)

    def test_d_o29_second_failure(self):
        self.check_outcome("second", "runner begin first second rollback", 0)

    def test_d_o34_refusal(self):
        self.check_outcome("refused", "runner begin first second commit abort", 0)

    def test_d_o35_lost_before(self):
        self.check_outcome("lost_before", "runner begin first second commit unknown", 0)

    def test_d_o35_lost_after(self):
        self.check_outcome("lost_after", "runner begin first second commit unknown", 1)

    def test_d_o36_pool_failure(self):
        self.check_outcome("pool", "runner begin first second commit confirmed pool", 1)


# Package E observes only the CLI boundary. No live catalog or credentials.
def _identity_probe(binding, inventory, fresh, count, fault):
    def offline(event, args):
        if event.startswith(("socket.", "subprocess.", "os.system")):
            raise SystemExit("external operation")

    sys.addaudithook(offline)
    src = Path(__file__).resolve().parents[1] / "src"
    sys.path.insert(0, str(src))
    import ctm

    def adapter(name, **members):
        module = types.ModuleType("ctm." + name)
        vars(module).update(members)
        sys.modules[module.__name__] = module
        setattr(ctm, name, module)

    history = []
    violations = []
    identities = dict(inventory)
    ledger = [] if fresh else [17]
    error = RuntimeError("synthetic")

    class Settings:
        log_level = "INFO"

        @property
        def bootstrap_token(self):
            violations.append("read")
            return {"absent": None, "blank": "", "bound": "synthetic"}[binding]

    class Cursor:
        def execute(self, *args, **kwargs):
            violations.append("execute")
            return self

        def fetchone(self):
            violations.append("fetch")
            return None

        def insert(self):
            violations.append("insert")
            identities["new"] = False

        def reactivate(self):
            violations.append("reactivate")
            for key in identities:
                identities[key] = False

    def forbidden(tag):
        def spy(*args, **kwargs):
            violations.append(tag)
        return spy

    cursor = Cursor()

    def migrate():
        history.append("runner")
        if fault == "runner":
            raise error
        if not ledger:
            ledger.append(17)
        return ledger[-1]

    @contextlib.contextmanager
    def transaction(*args, **kwargs):
        history.append("begin")
        yield cursor
        history.append("commit")

    def catalog(cur):
        if cur is not cursor:
            raise AssertionError("cursor")
        history.append("catalog")
        if fault == "catalog":
            raise error

    adapter("config", settings=Settings())
    adapter("db", tx=transaction, close_pool=lambda: history.append("pool"))
    adapter("migrate", migrate=migrate, MigrationIntegrityError=RuntimeError)
    adapter("seed", seed_catalog=catalog, bootstrap=forbidden("bootstrap"),
            ensure_principal=forbidden("principal"), seed_demo=forbidden("demo"))
    rows = []
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        from ctm import cli

        if not Path(cli.__file__).samefile(src / "ctm" / "cli.py"):
            raise AssertionError("module")
        for _ in range(count):
            try:
                result = cli.main(["migrate"])
            except RuntimeError as caught:
                if caught is not error:
                    raise
                result = "original"
            rows.append([history.copy(), violations.copy(), identities == inventory, result])
            history.clear()
            violations.clear()
    return rows


class CliIdentityBoundaryTests(unittest.TestCase):
    def check_boundary(self, binding="bound", inventory=None, fresh=False, count=1, fault=""):
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
        child = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "identity"],
            input=json.dumps([binding, inventory or {}, fresh, count, fault]),
            capture_output=True, text=True, timeout=30, env=env, check=False,
        )
        self.assertEqual(child.returncode, 0)
        rows = json.loads(child.stdout)
        self.assertEqual(len(rows), count)
        observations = []
        for history, violations, unchanged, result in rows:
            if fault:
                self.assertEqual(result, "original")
                expected = ["runner"] if fault == "runner" else ["runner", "begin", "catalog"]
                self.assertIn(history, [expected, expected + ["pool"]])
            else:
                self.assertIs(type(result), int)
                self.assertEqual(result, 0)
                self.assertEqual(history, ["runner", "begin", "catalog", "commit", "pool"])
            observations.append([violations, unchanged])
        if observations != [[[], True]] * count:
            self.fail("E_BOUNDARY " + json.dumps(observations))

    def test_e01_absent(self):
        self.check_boundary("absent")

    def test_e02_blank(self):
        self.check_boundary("blank")

    def test_e03_bound(self):
        self.check_boundary()

    def test_e04_fresh(self):
        self.check_boundary(fresh=True)

    def test_e05_repeat(self):
        self.check_boundary(fresh=True, count=2)

    def test_e06_active(self):
        self.check_boundary(inventory={"live": False})

    def test_e07_disabled(self):
        self.check_boundary(inventory={"fixed": True})

    def test_e08_other_disabled(self):
        self.check_boundary(inventory={"other": True})

    def test_e09_mixed(self):
        self.check_boundary(inventory={"live": False, "old": True})

    def test_e10_repeat_disabled(self):
        self.check_boundary(inventory={"fixed": True}, count=2)

    def test_e11_runner_failure(self):
        self.check_boundary(fault="runner")

    def test_e12_catalog_failure(self):
        self.check_boundary(fault="catalog")


# Package F observes cleanup attempts and exception identity at mocked boundaries.
def _cleanup_probe(faults, detail=False):
    outcome = "none"
    def offline(event, args):
        if event.startswith(("socket.", "subprocess.", "os.system")):
            raise SystemExit("external operation")

    sys.addaudithook(offline)
    src = Path(__file__).resolve().parents[1] / "src"
    sys.path.insert(0, str(src))
    import ctm

    def adapter(name, **members):
        module = types.ModuleType("ctm." + name)
        vars(module).update(members)
        sys.modules[module.__name__] = module
        setattr(ctm, name, module)

    events, raised, writes = [], [], []
    errors = {
        tag: (KeyboardInterrupt if tag.endswith("!") else OSError)("private-" + tag)
        for tag in faults
    }

    def hit(stage):
        events.append(stage)
        for tag, error in errors.items():
            if tag.rstrip("!") == stage:
                raised.append(tag)
                raise error

    def run():
        hit("runner")
        return 17

    cursor = object()

    @contextlib.contextmanager
    def transaction(*args, **kwargs):
        hit("begin")
        try:
            yield cursor
        except BaseException:
            hit("rollback")
            raise
        events.append("commit")
        if "refused" in faults:
            hit("refused")
        if "lost_before" in faults:
            hit("lost_before")
        writes.append(1)
        if "lost_after" in faults:
            hit("lost_after")
        events.append("confirmed")

    def catalog(cur):
        if cur is not cursor:
            raise AssertionError("cursor")
        hit("first")
        hit("second")

    def ignored(*args, **kwargs):
        # Identity calls are assessed separately by package E.
        return None

    adapter("config", settings=types.SimpleNamespace(log_level="INFO", bootstrap_token=None))
    adapter("migrate", migrate=run, MigrationIntegrityError=RuntimeError)
    adapter("db", tx=transaction, close_pool=lambda: hit("pool"))
    adapter("seed", seed_catalog=catalog, bootstrap=ignored,
            ensure_principal=ignored, seed_demo=ignored)
    out, err = io.StringIO(), io.StringIO()
    notes = []
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        from ctm import cli

        if not Path(cli.__file__).samefile(src / "ctm" / "cli.py"):
            raise AssertionError("module")
        try:
            result = cli.main(["migrate"])
        except (OSError, KeyboardInterrupt) as exc:
            visible = next((k for k, v in errors.items() if exc is v), "replacement")
            notes = list(getattr(exc, "__notes__", ()))
            outcome = getattr(exc, "migration_catalog_outcome", "none")
            if outcome not in ("none", "aborted", "confirmed", "unknown"):
                outcome = "invalid"
        else:
            visible = "ok" if type(result) is int and result == 0 else "wrong-return"
    allowed = {"rollback failed", "pool cleanup failed", "operation interrupted during cleanup"}
    safe = all(n in allowed for n in notes) and len(notes) <= 2
    safe = safe and "private-" not in out.getvalue() + err.getvalue()
    if detail:
        expected_output = "" if faults else _VERSION_LINE.replace("@VERSION@", "17")
        safe = safe and out.getvalue() == expected_output and err.getvalue() == ""
    result = [events, raised, visible, len(writes), notes if safe else ["redaction-failed"]]
    return result + [outcome] if detail else result


class CliCleanupTests(unittest.TestCase):
    def check_cleanup(self, faults, sequence, visible, commits=0, notes=()):
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
        child = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "cleanup"],
            input=json.dumps(faults.split()), capture_output=True,
            text=True, timeout=30, env=env, check=False,
        )
        self.assertEqual(child.returncode, 0)
        self.assertEqual(child.stderr, "")
        actual = json.loads(child.stdout)
        expected = [sequence.split(), faults.split(), visible, commits, list(notes)]
        if actual != expected:
            self.fail("F_TRACE " + json.dumps(actual))

    def test_f01_success(self):
        self.check_cleanup(
            '',
            'runner begin first second commit confirmed pool',
            'ok',
            1,
            (),
        )

    def test_f02_runner(self):
        self.check_cleanup(
            'runner',
            'runner',
            'runner',
            0,
            (),
        )

    def test_f03_begin(self):
        self.check_cleanup(
            'begin',
            'runner begin pool',
            'begin',
            0,
            (),
        )

    def test_f04_first(self):
        self.check_cleanup(
            'first',
            'runner begin first rollback pool',
            'first',
            0,
            (),
        )

    def test_f05_second(self):
        self.check_cleanup(
            'second',
            'runner begin first second rollback pool',
            'second',
            0,
            (),
        )

    def test_f06_o37_rollback(self):
        self.check_cleanup(
            'second rollback',
            'runner begin first second rollback pool',
            'second',
            0,
            ('rollback failed',),
        )

    def test_f07_o38_substitute(self):
        self.check_cleanup(
            'first rollback',
            'runner begin first rollback pool',
            'first',
            0,
            ('rollback failed',),
        )

    def test_f08_o39_before(self):
        self.check_cleanup(
            'lost_before pool',
            'runner begin first second commit lost_before pool',
            'lost_before',
            0,
            ('pool cleanup failed',),
        )

    def test_f09_o39_after(self):
        self.check_cleanup(
            'lost_after pool',
            'runner begin first second commit lost_after pool',
            'lost_after',
            1,
            ('pool cleanup failed',),
        )

    def test_f10_o40_refused(self):
        self.check_cleanup(
            'refused pool',
            'runner begin first second commit refused pool',
            'refused',
            0,
            ('pool cleanup failed',),
        )

    def test_f11_o41_first(self):
        self.check_cleanup(
            'first pool',
            'runner begin first rollback pool',
            'first',
            0,
            ('pool cleanup failed',),
        )

    def test_f12_o42_interrupt(self):
        self.check_cleanup(
            'second!',
            'runner begin first second rollback pool',
            'second!',
            0,
            (),
        )

    def test_f13_o43_pool_interrupt(self):
        self.check_cleanup(
            'pool!',
            'runner begin first second commit confirmed pool',
            'pool!',
            1,
            (),
        )

    def test_f14_triple(self):
        self.check_cleanup(
            'second rollback pool',
            'runner begin first second rollback pool',
            'second',
            0,
            ('rollback failed', 'pool cleanup failed'),
        )

    def test_f15_triple_interrupt(self):
        self.check_cleanup(
            'second! rollback pool',
            'runner begin first second rollback pool',
            'second!',
            0,
            ('rollback failed', 'pool cleanup failed'),
        )

    def test_f16_pool_error(self):
        self.check_cleanup(
            'pool',
            'runner begin first second commit confirmed pool',
            'pool',
            1,
            (),
        )

    def test_f17_begin_pool(self):
        self.check_cleanup(
            'begin pool',
            'runner begin pool',
            'begin',
            0,
            ('pool cleanup failed',),
        )

    def test_f18_interrupt_pool(self):
        self.check_cleanup(
            'first pool!',
            'runner begin first rollback pool',
            'pool!',
            0,
            ('operation interrupted during cleanup',),
        )

    def test_f19_refused(self):
        self.check_cleanup(
            'refused',
            'runner begin first second commit refused pool',
            'refused',
            0,
            (),
        )

    def test_f20_lost_after(self):
        self.check_cleanup(
            'lost_after',
            'runner begin first second commit lost_after pool',
            'lost_after',
            1,
            (),
        )


class CliCancellationTests(unittest.TestCase):
    def observe(self, faults, sequence, visible, commits, outcome, notes=()):
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
        child = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "detail"],
            input=json.dumps(faults.split()), capture_output=True,
            text=True, timeout=30, env=env, check=False,
        )
        self.assertEqual(child.returncode, 0)
        self.assertEqual(child.stderr, "")
        actual = json.loads(child.stdout)
        expected = [sequence.split(), faults.split(), visible, commits, list(notes), outcome]
        self.assertEqual(actual, expected, "GHI_CONTRACT")

    def test_g01_rollback_interrupt(self):
        self.observe(
            'first rollback!',
            'runner begin first rollback pool',
            'rollback!',
            0,
            'unknown',
            ('operation interrupted during cleanup',),
        )

    def test_g02_rollback_interrupt(self):
        self.observe(
            'second rollback!',
            'runner begin first second rollback pool',
            'rollback!',
            0,
            'unknown',
            ('operation interrupted during cleanup',),
        )

    def test_g03_triple(self):
        self.observe(
            'second rollback! pool',
            'runner begin first second rollback pool',
            'rollback!',
            0,
            'unknown',
            ('operation interrupted during cleanup', 'pool cleanup failed'),
        )

    def test_g04_body_cancel(self):
        self.observe(
            'first! rollback',
            'runner begin first rollback pool',
            'first!',
            0,
            'unknown',
            ('rollback failed',),
        )

    def test_g05_pool_cancel(self):
        self.observe(
            'first pool!',
            'runner begin first rollback pool',
            'pool!',
            0,
            'unknown',
            ('operation interrupted during cleanup',),
        )

    def test_g06_double_cancel(self):
        self.observe(
            'first! rollback!',
            'runner begin first rollback pool',
            'rollback!',
            0,
            'unknown',
            ('operation interrupted during cleanup',),
        )

    def test_h01_lost_before(self):
        self.observe(
            'lost_before',
            'runner begin first second commit lost_before pool',
            'lost_before',
            0,
            'unknown',
            (),
        )

    def test_h02_lost_before(self):
        self.observe(
            'lost_before pool',
            'runner begin first second commit lost_before pool',
            'lost_before',
            0,
            'unknown',
            ('pool cleanup failed',),
        )

    def test_h03_lost_before(self):
        self.observe(
            'lost_before pool!',
            'runner begin first second commit lost_before pool',
            'pool!',
            0,
            'unknown',
            ('operation interrupted during cleanup',),
        )

    def test_h04_lost_after(self):
        self.observe(
            'lost_after',
            'runner begin first second commit lost_after pool',
            'lost_after',
            1,
            'unknown',
            (),
        )

    def test_h05_lost_after(self):
        self.observe(
            'lost_after pool',
            'runner begin first second commit lost_after pool',
            'lost_after',
            1,
            'unknown',
            ('pool cleanup failed',),
        )

    def test_h06_lost_after(self):
        self.observe(
            'lost_after pool!',
            'runner begin first second commit lost_after pool',
            'pool!',
            1,
            'unknown',
            ('operation interrupted during cleanup',),
        )

    def test_h07_refused(self):
        self.observe(
            'refused',
            'runner begin first second commit refused pool',
            'refused',
            0,
            'unknown',
            (),
        )

    def test_h08_refused(self):
        self.observe(
            'refused pool',
            'runner begin first second commit refused pool',
            'refused',
            0,
            'unknown',
            ('pool cleanup failed',),
        )

    def test_h09_refused(self):
        self.observe(
            'refused pool!',
            'runner begin first second commit refused pool',
            'pool!',
            0,
            'unknown',
            ('operation interrupted during cleanup',),
        )

    def test_i01_early_cancel(self):
        self.observe(
            'runner!',
            'runner',
            'runner!',
            0,
            'none',
            (),
        )

    def test_i02_begin_cancel(self):
        self.observe(
            'begin!',
            'runner begin pool',
            'begin!',
            0,
            'unknown',
            (),
        )

    def test_i03_post_commit(self):
        self.observe(
            'pool!',
            'runner begin first second commit confirmed pool',
            'pool!',
            1,
            'confirmed',
            (),
        )

    def test_i04_pool_failure(self):
        self.observe(
            'pool',
            'runner begin first second commit confirmed pool',
            'pool',
            1,
            'confirmed',
            (),
        )

    def test_i05_clean(self):
        self.observe(
            '',
            'runner begin first second commit confirmed pool',
            'ok',
            1,
            'none',
            (),
        )

    def test_i06_entry_cleanup(self):
        self.observe(
            'begin pool',
            'runner begin pool',
            'begin',
            0,
            'unknown',
            ('pool cleanup failed',),
        )


class CliOtherCommandTests(unittest.TestCase):
    def sites(self, command):
        import ast

        path = Path(__file__).resolve().parents[1] / "src" / "ctm" / "cli.py"
        tree = ast.parse(path.read_bytes())
        main, = [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == "main"]
        if command:
            branch, = [
                n for n in ast.walk(main) if isinstance(n, ast.If)
                and any(isinstance(c, ast.Constant) and c.value == command for c in ast.walk(n.test))
            ]
            body = branch.body
        else:
            body = main.body[-2:]
            self.assertIsInstance(body[-1], ast.Return)
            self.assertEqual(ast.literal_eval(body[-1].value), 0)
        nodes = list(ast.walk(ast.Module(body=body, type_ignores=[])))
        self.assertFalse(any(isinstance(n, ast.Name) and n.id == "_version" for n in nodes))
        tracked = {"migrate", "seed_catalog", "bootstrap", "seed_demo", "close_pool", "ensure_principal"}
        return [
            ast.unparse(n.func).split(".")[-1] for n in sorted(
                (x for x in nodes if isinstance(x, ast.Call)), key=lambda x: (x.lineno, x.col_offset)
            ) if ast.unparse(n.func).split(".")[-1] in tracked
        ]

    def test_j01_seed_boundary(self):
        self.assertEqual(self.sites("seed"), ["seed_catalog", "bootstrap", "seed_demo"])

    def test_j02_shared_return(self):
        self.assertEqual(self.sites(None), ["close_pool"])

    def test_j03_admin_boundary(self):
        self.assertEqual(self.sites("create-principal"), ["ensure_principal"])

    def test_j04_service_boundaries(self):
        for command in ("api", "worker", "collector", "simulator", "allocate", "import-workbook"):
            self.assertEqual(self.sites(command), [], command)


def _boundary_probe(mode):
    def offline(event, args):
        if event.startswith(("socket.", "subprocess.", "os.system")):
            raise SystemExit(19)

    sys.addaudithook(offline)
    src = Path(__file__).resolve().parents[1] / "src"
    sys.path.insert(0, str(src))
    import ctm

    def bind(name, **values):
        adapter = types.ModuleType("ctm." + name)
        vars(adapter).update(values)
        setattr(ctm, name, adapter)
        sys.modules[adapter.__name__] = adapter

    steps = []
    cursor = object()
    token = object()
    marker = "PRIVATE_BOUNDARY_17"
    failure = RuntimeError(marker)
    interrupted = KeyboardInterrupt(marker)
    output_error = {"pipe": BrokenPipeError, "cancel": KeyboardInterrupt}.get(mode, OSError)(marker)

    class Transaction:
        def __enter__(self):
            steps.append("begin")
            return cursor

        def __exit__(self, kind, value, tb):
            if kind is None:
                steps.append("commit")
                if mode == "public_lost":
                    raise failure
            else:
                steps.append("rollback")
                if mode == "public_dual":
                    raise OSError(marker)
                if mode == "ack":
                    self.rollback_for = value
                if mode == "stale":
                    self.rollback_for = RuntimeError(marker)
            return False

    def catalog(cur):
        steps.append("catalog" if cur is cursor else "wrong")
        if mode in ("ack", "noack", "stale", "seed_stop", "public_dual"):
            raise failure
        if mode == "public_cancel":
            raise interrupted

    def bootstrap(cur, supplied):
        steps.append("bootstrap" if cur is cursor and supplied is token else "wrong")
        raise failure

    def migrate():
        steps.append("run")
        return 17

    def emit(*args, **kwargs):
        steps.append("output")
        raise output_error

    bind("config", settings=types.SimpleNamespace(log_level="INFO", bootstrap_token=token))
    bind("db", tx=lambda *a, **k: Transaction(), close_pool=lambda: steps.append("pool"))
    bind("seed", seed_catalog=catalog, bootstrap=bootstrap, seed_demo=lambda *a: steps.append("demo"),
         ensure_principal=lambda *a: steps.append("principal"))
    bind("migrate", migrate=migrate, MigrationIntegrityError=RuntimeError)
    from ctm import cli

    if not Path(cli.__file__).samefile(src / "ctm" / "cli.py"):
        raise RuntimeError("wrong module")
    if mode in ("pipe", "cancel", "io", "public_output"):
        cli.print = emit
    out, err = io.StringIO(), io.StringIO()
    visible, outcome = "returned", "none"
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            if mode.startswith("public_"):
                boundary = getattr(cli, "_migration_boundary", None)
                if boundary is None:
                    visible = "absent"
                else:
                    visible, outcome = boundary()
            else:
                cli.main(["seed" if mode.startswith("seed") else "migrate"])
        except (RuntimeError, OSError, KeyboardInterrupt) as exc:
            visible = "body" if exc is failure else "output" if exc is output_error else "other"
            outcome = getattr(exc, "migration_catalog_outcome", "none")
    approved = {"", "migration failed\n", "migration interrupted\n"}
    diagnostic = err.getvalue() if err.getvalue() in approved else "unexpected"
    return [steps, visible, outcome, out.getvalue() == "", diagnostic]


class CliBoundaryTests(unittest.TestCase):
    def verify(self, mode, trace, visible, status, diagnostic=""):
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
        child = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "boundary", mode],
            capture_output=True, text=True, timeout=30, env=env, check=False,
        )
        self.assertEqual(child.returncode, 0)
        self.assertEqual(child.stderr, "")
        self.assertEqual(json.loads(child.stdout), [trace.split(), visible, status, True, diagnostic], "BOUNDARY")

    def test_k01_seed(self):
        self.verify("seed", "begin catalog bootstrap rollback", "body", "none")

    def test_k02_seed_stop(self):
        self.verify("seed_stop", "begin catalog rollback", "body", "none")

    def test_k03_unconfirmed(self):
        self.verify("noack", "run begin catalog rollback pool", "body", "unknown")

    def test_k04_confirmed(self):
        self.verify("ack", "run begin catalog rollback pool", "body", "aborted")

    def test_k05_stale(self):
        self.verify("stale", "run begin catalog rollback pool", "body", "unknown")

    def test_k06_pipe(self):
        self.verify("pipe", "run begin catalog commit pool output", "output", "confirmed")

    def test_k07_io(self):
        self.verify("io", "run begin catalog commit pool output", "output", "confirmed")

    def test_k08_cancel(self):
        self.verify("cancel", "run begin catalog commit pool output", "output", "confirmed")

    def test_k09_dual(self):
        self.verify("public_dual", "run begin catalog rollback pool", 1, "unknown", "migration failed\n")

    def test_k10_interrupt(self):
        self.verify("public_cancel", "run begin catalog rollback pool", 130, "unknown", "migration interrupted\n")

    def test_k11_uncertain(self):
        self.verify("public_lost", "run begin catalog commit pool", 1, "unknown", "migration failed\n")

    def test_k12_post(self):
        self.verify("public_output", "run begin catalog commit pool output", 1, "confirmed", "migration failed\n")


def _stage_one(mode):
    def offline(event, args):
        if event.startswith(("socket.", "subprocess.", "os.system")):
            raise SystemExit(90)

    sys.addaudithook(offline)
    src = Path(__file__).resolve().parents[1] / "src"
    sys.path.insert(0, str(src))
    import ctm

    def bind(name, **kwargs):
        module = types.ModuleType("ctm." + name)
        vars(module).update(kwargs)
        setattr(ctm, name, module)
        sys.modules[module.__name__] = module

    log = []
    secret = "PRIVATE_18A"
    error = RuntimeError(secret)
    token = object()
    cursor = object()

    class Tx:
        def __enter__(self):
            log.append("begin")
            return cursor

        def __exit__(self, kind, value, tb):
            if kind:
                log.append("rollback")
                return mode in ("suppressed", "suppressed_cancel", "bootstrap_suppressed")
            log.append("commit")
            if mode == "lost":
                raise error
            return False

    def run():
        log.append("runner")
        if mode in ("foreign", "diagnostic", "console"):
            error.migration_catalog_outcome = "confirmed"
            raise error
        return 17

    def catalog(cur):
        log.append("catalog" if cur is cursor else "bad")
        if mode == "suppressed":
            raise error
        if mode == "suppressed_cancel":
            raise KeyboardInterrupt(secret)

    def bootstrap(cur, supplied):
        log.append("bootstrap" if cur is cursor and supplied is token else "bad")
        if mode == "bootstrap_suppressed":
            raise error

    def close():
        log.append("pool")
        if mode in ("lost", "post_pool"):
            raise OSError(secret)

    def emit(*args, **kwargs):
        log.append("print")
        if mode == "pipe":
            raise BrokenPipeError(secret)
        if mode == "cancel":
            raise KeyboardInterrupt(secret)

    class Diagnostic(io.StringIO):
        def write(self, text):
            if mode == "diagnostic":
                log.append("diagnostic")
                raise OSError(secret)
            return super().write(text)

    bind("config", settings=types.SimpleNamespace(log_level="INFO", bootstrap_token=token))
    bind("db", tx=lambda *a, **k: Tx(), close_pool=close)
    bind("seed", seed_catalog=catalog, bootstrap=bootstrap)
    bind("migrate", migrate=run, MigrationIntegrityError=RuntimeError)
    from ctm import cli

    if not Path(cli.__file__).samefile(src / "ctm" / "cli.py"):
        raise RuntimeError("wrong CLI module")
    cli.print = emit
    out, err = io.StringIO(), Diagnostic()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            if mode in ("console", "console_ok"):
                sys.argv = ["ctm", "migrate"]
                rc, outcome = cli.main(), "exit"
            elif hasattr(cli, "_migration_boundary"):
                rc, outcome = cli._migration_boundary()
            else:
                rc, outcome = cli.main(["migrate"]), "absent"
        except (RuntimeError, OSError, KeyboardInterrupt):
            rc, outcome = "escaped", "unknown"
    allowed = {"": "silent", "migration failed\n": "failure", "migration interrupted\n": "cancel"}
    return [log, rc, outcome, allowed.get(err.getvalue(), "unexpected"), out.getvalue() == ""]


class CliStageOneTests(unittest.TestCase):
    def contract(self, mode, trace, code, status, diagnostic):
        env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR", "TEMP", "TMP") if k in os.environ}
        child = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "stage_one", mode],
            capture_output=True, text=True, timeout=30, env=env, check=False,
        )
        self.assertEqual(child.returncode, 0)
        self.assertEqual(child.stderr, "")
        actual = json.loads(child.stdout)
        self.assertEqual(actual, [trace.split(), code, status, diagnostic, True], "STAGE_ONE")

    def test_l01_foreign(self):
        self.contract(
            'foreign',
            'runner',
            1,
            'unknown',
            'failure',
        )

    def test_l02_diagnostic(self):
        self.contract(
            'diagnostic',
            'runner diagnostic',
            1,
            'unknown',
            'silent',
        )

    def test_l03_suppressed(self):
        self.contract(
            'suppressed',
            'runner begin catalog rollback pool',
            1,
            'unknown',
            'failure',
        )

    def test_l04_suppressed_cancel(self):
        self.contract(
            'suppressed_cancel',
            'runner begin catalog rollback pool',
            130,
            'unknown',
            'cancel',
        )

    def test_l05_bootstrap_suppressed(self):
        self.contract(
            'bootstrap_suppressed',
            'runner begin catalog commit pool print',  # never reaches the failing bootstrap
            0,
            'confirmed',
            'silent',
        )

    def test_l06_lost(self):
        self.contract(
            'lost',
            'runner begin catalog commit pool',
            1,
            'unknown',
            'failure',
        )

    def test_l07_post_pool(self):
        self.contract(
            'post_pool',
            'runner begin catalog commit pool',
            1,
            'confirmed',
            'failure',
        )

    def test_l08_pipe(self):
        self.contract(
            'pipe',
            'runner begin catalog commit pool print',
            1,
            'confirmed',
            'failure',
        )

    def test_l09_cancel(self):
        self.contract(
            'cancel',
            'runner begin catalog commit pool print',
            130,
            'confirmed',
            'cancel',
        )

    def test_l10_clean(self):
        self.contract(
            'clean',
            'runner begin catalog commit pool print',
            0,
            'confirmed',
            'silent',
        )

    def test_l11_console(self):
        self.contract(
            'console',
            'runner',
            1,
            'exit',
            'failure',
        )

    def test_l12_console_ok(self):
        self.contract(
            'console_ok',
            'runner begin catalog commit pool print',
            0,
            'exit',
            'silent',
        )


if __name__ == "__main__":
    if sys.argv[1:2] == ["stage_one"]:
        print(json.dumps(_stage_one(sys.argv[2])))
    elif sys.argv[1:2] == ["boundary"]:
        print(json.dumps(_boundary_probe(sys.argv[2])))
    elif sys.argv[1:] == ["detail"]:
        print(json.dumps(_cleanup_probe(json.loads(sys.stdin.read()), detail=True)))
    elif sys.argv[1:] == ["cleanup"]:
        print(json.dumps(_cleanup_probe(json.loads(sys.stdin.read()))))
    elif sys.argv[1:] == ["identity"]:
        print(json.dumps(_identity_probe(*json.loads(sys.stdin.read()))))
    elif sys.argv[1:] == ["outcome"]:
        print(json.dumps(_outcome_probe(*json.loads(sys.stdin.read()))))
    else:
        print(json.dumps(_probe(*json.loads(sys.stdin.read()))))
