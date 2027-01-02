"""Test setup. Integration tests need a PostgreSQL 15+ database and a NON-superuser role:

    export CTM_TEST_DATABASE_URL=postgresql://ctm:ctm@localhost:5432/ctm

They run in a fresh schema (search_path), which is dropped afterwards.
"""
import os
import uuid

import pytest

TEST_URL = os.getenv("CTM_TEST_DATABASE_URL")
SCHEMA = f"ctm_test_{uuid.uuid4().hex[:8]}"
if TEST_URL:
    sep = "&" if "?" in TEST_URL else "?"
    os.environ["CTM_DATABASE_URL"] = f"{TEST_URL}{sep}options=-csearch_path%3D{SCHEMA}"
    os.environ["CTM_LEASE_NAMESPACE"] = SCHEMA
SERVICES = ("api", "worker", "collector")


def _service_accounts():
    """F-10: API, worker and collector use their own database account in all tests, like in production.

    The accounts ctm_api, ctm_worker and ctm_collector must exist, with their name as password. CI sets
    CTM_TEST_ACCOUNTS=required. Without the accounts everything runs as the owner. The tests themselves (db.tx) always do.
    """
    import contextvars

    import psycopg
    from psycopg.conninfo import make_conninfo

    from ctm import accounts, collector, db, worker
    from ctm.api import main

    def url(service):
        name = accounts.name(service)
        return make_conninfo(os.environ["CTM_DATABASE_URL"], user=name, password=name)
    try:
        for s in SERVICES:
            psycopg.connect(url(s)).close()
    except psycopg.OperationalError:
        if os.getenv("CTM_TEST_ACCOUNTS") == "required":
            raise
        return lambda: None
    from psycopg.rows import dict_row
    from psycopg_pool import ConnectionPool
    current = contextvars.ContextVar("service", default=None)
    pools = {s: ConnectionPool(url(s), min_size=0, max_size=10, kwargs={"row_factory": dict_row}, open=True) for s in SERVICES}
    owner_pool, owner_raw = db.pool, db.connect_raw
    db.pool = lambda: pools[current.get()] if current.get() else owner_pool()
    db.connect_raw = lambda autocommit=True: (psycopg.connect(url(current.get()), autocommit=autocommit, row_factory=dict_row)
                                              if current.get() else owner_raw(autocommit))

    def runs_as(service, fn):
        def call(*a, **k):
            token = current.set(service)
            try:
                return fn(*a, **k)
            finally:
                current.reset(token)
        return call
    for cls, service, methods in ((worker.Worker, "worker", ("run_once", "_is_leader")), (collector.Collector, "collector", ("cycle",))):
        for m in methods:
            setattr(cls, m, runs_as(service, getattr(cls, m)))

    class AsApi:
        def __init__(self, app):
            self.app = app

        async def __call__(self, scope, receive, send):
            current.set("api")
            await self.app(scope, receive, send)
    main.app.add_middleware(AsApi)
    return lambda: [p.close() for p in pools.values()]


@pytest.fixture(scope="session")
def database():
    if not TEST_URL:
        pytest.skip("CTM_TEST_DATABASE_URL not set")
    import psycopg
    with psycopg.connect(TEST_URL, autocommit=True) as c:
        c.execute(f"CREATE SCHEMA {SCHEMA}")
    from ctm import db, seed
    from ctm.engine import locks, usage_basis
    from ctm.migrate import migrate
    basis = locks.basis

    def in_order(cur):
        """F-05: no code path may take the basis lock after the audit lock."""
        cur.execute("SELECT array_agg(objid::bigint) AS held FROM pg_locks WHERE locktype = 'advisory' AND pid = pg_backend_pid()")
        held = cur.fetchone()["held"] or []
        assert locks.AUDIT not in held or locks.BASIS in held, "basis lock taken after the audit lock"
        basis(cur)
    locks.basis = in_order
    judge = usage_basis._judge_policies

    def also_judged_by_the_database(cur, start, end):
        """F-10: if a service accepts every window, the database must hold exactly those that the application holds."""
        judged = judge(cur, start, end)
        if judged:
            with cur.connection.transaction(force_rollback=True):
                cur.execute("SELECT ctm_basis_resolve(%s, %s, %s::bigint[], %s::timestamptz[], %s::text[])",
                            (start, end, [w[0] for w in judged], [w[1] for w in judged], [None] * len(judged)))
                cur.execute("SELECT policy_id, ts_start, reason FROM usage_hold WHERE policy_id IS NOT NULL AND ts_start >= %s"
                            " AND ts_start < %s", (start, end))
                held = {(r["policy_id"], r["ts_start"], r["reason"]) for r in cur.fetchall()}
            assert held == {(p, a, "UNVERIFIED_BASIS") for p, a, reason in judged if reason}, judged
        return judged
    usage_basis._judge_policies = also_judged_by_the_database
    assert migrate() >= 2
    with db.tx(actor="test") as cur:
        seed.seed_catalog(cur)
    close_services = _service_accounts()
    yield
    close_services()
    db.close_pool()
    with psycopg.connect(TEST_URL, autocommit=True) as c:
        c.execute(f"DROP SCHEMA {SCHEMA} CASCADE")
