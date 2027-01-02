"""F-02 and F-03: final invoices and their lines cannot change, and only consistent drafts become final.

All rules must hold for direct SQL, so most tests bypass the application. HA-07.1x are the lab cases in
docs/validation/TEST-MATRIX.md.
"""
import datetime as dt
import threading
import time
import uuid

import psycopg
import pytest

FINAL = "UPDATE invoice SET status = 'final', finalized_at = now() WHERE invoice_id = %s"
RATED = "UPDATE invoice SET basis_digest = ctm_invoice_basis(tenant_id, period_start, period_end) WHERE invoice_id = %s"
LINE = "INSERT INTO invoice_line (invoice_id, line_no, amount) VALUES (%s, %s, %s)"
ROLES = ["system", "operator", "finance"]


class Books:
    """Invoices without usage, so that only the rules for headers and lines matter."""

    def __init__(self):
        from ctm import db
        self.db, self.id = db, uuid.uuid4().hex[:8]
        self.tenant, self.month = f"t-{self.id}", dt.date(2000, 1, 1)
        self.sql("INSERT INTO tenant (tenant_id, name) VALUES (%s, 'x')", (self.tenant,))

    def sql(self, query, args=(), role="finance", tenant_id=None):
        with self.db.tx(role=role, tenant_id=tenant_id, actor="test") as cur:
            cur.execute(query, args)
            return cur.fetchall() if cur.description else cur.rowcount

    def draft(self, name, total=1, amounts=(1,)):
        inv, start = f"{name}-{self.id}", self.month
        self.month = (start + dt.timedelta(days=31)).replace(day=1)               # periods must not overlap (F-09)
        self.sql("""INSERT INTO invoice (invoice_id, tenant_id, period_start, period_end, status, total)
                    VALUES (%s, %s, %s, %s, 'draft', %s)""", (inv, self.tenant, start, self.month, total))
        for i, amount in enumerate(amounts, start=1):
            self.sql(LINE, (inv, i, amount))
        self.sql(RATED, (inv,))                                                   # as if the lines followed from the inputs (F-04)
        return inv

    def final(self, name="f", **kw):
        inv = self.draft(name, **kw)
        assert self.sql(FINAL, (inv,)) == 1
        return inv

    def state(self, inv):
        return (self.sql("SELECT * FROM invoice WHERE invoice_id = %s", (inv,)),
                self.sql("SELECT * FROM invoice_line WHERE invoice_id = %s ORDER BY line_no", (inv,)))

    def refused(self, match, query, args=(), **kw):
        with pytest.raises(psycopg.Error, match=match) as e:
            self.sql(query, args, **kw)
        assert e.value.sqlstate == "CTM02"


@pytest.fixture
def b(database):
    return Books()


# ------------------------------------------------------------------ F-02: lines
@pytest.mark.parametrize("role", ROLES)
def test_lines_of_a_final_invoice_cannot_change(b, role):                         # HA-07.1i, o1
    final, draft = b.final(), b.draft("d")
    before = b.state(final), b.state(draft)
    for query, args in [
            (LINE, (final, 2, 1)),                                                # add
            (LINE, (final, 2, 0)),                                                # even without an amount
            ("UPDATE invoice_line SET amount = 2 WHERE invoice_id = %s", (final,)),
            ("UPDATE invoice_line SET description = 'x' WHERE invoice_id = %s", (final,)),
            ("DELETE FROM invoice_line WHERE invoice_id = %s", (final,)),
            ("UPDATE invoice_line SET invoice_id = %s, line_no = 2 WHERE invoice_id = %s", (final, draft)),   # move in
            ("UPDATE invoice_line SET invoice_id = %s, line_no = 2 WHERE invoice_id = %s", (draft, final))]:  # move out
        b.refused("is final and its lines cannot be changed", query, args, role=role)
    assert (b.state(final), b.state(draft)) == before


def test_tenant_cannot_add_lines_to_its_final_invoice(b):
    final = b.final()
    b.refused("is final", LINE, (final, 2, 1), role="tenant_admin", tenant_id=b.tenant)
    b.refused("does not exist or is not visible", LINE, (final, 2, 1), role="tenant_admin", tenant_id="other")


