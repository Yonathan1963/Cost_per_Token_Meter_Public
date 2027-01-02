"""Command line: ctm <command>. One image, several roles (api, worker, collector, migrate, simulator)."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import os
import pathlib
import sys


class _MigrationState:
    """Outcome of this invocation's catalog transaction only."""

    def __init__(self) -> None:
        self.outcome = "unknown"
        self.started = False


def _migration_job(state: _MigrationState) -> int:
    from .migrate import migrate

    version = migrate()
    state.started = True
    from . import db, seed

    body_error = None
    completed = False
    work = None
    try:
        try:
            work = db.tx(role="system", actor="migrate")
            with work as cur:
                try:
                    # default parameters and characteristics only: accounts are never created here
                    seed.seed_catalog(cur)
                    completed = True
                except BaseException as exc:
                    body_error = exc
                    raise
        except BaseException as outer:
            if body_error is not None and outer is not body_error:
                if isinstance(outer, KeyboardInterrupt):
                    outer.add_note("operation interrupted during cleanup")
                elif isinstance(outer, Exception):
                    body_error.add_note("rollback failed")
                    raise body_error from None
            elif body_error is not None and getattr(work, "rollback_for", None) is body_error:
                state.outcome = "aborted"  # confirmed for exactly this error, not for an earlier one
            raise
        if not completed:
            if body_error is not None:
                raise body_error
            raise RuntimeError("Migration work did not complete")
    except BaseException as primary:
        try:
            db.close_pool()
        except KeyboardInterrupt as cancel:
            cancel.add_note("operation interrupted during cleanup")
            raise
        except Exception:
            primary.add_note("pool cleanup failed")
        raise

    state.outcome = "confirmed"
    db.close_pool()
    print(f"schema version {version}")
    return 0


def _migration_boundary() -> tuple[int, str]:
    """Console error reporting must not change the job outcome or retry it."""
    import sys

    state = _MigrationState()
    try:
        code = _migration_job(state)
    except (Exception, KeyboardInterrupt) as exc:
        interrupted = isinstance(exc, KeyboardInterrupt)
        code = 130 if interrupted else 1
        try:
            sys.stderr.write("migration interrupted\n" if interrupted else "migration failed\n")
        except Exception:
            pass
    return code, state.outcome


def _migration_call() -> int:
    """Keep the original exception for programmatic calls with explicit argv."""
    state = _MigrationState()
    try:
        return _migration_job(state)
    except BaseException as exc:
        if not state.started:
            raise
        try:
            exc.migration_catalog_outcome = state.outcome
        except Exception:
            pass
        raise


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="ctm", description="Cost per Token Meter")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("api", help="run the REST API and web frontend")
    a.add_argument("--host", default="0.0.0.0")
    a.add_argument("--port", type=int, default=8080)
    a.add_argument("--workers", type=int, default=1)
    sub.add_parser("worker", help="run allocation, roll-up and data quality jobs (leader-elected)")
    sub.add_parser("collector", help="run the meter adapters (adapters are leased per replica)")
    sub.add_parser("migrate", help="apply database migrations")
    s = sub.add_parser("seed", help="load catalog defaults, optionally the demo rack and its history")
    s.add_argument("--demo", action="store_true")
    s.add_argument("--adapters", choices=["sim", "protocols"], default="sim",
                   help="sim = in-process simulator, protocols = Redfish/DCGM/Modbus/SNMP against the simulator service")
    s.add_argument("--sim-host", default="simulator")
    s.add_argument("--backfill-days", type=float, default=0)
    sub.add_parser("simulator", help="run the device simulator (Redfish, DCGM, Modbus TCP, SNMP, usage push)")
    i = sub.add_parser("import-workbook", help="import the sample day of a companion workbook")
    i.add_argument("file", type=pathlib.Path)
    i.add_argument("--day", required=True)
    i.add_argument("--rack-id", default="WORKBOOK-R1")
    al = sub.add_parser("allocate", help="recompute the allocation for a period")
    al.add_argument("--start", required=True)
    al.add_argument("--end", required=True)
    pr = sub.add_parser("create-principal", help="create a user or system account and print its token once")
    pr.add_argument("principal_id")
    pr.add_argument("role", choices=["operator", "finance", "auditor", "tenant_admin", "tenant_viewer", "ingest"])
    pr.add_argument("--tenant")
    args = ap.parse_args(argv)
    log_format = "%(asctime)s %(levelname)s %(name)s %(message)s"
    if args.cmd == "simulator":
        logging.basicConfig(level=os.getenv("CTM_LOG_LEVEL", "INFO"), format=log_format)
        from .sim.server import serve

        serve()
        return 0

    from .config import settings

    logging.basicConfig(level=settings.log_level, format=log_format)

    if args.cmd == "api":
        import uvicorn
        uvicorn.run("ctm.api.main:app", host=args.host, port=args.port, workers=args.workers,
                    proxy_headers=True, forwarded_allow_ips="*", timeout_graceful_shutdown=20)
    elif args.cmd == "worker":
        from .worker import Worker
        Worker().run()
    elif args.cmd == "collector":
        from .collector import Collector
        Collector().run()
    elif args.cmd == "migrate":
        if argv is None:
            return _migration_boundary()[0]
        return _migration_call()
    elif args.cmd == "seed":
        from . import db, seed
        with db.tx(actor="seed") as cur:
            seed.seed_catalog(cur)
            seed.bootstrap(cur, settings.bootstrap_token)
            if args.demo:
                seed.seed_demo(cur, adapters=args.adapters, sim_host=args.sim_host)
        if args.demo and args.backfill_days > 0:
            with db.tx(actor="seed") as cur:
                cur.execute("SELECT count(*) AS n FROM meter_reading mr JOIN meter m USING (meter_id) "
                            "WHERE m.attributes ? 'sim_profile'")
                if cur.fetchone()["n"] == 0:
                    print(json.dumps(seed.backfill(cur, args.backfill_days), default=str))
            from .engine import allocation
            from .worker import Worker
            now = dt.datetime.now(dt.timezone.utc)
            with db.tx(actor="seed") as cur:
                print(json.dumps(allocation.allocate(cur, now - dt.timedelta(days=args.backfill_days + 1),
                                                     now + dt.timedelta(hours=1), actor="seed")))
            del Worker
        print("seed done")
    elif args.cmd == "import-workbook":
        from . import db
        from .workbook.io import import_workbook
        with db.tx(actor="cli") as cur:
            print(json.dumps(import_workbook(cur, args.file.read_bytes(), dt.date.fromisoformat(args.day),
                                             rack_id=args.rack_id), default=str, indent=1))
    elif args.cmd == "allocate":
        from . import db
        from .engine import allocation
        with db.tx(actor="cli") as cur:
            print(json.dumps(allocation.allocate(cur, dt.datetime.fromisoformat(args.start).replace(tzinfo=dt.timezone.utc),
                                                 dt.datetime.fromisoformat(args.end).replace(tzinfo=dt.timezone.utc),
                                                 actor="cli")))
    elif args.cmd == "create-principal":
        import secrets

        from . import db, seed
        token = "ctm_" + secrets.token_urlsafe(32)
        with db.tx(actor="cli") as cur:
            seed.ensure_principal(cur, args.principal_id, args.principal_id, args.role, args.tenant, token)
        print(token)
    from . import db as _db
    _db.close_pool()
    return 0


if __name__ == "__main__":
    sys.exit(main())
