"""Database access: connection pool and tenant-scoped transactions.

Every transaction sets three session variables with SET LOCAL semantics:
ctm.role, ctm.tenant_id and ctm.actor. Row-level security policies and the
audit trigger read them (see db/migrations/0002_application.sql). It also limits
how long a statement waits for a lock (CTM_LOCK_TIMEOUT_S, see engine/locks.py).
"""
from __future__ import annotations

import contextlib
import threading
from typing import Iterator

import psycopg
from psycopg.pq import TransactionStatus
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import settings

_pool: ConnectionPool | None = None
_lock = threading.Lock()


def pool() -> ConnectionPool:
    global _pool
    with _lock:
        if _pool is None:
            _pool = ConnectionPool(settings.database_url, min_size=settings.pool_min,
                                   max_size=settings.pool_max, kwargs={"row_factory": dict_row,
                                           **({"prepare_threshold": None} if settings.disable_prepare else {})},
                                   open=True)
        return _pool


def close_pool() -> None:
    global _pool
    with _lock:
        if _pool is not None:
            _pool.close()
            _pool = None


class tx(contextlib.AbstractContextManager):
    """A transaction with the tenant context set. Commits on success.

    rollback_for is the exception of the block for which the server confirmed the
    rollback. It stays None if the outcome is not known, for example after a lost
    connection: psycopg only logs a rollback that fails.
    """

    def __init__(self, role: str = "system", tenant_id: str | None = None, actor: str = "system"):
        self.rollback_for: BaseException | None = None
        self._context = self._run(role, tenant_id, actor)

    def __enter__(self) -> psycopg.Cursor:
        return self._context.__enter__()

    def __exit__(self, *exc) -> bool | None:
        return self._context.__exit__(*exc)

    @contextlib.contextmanager
    def _run(self, role, tenant_id, actor) -> Iterator[psycopg.Cursor]:
        with pool().connection() as conn:
            failure = None
            try:
                with conn.transaction():
                    with conn.cursor() as cur:
                        cur.execute("SELECT set_config('ctm.role', %s, true), set_config('ctm.tenant_id', %s, true),"
                                    " set_config('ctm.actor', %s, true), set_config('lock_timeout', %s, true)",
                                    (role, tenant_id or "", actor, f"{int(settings.lock_timeout_s * 1000)}ms"))
                        try:
                            yield cur
                        except BaseException as e:
                            failure = e
                            raise
            except BaseException as e:
                if e is failure and conn.info.transaction_status == TransactionStatus.IDLE:
                    self.rollback_for = e
                raise


def connect_raw(autocommit: bool = True) -> psycopg.Connection:
    """A dedicated connection outside the pool (advisory-lock leases, migrations)."""
    return psycopg.connect(settings.database_url, autocommit=autocommit, row_factory=dict_row)
