"""Offline regression tests for migration planning. No SQL driver calls."""

import hashlib
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import ctm.migrate as runner

RIGHTS = patch.object(runner.accounts, "apply")  # needs a database, see test_service_accounts.py


def setUpModule():
    RIGHTS.start()


def tearDownModule():
    RIGHTS.stop()


def checksum(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class RecordingConnection:
    """Track attempted payloads independently of committed ledger rows."""

    def __init__(self):
        self.rows = []
        self.payloads = []
        self.inserts = []
        self.begins = 0
        self.locked = False
        self.active = False
        self.on_first = None

    @contextmanager
    def connect(self, *, autocommit):
        if not autocommit:
            raise AssertionError("Expected autocommit around the explicit transaction")
        yield self

    @contextmanager
    def transaction(self):
        if self.active or not self.locked:
            raise AssertionError("Expected one transaction under lock")
        self.begins += 1
        self.active = True
        before = self.rows.copy()
        try:
            yield
        except BaseException:
            self.rows = before
            raise
        finally:
            self.active = False

    def fetchone(self):
        return {"pg_advisory_unlock": True}

    def execute(self, statement, params=None):
        text = " ".join(statement.lower().split())
        if "pg_advisory_lock(" in text:
            self.locked = True
        elif "pg_advisory_unlock(" in text:
            self.locked = False
            return self
        elif text.startswith("create table"):
            return None
        elif text.startswith("select") and "checksum" in text:
            return [dict(version=v, name=n, checksum=h) for v, n, h in self.rows]
        elif statement.startswith("fixture-"):
            if not self.active:
                raise AssertionError("Payload outside transaction")
            self.payloads.append(statement)
            if len(self.payloads) == 1 and self.on_first:
                self.on_first()
        elif text.startswith("insert into") and "checksum" in text:
            if not self.active:
                raise AssertionError("Ledger insert outside transaction")
            self.inserts.append(tuple(params))
            if any(row[0] == params[0] for row in self.rows):
                raise RuntimeError("Simulated duplicate on insert")
            self.rows.append(tuple(params))
        elif not (self.active and text.startswith("select")):
            raise AssertionError("Unexpected statement in migration runner")
        return None


class MigrationIntegrityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.conn = RecordingConnection()
        self.files = {}
        for version in (1, 2):
            self.add_file(version)
        for name, value in (
            ("migrations_dir", lambda: self.root),
            ("connect_raw", self.conn.connect),
            ("current_version", lambda c: max((x[0] for x in c.rows), default=0)),
        ):
            mock = patch.object(runner, name, value)
            mock.start()
            self.addCleanup(mock.stop)

    def add_file(self, version):
        path = self.root / f"{version:04d}_step_{version}.sql"
        path.write_text(f"fixture-{version}\r\n", encoding="utf-8", newline="")
        self.files[version] = path

    def ledger(self, *versions):
        self.conn.rows = [
            (v, f"step_{v}", checksum(f"fixture-{v}\n")) for v in versions
        ]

    def change(self, version):
        self.files[version].write_text("fixture-drift", encoding="utf-8")

    def valid(self, expected, *versions):
        prior = self.conn.rows.copy()
        index = len(self.conn.payloads)
        start = len(self.conn.inserts)
        before = self.conn.begins
        self.assertEqual(runner.migrate(), expected)
        self.assertEqual(self.conn.begins - before, len(versions))
        self.assertEqual(self.conn.payloads[index:], [f"fixture-{v}\n" for v in versions])
        expected_rows = [(v, f"step_{v}", checksum(f"fixture-{v}\n")) for v in versions]
        self.assertEqual(self.conn.inserts[start:], expected_rows)
        self.assertEqual(self.conn.rows, prior + expected_rows)
        self.assertFalse(self.conn.locked)

    def reject(self, reason):
        before = self.conn.rows.copy()
        with self.assertRaisesRegex(RuntimeError, "^Migration integrity: " + reason):
            runner.migrate()
        self.assertEqual(self.conn.begins, 0)
        self.assertEqual(self.conn.payloads, [])
        self.assertEqual(self.conn.inserts, [])
        self.assertEqual(self.conn.rows, before)
        self.assertFalse(self.conn.locked)

    def test_m02_fresh(self):
        self.valid(2, 1, 2)

    def test_m03_matching(self):
        self.ledger(1, 2)
        self.valid(2)

    def test_m04_pending(self):
        self.ledger(1)
        self.valid(2, 2)

    def test_m05_changed_only(self):
        self.files[2].unlink()
        self.ledger(1)
        self.change(1)
        self.reject("checksum mismatch")

    def test_m06_changed_before_pending(self):
        self.ledger(1)
        self.change(1)
        self.reject("checksum mismatch")

    def test_m07_changed_after_gap(self):
        self.ledger(2)
        self.change(2)
        self.reject("checksum mismatch")

    def test_m08_two_mismatches(self):
        self.ledger(1, 2)
        self.change(1)
        self.change(2)
        self.reject("checksum mismatch")

    def test_m12_duplicate_version(self):
        self.files[2].rename(self.root / "0001_other.sql")
        self.reject("duplicate file version")

    def test_m18_append(self):
        self.ledger(1, 2)
        self.add_file(3)
        self.valid(3, 3)

    def test_m39_fresh_then_repeated(self):
        self.valid(2, 1, 2)
        self.valid(2)

    def test_m40_repeat_mismatch(self):
        self.ledger(1)
        self.change(1)
        for attempt in range(2):
            with self.subTest(attempt=attempt):
                self.reject("checksum mismatch")

    def test_frozen_pending_content(self):
        self.conn.on_first = lambda: self.change(2)
        self.valid(2, 1, 2)
        self.assertEqual(self.files[2].read_text(encoding="utf-8"), "fixture-drift")

    def reject_missing(self):
        before = self.conn.rows.copy()
        with self.assertRaisesRegex(runner.MigrationIntegrityError, "missing applied version"):
            runner.migrate()
        self.assertEqual(self.conn.begins, 0)
        self.assertEqual(self.conn.payloads, [])
        self.assertEqual(self.conn.inserts, [])
        self.assertEqual(self.conn.rows, before)
        self.assertFalse(self.conn.locked)

    def test_m09_removed(self):
        self.ledger(1, 2)
        self.files[2].unlink()
        self.reject_missing()

    def test_m10_newer(self):
        self.ledger(1, 2, 3)
        self.reject_missing()

    def test_g01_removed_before_pending(self):
        self.ledger(1, 2)
        self.files[2].unlink()
        self.add_file(3)
        self.reject_missing()

    def test_g02_newer_with_pending(self):
        self.ledger(1, 3)
        self.reject_missing()

    def test_g03_empty_with_history(self):
        self.ledger(1)
        for path in self.files.values():
            path.unlink()
        self.reject_missing()

    def test_g13_unpadded(self):
        self.files[1].unlink()
        self.add_file(10)
        for v in (2, 10):
            self.files[v].rename(self.root / f"{v}_step_{v}.sql")
        self.valid(10, 2, 10)
        self.valid(10)

    def test_g14_padded(self):
        self.files[1].unlink()
        self.add_file(10)
        self.valid(10, 2, 10)

    def test_g15_padding_alias(self):
        (self.root / "00001_alias.sql").write_text("fixture-1", encoding="utf-8")
        self.reject("duplicate file version")

    def test_g08_sparse_inventory(self):
        self.files[2].unlink()
        self.add_file(3)
        self.valid(3, 1, 3)


class UnlockTests(unittest.TestCase):
    def setUp(self):
        self.conn = RecordingConnection()
        self.result = {"pg_advisory_unlock": True}
        self.unlocks = 0
        self.fetches = 0
        self.closed = 0
        self.fault = None
        self.primary = RuntimeError("primary")
        self.secondary = RuntimeError("secondary-sentinel")
        self.cleanup_fault = None
        self.original = self.conn.execute
        self.transaction = self.conn.transaction
        self.conn.execute = self.execute
        self.conn.transaction = self.tx
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        root = Path(self.folder.name)
        (root / "0001_step.sql").write_text("fixture-1", encoding="utf-8")
        for key, value in (
            ("migrations_dir", lambda: root),
            ("connect_raw", self.connect),
            ("current_version", lambda c: 1),
        ):
            mock = patch.object(runner, key, value)
            mock.start()
            self.addCleanup(mock.stop)

    @contextmanager
    def connect(self, *, autocommit):
        try:
            with self.conn.connect(autocommit=autocommit) as conn:
                yield conn
        finally:
            self.closed += 1

    @contextmanager
    def tx(self):
        with self.transaction():
            yield
            if self.fault == "commit":
                raise self.primary
        if self.fault == "lost":
            raise self.primary

    def execute(self, statement, params=None):
        text = statement.lower().strip()
        if "pg_advisory_unlock(" in text:
            self.unlocks += 1
            if self.cleanup_fault == "execute":
                raise self.secondary
            self.original(statement, params)
            return self
        if (
            (self.fault == "lock" and "pg_advisory_lock(" in text)
            or (self.fault == "payload" and text.startswith("fixture-"))
            or (self.fault == "insert" and text.startswith("insert into"))
        ):
            raise self.primary
        return self.original(statement, params)

    def fetchone(self):
        self.fetches += 1
        if self.cleanup_fault == "fetch":
            raise self.secondary
        return self.result

    def capture(self):
        try:
            runner.migrate()
        except Exception as error:
            return error
        return None

    def check_cleanup(self, fetches=1):
        self.assertEqual((self.unlocks, self.fetches, self.closed), (1, fetches, 1))

    def invalid(self, row):
        self.result = row
        error = self.capture()
        self.assertIsInstance(error, RuntimeError)
        self.assertEqual(str(error), "Migration lock release not confirmed")
        self.check_cleanup()
        self.assertEqual((self.conn.begins, len(self.conn.rows)), (1, 1))

    def dual(self, fault, cleanup="execute"):
        self.fault = fault
        self.cleanup_fault = cleanup
        if cleanup == "negative":
            self.result = {"pg_advisory_unlock": False}
        error = self.capture()
        self.assertIs(error, self.primary)
        self.assertEqual(
            getattr(error, "__notes__", []), ["Migration lock release also failed"]
        )
        self.assertIsNone(error.__context__)
        self.check_cleanup(int(cleanup != "execute"))
        self.assertEqual(self.conn.begins, 1)
        self.assertEqual(len(self.conn.rows), int(fault == "lost"))

    def test_true(self):
        self.assertEqual(runner.migrate(), 1)
        self.check_cleanup()

    def test_false(self):
        self.invalid({"pg_advisory_unlock": False})

    def test_empty(self):
        self.invalid(None)

    def test_null(self):
        self.invalid({"pg_advisory_unlock": None})

    def test_integer(self):
        self.invalid({"pg_advisory_unlock": 1})

    def test_wrong_key(self):
        self.invalid({"wrong": True})

    def test_extra_field(self):
        self.invalid({"pg_advisory_unlock": True, "extra": True})

    def test_tuple(self):
        self.invalid((True,))

    def test_execute_error(self):
        self.cleanup_fault = "execute"
        self.assertIs(self.capture(), self.secondary)
        self.check_cleanup(0)

    def test_fetch_error(self):
        self.cleanup_fault = "fetch"
        self.assertIs(self.capture(), self.secondary)
        self.check_cleanup()

    def test_lock_failure(self):
        self.fault = "lock"
        self.assertIs(self.capture(), self.primary)
        self.assertEqual((self.unlocks, self.fetches, self.closed), (0, 0, 1))

    def test_payload_alone(self):
        self.fault = "payload"
        error = self.capture()
        self.assertIs(error, self.primary)
        self.assertFalse(getattr(error, "__notes__", []))
        self.check_cleanup()

    def test_payload_unlock(self):
        self.dual("payload")

    def test_insert_unlock(self):
        self.dual("insert")

    def test_payload_negative(self):
        self.dual("payload", "negative")

    def test_insert_fetch(self):
        self.dual("insert", "fetch")

    def test_commit_refused(self):
        self.dual("commit")

    def test_ack_lost(self):
        self.dual("lost")

    def test_integrity_unlock(self):
        self.conn.rows = [(1, "step", "mismatch")]
        self.cleanup_fault = "execute"
        error = self.capture()
        self.assertIsInstance(error, runner.MigrationIntegrityError)
        self.assertEqual(error.__notes__, ["Migration lock release also failed"])
        self.assertEqual(self.conn.begins, 0)
        self.check_cleanup(0)


class LifecycleTests(unittest.TestCase):
    def exercise(self, fault=None, cleanup=None, close=None, exit_error=None,
                 still_open=False, primary=None, fallback=None):
        case = UnlockTests("test_true")
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.fault = fault
        if primary is not None:
            case.primary = primary
        case.primary.add_note("prior")
        if cleanup is not None:
            case.cleanup_fault = "execute"
            case.secondary = cleanup
        self.primary = case.primary
        self.closes = 0
        self.opens = 0
        owner = self

        class Resource:
            closed = False

            def __enter__(self):
                return case.conn

            def __exit__(self, kind, value, tb):
                if exit_error is not None:
                    raise exit_error
                self.close()

            def close(self):
                owner.closes += 1
                self.closed = not still_open
                if owner.closes == 1 and close is not None:
                    raise close
                if fallback is not None:
                    raise fallback

        def connect(*, autocommit):
            self.assertIs(autocommit, True)
            self.opens += 1
            return Resource()

        with patch.object(runner, "connect_raw", connect):
            try:
                runner.migrate()
            except BaseException as error:
                self.visible = error
            else:
                self.visible = None
        self.assertEqual((self.opens, case.conn.begins, case.unlocks), (1, 1, 1))
        self.assertEqual(len(case.conn.rows), int(fault in (None, "lost")))
        self.assertEqual(self.primary.__notes__[0], "prior")

    def check_primary(self, *notes):
        self.assertIs(self.visible, self.primary)
        self.assertEqual(self.primary.__notes__, ["prior", *notes])
        self.assertIsNone(self.primary.__context__)

    def test_clean(self):
        self.exercise()
        self.assertIsNone(self.visible)
        self.assertEqual(self.closes, 1)

    def test_close_only(self):
        error = RuntimeError("close")
        self.exercise(close=error)
        self.assertIs(self.visible, error)
        self.assertEqual(self.closes, 1)

    def test_payload_close(self):
        self.exercise("payload", close=RuntimeError("private"))
        self.check_primary("Migration connection cleanup also failed")
        self.assertEqual(self.closes, 1)

    def test_triple(self):
        self.exercise("insert", RuntimeError("unlock"), RuntimeError("close"))
        self.check_primary("Migration lock release also failed",
                           "Migration connection cleanup also failed")

    def test_lost_close(self):
        self.exercise("lost", close=RuntimeError("close"))
        self.check_primary("Migration connection cleanup also failed")

    def test_interrupt_primary(self):
        self.exercise("payload", close=RuntimeError(), primary=KeyboardInterrupt())
        self.check_primary("Migration connection cleanup also failed")

    def test_exit_primary(self):
        self.exercise("payload", close=RuntimeError(), primary=SystemExit(3))
        self.check_primary("Migration connection cleanup also failed")

    def test_unlock_interrupt(self):
        stop = KeyboardInterrupt()
        self.exercise("payload", cleanup=stop)
        self.assertIs(self.visible, stop)
        self.assertIs(stop.__context__, self.primary)

    def test_close_exit(self):
        stop = SystemExit(4)
        self.exercise("payload", close=stop)
        self.assertIs(self.visible, stop)
        self.assertIs(stop.__context__, self.primary)

    def test_context_commit(self):
        error = RuntimeError("commit")
        self.exercise(exit_error=error)
        self.assertIs(self.visible, error)
        self.assertEqual(self.closes, 1)

    def test_context_commit_close(self):
        error = RuntimeError("commit")
        self.exercise(exit_error=error, close=RuntimeError("private"))
        self.assertIs(self.visible, error)
        self.assertEqual(self.closes, 1)
        self.assertEqual(error.__notes__, ["Migration fallback close also failed"])

    def test_rollback_interrupt(self):
        stop = KeyboardInterrupt()
        self.exercise("payload", exit_error=stop)
        self.assertIs(self.visible, stop)
        self.assertIs(stop.__context__, self.primary)
        self.assertEqual(self.closes, 1)

    def test_bounded_close(self):
        self.exercise("lost", close=RuntimeError(), still_open=True, fallback=RuntimeError())
        self.assertEqual(self.closes, 2)
        self.check_primary("Migration connection cleanup also failed",
                           "Migration fallback close also failed")
