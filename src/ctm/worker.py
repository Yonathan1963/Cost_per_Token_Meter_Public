"""Worker: hourly allocation, PUE, request roll-up and daily data quality.

Leader election: a session advisory lock on a dedicated connection. Run two
replicas; one works, the other waits and takes over within one cycle if the
leader disappears. All jobs are idempotent (recompute and replace), so a
take-over in the middle of a run is harmless.
"""
from __future__ import annotations

import datetime as dt
import logging
import signal
import threading

from . import accounts, db
from .config import settings
from .engine import allocation, costing, quality, rollup
from .metrics import WORKER_LEADER, WORKER_RUNS
from .metrics import serve as serve_metrics

log = logging.getLogger("ctm.worker")
import zlib  # noqa: E402

LEADER_LOCK = 7_310_002 + (zlib.crc32(settings.lease_namespace.encode()) & 0xFFFF if settings.lease_namespace else 0)


class Worker:
    def __init__(self):
        self.stop = threading.Event()
        self.conn = None
        self.leader = False

    def _is_leader(self) -> bool:
        if self.conn is None or self.conn.closed:
            self.conn = db.connect_raw(autocommit=True)
            self.leader = False
        if not self.leader:
            self.leader = bool(self.conn.execute("SELECT pg_try_advisory_lock(%s) AS ok", (LEADER_LOCK,)).fetchone()["ok"])
            if self.leader:
                log.info("worker %s is leader", settings.instance)
        else:
            self.conn.execute("SELECT 1")  # keep-alive; raises if the connection is gone
        WORKER_LEADER.set(1 if self.leader else 0)
        return self.leader

    def run_once(self, now: dt.datetime | None = None) -> dict:
        now = now or dt.datetime.now(dt.timezone.utc)
        h = allocation.floor_hour(now)
        start, end = h - dt.timedelta(hours=settings.recompute_hours), h + dt.timedelta(hours=1)
        out = {}
        for job, fn in (("rollup", lambda c: rollup.rollup_requests(c, start, end)),
                        ("allocate", lambda c: allocation.allocate(c, start, end, actor="worker")),
                        ("late", lambda c: allocation.catch_up(c, start, actor="worker")),
                        ("prices", lambda c: costing.check_rate_cards(c, now)),
                        ("quality", lambda c: quality.daily(c, now.date()))):
            try:
                with db.tx(actor=f"worker:{settings.instance}") as cur:
                    res = fn(cur)
                out[job] = res if job != "quality" else "ok"
                WORKER_RUNS.labels(job=job, status="ok").inc()
            except Exception:
                WORKER_RUNS.labels(job=job, status="failed").inc()
                log.exception("job %s failed", job)
        if now.hour == 0 and now.minute < 10:  # close yesterday's quality report after midnight
            with db.tx(actor=f"worker:{settings.instance}") as cur:
                quality.daily(cur, (now - dt.timedelta(days=1)).date())
        return out

    def run(self):
        serve_metrics(settings.metrics_port)
        signal.signal(signal.SIGTERM, lambda *_: self.stop.set())
        log.info("worker %s started", settings.instance)
        accounts.warn("worker")
        while not self.stop.is_set():
            try:
                if self._is_leader():
                    self.run_once()
            except Exception:
                log.exception("worker cycle failed")
                self.conn, self.leader = None, False
            self.stop.wait(settings.worker_interval_s)
        log.info("worker stopped")
