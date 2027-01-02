"""Forward-only SQL migrations with an advisory lock.

Run as a Kubernetes Job (Helm pre-upgrade hook) or `ctm migrate`. Several
runners may start at once: the advisory lock lets exactly one of them work.
Rule for zero-downtime updates: a migration must be backward compatible with
the previous release (expand), and removals happen one release later (contract).
"""
from __future__ import annotations

import hashlib
import logging
import pathlib
import re
from contextlib import contextmanager

from . import accounts
from .db import connect_raw

log = logging.getLogger("ctm.migrate")
MIGRATION_LOCK = 7_310_001


def migrations_dir() -> pathlib.Path:
    here = pathlib.Path(__file__).resolve()
    for cand in (here.parent / "migrations", here.parents[2] / "db" / "migrations", pathlib.Path("/app/db/migrations")):
        if cand.is_dir():
            return cand
    raise FileNotFoundError("migrations directory not found")


def available() -> list[tuple[int, str, pathlib.Path]]:
    out = []
    for p in sorted(migrations_dir().glob("*.sql")):
        m = re.match(r"(\d+)_(.+)\.sql$", p.name)
        if m:
            out.append((int(m.group(1)), m.group(2), p))
    return sorted(out)


def current_version(conn) -> int:
    row = conn.execute("SELECT to_regclass('schema_migrations') AS t").fetchone()
    if row["t"] is None:
        return 0
    row = conn.execute("SELECT coalesce(max(version), 0) AS v FROM schema_migrations").fetchone()
    return int(row["v"])


class MigrationIntegrityError(RuntimeError):
    """The local inventory conflicts with itself or a recorded checksum."""


def _migration_plan(done):
    """Validate all recognized files before applying the first pending payload."""
    seen = set()
    pending = []
    for version, name, path in available():
        if version in seen:
            raise MigrationIntegrityError(
                f"Migration integrity: duplicate file version {version}"
            )
        seen.add(version)
        sql = path.read_text(encoding="utf-8")
        checksum = hashlib.sha256(sql.encode()).hexdigest()
        if version in done:
            if done[version] != checksum:
                raise MigrationIntegrityError(
                    f"Migration integrity: checksum mismatch at version {version}"
                )
            continue
        pending.append((version, name, path, sql, checksum))
    if set(done) - seen:
        raise MigrationIntegrityError("Migration integrity: missing applied version")
    return tuple(pending)


@contextmanager
def _migration_connection():
    """Keep the original failure across ordinary connection cleanup errors."""
    raw = connect_raw(autocommit=True)
    primary = None
    try:
        with raw as conn:
            try:
                yield conn
            except BaseException as error:
                primary = error
                raise
    except BaseException as failure:
        # A failed context commit or interrupted rollback can skip close.
        preserve = primary is not None and isinstance(failure, Exception)
        visible = primary if preserve else failure
        if preserve and failure is not primary:
            visible.add_note("Migration connection cleanup also failed")
        try:
            if not getattr(raw, "closed", True):
                raw.close()
        except Exception:
            visible.add_note("Migration fallback close also failed")
        if not preserve or failure is primary:
            raise
    # Outside the handler to avoid creating a cycle in the exception chain.
    if primary is not None:
        raise primary


def migrate() -> int:
    with _migration_connection() as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (MIGRATION_LOCK,))
        primary_error = None
        try:
            conn.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
                                version int PRIMARY KEY, name text NOT NULL, checksum text NOT NULL,
                                applied_at timestamptz NOT NULL DEFAULT now())""")
            done = {r["version"]: r["checksum"] for r in conn.execute("SELECT version, checksum FROM schema_migrations")}
            for version, name, path, sql, checksum in _migration_plan(done):
                log.info("applying migration %s", path.name)
                with conn.transaction():
                    conn.execute("SELECT set_config('ctm.role','system',true), set_config('ctm.actor','migration',true)")
                    conn.execute(sql)
                    conn.execute("INSERT INTO schema_migrations (version, name, checksum) VALUES (%s,%s,%s)",
                                 (version, name, checksum))
            accounts.apply(conn)
            return current_version(conn)
        except BaseException as error:
            primary_error = error
            raise
        finally:
            try:
                released = conn.execute("SELECT pg_advisory_unlock(%s)", (MIGRATION_LOCK,)).fetchone()
                if (
                    not isinstance(released, dict)
                    or len(released) != 1
                    or released.get("pg_advisory_unlock") is not True
                ):
                    raise RuntimeError("Migration lock release not confirmed")
            except Exception:
                if primary_error is None:
                    raise
                primary_error.add_note("Migration lock release also failed")
