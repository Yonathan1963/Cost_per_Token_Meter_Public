"""Collector: runs the meter adapters and writes interval energy into meter_reading.

High availability without an extra coordinator: every adapter instance is a
lease, held as a PostgreSQL session advisory lock on a dedicated connection.
Run two or more collector replicas; each adapter is read by exactly one of them.
If a replica dies, its connection closes, the lock is released and another
replica takes the adapter over within one reload cycle. The last counter of
every meter is stored in meter_counter_state, so the new owner continues
without a gap.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import signal
import threading
import time
import zlib

from . import accounts, db
from .adapters import base as adapters
from .config import settings
from .metrics import COLLECTOR_ERRORS, COLLECTOR_SAMPLES
from .metrics import serve as serve_metrics

log = logging.getLogger("ctm.collector")
HOUR = dt.timedelta(hours=1)


def lease_key(adapter_id: str) -> int:
    return 0x7C700000 + (zlib.crc32((settings.lease_namespace + adapter_id).encode()) & 0x000FFFFF)


def split_hours(t0: dt.datetime, t1: dt.datetime):
    """Split [t0, t1) at full hours, so that hourly allocation gets exact energy."""
    cur = t0
    while cur < t1:
        nxt = min(t1, cur.replace(minute=0, second=0, microsecond=0) + HOUR)
        yield cur, nxt
        cur = nxt


def to_readings(meter_id: str, prev: dict | None, s: adapters.Sample, interval_s: int) -> list[tuple]:
    """Turn two consecutive samples into interval readings. Pure function, see tests."""
    if prev is None:
        return []
    t0, t1 = prev["ts"], s.ts
    span_h = (t1 - t0).total_seconds() / 3600
    if span_h <= 0:
        return []
    quality = s.quality
    p0 = float(prev["power_w"]) if prev.get("power_w") is not None else None
    p1 = s.power_w
    if s.counter_kwh is not None and prev.get("counter_kwh") is not None:
        delta = s.counter_kwh - float(prev["counter_kwh"])
        if delta < 0:  # counter reset (device reboot, wrap): estimate from power
            pw = p1 if p1 is not None else (p0 or 0.0)
            delta, quality = pw / 1000 * span_h, "estimated"
    elif p1 is not None:
        pw = (p1 + p0) / 2 if p0 is not None else p1
        delta, quality = pw / 1000 * span_h, "estimated"
    else:
        return []
    if span_h * 3600 > 3 * max(interval_s, 1) and quality == "measured":
        quality = "gap_filled"
    out = []
    for a, b in split_hours(t0, t1):
        frac = (b - a).total_seconds() / 3600 / span_h
        kwh = delta * frac
        avg_w = kwh / ((b - a).total_seconds() / 3600) * 1000
        mx = max([x for x in (p0, p1, avg_w) if x is not None])
        out.append((meter_id, a, b, round(kwh, 6), round(avg_w, 2), round(mx, 2), quality))
    return out


class Collector:
    def __init__(self):
        self.stop = threading.Event()
        self.lease_conn = None
        self.owned: set[str] = set()
        self.instances: dict[str, tuple[str, adapters.MeterAdapter]] = {}  # id -> (config hash, adapter)
        self.last_run: dict[str, float] = {}

    # -------------------------------------------------- leases
    def _ensure_lease_conn(self):
        if self.lease_conn is None or self.lease_conn.closed:
            self.lease_conn = db.connect_raw(autocommit=True)
            self.owned.clear()

    def _try_lease(self, adapter_id: str) -> bool:
        if adapter_id in self.owned:
            return True
        row = self.lease_conn.execute("SELECT pg_try_advisory_lock(%s) AS ok", (lease_key(adapter_id),)).fetchone()
        if row["ok"]:
            self.owned.add(adapter_id)
            log.info("took over adapter %s", adapter_id)
        return bool(row["ok"])

    def _release(self, adapter_id: str):
        if adapter_id in self.owned:
            self.lease_conn.execute("SELECT pg_advisory_unlock(%s)", (lease_key(adapter_id),))
            self.owned.discard(adapter_id)
        inst = self.instances.pop(adapter_id, None)
        if inst:
            inst[1].close()

    # -------------------------------------------------- one cycle
    def cycle(self):
        self._ensure_lease_conn()
        with db.tx(actor=f"collector:{settings.instance}") as cur:
            cur.execute("SELECT * FROM adapter_instance")
            configs = {r["adapter_id"]: r for r in cur.fetchall()}
            cur.execute("SELECT * FROM meter WHERE adapter_id IS NOT NULL AND (valid_to IS NULL OR valid_to > now())")
            meters: dict[str, list] = {}
            for m in cur.fetchall():
                meters.setdefault(m["adapter_id"], []).append(m)
        for aid in list(self.owned):
            if aid not in configs or not configs[aid]["enabled"]:
                self._release(aid)
        now_mono = time.monotonic()
        for aid, cfg in configs.items():
            if not cfg["enabled"] or not meters.get(aid):
                continue
            if now_mono - self.last_run.get(aid, 0) < cfg["interval_s"]:
                continue
            if not self._try_lease(aid):
                continue
            self.last_run[aid] = now_mono
            self._run_adapter(cfg, meters[aid])

    def _run_adapter(self, cfg: dict, meters: list[dict]):
        aid = cfg["adapter_id"]
        chash = json.dumps([cfg["adapter_type"], cfg["config"], sorted(m["meter_id"] + (m["source_ref"] or "") for m in meters)],
                           sort_keys=True, default=str)
        inst = self.instances.get(aid)
        try:
            if inst is None or inst[0] != chash:
                if inst:
                    inst[1].close()
                inst = (chash, adapters.create(cfg["adapter_type"], aid, cfg["config"], meters))
                self.instances[aid] = inst
            now = dt.datetime.now(dt.timezone.utc)
            samples = inst[1].read(now)
            self._store(cfg, meters, samples)
            COLLECTOR_SAMPLES.labels(adapter=aid).inc(len(samples))
        except Exception as e:  # keep the other adapters running
            COLLECTOR_ERRORS.labels(adapter=aid).inc()
            log.warning("adapter %s failed: %s", aid, e)
            self.instances.pop(aid, None)
            with db.tx(actor=f"collector:{settings.instance}") as cur:
                cur.execute("""INSERT INTO adapter_status (adapter_id, owner, last_run, last_error)
                               VALUES (%s,%s,now(),%s)
                               ON CONFLICT (adapter_id) DO UPDATE SET owner = EXCLUDED.owner, last_run = now(),
                                     last_error = EXCLUDED.last_error""", (aid, settings.instance, str(e)[:500]))

    def _store(self, cfg: dict, meters: list[dict], samples: list[adapters.Sample]):
        by_id = {m["meter_id"]: m for m in meters}
        with db.tx(actor=f"collector:{settings.instance}") as cur:
            ids = [s.meter_id for s in samples]
            cur.execute("SELECT * FROM meter_counter_state WHERE meter_id = ANY(%s) ORDER BY meter_id FOR UPDATE", (ids,))
            state = {r["meter_id"]: r for r in cur.fetchall()}
            rows = []
            for s in sorted(samples, key=lambda x: x.meter_id):
                rows += to_readings(s.meter_id, state.get(s.meter_id), s, cfg["interval_s"])
                cur.execute("""INSERT INTO meter_counter_state (meter_id, ts, counter_kwh, power_w) VALUES (%s,%s,%s,%s)
                               ON CONFLICT (meter_id) DO UPDATE SET ts = EXCLUDED.ts, counter_kwh = EXCLUDED.counter_kwh,
                                     power_w = EXCLUDED.power_w""",
                            (s.meter_id, s.ts, s.counter_kwh, s.power_w))
                if s.labels.get("deployment_id") and by_id.get(s.meter_id, {}).get("gpu_uuid"):
                    self._assign(cur, by_id[s.meter_id]["gpu_uuid"], s)
            if rows:
                cur.executemany("""INSERT INTO meter_reading (meter_id, ts_start, ts_end, energy_kwh, power_w_avg, power_w_max, quality)
                                   VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (meter_id, ts_start) DO NOTHING""", rows)
            cur.execute("""INSERT INTO adapter_status (adapter_id, owner, last_run, last_ok, last_error, samples_total)
                           VALUES (%s,%s,now(),now(),NULL,%s)
                           ON CONFLICT (adapter_id) DO UPDATE SET owner = EXCLUDED.owner, last_run = now(), last_ok = now(),
                                 last_error = NULL, samples_total = adapter_status.samples_total + EXCLUDED.samples_total""",
                        (cfg["adapter_id"], settings.instance, len(samples)))

    @staticmethod
    def _assign(cur, gpu_uuid: str, s: adapters.Sample):
        cur.execute("SELECT deployment_id, ts_start FROM gpu_assignment WHERE gpu_uuid = %s AND ts_end IS NULL",
                    (gpu_uuid,))
        cur_a = cur.fetchone()
        dep = s.labels["deployment_id"]
        if cur_a and cur_a["deployment_id"] == dep:
            return
        if cur_a:
            cur.execute("UPDATE gpu_assignment SET ts_end = %s WHERE gpu_uuid = %s AND ts_start = %s",
                        (s.ts, gpu_uuid, cur_a["ts_start"]))
        cur.execute("""INSERT INTO gpu_assignment (gpu_uuid, deployment_id, pod, namespace, ts_start)
                       VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                    (gpu_uuid, dep, s.labels.get("pod"), s.labels.get("namespace"), s.ts))

    # -------------------------------------------------- main loop
    def run(self):
        serve_metrics(settings.metrics_port)
        adapters.load_plugins()
        signal.signal(signal.SIGTERM, lambda *_: self.stop.set())
        log.info("collector %s started", settings.instance)
        accounts.warn("collector")
        while not self.stop.is_set():
            try:
                self.cycle()
            except Exception:
                log.exception("collector cycle failed")
                if self.lease_conn is not None:
                    try:
                        self.lease_conn.close()
                    except Exception:
                        pass
                    self.lease_conn = None
                self.stop.wait(5)
            self.stop.wait(settings.collector_tick_s)
        for aid in list(self.instances):
            self._release(aid)
        log.info("collector stopped")