def test_drafts_stay_editable(b):                                                 # the control group of HA-07.1o1
    one, two = b.draft("one"), b.draft("two")
    assert b.sql(LINE, (one, 2, 5)) == 1
    assert b.sql("UPDATE invoice_line SET amount = 6 WHERE invoice_id = %s AND line_no = 2", (one,)) == 1
    assert b.sql("UPDATE invoice_line SET invoice_id = %s WHERE invoice_id = %s AND line_no = 2", (two, one)) == 1
    assert b.sql("DELETE FROM invoice_line WHERE invoice_id = %s AND line_no = 2", (two,)) == 1
    assert b.sql("DELETE FROM invoice_line WHERE invoice_id = %s", (one,)) == 1
    assert b.sql("DELETE FROM invoice WHERE invoice_id = %s", (one,)) == 1
    b.sql(RATED, (two,))
    assert b.sql(FINAL, (two,)) == 1


@pytest.mark.parametrize("statement", ["TRUNCATE invoice_line", "TRUNCATE invoice CASCADE"])
def test_truncate_does_not_bypass_the_rules(b, statement):
    final = b.final()
    before = b.state(final)
    b.refused("cannot be truncated", statement, role="system")
    assert b.state(final) == before


def test_temporary_tables_do_not_replace_the_real_ones(b):
    final, empty = b.final(), b.draft("e", amounts=())
    b.refused("is final", f"""CREATE TEMP TABLE invoice (invoice_id text, status text) ON COMMIT DROP;
                              INSERT INTO pg_temp.invoice VALUES ('{final}', 'draft');
                              INSERT INTO {b.sql('SELECT current_schema() AS s')[0]['s']}.invoice_line (invoice_id, line_no, amount)
                              VALUES ('{final}', 2, 1)""")
    b.refused("has no lines", f"""CREATE TEMP TABLE invoice_line (invoice_id text, amount numeric) ON COMMIT DROP;
                                  INSERT INTO pg_temp.invoice_line VALUES ('{empty}', 1);
                                  UPDATE invoice SET status = 'final', finalized_at = now() WHERE invoice_id = '{empty}'""")


# ------------------------------------------------------------------ F-03: header
@pytest.mark.parametrize("total,amounts,problem", [
    (1, (1, 1), "the total is 1.00, but the lines add up to 2.00"),               # HA-07.1k
    (0.99, (1,), "the total is 0.99"),
    (None, (1,), "the total is missing"),
    (0, (), "has no lines"),
    (1, (1, None), "no valid amount"),
    ("NaN", ("NaN",), "no valid amount"),
    ("NaN", (1,), "the total is NaN"),
])
def test_inconsistent_draft_cannot_become_final(b, total, amounts, problem):
    inv = b.draft("d", total=total, amounts=amounts)
    b.refused(problem, FINAL, (inv,))
    assert b.state(inv)[0][0]["status"] == "draft"


@pytest.mark.parametrize("total,amounts", [(0, (0,)), (-0.05, (0.10, -0.15)), (0.30, (0.10, 0.10, 0.10)),
                                           ("999999999999.99", ("999999999999.98", "0.01"))])
def test_consistent_draft_becomes_final_with_exact_cents(b, total, amounts):
    b.final(total=total, amounts=amounts)


def test_the_way_to_final_leads_through_a_draft(b):
    insert = """INSERT INTO invoice (invoice_id, tenant_id, period_start, period_end, status, total, finalized_at)
                VALUES (%s, %s, '2026-01-01', '2026-02-01', %s, 0, now())"""
    b.refused("must be a draft first", insert, (f"x-{b.id}", b.tenant, "final"))
    b.refused("must be draft or final", insert, (f"x-{b.id}", b.tenant, "paid"))
    b.refused("must be draft or final", insert, (f"x-{b.id}", b.tenant, None))
    inv = b.draft("d")
    b.refused("finalized_at is missing", "UPDATE invoice SET status = 'final' WHERE invoice_id = %s", (inv,))
    b.refused("must be draft or final", "UPDATE invoice SET status = NULL WHERE invoice_id = %s", (inv,))
    # a wrong total can be corrected
    b.sql(LINE, (inv, 2, 1))
    b.sql("UPDATE invoice SET total = 2 WHERE invoice_id = %s", (inv,))
    b.sql(RATED, (inv,))
    assert b.sql(FINAL, (inv,)) == 1
    with pytest.raises(psycopg.Error, match="is final and cannot be changed"):
        b.sql("UPDATE invoice SET status = 'draft' WHERE invoice_id = %s", (inv,))


def test_one_statement_cannot_do_both(b):
    inv = b.draft("d")
    b.refused("is final|add up to 2.00", f"""WITH x AS (UPDATE invoice SET status = 'final', finalized_at = now()
                                                        WHERE invoice_id = '{inv}' RETURNING invoice_id)
                                             INSERT INTO invoice_line (invoice_id, line_no, amount) SELECT invoice_id, 2, 1 FROM x""")
    assert b.state(inv)[0][0]["status"] == "draft"


