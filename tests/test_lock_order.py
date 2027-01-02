"""F-05: concurrent writers wait for each other in one order, for a limited time, and never in a circle."""
import dataclasses
import datetime as dt
import pathlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from test_invoice_basis import Drafts
from test_invoice_integrity import FINAL, LINE, Books
from test_usage_basis import HOUR, NS

from ctm.engine import billing

WB = pathlib.Path(__file__).resolve().parents[1] / "workbook-template" / "Cost_per_Token_Metering_Workbook_v1.5.xlsx"


class Session:
    """A second database session whose statements run in the background."""

    def __init__(self, db):
        self.c = db.connect_raw(autocommit=False)
        self.c.execute("SELECT set_config('ctm.role', 'finance', true)")
        self.watch = db.connect_raw()
        self.pool = ThreadPoolExecutor(1)

    def start(self, query, args=()):
        """Run the statement; return its future once it is finished or waits for a lock."""
        f = self.pool.submit(self.c.execute, query, args)
        deadline = time.monotonic() + 10
        while not f.done() and time.monotonic() < deadline:
            if self.watch.execute("SELECT cardinality(pg_blocking_pids(%s)) AS n", (self.c.info.backend_pid,)).fetchone()["n"]:
                self.waited = True
                return f
            time.sleep(0.01)
        self.waited = False
        return f

    def close(self):
        self.pool.shutdown()
        self.c.close()
        self.watch.close()


@pytest.fixture
def other(database):
    from ctm import db
    s = Session(db)
    yield s
    s.close()


def finalized(d):
    return d.sql("SELECT status, finalized_at FROM invoice WHERE invoice_id = %s", (d.draft,))[0]


# ------------------------------------------------------------------ circles that existed before migration 0010
def test_two_transactions_change_the_same_rows_in_opposite_order(database, other):
    one, two = Drafts("token"), Drafts("token")
    price = "UPDATE rate_card SET price_per_million = 7 WHERE deployment_id = %s"
    with one.db.tx(actor="test") as cur:
        cur.execute(price, (one.dep,))
        waiting = other.start(price, (two.dep,))
        assert other.waited
        cur.execute(price, (two.dep,))
    waiting.result(10)
    other.c.execute(price, (one.dep,))
    other.c.commit()


def test_line_edit_and_price_change_in_opposite_order(database, other):
    b = Books()
    inv = b.draft("d")
    with b.db.tx(actor="test") as cur:
        cur.execute("UPDATE tenant SET name = 'y' WHERE tenant_id = %s", (b.tenant,))
        waiting = other.start(LINE, (inv, 2, 1))
        assert other.waited
        cur.execute("UPDATE invoice_line SET amount = 3 WHERE invoice_id = %s", (inv,))
    waiting.result(10)
    other.c.commit()
    assert len(b.state(inv)[1]) == 2


def test_application_and_direct_sql_finalize_the_same_invoice(database, other, monkeypatch):    # HA-07.1z15, z16
    d = Drafts()
    settle, waiting = billing._settle, []

    def meanwhile(*args):
        settle(*args)                                                             # now this session holds basis and audit lock
        waiting.append(other.start(FINAL, (d.draft,)))
    monkeypatch.setattr(billing, "_settle", meanwhile)
    d.finalize()
    assert finalized(d)["status"] == "final"
    with pytest.raises(psycopg.Error, match="is final and cannot be changed"):
        waiting[0].result(10)


def test_two_rollups_of_the_same_hours(database, other):
    from ctm.engine import rollup
    d = Drafts("token")
    d.requests([{"id": "a", "output": 50}])
    with ThreadPoolExecutor(1) as pool:
        def second():
            with d.db.tx(actor="second") as cur:
                return rollup.rollup_requests(cur, d.t, d.t + HOUR)
        with d.db.tx(actor="first") as cur:
            assert rollup.rollup_requests(cur, d.t, d.t + HOUR) == 1
            f = pool.submit(second)
            time.sleep(0.3)
        assert f.result(10) == 1


