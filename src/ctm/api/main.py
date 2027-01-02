"""REST API and web frontend of the Cost per Token Meter.

OpenAPI documentation: /docs (Swagger UI) and /openapi.json.
"""
from __future__ import annotations

import asyncio
import contextlib
import csv
import datetime as dt
import io
import logging
import pathlib
import secrets
import time
from collections import defaultdict
from typing import Any

import psycopg
from fastapi import Body, Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from psycopg.types.json import Jsonb

from .. import SCHEMA_VERSION_REQUIRED, __version__, accounts, db, seed
from ..adapters import base as adapters
from ..config import settings
from ..engine import allocation, billing, costing, locks, quality, usage_basis, usage_sources
from ..engine.parameters import BY_KEY, CATALOG
from ..metrics import API_LATENCY, INGEST_ROWS
from ..workbook import io as wbio
from .auth import ANY_HUMAN, FINANCE, GLOBAL, INGEST, OPERATOR, Principal, authenticate, require

log = logging.getLogger("ctm.api")
STATIC = pathlib.Path(__file__).resolve().parent.parent / "static"
TIERS = ["T0", "T1", "T2", "T3", "T4"]
KINDS = ["llm", "slm", "reasoning_llm", "encoder", "gbdt", "linear", "tabpfn", "rules", "cache", "sql", "search",
         "calculator", "other"]

def _create_first_operator() -> bool:
    try:
        with db.tx(role="system", actor="startup") as cur:
            seed.bootstrap(cur, settings.bootstrap_token)
        return True
    except Exception as e:
        log.warning("first operator not checked yet (is the schema migrated?): %s", type(e).__name__)
        return False


async def _first_operator(wait_s: float = 5) -> None:
    """On a first Helm install the API starts before the migration job, and only the API creates the operator."""
    while True:
        await asyncio.sleep(wait_s)
        if await asyncio.to_thread(_create_first_operator):
            return


@contextlib.asynccontextmanager
async def lifespan(_app):
    task = asyncio.create_task(_first_operator()) if settings.bootstrap_token and not _create_first_operator() else None
    account = asyncio.create_task(asyncio.to_thread(accounts.warn, "api"))  # in the background: the database may still be starting
    yield
    account.cancel()
    if task:
        task.cancel()
    db.close_pool()


app = FastAPI(title="Cost per Token Meter", version=__version__, lifespan=lifespan,
              description="Metering, cost allocation and billing per token. Companion to the special edition "
                          "'What Does a Token Really Cost?'. Draft software, MIT license, no warranty.")


@app.middleware("http")
async def timing(request: Request, call_next):
    t = time.perf_counter()
    response = await call_next(request)
    route = request.scope.get("route")
    API_LATENCY.labels(route=getattr(route, "path", "other"), method=request.method).observe(time.perf_counter() - t)
    return response


@app.exception_handler(billing.BillingError)
@app.exception_handler(usage_basis.UnresolvedUsage)
@app.exception_handler(wbio.WorkbookError)
@app.exception_handler(adapters.AdapterError)
async def domain_error(_request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=422)


BUSY = (psycopg.errors.DeadlockDetected, psycopg.errors.LockNotAvailable, psycopg.errors.SerializationFailure)


@app.exception_handler(psycopg.errors.DeadlockDetected)
@app.exception_handler(psycopg.errors.LockNotAvailable)
@app.exception_handler(psycopg.errors.SerializationFailure)
async def busy(_request, _exc):
    """The database rolled the transaction back. A feed must repeat the call instead of dropping its data."""
    return JSONResponse({"detail": "the database is busy; nothing was saved, try again"}, status_code=503, headers={"Retry-After": "5"})


# ---------------------------------------------------------------------------------------- helpers
def _period(start: str | None, end: str | None, default_hours: int = 24) -> tuple[dt.datetime, dt.datetime]:
    now = dt.datetime.now(dt.timezone.utc)
    e = _ts(end) if end else allocation.floor_hour(now) + dt.timedelta(hours=1)
    s = _ts(start) if start else e - dt.timedelta(hours=default_hours)
    if e <= s:
        raise HTTPException(422, "end must be after start")
    if (e - s) > dt.timedelta(days=400):
        raise HTTPException(422, "period longer than 400 days")
    return s, e


def _ts(v: str) -> dt.datetime:
    try:
        t = dt.datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(422, f"bad timestamp {v!r}") from None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def _day(v: str) -> dt.date:
    try:
        return dt.date.fromisoformat(v)
    except ValueError:
        raise HTTPException(422, f"bad date {v!r}") from None


# ---------------------------------------------------------------------------------------- health, meta
@app.get("/healthz/live", tags=["health"])
def live():
    return {"status": "ok"}


@app.get("/healthz/ready", tags=["health"])
def ready():
    try:
        with db.tx(role="system", actor="probe") as cur:
            cur.execute("SELECT coalesce(max(version),0) AS v, (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) AS su"
                        " FROM schema_migrations")
            row = cur.fetchone()
            v = row["v"]
    except Exception as e:
        return JSONResponse({"status": "db unavailable", "error": str(e)[:200]}, status_code=503)
    if v < SCHEMA_VERSION_REQUIRED:
        return JSONResponse({"status": "schema too old", "schema": v, "required": SCHEMA_VERSION_REQUIRED}, status_code=503)
    out = {"status": "ok", "schema": v, "version": __version__}
    if row["su"]:
        out["warning"] = "connected as a superuser: row-level security (tenant isolation) is bypassed"
    return out


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/v1/me", tags=["meta"])
def me(p: Principal = Depends(authenticate)):
    return {"principal_id": p.principal_id, "name": p.name, "role": p.role, "tenant_id": p.tenant_id, "is_global": p.is_global}


@app.get("/api/v1/meta", tags=["meta"])
def meta(p: Principal = Depends(authenticate)):
    adapters.load_plugins()
    with p.tx() as cur:
        cur.execute("SELECT coalesce(max(version),0) AS v FROM schema_migrations")
        schema = cur.fetchone()["v"]
    return {"version": __version__, "schema": schema, "tiers": TIERS, "kinds": KINDS,
            "token_classes": costing.TOKEN_CLASSES,
            "adapter_types": [{"type": c.type, "description": c.description, "meter_points": c.meter_points,
                               "config": c.config_doc} for c in adapters.REGISTRY.values()],
            "parameters": [p.__dict__ for p in CATALOG]}