# ------------------------------------------------------------------ concurrent sessions
def race(b, first, second, isolation=psycopg.IsolationLevel.READ_COMMITTED):
    """Run `first`, start `second` in another session, commit `first` once `second` waits for it."""
    result = {}
    with b.db.connect_raw(autocommit=False) as c1, b.db.connect_raw(autocommit=False) as c2, b.db.connect_raw() as watch:
        c2.isolation_level = isolation
        for c in (c1, c2):
            c.execute("SELECT set_config('ctm.role', 'finance', true), count(*) FROM invoice")   # also takes the snapshot
        c1.execute(*first)

        def run():
            try:
                c2.execute(*second)
                c2.commit()
            except psycopg.Error as e:
                c2.rollback()
                result["error"] = e
        t = threading.Thread(target=run)
        t.start()
        deadline = time.monotonic() + 10
        while not watch.execute("SELECT cardinality(pg_blocking_pids(%s)) AS n", (c2.info.backend_pid,)).fetchone()["n"]:
            if not t.is_alive() or time.monotonic() > deadline:
                break
            time.sleep(0.01)
        else:
            result["waited"] = True
        c1.commit()
        t.join(10)
        assert not t.is_alive()
    return result


@pytest.mark.parametrize("change", [
    (LINE, 2, 1), ("UPDATE invoice_line SET amount = 5 WHERE invoice_id = %s",), ("DELETE FROM invoice_line WHERE invoice_id = %s",)],
    ids=["insert", "update", "delete"])
def test_line_change_and_finalization_exclude_each_other(b, change):              # HA-07.1k, both orders
    query, extra = change[0], change[1:]
    inv = b.draft("line-first")
    r = race(b, (query, (inv, *extra)), (FINAL, (inv,)))
    assert r["waited"] and r["error"].sqlstate == "CTM02"
    assert b.state(inv)[0][0]["status"] == "draft"
    inv = b.draft("final-first")
    r = race(b, (FINAL, (inv,)), (query, (inv, *extra)))
    assert r["waited"] and "is final" in str(r["error"])
    header, lines = b.state(inv)
    assert header[0]["status"] == "final" and [x["amount"] for x in lines] == [header[0]["total"]]


def test_moves_race_with_finalization(b):
    move = "UPDATE invoice_line SET invoice_id = %s, line_no = 2 WHERE invoice_id = %s AND line_no = 1"
    for side in (0, 1):                                                           # the target, the source
        pair = b.draft(f"to{side}"), b.draft(f"from{side}")
        r = race(b, (move, pair), (FINAL, (pair[side],)))
        assert r["waited"] and r["error"].sqlstate == "CTM02"
        pair = b.draft(f"to{side}b"), b.draft(f"from{side}b")
        r = race(b, (FINAL, (pair[side],)), (move, pair))
        assert r["waited"] and "is final" in str(r["error"])


def test_opposite_moves_do_not_deadlock(b):
    x, y = b.draft("x", amounts=(1, 1)), b.draft("y", amounts=(1, 1))
    move = "UPDATE invoice_line SET invoice_id = %s, line_no = %s WHERE invoice_id = %s AND line_no = 1"
    r = race(b, (move, (x, 3, y)), (move, (y, 4, x)))
    assert r == {"waited": True}


@pytest.mark.parametrize("level", [psycopg.IsolationLevel.REPEATABLE_READ, psycopg.IsolationLevel.SERIALIZABLE])
def test_old_snapshot_cannot_hide_a_new_line(b, level):
    inv = b.draft("d")
    r = race(b, (LINE, (inv, 2, 1)), (FINAL, (inv,)), level)
    assert r["error"].sqlstate in ("CTM02", "40001")
    assert b.state(inv)[0][0]["status"] == "draft"
    inv = b.draft("e")
    r = race(b, (FINAL, (inv,)), (LINE, (inv, 2, 1)), level)
    assert r["error"].sqlstate == "40001"
    assert len(b.state(inv)[1]) == 1


# ------------------------------------------------------------------ the application
def test_application_explains_the_refusal(b):
    from ctm.engine import billing
    period = dt.date(2026, 1, 1), dt.date(2026, 2, 1)
    with b.db.tx(actor="test") as cur:
        inv = billing.generate(cur, b.tenant, *period)
    assert inv["lines"] == [] and inv["total"] == 0
    with pytest.raises(billing.BillingError, match="has no lines"), b.db.tx(actor="test") as cur:
        billing.finalize(cur, inv["invoice_id"])