# ------------------------------------------------------------------ real writers together
def together(*jobs):
    """Start all jobs at the same moment and return their results."""
    barrier = threading.Barrier(len(jobs))

    def run(job):
        barrier.wait(10)
        return job()
    with ThreadPoolExecutor(len(jobs)) as pool:
        return [f.result(60) for f in [pool.submit(run, j) for j in jobs]]


@pytest.mark.parametrize("events", [False, True], ids=["totals", "with events"])
def test_two_gateways_send_the_same_records_in_opposite_order(database, events):
    d = Drafts("token")
    records = []
    for i in range(40):
        start, end = (d.t + dt.timedelta(minutes=x) for x in (i, i + 1))
        r = {"ts_start": start.isoformat(), "ts_end": end.isoformat(), "output": 5, "requests": 1, **d.scope()}
        if events and i % 2:
            r |= {"record_id": f"r{i}-{d.id}", "event_namespace": NS, "events": [d.event(f"e{i}", i, 5, start=d.t)]}
        records.append(r)
    for _ in range(3):
        together(lambda: d.call("POST", "/ingest/usage", records=records), lambda: d.call("POST", "/ingest/usage", records=records[::-1]))
    n = d.sql("SELECT count(*) AS n FROM usage_interval WHERE tenant_id = %s AND output_tokens = 5", (d.tenant,))
    assert n == [{"n": 40}]


def test_two_feeds_send_the_same_requests_in_opposite_order(database):
    d = Drafts("token")
    for n in range(3):
        items = [{"id": f"{n}-{i}", "output": 5} for i in range(200)]
        together(lambda x=items: d.requests(x), lambda x=items: d.requests(x[::-1]))
    assert d.sql("SELECT count(*) AS n FROM request_usage WHERE tenant_id = %s", (d.tenant,)) == [{"n": 600}]


def test_import_usage_prices_worker_and_finalization_together(database):          # HA-07.1z15 with the real finalizer
    from ctm.engine import allocation, rollup
    from ctm.workbook.io import import_workbook
    worlds = [Drafts("token") for _ in range(4)]
    a = worlds[0]
    data = WB.read_bytes()

    def book():
        with a.db.tx(actor="import") as cur:
            return import_workbook(cur, data, dt.date(2026, 9, 1), rack_id=f"wb-{a.id}")

    def worker():
        for w in worlds:
            with a.db.tx(actor="worker") as cur:
                rollup.rollup_requests(cur, w.t, w.t + HOUR)
                allocation.allocate(cur, w.t, w.t + HOUR, actor="worker")

    def prices():
        for w in worlds:                                                          # another list, so the drafts stay valid
            a.sql("""INSERT INTO rate_card (rate_card_id, deployment_id, token_class, price_per_million, valid_from)
                     VALUES ('other', %s, 'output', 1, '2026-01-01'), ('other', %s, 'input', 1, '2026-01-01')""", (w.dep, a.dep)
                  if w is not a else (w.dep, w.dep))
            a.sql("DELETE FROM rate_card WHERE rate_card_id = 'other'")

    def usage():
        for i in range(10):
            a.aggregate(5, 1, start=a.t + (i + 30) * HOUR)
    finalizers = [lambda w=w: w.call("POST", f"/invoices/{w.draft}/finalize", "finance") for w in worlds]
    together(book, worker, prices, usage, *finalizers)
    assert {finalized(w)["status"] for w in worlds} == {"final"}


# ------------------------------------------------------------------ limited waiting
@pytest.fixture
def impatient(database, monkeypatch):
    from ctm import db
    monkeypatch.setattr(db, "settings", dataclasses.replace(db.settings, lock_timeout_s=0.3))