# ---------------------------------------------------------------------------------------- registry (generic CRUD)
REGISTRY: dict[str, tuple[list[str], tuple[str, ...], tuple[str, ...]]] = {
    # table: (key columns, read roles, write roles)
    "site": (["site_id"], GLOBAL, OPERATOR),
    "rack": (["rack_id"], GLOBAL, OPERATOR),
    "node": (["node_id"], GLOBAL, OPERATOR),
    "gpu": (["gpu_uuid"], GLOBAL, OPERATOR),
    "gpu_assignment": (["gpu_uuid", "ts_start"], GLOBAL, OPERATOR),
    "meter": (["meter_id"], GLOBAL, OPERATOR),
    "adapter_instance": (["adapter_id"], GLOBAL, OPERATOR),
    "deployment": (["deployment_id"], ANY_HUMAN, OPERATOR),
    "characteristic_def": (["key"], ANY_HUMAN, OPERATOR),
    "token_weight": (["deployment_id", "valid_from"], ANY_HUMAN, FINANCE),
    "tenant": (["tenant_id"], ANY_HUMAN, OPERATOR),
    "app": (["app_id"], ANY_HUMAN, ("operator", "tenant_admin")),
    "api_key": (["api_key_id"], ANY_HUMAN, ("operator", "tenant_admin")),
    "tenant_contract": (["tenant_id", "valid_from"], ANY_HUMAN, FINANCE),
    "route_policy": (["policy_id"], ANY_HUMAN, ("operator", "tenant_admin")),
    "cost_pool": (["month", "rack_id", "item"], GLOBAL, FINANCE),
    "power_price": (["site_id", "ts_start"], GLOBAL, FINANCE),
    "pue_reading": (["site_id", "ts_start"], GLOBAL, FINANCE),
    "rate_card": (["rate_card_id", "deployment_id", "token_class", "valid_from"], ANY_HUMAN, FINANCE),
}
_columns_cache: dict[str, dict[str, str]] = {}


def _columns(cur, table: str) -> dict[str, str]:
    if table not in _columns_cache:
        cur.execute("""SELECT column_name, data_type FROM information_schema.columns
                       WHERE table_schema = current_schema() AND table_name = %s""", (table,))
        _columns_cache[table] = {r["column_name"]: r["data_type"] for r in cur.fetchall()}
    return _columns_cache[table]


def _validate_attributes(cur, entity: str, kind: str | None, attrs: dict) -> None:
    cur.execute("SELECT * FROM characteristic_def WHERE entity = %s", (entity,))
    defs = {d["key"]: d for d in cur.fetchall()}
    errors = []
    for k, v in attrs.items():
        d = defs.get(k)
        if d is None:
            errors.append(f"unknown characteristic {k!r} (define it first in characteristic_def)")
            continue
        if v is None:
            continue
        t = d["datatype"]
        ok = ((t == "number" and isinstance(v, (int, float)) and not isinstance(v, bool))
              or (t == "integer" and isinstance(v, int) and not isinstance(v, bool))
              or (t == "boolean" and isinstance(v, bool)) or (t == "text" and isinstance(v, str))
              or (t == "enum" and v in (d["enum_values"] or [])))
        if not ok:
            errors.append(f"{k}: expected {t}{' ' + str(d['enum_values']) if t == 'enum' else ''}, got {v!r}")
    for k, d in defs.items():
        applies = not d["applies_to_kinds"] or (kind in d["applies_to_kinds"])
        if d["required"] and applies and attrs.get(k) is None:
            errors.append(f"{k} is required for kind {kind}")
    if errors:
        raise HTTPException(422, {"attribute_errors": errors})


@app.get("/api/v1/registry/{table}", tags=["registry"])
def registry_list(table: str, request: Request, limit: int = Query(1000, le=10000), p: Principal = Depends(authenticate)):
    if table not in REGISTRY:
        raise HTTPException(404, f"unknown table {table}")
    keys, read_roles, _ = REGISTRY[table]
    if p.role not in read_roles:
        raise HTTPException(403, "not allowed")
    filters = {k: v for k, v in request.query_params.items() if k not in ("limit", "token")}
    with p.tx() as cur:
        cols = _columns(cur, table)
        where, args = [], []
        for k, v in filters.items():
            if k not in cols:
                raise HTTPException(422, f"unknown column {k}")
            where.append(f"{k} = %s")
            args.append(v)
        order = ", ".join(keys)
        sql = f"SELECT * FROM {table}" + (" WHERE " + " AND ".join(where) if where else "") + f" ORDER BY {order} LIMIT %s"
        cur.execute(sql, (*args, limit))
        rows = cur.fetchall()
        if table == "principal":
            for r in rows:
                r.pop("token_sha256", None)
        return rows


@app.post("/api/v1/registry/{table}", tags=["registry"])
def registry_upsert(table: str, row: dict[str, Any] = Body(...), p: Principal = Depends(authenticate)):
    if table not in REGISTRY:
        raise HTTPException(404, f"unknown table {table}")
    keys, _, write_roles = REGISTRY[table]
    if p.role not in write_roles:
        raise HTTPException(403, f"role {p.role} may not write {table}")
    with p.tx() as cur:
        cols = _columns(cur, table)
        unknown = [k for k in row if k not in cols]
        if unknown:
            raise HTTPException(422, f"unknown columns {unknown}")
        missing = [k for k in keys if row.get(k) in (None, "")]
        if missing:
            raise HTTPException(422, f"key columns missing: {missing}")
        if table in ("deployment", "app") and "attributes" in row:
            if not isinstance(row["attributes"], dict):
                raise HTTPException(422, "attributes must be an object")
            _validate_attributes(cur, table, row.get("kind"), row["attributes"])
        if table == "deployment" and row.get("tier") not in (None, *TIERS):
            raise HTTPException(422, f"tier must be one of {TIERS}")
        names = list(row)
        upd = [k for k in names if k not in keys]
        val = {k: Jsonb(v) if cols[k] == "jsonb" else v for k, v in row.items()}
        where = " AND ".join(f"{k} = %({k})s" for k in keys)
        try:
            # partial update of an existing row, insert otherwise
            if upd:
                cur.execute(f"UPDATE {table} SET {', '.join(f'{k} = %({k})s' for k in upd)} WHERE {where} RETURNING *", val)
            else:
                cur.execute(f"SELECT * FROM {table} WHERE {where}", val)
            if cur.rowcount == 0:
                cur.execute(f"INSERT INTO {table} ({', '.join(names)}) VALUES ({', '.join(f'%({k})s' for k in names)}) "
                            "RETURNING *", val)
        except psycopg.OperationalError:
            raise
        except Exception as e:  # constraint violations -> 422
            raise HTTPException(422, str(e).split("\n")[0]) from None
        return cur.fetchone() or row


@app.delete("/api/v1/registry/{table}", tags=["registry"])
def registry_delete(table: str, request: Request, p: Principal = Depends(require(*OPERATOR))):
    if table not in REGISTRY:
        raise HTTPException(404, f"unknown table {table}")
    keys = REGISTRY[table][0]
    q = dict(request.query_params)
    if any(k not in q for k in keys):
        raise HTTPException(422, f"give all key columns: {keys}")
    with p.tx() as cur:
        try:
            cur.execute(f"DELETE FROM {table} WHERE " + " AND ".join(f"{k} = %s" for k in keys), [q[k] for k in keys])
        except psycopg.OperationalError:
            raise
        except Exception as e:
            raise HTTPException(422, str(e).split("\n")[0]) from None
        return {"deleted": cur.rowcount}


