"""The order in which transactions take locks (F-05). It rules out that two of them wait for each other.

1. The billing basis: `basis(cur)`. Everything that judges usage or shares energy.
2. The audit chain: the database takes it before the first row of an audited table changes (migration 0010).
3. Rows. A call that writes several rows of a table without audit sorts them by key first.

A transaction that needs 1 must take it before it changes anything audited. Waiting is limited by
CTM_LOCK_TIMEOUT_S.
"""
BASIS = 7_310_003
AUDIT = 424_242  # also in db/migrations/0002_application.sql


def basis(cur) -> None:
    cur.execute("SELECT pg_advisory_xact_lock(%s)", (BASIS,))
