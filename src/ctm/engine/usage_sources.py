"""Who may deliver usage under which name, and which names count (F-01, S06).

A source belongs to a tenant. The first account that sends under a new name claims it. Its usage is stored, but held
with the reason UNCONFIRMED_SOURCE until an operator confirms the source. Other accounts need the permission of an
operator, because a source can also correct what it has sent before.

The functions of migration 0014 write the decisions. They need the credential of the account, see api/auth.py.
"""
from __future__ import annotations

from . import locks

UNCONFIRMED = "UNCONFIRMED_SOURCE"


class NotAllowed(Exception):
    """The account may not send under this name."""


def _known(cur, tenants: list[str]) -> dict:
    cur.execute("""SELECT s.tenant_id, s.source, s.confirmed_at, array_remove(array_agg(a.principal_id), NULL) AS accounts
                   FROM usage_source s LEFT JOIN usage_source_account a USING (tenant_id, source)
                   WHERE s.tenant_id = ANY(%s) GROUP BY s.tenant_id, s.source""", (tenants,))
    return {(r["tenant_id"], r["source"]): r for r in cur.fetchall()}


def authorize(cur, principal, pairs) -> None:
    """Check every (tenant, source) of a delivery, and register new sources. An operator may send under every name."""
    pairs = sorted(set(pairs))
    tenants = sorted({t for t, _ in pairs})
    sender = principal.principal_id if principal.role == "ingest" else None

    def is_open(known, pair):
        s = known.get(pair)
        return s is None or (sender and not s["accounts"] and s["confirmed_at"] is None)
    known = _known(cur, tenants)
    if any(is_open(known, p) for p in pairs):
        locks.basis(cur)                                          # two accounts cannot claim one name
        known = _known(cur, tenants)
    for tenant, source in pairs:
        if is_open(known, (tenant, source)):
            if sender and principal.tenant_id not in (None, tenant):
                raise NotAllowed(f"account {sender} belongs to another tenant than {tenant}")
            cur.execute("SELECT ctm_source_claim(%s, %s, %s)", (principal.credential, tenant, source))
        elif sender and sender not in known[tenant, source]["accounts"]:
            raise NotAllowed(f"account {sender} may not send usage of tenant {tenant} as source '{source}'; "
                             "an operator can allow it on the page Audit & jobs")


def confirm(cur, tenant_id: str, source: str, *, reason: str, credential: str | None = None) -> None:
    """From now on the usage of this source counts, also what is already stored. Idempotent. Needs an operator."""
    if not reason.strip():
        raise ValueError("a confirmation needs a reason")
    cur.execute("SELECT 1 FROM usage_source WHERE tenant_id = %s AND source = %s AND confirmed_at IS NOT NULL", (tenant_id, source))
    if cur.fetchone():
        return
    locks.basis(cur)
    cur.execute("SELECT ctm_source_confirm(%s, %s, %s, %s)", (credential, tenant_id, source, reason))


def set_account(cur, tenant_id: str, source: str, account: str, *, allowed: bool, reason: str, credential: str | None = None) -> None:
    """Whether an ingest account may send under this name. Needs an operator."""
    if not reason.strip():
        raise ValueError("this decision needs a reason")
    locks.basis(cur)
    cur.execute("SELECT ctm_source_account(%s, %s, %s, %s, %s, %s)", (credential, tenant_id, source, account, allowed, reason))


def unconfirmed(cur, tenant_id: str, sources) -> bool:
    cur.execute("SELECT count(*) AS n FROM usage_source WHERE tenant_id = %s AND source = ANY(%s) AND confirmed_at IS NOT NULL",
                (tenant_id, sorted(sources)))
    return cur.fetchone()["n"] < len(set(sources))