# ---------------------------------------------------------------------------------------- principals
@app.get("/api/v1/principals", tags=["admin"])
def principals(p: Principal = Depends(require(*OPERATOR))):
    with p.tx() as cur:
        cur.execute("SELECT principal_id, name, role, tenant_id, disabled, created_at FROM principal ORDER BY 1")
        return cur.fetchall()


@app.post("/api/v1/principals", tags=["admin"])
def create_principal(body: dict = Body(...), p: Principal = Depends(require(*OPERATOR))):
    token = "ctm_" + secrets.token_urlsafe(32)
    with p.tx() as cur:
        try:
            cur.execute("SELECT ctm_principal_create(%s, %s, %s, %s, %s, %s)",
                        (p.credential, body["principal_id"], body.get("name") or body["principal_id"], body["role"],
                         body.get("tenant_id"), seed.sha(token)))
        except KeyError as e:
            raise HTTPException(422, f"missing {e}") from None
        except psycopg.OperationalError:
            raise
        except Exception as e:
            raise HTTPException(422, str(e).split("\n")[0]) from None
    return {"principal_id": body["principal_id"], "token": token, "note": "Shown once. Only the hash is stored."}


@app.post("/api/v1/principals/{pid}/disable", tags=["admin"])
def disable_principal(pid: str, p: Principal = Depends(require(*OPERATOR))):
    with p.tx() as cur:
        cur.execute("SELECT ctm_principal_disable(%s, %s)", (p.credential, pid))
    return {"disabled": pid}


# ---------------------------------------------------------------------------------------- parameters
@app.get("/api/v1/parameters", tags=["parameters"])
def parameters(p: Principal = Depends(require(*GLOBAL))):
    with p.tx() as cur:
        cur.execute("SELECT * FROM parameter ORDER BY key, scope, valid_from DESC")
        rows = cur.fetchall()
    current: dict[tuple, dict] = {}
    now = dt.datetime.now(dt.timezone.utc)
    for r in rows:
        k = (r["key"], r["scope"])
        if r["valid_from"] <= now and k not in current:
            current[k] = r
    return {"catalog": [c.__dict__ for c in CATALOG], "current": list(current.values()), "history": rows}


