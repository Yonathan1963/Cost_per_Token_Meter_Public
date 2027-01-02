"""Bearer-token authentication and role checks.

Tokens are random strings handed to people and systems; only their SHA-256 is
stored (table principal). In production put an OIDC proxy in front and map
groups to principals, or extend `authenticate` (see docs/en/architecture.md).
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field

from fastapi import Depends, HTTPException, Request

from .. import db

GLOBAL_READ = {"operator", "finance", "auditor"}
ROLES_WRITE_FINANCE = {"operator", "finance"}


@dataclass(frozen=True)
class Principal:
    principal_id: str
    name: str
    role: str
    tenant_id: str | None
    # hash of the token: proves the account to the functions of migration 0014. Only the database can compare it.
    credential: str | None = field(default=None, repr=False, compare=False)

    @property
    def is_global(self) -> bool:
        return self.role in GLOBAL_READ

    def tx(self):
        return db.tx(role=self.role if self.role != "ingest" else "system", tenant_id=self.tenant_id,
                     actor=self.principal_id)


_cache: dict[str, tuple[float, Principal | None]] = {}


def authenticate(request: Request) -> Principal:
    h = request.headers.get("authorization", "")
    token = h[7:].strip() if h.lower().startswith("bearer ") else request.query_params.get("token", "")
    if not token:
        raise HTTPException(401, "missing bearer token", headers={"WWW-Authenticate": "Bearer"})
    digest = hashlib.sha256(token.encode()).hexdigest()
    hit = _cache.get(digest)
    if hit and hit[0] > time.monotonic():
        p = hit[1]
    else:
        with db.tx(role="system", actor="auth") as cur:
            cur.execute("SELECT * FROM ctm_authenticate(%s)", (digest,))
            row = cur.fetchone()
        p = Principal(**row, credential=digest) if row else None
        _cache[digest] = (time.monotonic() + 30, p)
    if p is None:
        raise HTTPException(401, "invalid token", headers={"WWW-Authenticate": "Bearer"})
    return p


def require(*roles: str):
    def dep(p: Principal = Depends(authenticate)) -> Principal:
        if p.role not in roles:
            raise HTTPException(403, f"role {p.role} may not do this")
        return p
    return dep


ANY_HUMAN = ("operator", "finance", "auditor", "tenant_admin", "tenant_viewer")
GLOBAL = ("operator", "finance", "auditor")
OPERATOR = ("operator",)
FINANCE = ("operator", "finance")
INGEST = ("ingest", "operator")