def test_finalization_gives_up_keeps_the_draft_and_succeeds_later(impatient, other):            # HA-07.1z59, z60
    d = Drafts("token")
    other.c.execute("SELECT pg_advisory_xact_lock(424242)")
    url, auth = f"/api/v1/invoices/{d.draft}/finalize", {"Authorization": f"Bearer finance-{d.id}"}
    r = d.client.post(url, headers=auth)
    assert r.status_code == 503 and r.headers["retry-after"] == "5" and "nothing was saved" in r.json()["detail"]
    assert finalized(d) == {"status": "draft", "finalized_at": None}
    other.c.rollback()
    assert d.client.post(url, headers=auth).status_code == 200
    first = finalized(d)
    r = d.client.post(url, headers=auth)
    assert r.status_code == 422 and "is already final" in r.json()["detail"]
    assert finalized(d) == first                                                  # repeated requests change nothing


@pytest.mark.parametrize("path,body", [
    ("/ingest/usage", {"records": [{"ts_start": "2026-10-01T00:00:00Z", "ts_end": "2026-10-01T01:00:00Z", "output": 1, "requests": 1}]}),
    ("/ingest/requests", {"requests": [{"request_id": "busy", "ts": "2026-10-01T00:00:00Z"}]}),
    ("/ingest/coverage", {"windows": [{"ts_start": "2026-10-01T00:00:00Z", "ts_end": "2026-10-01T01:00:00Z", "source": "gateway",
                                       "requests": 0, "evidence_ref": "x"}]})])
def test_busy_database_is_not_reported_as_bad_data(impatient, other, path, body):
    d = Drafts("token")
    start = dt.datetime(2026, 10, 1, tzinfo=dt.timezone.utc)
    d.policy("single_source", ["request_rollup"], start=start, end=start + HOUR)
    other.c.execute("LOCK TABLE usage_interval, request_usage, usage_coverage IN SHARE MODE")
    body = {k: [{**x, **d.scope()} for x in v] for k, v in body.items()}
    d.call("POST", path, expect=503, **body)                                      # with 422, a gateway would drop the records
    other.c.rollback()
    d.call("POST", path, **body)


# ------------------------------------------------------------------ one repetition
def failing(monkeypatch, times, error):
    calls, finalize = [], billing.finalize

    def attempt(cur, invoice_id):
        calls.append(1)
        if len(calls) <= times:
            error(cur)
        finalize(cur, invoice_id)
    monkeypatch.setattr(billing, "finalize", attempt)
    return calls


def deadlock(cur):
    cur.execute("DO $$ BEGIN RAISE EXCEPTION 'test' USING ERRCODE = '40P01'; END $$")


@pytest.mark.parametrize("times,status,state", [(1, 200, "final"), (2, 503, "draft")])
def test_deadlock_is_repeated_once(database, monkeypatch, times, status, state):
    d = Drafts("token")
    calls = failing(monkeypatch, times, deadlock)
    d.call("POST", f"/invoices/{d.draft}/finalize", "finance", status)
    assert len(calls) == 2 and finalized(d)["status"] == state


def test_lost_connection_is_not_repeated(database, monkeypatch):
    d = Drafts("token")

    def lost(cur):
        cur.connection.close()
        cur.execute("SELECT 1")
    calls = failing(monkeypatch, 1, lost)
    with pytest.raises(psycopg.OperationalError):
        d.call("POST", f"/invoices/{d.draft}/finalize", "finance")
    assert len(calls) == 1 and finalized(d)["status"] == "draft"


# ------------------------------------------------------------------ the rule itself
def test_every_audited_table_takes_the_audit_lock_first(database):
    from ctm import db
    with db.tx() as cur:
        cur.execute("""SELECT tgrelid::regclass::text AS t, array_agg(tgname::text) FILTER (WHERE tgtype & 1 = 0) AS before
                       FROM pg_trigger WHERE tgrelid IN (SELECT tgrelid FROM pg_trigger WHERE tgfoid = 'ctm_audit_trigger'::regproc)
                         AND NOT tgisinternal GROUP BY 1""")
        rows = cur.fetchall()
    assert len(rows) >= 21 and all("a_audit_lock" in (r["before"] or []) for r in rows)