@app.post("/api/v1/parameters", tags=["parameters"])
def add_parameter(body: dict = Body(...), p: Principal = Depends(require(*FINANCE))):
    """Add a new version. Values are never overwritten (FR-05)."""
    key = body.get("key")
    if not key:
        raise HTTPException(422, "key missing")
    vf = _ts(body["valid_from"]) if body.get("valid_from") else dt.datetime.now(dt.timezone.utc)
    with p.tx() as cur:
        try:
            cur.execute("""INSERT INTO parameter (key, scope, valid_from, value, text_value, unit, note)
                           VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                        (key, body.get("scope", "global"), vf, body.get("value"), body.get("text_value"),
                         body.get("unit") or (BY_KEY[key].unit if key in BY_KEY else None), body.get("note")))
        except psycopg.OperationalError:
            raise
        except Exception as e:
            raise HTTPException(422, str(e).split("\n")[0]) from None
        return cur.fetchone()


# ---------------------------------------------------------------------------------------- catalog
@app.get("/api/v1/catalog", tags=["catalog"])
def catalog(p: Principal = Depends(authenticate)):
    with p.tx() as cur:
        cur.execute("SELECT * FROM characteristic_def ORDER BY entity, sort_order, key")
        defs = cur.fetchall()
        cur.execute("""SELECT d.*, (SELECT count(*) FROM gpu_assignment ga WHERE ga.deployment_id = d.deployment_id
                                    AND ga.ts_end IS NULL) AS gpus
                       FROM deployment d ORDER BY tier NULLS LAST, deployment_id""")
        deps = cur.fetchall()
    return {"tiers": TIERS, "kinds": KINDS, "characteristics": defs, "deployments": deps}


# ---------------------------------------------------------------------------------------- meters and adapters
@app.get("/api/v1/meters", tags=["meters"])
def meters(p: Principal = Depends(require(*GLOBAL))):
    with p.tx() as cur:
        cur.execute("""SELECT m.*, s.ts AS last_ts, s.counter_kwh AS last_counter_kwh, s.power_w AS last_power_w
                       FROM meter m LEFT JOIN meter_counter_state s USING (meter_id)
                       ORDER BY m.meter_point, m.level, m.meter_id""")
        return cur.fetchall()


@app.get("/api/v1/meters/{meter_id}/readings", tags=["meters"])
def meter_readings(meter_id: str, start: str | None = None, end: str | None = None, p: Principal = Depends(require(*GLOBAL))):
    s, e = _period(start, end)
    with p.tx() as cur:
        cur.execute("""SELECT date_trunc('hour', ts_start) AS hour, sum(energy_kwh) AS energy_kwh, max(power_w_max) AS power_w_max,
                              count(*) AS intervals, count(*) FILTER (WHERE quality <> 'measured') AS flagged
                       FROM meter_reading WHERE meter_id = %s AND ts_start >= %s AND ts_start < %s GROUP BY 1 ORDER BY 1""",
                    (meter_id, s, e))
        return cur.fetchall()


@app.get("/api/v1/adapters", tags=["meters"])
def adapter_list(p: Principal = Depends(require(*GLOBAL))):
    adapters.load_plugins()
    with p.tx() as cur:
        cur.execute("""SELECT a.*, s.owner, s.last_run, s.last_ok, s.last_error, s.samples_total,
                              (SELECT count(*) FROM meter m WHERE m.adapter_id = a.adapter_id) AS meters
                       FROM adapter_instance a LEFT JOIN adapter_status s USING (adapter_id) ORDER BY a.adapter_id""")
        inst = cur.fetchall()
    return {"instances": inst,
            "types": [{"type": c.type, "description": c.description, "meter_points": c.meter_points, "config": c.config_doc}
                      for c in adapters.REGISTRY.values()]}


# ---------------------------------------------------------------------------------------- ingest (M5)
def _resolve_keys(cur, recs: list[dict]) -> None:
    keys = {r.get("api_key_id") for r in recs if r.get("api_key_id") and not (r.get("app_id") and r.get("tenant_id"))}
    if keys:
        cur.execute("SELECT k.api_key_id, k.app_id, a.tenant_id FROM api_key k JOIN app a USING (app_id) WHERE k.api_key_id = ANY(%s)",
                    (list(keys),))
        m = {r["api_key_id"]: r for r in cur.fetchall()}
        for r in recs:
            k = m.get(r.get("api_key_id"))
            if k:
                r.setdefault("app_id", k["app_id"])
                r.setdefault("tenant_id", k["tenant_id"])


def _authorize(cur, p: Principal, pairs: list[tuple[str, str]]) -> None:
    try:
        usage_sources.authorize(cur, p, pairs)
    except usage_sources.NotAllowed as e:
        raise HTTPException(403, str(e)) from None
    except psycopg.IntegrityError as e:                           # for example an unknown tenant
        raise HTTPException(422, str(e).split("\n")[0]) from None


@app.post("/api/v1/ingest/usage", tags=["ingest"])
def ingest_usage(body: dict = Body(..., examples=[{"records": [{
        "ts_start": "2026-12-15T10:00:00Z", "ts_end": "2026-12-15T10:01:00Z", "api_key_id": "key-eng-coding",
        "deployment_id": "llm70b-fp8", "input": 21000, "cache_write": 14000, "cache_read": 300000, "output": 11000,
        "reasoning": 7000, "requests": 9, "failed": 0}]}]),
        p: Principal = Depends(require(*INGEST))):
    """Aggregated usage records from a gateway (per minute or per hour). Idempotent per natural key.

    If another feed can report the same work, add the member events: record_id, event_namespace and
    events [{event_id, ts, status, input, output, ...}], with a higher revision for a correction."""
    recs = body.get("records") or []
    if len(recs) > 50000:
        raise HTTPException(413, "max 50000 records per call")
    conflicts, usage = [], []
    with db.tx(role="system", actor=p.principal_id) as cur:  # ingest and operator only; registers scopes and evidence
        _resolve_keys(cur, recs)
        for r in recs:
            source = str(r.get("source") or "gateway")
            if source in usage_basis.RESERVED_SOURCES:
                raise HTTPException(422, f"source {source!r} is reserved for the application")
            try:
                u = {"ts_start": _ts(r["ts_start"]), "ts_end": _ts(r["ts_end"]), "tenant_id": r["tenant_id"],
                     "app_id": r["app_id"], "api_key_id": r.get("api_key_id"), "deployment_id": r["deployment_id"],
                     "route_tier": r.get("route_tier"),
                     **{k: int(r.get(k) or 0) for k in ("input", "cache_write", "cache_read", "output", "reasoning",
                                                       "requests", "failed")}}
            except KeyError as e:
                raise HTTPException(422, f"record misses {e} (give api_key_id or tenant_id + app_id)") from None
            if u["ts_end"] - u["ts_start"] > dt.timedelta(days=1):
                raise HTTPException(422, "a usage interval may not be longer than one day")
            usage.append((r, u, source))
        _authorize(cur, p, [(u["tenant_id"], source) for _, u, source in usage])
        if any(r.get("events") is not None for r in recs):
            locks.basis(cur)                                      # before the first row, see engine/locks.py
        usage.sort(key=lambda x: tuple(str(x[1][k]) for k in ("ts_start", "ts_end", *usage_basis.SCOPE_COLUMNS)) + (x[2],))
        for r, u, source in usage:
            try:
                if r.get("events") is not None:
                    result = usage_basis.store_events(
                        cur, {**u, **_token_columns(u), "failed_requests": u["failed"]}, producer=source, record_id=str(r["record_id"]),
                        revision=int(r.get("revision", 1)), namespace=str(r["event_namespace"]),
                        events=[{**e, "ts": _ts(e["ts"]), **_token_columns(e)} for e in r["events"]])
                    if result == "conflict":
                        conflicts.append(r["record_id"])
                    if result != "stored":
                        continue
                seed.insert_usage(cur, u, source)
            except HTTPException:
                raise
            except KeyError as e:
                raise HTTPException(422, f"record with events misses {e}") from None
            except psycopg.OperationalError:
                raise
            except Exception as e:
                raise HTTPException(422, str(e).split("\n")[0]) from None
    INGEST_ROWS.labels(kind="usage").inc(len(recs))
    return {"accepted": len(recs) - len(conflicts)} | ({"conflicts": conflicts} if conflicts else {})


def _token_columns(r: dict) -> dict:
    return {f"{k}_tokens": int(r.get(k) or 0) for k in ("input", "cache_write", "cache_read", "output", "reasoning")}


@app.post("/api/v1/ingest/coverage", tags=["ingest"])
def ingest_coverage(body: dict = Body(..., examples=[{"windows": [{
        "ts_start": "2026-12-15T10:00:00Z", "ts_end": "2026-12-15T11:00:00Z", "api_key_id": "key-eng-coding",
        "deployment_id": "llm70b-fp8", "source": "gateway", "evidence_ref": "gw-export-4711",
        "requests": 540, "failed": 0, "input": 1260000, "output": 660000}]}]),
        p: Principal = Depends(require(*INGEST))):
    """A producer confirms that a window (one UTC hour) is complete, and states its totals. Zero usage needs a
    confirmation too. source request_rollup confirms the per-request feed. state: complete, pending or invalidated."""
    windows = body.get("windows") or []
    out = []
    with db.tx(role="system", actor=p.principal_id) as cur:
        _resolve_keys(cur, windows)
        _authorize(cur, p, [(w["tenant_id"], str(w["source"])) for w in windows if w.get("tenant_id") and w.get("source")])
        for w in windows:
            try:
                state = w.get("state", "complete")
                declared = usage_basis.declared_totals({**_token_columns(w), "requests": w["requests"],
                                                        "failed_requests": w.get("failed")}) if state == "complete" else None
                out.append(usage_basis.add_coverage(
                    cur, _scope(w), producer=str(w["source"]), start=_ts(w["ts_start"]), end=_ts(w["ts_end"]), state=state,
                    evidence_ref=w.get("evidence_ref"), declared=declared))
            except HTTPException:
                raise
            except KeyError as e:
                raise HTTPException(422, f"window misses {e}") from None
            except psycopg.OperationalError:
                raise
            except Exception as e:
                raise HTTPException(422, str(e).split("\n")[0]) from None
    return {"revisions": out}


def _scope(r: dict) -> dict:
    return {"tenant_id": r["tenant_id"], "app_id": r["app_id"], "deployment_id": r["deployment_id"],
            "api_key_id": r.get("api_key_id"), "route_tier": r.get("route_tier")}


# ---------------------------------------------------------------------------------------- billing basis (F-01)
@app.get("/api/v1/usage/holds", tags=["billing"])
def usage_holds(start: str | None = None, end: str | None = None, p: Principal = Depends(require(*ANY_HUMAN))):
    """Usage that is not billable yet, with the reason. State of the last allocation run for the period."""
    s, e = _period(start, end, 24 * 31)
    with p.tx() as cur:
        cur.execute("SELECT * FROM usage_hold WHERE ts_start >= %s AND ts_start < %s ORDER BY ts_start, tenant_id, app_id LIMIT 5000",
                    (s, e))
        return cur.fetchall()


@app.get("/api/v1/usage/sources", tags=["billing"])
def list_usage_sources(p: Principal = Depends(require(*GLOBAL))):
    """Under which names usage arrives, who may send it, and whether it counts. Open confirmations come first."""
    with p.tx() as cur:
        cur.execute("""SELECT s.*, ARRAY(SELECT principal_id FROM usage_source_account a
                                         WHERE (a.tenant_id, a.source) = (s.tenant_id, s.source) ORDER BY 1) AS accounts
                       FROM usage_source s ORDER BY confirmed_at IS NOT NULL, tenant_id, source""")
        return cur.fetchall()


@app.post("/api/v1/usage/sources", tags=["billing"])
def decide_usage_source(body: dict = Body(..., examples=[{
        "tenant_id": "engineering", "source": "gateway", "action": "confirm", "reason": "new gateway of the coding team"}]),
        p: Principal = Depends(require(*OPERATOR))):
    """action confirm: the usage of this source counts, also what is already stored. allow and revoke: whether the
    ingest account may send under this name."""
    with db.tx(role="system", actor=p.principal_id) as cur:
        try:
            tenant, source, action, reason = (str(body[k]) for k in ("tenant_id", "source", "action", "reason"))
            if action == "confirm":
                usage_sources.confirm(cur, tenant, source, reason=reason, credential=p.credential)
            elif action in ("allow", "revoke"):
                usage_sources.set_account(cur, tenant, source, str(body["account"]), allowed=action == "allow", reason=reason,
                                          credential=p.credential)
            else:
                raise ValueError("action: confirm, allow or revoke")
        except KeyError as e:
            raise HTTPException(422, f"decision misses {e}") from None
        except psycopg.OperationalError:
            raise
        except (ValueError, psycopg.Error) as e:
            raise HTTPException(422, str(e).split("\n")[0]) from None
    return {"tenant_id": tenant, "source": source, "action": action}


@app.get("/api/v1/usage/conflicts", tags=["billing"])
def usage_conflicts(p: Principal = Depends(require(*GLOBAL))):
    """Requests that were delivered twice with different content and are not decided yet."""
    with p.tx() as cur:
        cur.execute("SELECT * FROM usage_request_conflict WHERE decision IS NULL ORDER BY conflict_id LIMIT 5000")
        return cur.fetchall()


@app.post("/api/v1/usage/conflicts/{conflict_id}", tags=["billing"])
def decide_usage_conflict(conflict_id: int, body: dict = Body(..., examples=[{"decision": "keep", "reason": "retry with wrong count"}]),
                          p: Principal = Depends(require(*OPERATOR))):
    """decision keep: the stored request counts. replace: the later delivery counts."""
    with db.tx(role="system", actor=p.principal_id) as cur:
        try:
            usage_basis.decide_request_conflict(cur, conflict_id, decision=body["decision"], reason=body["reason"], credential=p.credential)
        except KeyError as e:
            raise HTTPException(422, f"decision misses {e}") from None
        except psycopg.OperationalError:
            raise
        except (ValueError, psycopg.Error) as e:
            raise HTTPException(422, str(e).split("\n")[0]) from None
    return {"conflict_id": conflict_id, "decision": body["decision"]}


@app.get("/api/v1/usage/policies", tags=["billing"])
def usage_policies(p: Principal = Depends(require(*GLOBAL))):
    with p.tx() as cur:
        cur.execute("""SELECT p.*, s.app_id, s.deployment_id, s.api_key_id, s.route_tier,
                              ARRAY(SELECT f.producer_id FROM usage_policy_feed f WHERE f.policy_id = p.policy_id ORDER BY 1) AS feeds
                       FROM usage_source_policy p JOIN usage_scope s USING (tenant_id, scope_id) ORDER BY p.policy_id""")
        return cur.fetchall()


@app.post("/api/v1/usage/policies", tags=["billing"])
def create_usage_policy(body: dict = Body(..., examples=[{
        "api_key_id": "key-eng-coding", "deployment_id": "llm70b-fp8", "mode": "single_source", "primary": "gateway",
        "feeds": ["request_rollup"], "valid_from": "2026-12-01T00:00:00Z", "reason": "gateway export is contractual"}]),
        p: Principal = Depends(require(*OPERATOR))):
    """Decide how a scope with several feeds is billed. single_source: primary counts, feeds are mirrors.
    event_identity: primary and feeds are merged by event ID (event_namespace). Applies to unbilled periods only."""
    with db.tx(role="system", actor=p.principal_id) as cur:
        _resolve_keys(cur, [body])
        try:
            pid = usage_basis.add_policy(cur, _scope(body), mode=body["mode"], primary=body["primary"],
                                         feeds=list(body.get("feeds") or []), namespace=body.get("event_namespace"),
                                         valid_from=_ts(body["valid_from"]),
                                         valid_to=_ts(body["valid_to"]) if body.get("valid_to") else None,
                                         reason=body["reason"], credential=p.credential)
        except HTTPException:
            raise
        except KeyError as e:
            raise HTTPException(422, f"policy misses {e}") from None
        except psycopg.OperationalError:
            raise
        except Exception as e:
            raise HTTPException(422, str(e).split("\n")[0]) from None
    return {"policy_id": pid}


@app.post("/api/v1/usage/policies/{policy_id}/close", tags=["billing"])
def close_usage_policy(policy_id: int, body: dict = Body(...), p: Principal = Depends(require(*OPERATOR))):
    """End an open policy at a future time, so that a new one can follow."""
    with db.tx(role="system", actor=p.principal_id) as cur:
        try:
            closed = usage_basis.close_policy(cur, policy_id, valid_to=_ts(body["valid_to"]), reason=body["reason"],
                                              credential=p.credential)
        except KeyError as e:
            raise HTTPException(422, f"closure misses {e}") from None
        except psycopg.OperationalError:
            raise
        except psycopg.Error as e:
            raise HTTPException(422, str(e).split("\n")[0]) from None
        if not closed:
            raise HTTPException(404, "no open policy with this ID")
    return {"policy_id": policy_id, "valid_to": body["valid_to"]}


OTEL_MAP = {"gen_ai.usage.output_tokens": "output_tokens", "gen_ai.usage.reasoning_tokens": "reasoning_tokens",
            "gen_ai.usage.cache_read.input_tokens": "cache_read_tokens",
            "gen_ai.usage.cache_creation.input_tokens": "cache_write_tokens"}


@app.post("/api/v1/ingest/requests", tags=["ingest"])
def ingest_requests(body: dict = Body(...), p: Principal = Depends(require(*INGEST))):
    """Per-request records (request_usage). Accepts the table's column names or OpenTelemetry GenAI
    attribute names (gen_ai.usage.*; gen_ai.usage.input_tokens includes cached tokens and is split).
    The worker rolls them up hourly into usage_interval."""
    recs = body.get("requests") or []
    rows, conflicts = [], []
    with db.tx(role="system", actor=p.principal_id) as cur:  # ingest and operator only; compares with stored requests
        _resolve_keys(cur, recs)
        for r in recs:
            x = dict(r)
            for k, v in OTEL_MAP.items():
                if k in r:
                    x[v] = r[k]
            if "gen_ai.usage.input_tokens" in r:
                x["input_tokens"] = max(0, int(r["gen_ai.usage.input_tokens"]) - int(x.get("cache_read_tokens") or 0)
                                        - int(x.get("cache_write_tokens") or 0))
            try:
                rows.append((x["request_id"], _ts(x["ts"]), x["tenant_id"], x["app_id"], x.get("api_key_id"),
                             x["deployment_id"], x.get("session_id"), int(x.get("input_tokens") or 0),
                             int(x.get("cache_write_tokens") or 0), int(x.get("cache_read_tokens") or 0),
                             int(x.get("output_tokens") or 0), int(x.get("reasoning_tokens") or 0),
                             int(x.get("tool_calls") or 0), x.get("status", "ok"), bool(x.get("is_retry", False)),
                             x.get("ttft_ms"), x.get("duration_ms"), x.get("route_tier"), x.get("route_reason"),
                             x.get("router_version"), x.get("escalated_from"), bool(x.get("deferred", False)),
                             bool(x.get("shadow_sampled", False))))
            except KeyError as e:
                raise HTTPException(422, f"request misses {e}") from None
        rows.sort(key=lambda x: str(x[0]))
        _authorize(cur, p, [(x[2], usage_basis.ROLLUP) for x in rows])
        try:
            cur.executemany("""INSERT INTO request_usage (request_id, ts, tenant_id, app_id, api_key_id, deployment_id, session_id,
                                   input_tokens, cache_write_tokens, cache_read_tokens, output_tokens, reasoning_tokens, tool_calls,
                                   status, is_retry, ttft_ms, duration_ms, route_tier, route_reason, router_version,
                                   escalated_from, deferred, shadow_sampled)
                               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                               ON CONFLICT (request_id) DO NOTHING""", rows)
            conflicts = usage_basis.note_request_conflicts(cur, [
                {"request_id": x[0], "ts": x[1], "tenant_id": x[2], "app_id": x[3], "api_key_id": x[4], "deployment_id": x[5],
                 **dict(zip(usage_basis.CLASSES, x[7:12], strict=True)), "status": x[13], "route_tier": x[17]} for x in rows])
        except psycopg.OperationalError:
            raise
        except Exception as e:
            raise HTTPException(422, str(e).split("\n")[0]) from None
    INGEST_ROWS.labels(kind="request").inc(len(rows))
    return {"accepted": len(rows) - len(conflicts)} | ({"conflicts": conflicts} if conflicts else {})


# ---------------------------------------------------------------------------------------- jobs
@app.post("/api/v1/jobs/allocate", tags=["jobs"])
def job_allocate(body: dict = Body(default={}), p: Principal = Depends(require(*FINANCE))):
    s, e = _period(body.get("start"), body.get("end"))
    with p.tx() as cur:
        return allocation.allocate(cur, s, e, actor=p.principal_id)


@app.post("/api/v1/jobs/quality", tags=["jobs"])
def job_quality(body: dict = Body(default={}), p: Principal = Depends(require(*FINANCE))):
    day = _day(body["day"]) if body.get("day") else dt.date.today()
    with p.tx() as cur:
        return quality.daily(cur, day)


@app.get("/api/v1/jobs", tags=["jobs"])
def jobs(limit: int = 100, p: Principal = Depends(require(*GLOBAL))):
    with p.tx() as cur:
        cur.execute("SELECT * FROM job_run ORDER BY run_id DESC LIMIT %s", (limit,))
        return cur.fetchall()


# ---------------------------------------------------------------------------------------- results
@app.get("/api/v1/dashboard", tags=["results"])
def dashboard(start: str | None = None, end: str | None = None, p: Principal = Depends(require(*GLOBAL))):
    s, e = _period(start, end)
    with p.tx() as cur:
        c = costing.compute(cur, s, e)
        cur.execute("""SELECT ts_start AS hour, deployment_id, sum(facility_kwh) AS facility_kwh, sum(it_kwh) AS it_kwh,
                              sum(useful_eot) AS useful_eot
                       FROM deployment_energy WHERE ts_start >= %s AND ts_start < %s GROUP BY 1, 2 ORDER BY 1, 2""", (s, e))
        series = cur.fetchall()
        cur.execute("""SELECT sum(eot) AS eot, sum(useful_eot) AS useful FROM v_billable_usage_eot
                       WHERE ts_start >= %s AND ts_start < %s""",
                    (s, e))
        w = cur.fetchone()
        cur.execute("SELECT * FROM alert WHERE NOT acknowledged ORDER BY ts DESC LIMIT 20")
        alerts = cur.fetchall()
        cur.execute("""SELECT count(*) AS total, count(*) FILTER (WHERE s.last_ok > now() - interval '5 minutes') AS healthy
                       FROM adapter_instance a LEFT JOIN adapter_status s USING (adapter_id) WHERE a.enabled""")
        ad = cur.fetchone()
        q = quality.daily(cur, (e - dt.timedelta(seconds=1)).date())
    waste = (float(w["eot"]) - float(w["useful"])) / float(w["eot"]) if w and w["eot"] else None
    return {"period": {"start": s, "end": e}, "costs": c, "series": series, "waste_ratio": waste, "alerts": alerts,
            "adapters": ad, "meter_gap": q["meter_gap"], "pue": q["pue"]}


@app.get("/api/v1/allocation", tags=["results"])
def allocation_rows(start: str | None = None, end: str | None = None, p: Principal = Depends(require(*GLOBAL))):
    s, e = _period(start, end)
    with p.tx() as cur:
        cur.execute("""SELECT *, CASE WHEN useful_eot > 0 THEN facility_kwh * 3600000 / useful_eot END AS joule_per_useful_eot
                       FROM deployment_energy WHERE ts_start >= %s AND ts_start < %s ORDER BY ts_start, rack_id, deployment_id""",
                    (s, e))
        return cur.fetchall()


@app.get("/api/v1/costs", tags=["results"])
def costs(start: str | None = None, end: str | None = None, p: Principal = Depends(require(*GLOBAL))):
    s, e = _period(start, end)
    with p.tx() as cur:
        return costing.compute(cur, s, e)


@app.post("/api/v1/costs/rate-card", tags=["results"])
def publish_rate_card(body: dict = Body(...), p: Principal = Depends(require(*FINANCE))):
    """Derive prices from the measured full cost of a period and publish them as a rate card version."""
    s, e = _period(body.get("start"), body.get("end"))
    rc = body.get("rate_card_id", "standard")
    vf = _day(body["valid_from"]) if body.get("valid_from") else e.date()

    def publish(cur):
        allocation.ensure_current(cur, s, e, actor=p.principal_id)
        c = costing.compute(cur, s, e)
        return c, costing.publish_rate_card(cur, c, rc, vf)
    c, n = _settled(p, publish)
    return {"rate_card_id": rc, "valid_from": vf, "prices": n, "price_list": c["price_list"]}


@app.get("/api/v1/usage", tags=["results"])
def usage(start: str | None = None, end: str | None = None, group_by: str = "app",
          p: Principal = Depends(require(*ANY_HUMAN))):
    """Usage, energy and cost per tool (tenants see only their own rows)."""
    s, e = _period(start, end, 24 * 30)
    if group_by not in ("app", "tenant", "deployment", "hour", "day"):
        raise HTTPException(422, "group_by: app, tenant, deployment, hour or day")
    cols = {"app": "tenant_id, app_id, deployment_id", "tenant": "tenant_id", "deployment": "deployment_id",
            "hour": "date_trunc('hour', ts_start) AS period", "day": "date_trunc('day', ts_start) AS period"}[group_by]
    n = {"app": 3}.get(group_by, 1)
    with p.tx() as cur:
        cur.execute(f"""SELECT {cols},
                               sum(requests) AS requests, sum(failed_requests) AS failed_requests, sum(eot) AS eot,
                               sum(useful_eot) AS useful_eot, sum(facility_kwh) AS facility_kwh
                        FROM v_billable_usage_energy WHERE ts_start >= %s AND ts_start < %s
                        GROUP BY {', '.join(str(i) for i in range(1, n + 1))} ORDER BY 1""", (s, e))
        rows = cur.fetchall()
        cur.execute("""SELECT deployment_id, sum(input_tokens) i, sum(cache_write_tokens) cw, sum(cache_read_tokens) cr,
                              sum(output_tokens) o, sum(reasoning_tokens) r
                       FROM billable_usage_interval WHERE ts_start >= %s AND ts_start < %s GROUP BY 1""", (s, e))
        tokens = cur.fetchall()
        cur.execute("""SELECT DISTINCT ON (deployment_id, token_class) deployment_id, token_class, price_per_million
                       FROM rate_card WHERE rate_card_id = 'standard' AND valid_from <= %s
                       ORDER BY deployment_id, token_class, valid_from DESC""", (e.date(),))
        prices = {(r["deployment_id"], r["token_class"]): float(r["price_per_million"]) for r in cur.fetchall()}
    for r in rows:
        u = float(r["useful_eot"] or 0)
        r["joule_per_useful_eot"] = float(r["facility_kwh"] or 0) * 3.6e6 / u if u else None
        r["waste_ratio"] = (float(r["eot"]) - u) / float(r["eot"]) if r["eot"] else None
    est = defaultdict(float)
    for t in tokens:
        for c, col in (("input", "i"), ("cache_write", "cw"), ("cache_read", "cr"), ("output", "o"), ("reasoning", "r")):
            est[t["deployment_id"]] += float(t[col] or 0) / 1e6 * prices.get((t["deployment_id"], c), 0)
    return {"period": {"start": s, "end": e}, "group_by": group_by, "rows": rows,
            "estimated_amount_by_deployment": dict(est), "rate_card": "standard"}


@app.get("/api/v1/router/input", tags=["router"])
def router_input(hours: int = Query(24, ge=1, le=24 * 31), p: Principal = Depends(authenticate)):
    """What a cost-aware router reads: per deployment and tier the measured J and cost per useful EOT
    of the last hours, plus the characteristics that matter for routing (Table 13, Figure 13)."""
    if p.role not in (*GLOBAL, "ingest", "tenant_admin", "tenant_viewer"):
        raise HTTPException(403, "not allowed")
    e = allocation.floor_hour(dt.datetime.now(dt.timezone.utc)) + dt.timedelta(hours=1)
    s = e - dt.timedelta(hours=hours)
    with db.tx(role="system", actor=p.principal_id) as cur:
        c = costing.compute(cur, s, e)
        cur.execute("SELECT * FROM deployment ORDER BY tier NULLS LAST, deployment_id")
        deps = cur.fetchall()
    measured = {d["deployment_id"]: d for d in c["deployments"]}
    out = []
    for d in deps:
        m = measured.get(d["deployment_id"], {})
        a = d["attributes"] or {}
        out.append({"deployment_id": d["deployment_id"], "tier": d["tier"], "kind": d["kind"], "model_name": d["model_name"],
                    "joule_per_useful_eot": m.get("joule_per_useful_eot"),
                    "full_cost_per_m_eot": m.get("full_cost_per_m_eot"),
                    "energy_cost_per_m_eot": (m["energy_cost"] / m["useful_eot"] * 1e6) if m.get("useful_eot") else None,
                    "energy_per_call_j_documented": a.get("energy_per_call_j"),
                    "quality_score": a.get("quality_score"), "deterministic": a.get("deterministic"),
                    "explainability": a.get("explainability"), "p50_latency_ms": a.get("p50_latency_ms"),
                    "measured": bool(m)})
    return {"window": {"start": s, "end": e}, "deployments": out}


@app.get("/api/v1/router/mix", tags=["router"])
def router_mix(start: str | None = None, end: str | None = None, p: Principal = Depends(require(*ANY_HUMAN))):
    s, e = _period(start, end, 24 * 7)
    with p.tx() as cur:
        cur.execute("""SELECT app_id, coalesce(route_tier, '-') AS route_tier, deployment_id, sum(requests) AS requests,
                              sum(useful_eot) AS useful_eot, sum(facility_kwh) AS facility_kwh
                       FROM v_billable_usage_energy WHERE ts_start >= %s AND ts_start < %s GROUP BY 1, 2, 3 ORDER BY 1, 2""", (s, e))
        mix = cur.fetchall()
        cur.execute("SELECT * FROM route_policy ORDER BY app_id")
        pol = cur.fetchall()
    return {"mix": mix, "policies": pol}


# ---------------------------------------------------------------------------------------- invoices
def _settled(p: Principal, work):
    """Run work(cur) in a transaction that needs decided usage. If usage is undecided, keep the reasons: the rollback
    removed them. If the database aborted the transaction in favor of another one, repeat it once."""
    for last in (False, True):
        tx = p.tx()
        try:
            with tx as cur:
                return work(cur)
        except usage_basis.UnresolvedUsage as e:
            with p.tx() as cur:
                usage_basis.resolve(cur, e.start, e.end)
            raise
        except BUSY as e:
            # not after a lost connection: then nobody knows whether the first try was saved
            if last or tx.rollback_for is not e:
                raise


@app.get("/api/v1/invoices", tags=["billing"])
def invoices(p: Principal = Depends(require(*ANY_HUMAN))):
    with p.tx() as cur:
        cur.execute("SELECT * FROM invoice ORDER BY period_start DESC, tenant_id")
        return cur.fetchall()


@app.post("/api/v1/invoices", tags=["billing"])
def create_invoice(body: dict = Body(...), p: Principal = Depends(require(*FINANCE))):
    tenant, start, end = body["tenant_id"], _day(body["period_start"]), _day(body["period_end"])
    return _settled(p, lambda cur: billing.generate(cur, tenant, start, end))


@app.get("/api/v1/invoices/{invoice_id}", tags=["billing"])
def invoice(invoice_id: str, p: Principal = Depends(require(*ANY_HUMAN))):
    with p.tx() as cur:
        cur.execute("SELECT * FROM invoice WHERE invoice_id = %s", (invoice_id,))
        inv = cur.fetchone()
        if not inv:
            raise HTTPException(404, "invoice not found")
        cur.execute("SELECT * FROM invoice_line WHERE invoice_id = %s ORDER BY line_no", (invoice_id,))
        lines = cur.fetchall()
        cur.execute("SELECT invoice_id FROM invoice WHERE corrects = %s AND status = 'final'", (invoice_id,))
        return inv | {"lines": lines, "corrected_by": (cur.fetchone() or {}).get("invoice_id")}


@app.post("/api/v1/invoices/{invoice_id}/correction", tags=["billing"])
def correct_invoice(invoice_id: str, p: Principal = Depends(require(*FINANCE))):
    """Draft that credits a final invoice and charges its period again."""
    return _settled(p, lambda cur: billing.correct(cur, invoice_id))


@app.post("/api/v1/invoices/{invoice_id}/finalize", tags=["billing"])
def finalize_invoice(invoice_id: str, p: Principal = Depends(require(*FINANCE))):
    _settled(p, lambda cur: billing.finalize(cur, invoice_id))
    return {"invoice_id": invoice_id, "status": "final"}


@app.get("/api/v1/invoices/{invoice_id}/trace", tags=["billing"])
def invoice_trace(invoice_id: str, live: bool = False, p: Principal = Depends(require(*ANY_HUMAN))):
    """Usage, energy and readings behind an invoice. For a final invoice, the evidence frozen with it; live=true shows
    the current data instead. evidence.state: frozen, live, unavailable or damaged."""
    with p.tx() as cur:
        cur.execute("SELECT 1 FROM invoice WHERE invoice_id = %s", (invoice_id,))
        if not cur.fetchone():
            raise HTTPException(404, "invoice not found")
        result = billing.trace(cur, invoice_id, live=live)
    if p.role not in GLOBAL:
        result.pop("inputs", None)                                # prices of power and parameters of the site
    return result


@app.get("/api/v1/invoices/{invoice_id}/export.csv", tags=["billing"])
def invoice_csv(invoice_id: str, p: Principal = Depends(require(*ANY_HUMAN))):
    """ERP export: one row per invoice line."""
    inv = invoice(invoice_id, p)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["invoice_id", "tenant_id", "period_start", "period_end", "status", "currency", "line_no", "line_type",
                "description", "deployment_id", "token_class", "quantity", "unit_price_per_million", "amount",
                "info_kwh", "info_co2_kg", "corrects"])
    for line in inv["lines"]:
        w.writerow([inv["invoice_id"], inv["tenant_id"], inv["period_start"], inv["period_end"], inv["status"],
                    inv["currency"], line["line_no"], line["line_type"], line["description"], line["deployment_id"],
                    line["token_class"], line["quantity"], line["unit_price_per_million"], line["amount"],
                    line["info_kwh"], line["info_co2_kg"], inv["corrects"]])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{invoice_id}.csv"'})


# ---------------------------------------------------------------------------------------- quality, alerts, audit
@app.get("/api/v1/quality", tags=["quality"])
def quality_report(day: str | None = None, p: Principal = Depends(require(*GLOBAL))):
    d = _day(day) if day else dt.datetime.now(dt.timezone.utc).date()
    with p.tx() as cur:
        return quality.daily(cur, d)


@app.get("/api/v1/alerts", tags=["quality"])
def alerts(p: Principal = Depends(require(*GLOBAL))):
    with p.tx() as cur:
        cur.execute("SELECT * FROM alert ORDER BY acknowledged, ts DESC LIMIT 200")
        return cur.fetchall()


@app.post("/api/v1/alerts/{alert_id}/ack", tags=["quality"])
def ack_alert(alert_id: int, p: Principal = Depends(require("operator", "finance"))):
    with p.tx() as cur:
        cur.execute("UPDATE alert SET acknowledged = true WHERE alert_id = %s", (alert_id,))
    return {"acknowledged": alert_id}


@app.get("/api/v1/audit", tags=["audit"])
def audit(limit: int = Query(200, le=5000), entity: str | None = None, p: Principal = Depends(require(*GLOBAL))):
    with p.tx() as cur:
        if entity:
            cur.execute("SELECT * FROM audit_log WHERE entity = %s ORDER BY audit_id DESC LIMIT %s", (entity, limit))
        else:
            cur.execute("SELECT * FROM audit_log ORDER BY audit_id DESC LIMIT %s", (limit,))
        return cur.fetchall()


@app.get("/api/v1/audit/verify", tags=["audit"])
def audit_verify(p: Principal = Depends(require(*GLOBAL))):
    """Recompute the hash chain and check the evidence of the final invoices against it. Any edit in the database
    outside the application breaks it."""
    with p.tx() as cur:
        cur.execute("""
            SELECT audit_id,
                   hash = encode(sha256(convert_to(coalesce(prev_hash,'') || '|' ||
                          to_char(ts AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US') || '|' || actor || '|' || action || '|' ||
                          entity || '|' || coalesce(old_row::text,'') || '|' || coalesce(new_row::text,''), 'UTF8')), 'hex') AS hash_ok,
                   prev_hash IS NOT DISTINCT FROM lag(hash) OVER (ORDER BY audit_id) AS chain_ok
            FROM audit_log ORDER BY audit_id""")
        rows = cur.fetchall()
        evidence = billing.check_evidence(cur)
        account = accounts.problem(cur)
    bad = [r["audit_id"] for r in rows if not (r["hash_ok"] and r["chain_ok"])]
    return {"entries": len(rows), "valid": not bad, "broken_at": bad[:20], "invoice_evidence": evidence,
            "database_account": account}


# ---------------------------------------------------------------------------------------- workbook
@app.post("/api/v1/workbook/import", tags=["workbook"])
async def workbook_import(file: UploadFile = File(...), day: str = Form(...), rack_id: str = Form("WORKBOOK-R1"),
                          site_id: str = Form("WORKBOOK"), dep_a: str = Form("wb-A"), dep_b: str = Form("wb-B"),
                          p: Principal = Depends(require(*FINANCE))):
    data = await file.read()
    if len(data) > 20 * 1024 * 1024:
        raise HTTPException(413, "file larger than 20 MB")
    with p.tx() as cur:
        return wbio.import_workbook(cur, data, _day(day), site_id=site_id, rack_id=rack_id, dep_a=dep_a, dep_b=dep_b,
                                    actor=p.principal_id, credential=p.credential)


@app.get("/api/v1/workbook/export", tags=["workbook"])
def workbook_export(day: str, rack_id: str, dep_a: str | None = None, dep_b: str | None = None,
                    p: Principal = Depends(require(*GLOBAL))):
    with p.tx() as cur:
        data = wbio.export_template(cur, _day(day), rack_id, dep_a, dep_b)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="Cost_per_Token_{rack_id}_{day}.xlsx"'})


@app.get("/api/v1/export/flat", tags=["workbook"])
def export_flat(start: str | None = None, end: str | None = None, p: Principal = Depends(require(*GLOBAL))):
    s, e = _period(start, end)
    with p.tx() as cur:
        data = wbio.export_flat(cur, s, e)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="Cost_per_Token_export_{s:%Y%m%d%H}_{e:%Y%m%d%H}.xlsx"'})


# ---------------------------------------------------------------------------------------- frontend
@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/robots.txt", include_in_schema=False)
def robots():
    return PlainTextResponse("User-agent: *\nDisallow: /\n")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
