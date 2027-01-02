"""Roll per-request records (request_usage, written by a gateway) up into hourly usage_interval rows."""
from __future__ import annotations

import datetime as dt

from . import locks


def rollup_requests(cur, start: dt.datetime, end: dt.datetime) -> int:
    locks.basis(cur)  # resolve() replaces the same rows
    cur.execute("SELECT ctm_rollup_requests(%s, %s) AS n", (start, end))
    return cur.fetchone()["n"]
