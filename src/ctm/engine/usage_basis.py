"""The billing basis: decide which stored usage counts, and count it once (F-01, ADR-001).

usage_interval and request_usage are evidence. Everything that ends up in money,
energy shares or prices reads billable_usage_interval, which resolve() rebuilds.
The judgment is made here. The database writes the basis and checks each accepted
window itself (migration 0014), so no service needs a right to write it:

  not confirmed    a new source is held until an operator confirms it (usage_sources).
  no policy        one producer counts as before. Two producers that overlap in
                   time and scope are held, because totals cannot show whether
                   they describe the same work.
  single_source    the owner counts, mirrors are evidence only.
  event_identity   the union of identified events across all required feeds.

Undecided windows go to usage_hold. require_clear() turns them into an error
before an invoice or a rate card uses the hours concerned.
"""
from __future__ import annotations

import datetime as dt
import json
from bisect import bisect_left
from collections import defaultdict
from dataclasses import fields

from . import locks, usage_sources
from .usage_corrections import Observation, correction_chains
from .usage_coverage import Coverage
from .usage_event_window import resolve_event_window
from .usage_policy import Scope, SourcePolicy
from .usage_replay import Delivery
from .usage_resolution import TokenCounts, UsageEvent, UsageHold
from .usage_schedule import ScopePeriod, plan_usage_windows
from .usage_single_source import resolve_single_source

UTC = dt.timezone.utc
HOUR = dt.timedelta(hours=1)
ROLLUP = "request_rollup"           # producer ID of the per-request feed
RESERVED_SOURCES = {ROLLUP, "workbook"}  # written by the application only, never accepted from outside
SOURCE_KIND = {ROLLUP: "requests", "workbook": "workbook", "simulator": "simulator"}  # all others: gateway
FAILED = {"ok": False, "error": True, "timeout": True, "cancelled": True, "quality_fail": True}
CLASSES = tuple(f.name for f in fields(TokenCounts))
SCOPE_COLUMNS = ("tenant_id", "app_id", "deployment_id", "api_key_id", "route_tier")


class UnresolvedUsage(Exception):
    """The requested hours contain usage whose billable quantity is not established."""

    def __init__(self, message: str, start: dt.datetime, end: dt.datetime):
        super().__init__(message)
        self.start, self.end = start, end


def _utc(t: dt.datetime) -> dt.datetime:
    return t.astimezone(UTC)


def _tokens(row) -> TokenCounts:
    return TokenCounts(**{c: int(row[c] or 0) for c in CLASSES})


def _total(counts) -> TokenCounts:
    counts = list(counts)
    return TokenCounts(**{c: sum(getattr(t, c) for t in counts) for c in CLASSES})


def declared_totals(row: dict) -> dict:
    """The totals a producer signs for a window, in one fixed form."""
    return {"requests": int(row["requests"]), "failed_requests": int(row.get("failed_requests") or 0),
            **{c: int(row.get(c) or 0) for c in CLASSES}}


def _matches(declared: dict | None, tokens: TokenCounts, requests: int, failed: int) -> bool:
    return declared == {"requests": requests, "failed_requests": failed, **{c: getattr(tokens, c) for c in CLASSES}}


# ------------------------------------------------------------------ registry
def ensure_scope(cur, rec: dict) -> int:
    key = [rec.get(c) for c in SCOPE_COLUMNS]
    cur.execute("INSERT INTO usage_scope (tenant_id, app_id, deployment_id, api_key_id, route_tier) VALUES (%s,%s,%s,%s,%s) "
                "ON CONFLICT DO NOTHING", key)
    cur.execute("""SELECT scope_id FROM usage_scope WHERE tenant_id = %s AND app_id = %s AND deployment_id = %s
                   AND api_key_id IS NOT DISTINCT FROM %s AND route_tier IS NOT DISTINCT FROM %s""", key)
    return cur.fetchone()["scope_id"]


def ensure_producer(cur, tenant_id: str, producer_id: str) -> None:
    cur.execute("INSERT INTO usage_producer (tenant_id, producer_id, source_kind) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                (tenant_id, producer_id, SOURCE_KIND.get(producer_id, "gateway")))


def add_policy(cur, rec: dict, *, mode: str, primary: str, feeds: list[str], namespace: str | None,
               valid_from: dt.datetime, valid_to: dt.datetime | None, reason: str, credential: str | None = None) -> int:
    """Register who owns the billing of a scope. Needs an operator. Policies are append-only."""
    locks.basis(cur)
    scope_id = ensure_scope(cur, rec)
    tenant = rec["tenant_id"]
    kind = "mirror" if mode == "single_source" else "required"
    # the engine type rejects inconsistent modes, namespaces and feeds before anything is stored
    SourcePolicy(Scope(tenant, scope_id), 1, 1, _utc(valid_from), _utc(valid_to) if valid_to else None, mode, primary,
                 tuple((f, kind) for f in feeds), namespace)
    for producer in (primary, *feeds):
        ensure_producer(cur, tenant, producer)
    cur.execute("SELECT ctm_policy_add(%s, %s, %s, %s, %s::text[], %s, %s, %s, %s) AS policy_id",
                (credential, scope_id, mode, primary, feeds, namespace, valid_from, valid_to, reason))
    return cur.fetchone()["policy_id"]


def close_policy(cur, policy_id: int, *, valid_to: dt.datetime, reason: str, credential: str | None = None) -> bool:
    """End an open policy at a future time. False if there is none with this ID."""
    locks.basis(cur)
    cur.execute("SELECT ctm_policy_close(%s, %s, %s, %s) AS closed", (credential, policy_id, valid_to, reason))
    return cur.fetchone()["closed"]


def add_coverage(cur, rec: dict, *, producer: str, start: dt.datetime, end: dt.datetime, state: str,
                 evidence_ref: str | None, declared: dict | None) -> int:
    """Store a producer's statement that a window is complete, with its totals. Later revisions win."""
    locks.basis(cur)
    scope_id = ensure_scope(cur, rec)
    cur.execute("""SELECT policy_id FROM usage_source_policy WHERE scope_id = %s AND valid_from <= %s
                   AND (valid_to IS NULL OR valid_to >= %s)""", (scope_id, start, end))
    row = cur.fetchone()
    if row is None:
        raise ValueError("no single source policy covers this window")
    ensure_producer(cur, rec["tenant_id"], producer)
    cur.execute("""INSERT INTO usage_coverage (tenant_id, scope_id, policy_id, producer_id, ts_start, ts_end, revision, state,
                                               evidence_ref, declared)
                   SELECT %s,%s,%s,%s,%s,%s, coalesce(max(revision), 0) + 1, %s,%s,%s FROM usage_coverage
                   WHERE policy_id = %s AND producer_id = %s AND ts_start = %s AND ts_end = %s RETURNING revision""",
                (rec["tenant_id"], scope_id, row["policy_id"], producer, start, end, state, evidence_ref,
                 json.dumps(declared) if declared is not None else None, row["policy_id"], producer, start, end))
    return cur.fetchone()["revision"]


def store_events(cur, rec: dict, *, producer: str, record_id: str, revision: int, namespace: str,
                 events: list[dict]) -> str:
    """Keep an aggregate together with its member events. Returns stored, replayed or conflict."""
    locks.basis(cur)
    tenant, scope_id = rec["tenant_id"], ensure_scope(cur, rec)
    ensure_producer(cur, tenant, producer)
    scope = Scope(tenant, scope_id)
    members = tuple(UsageEvent(tenant, namespace, str(e["event_id"]), scope_id, _utc(e["ts"]), e.get("status", "ok"), _tokens(e))
                    for e in events)
    new = Delivery(scope, producer, record_id, revision, _utc(rec["ts_start"]), _utc(rec["ts_end"]), _tokens(rec),
                   rec["requests"], rec["failed_requests"], members=members)
    if any(not new.start <= m.occurred_at < new.end for m in members):
        raise ValueError("an event lies outside its interval")
    cur.execute("""SELECT observation_id, scope_id, revision FROM usage_observation
                   WHERE tenant_id = %s AND producer_id = %s AND record_id = %s ORDER BY observation_id""",
                (tenant, producer, record_id))
    chain = cur.fetchall()
    same = next((r for r in chain if r["revision"] == revision), None)
    if same:
        old = _observations(cur, [same["observation_id"]])[0].delivery
        if (old.scope, old.start, old.end, old.tokens, old.requests, old.failed_requests, old.members) == (
                new.scope, new.start, new.end, new.tokens, new.requests, new.failed_requests, new.members):
            return "replayed"
        cur.execute("""INSERT INTO usage_observation_conflict (tenant_id, scope_id, observation_id, reason, conflicting_values)
                       VALUES (%s,%s,%s,'DELIVERY_CONFLICT',%s)""",
                    (tenant, same["scope_id"], same["observation_id"],
                     json.dumps({"scope_id": scope_id, "ts_start": new.start.isoformat(), "ts_end": new.end.isoformat(),
                                 "requests": new.requests, "failed_requests": new.failed_requests,
                                 "tokens": {c: getattr(new.tokens, c) for c in CLASSES},
                                 "events": [[m.event_id, m.occurred_at.isoformat(), m.outcome,
                                             *(getattr(m.tokens, c) for c in CLASSES)] for m in members]})))
        return "conflict"
    if chain and revision < chain[-1]["revision"]:
        raise ValueError("revision is older than the stored one")
    cur.execute("""INSERT INTO usage_observation (tenant_id, scope_id, producer_id, record_id, revision, supersedes, ts_start, ts_end,
                       input_tokens, cache_write_tokens, cache_read_tokens, output_tokens, reasoning_tokens, requests, failed_requests)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING observation_id""",
                (tenant, scope_id, producer, record_id, revision, chain[-1]["observation_id"] if chain else None,
                 new.start, new.end, *(getattr(new.tokens, c) for c in CLASSES), new.requests, new.failed_requests))
    oid = cur.fetchone()["observation_id"]
    cur.executemany("INSERT INTO usage_event (tenant_id, event_namespace, event_id) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                    [m.key for m in members])
    cur.executemany("""INSERT INTO usage_event_claim (tenant_id, scope_id, observation_id, event_namespace, event_id, occurred_at,
                           outcome, input_tokens, cache_write_tokens, cache_read_tokens, output_tokens, reasoning_tokens)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    [(tenant, scope_id, oid, namespace, m.event_id, m.occurred_at, m.outcome,
                      *(getattr(m.tokens, c) for c in CLASSES)) for m in members])
    return "stored"


def _observations(cur, ids: list[int]) -> list[Observation]:
    cur.execute("SELECT * FROM usage_event_claim WHERE observation_id = ANY(%s)", (ids,))
    members = defaultdict(list)
    for r in cur.fetchall():
        members[r["observation_id"]].append(UsageEvent(r["tenant_id"], r["event_namespace"], r["event_id"], r["scope_id"],
                                                       _utc(r["occurred_at"]), r["outcome"], _tokens(r)))
    cur.execute("SELECT * FROM usage_observation WHERE observation_id = ANY(%s) ORDER BY observation_id", (ids,))
    return [Observation(r["observation_id"],
                        Delivery(Scope(r["tenant_id"], r["scope_id"]), r["producer_id"], r["record_id"], r["revision"],
                                 _utc(r["ts_start"]), _utc(r["ts_end"]), _tokens(r), r["requests"], r["failed_requests"],
                                 r["supersedes"], tuple(members[r["observation_id"]])))
            for r in cur.fetchall()]


# ------------------------------------------------------------------ resolution
def resolve(cur, start: dt.datetime, end: dt.datetime) -> dict:
    """Rebuild the basis and the holds of all hours in [start, end). Idempotent."""
    start = _utc(start).replace(minute=0, second=0, microsecond=0)
    last = _utc(end).replace(minute=0, second=0, microsecond=0)
    end = last if last == _utc(end) else last + HOUR
    locks.basis(cur)
    # first mark the notes, then read the evidence: whatever commits in between leaves a new note
    cur.execute("SELECT ctm_basis_begin(%s, %s)", (start, end))
    judged = _judge_policies(cur, start, end)
    cur.execute("SELECT ctm_basis_resolve(%s, %s, %s::bigint[], %s::timestamptz[], %s::text[]) AS holds",
                (start, end, *([w[i] for w in judged] for i in range(3))))
    return {"holds": cur.fetchone()["holds"]}


# ------------------------------------------------------------------ single requests
REQUEST_FACTS = ("ts", *SCOPE_COLUMNS, "status", *CLASSES)


def note_request_conflicts(cur, rows: list[dict]) -> list[str]:
    """Compare delivered requests with the stored ones. Other content under a known ID is kept as a conflict."""
    cur.execute(f"SELECT request_id, {', '.join(REQUEST_FACTS)} FROM request_usage WHERE request_id = ANY(%s)",
                ([r["request_id"] for r in rows],))
    stored = {r["request_id"]: r for r in cur.fetchall()}
    conflicts = []
    for r in rows:
        old = stored[r["request_id"]]
        if all((old[f] or 0) == (r[f] or 0) for f in REQUEST_FACTS):
            continue
        conflicts.append(r["request_id"])
        claimed = {**{f: r[f] for f in REQUEST_FACTS}, "ts": _utc(r["ts"]).isoformat()}
        cur.execute("""INSERT INTO usage_request_conflict (request_id, ts, tenant_id, app_id, api_key_id, deployment_id,
                                                           route_tier, claimed)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                    (r["request_id"], r["ts"], r["tenant_id"], r["app_id"], r["api_key_id"], r["deployment_id"], r["route_tier"],
                     json.dumps(claimed)))
    return conflicts


def decide_request_conflict(cur, conflict_id: int, *, decision: str, reason: str, credential: str | None = None) -> None:
    """keep: the stored request counts. replace: the later delivery counts. Needs an operator."""
    if decision not in ("keep", "replace"):
        raise ValueError("decision: keep or replace")
    locks.basis(cur)
    cur.execute("SELECT ctm_request_conflict_decide(%s, %s, %s, %s)", (credential, conflict_id, decision, reason))


# ------------------------------------------------------------------ judgment
def _load_policies(cur, start, end) -> tuple[dict[int, dict], list[SourcePolicy]]:
    cur.execute("""SELECT p.*, s.app_id, s.deployment_id, s.api_key_id, s.route_tier,
                          coalesce((SELECT array_agg(ARRAY[f.producer_id, f.feed_kind] ORDER BY f.producer_id)
                                    FROM usage_policy_feed f WHERE f.policy_id = p.policy_id), '{}') AS feeds
                   FROM usage_source_policy p JOIN usage_scope s USING (tenant_id, scope_id)
                   WHERE p.valid_from < %s AND (p.valid_to IS NULL OR p.valid_to > %s)
                   ORDER BY p.scope_id, p.valid_from""", (end, start))
    scopes, policies = {}, []
    for r in cur.fetchall():
        scopes[r["scope_id"]] = {c: r[c] for c in SCOPE_COLUMNS}
        policies.append(SourcePolicy(Scope(r["tenant_id"], r["scope_id"]), r["policy_id"], r["revision"], _utc(r["valid_from"]),
                                     _utc(r["valid_to"]) if r["valid_to"] else None, r["mode"], r["primary_producer"],
                                     tuple(tuple(f) for f in r["feeds"]), r["event_namespace"]))
    return scopes, policies


def _judge_policies(cur, start, end) -> list[tuple[int, dt.datetime, str | None]]:
    """Every window that a policy governs: policy, start and the reason to hold it. None accepts it."""
    scopes, policies = _load_policies(cur, start, end)
    if not policies:
        return []
    # nothing is expected from the future, but whatever is already stored must be decided
    cur.execute("SELECT greatest(now(), max(ts_end)) AS t FROM usage_interval WHERE ts_start >= %s AND ts_start < %s", (start, end))
    horizon = _utc(cur.fetchone()["t"])
    if horizon != horizon.replace(minute=0, second=0, microsecond=0):
        horizon = horizon.replace(minute=0, second=0, microsecond=0) + HOUR
    periods = []
    for p in policies:
        a, b = max(start, p.valid_from), min(end, p.valid_to or end, horizon)
        if a < b:
            periods.append(ScopePeriod(p.scope, a, b))
    if not periods:
        return []
    data = {}
    for sid in sorted({p.scope.scope_id for p in periods}):
        try:
            data[sid] = _load_scope(cur, sid, scopes[sid], start, end)
        except UsageHold as h:
            data[sid] = h
        except ValueError:  # stored values the engine types refuse, for example negative counts
            data[sid] = UsageHold("INVALID_EVIDENCE")
    judged = []
    for w in plan_usage_windows(periods, policies):
        d = data[w.policy.scope.scope_id]
        reason = None
        try:
            if isinstance(d, UsageHold):
                raise d
            if w.policy.mode == "single_source":
                _check_owner(w, policies, d)
            else:
                _require_one_place(cur, w, scopes[w.policy.scope.scope_id], _event_window(w, policies, d))
            if usage_sources.unconfirmed(cur, w.policy.scope.tenant_id, w.policy.required_producers):
                raise UsageHold(usage_sources.UNCONFIRMED)
        except UsageHold as h:
            reason = h.reason
        except ValueError:
            reason = "INVALID_EVIDENCE"
        judged.append((w.policy.policy_id, w.start, reason))
    return judged


def _load_scope(cur, scope_id: int, scope: dict, start, end) -> dict:
    same = ("tenant_id = %(tenant_id)s AND app_id = %(app_id)s AND deployment_id = %(deployment_id)s "
            "AND api_key_id IS NOT DISTINCT FROM %(api_key_id)s AND route_tier IS NOT DISTINCT FROM %(route_tier)s")
    args = {**scope, "scope_id": scope_id, "start": start, "end": end}
    key = Scope(scope["tenant_id"], scope_id)
    cur.execute(f"""SELECT * FROM usage_interval WHERE {same} AND ts_start > %(start)s - interval '1 day'
                    AND ts_start < %(end)s AND ts_end > %(start)s ORDER BY usage_id""", args)
    intervals = [Delivery(key, r["source"], f"interval:{r['usage_id']}", 1, _utc(r["ts_start"]), _utc(r["ts_end"]), _tokens(r),
                          r["requests"], r["failed_requests"]) for r in cur.fetchall()]
    cur.execute(f"SELECT * FROM request_usage WHERE {same} AND ts >= %(start)s AND ts < %(end)s ORDER BY ts", args)
    requests = cur.fetchall()
    cur.execute("SELECT * FROM usage_coverage WHERE scope_id = %(scope_id)s AND ts_start < %(end)s AND ts_end > %(start)s", args)
    coverage, declared = [], {}
    for r in cur.fetchall():
        c = Coverage(key, r["policy_id"], r["producer_id"], _utc(r["ts_start"]), _utc(r["ts_end"]), r["revision"], r["state"],
                     r["evidence_ref"])
        coverage.append(c)
        declared[c] = r["declared"]
    # whole correction chains, so that a record moved out of the window is recognized as superseded
    cur.execute("""SELECT o.observation_id FROM usage_observation o WHERE EXISTS (
                       SELECT 1 FROM usage_observation x WHERE x.scope_id = %(scope_id)s AND x.ts_start < %(end)s
                         AND x.ts_end > %(start)s
                         AND (x.tenant_id, x.producer_id, x.record_id) = (o.tenant_id, o.producer_id, o.record_id))""",
                args)
    ids = [r["observation_id"] for r in cur.fetchall()]
    chains = correction_chains(_observations(cur, ids), unresolved_ids=()) if ids else ()
    cur.execute("SELECT DISTINCT observation_id FROM usage_observation_conflict WHERE observation_id = ANY(%s)", (ids,))
    return {"intervals": intervals, "requests": requests, "coverage": coverage, "declared": declared,
            "observations": [c[-1] for c in chains if c[-1].delivery.scope == key],
            "conflicts": {r["observation_id"] for r in cur.fetchall()}}


def _touching(rows, w):
    return [r for r in rows if r.start < w.end and r.end > w.start]


def _check_owner(w, policies, d) -> None:
    rows = _touching(d["intervals"], w)

    def verify_owner(_policy, receipt, owners) -> bool:
        return _matches(d["declared"][receipt], _total(r.tokens for r in owners), sum(r.requests for r in owners),
                        sum(r.failed_requests for r in owners))

    def verify_mirror(policy, owners, mirror) -> bool:
        # totals cannot prove a mirror right, but more work than the owner reported proves the ownership wrong
        feed = [r for r in rows if r.producer_id == mirror.producer_id]
        have, seen = _total(r.tokens for r in owners), _total(r.tokens for r in feed)
        return (sum(r.requests for r in feed) <= sum(r.requests for r in owners)
                and all(getattr(seen, c) <= getattr(have, c) for c in CLASSES))

    resolve_single_source(policies, w.policy.scope, w.start, w.end, rows, d["coverage"],
                          verify_owner=verify_owner, verify_mirror=verify_mirror)


def _at(request) -> dt.datetime:
    return request["ts"]


def _event_window(w, policies, d):
    observations = [o for o in d["observations"] if o.delivery.start < w.end and o.delivery.end > w.start]
    if any(o.observation_id in d["conflicts"] for o in observations):
        raise UsageHold("DELIVERY_CONFLICT")
    if any(o.delivery.producer_id == ROLLUP for o in observations):
        raise UsageHold("UNAUTHORIZED_PRODUCER")
    # the per-request feed identifies its events itself: one row is one event
    ns, scope = w.policy.event_namespace, w.policy.scope
    events = tuple(UsageEvent(scope.tenant_id, ns, r["request_id"], scope.scope_id, _utc(r["ts"]), r["status"], _tokens(r))
                   for r in d["requests"][bisect_left(d["requests"], w.start, key=_at):bisect_left(d["requests"], w.end, key=_at)])
    if events:
        failed = sum(FAILED.get(e.outcome, True) for e in events)
        oid = max((o.observation_id for o in d["observations"]), default=0) + 1
        observations.append(Observation(oid, Delivery(scope, ROLLUP, "requests", 1, w.start, w.end,
                                                      _total(e.tokens for e in events), len(events), failed, members=events)))
    # an aggregate whose members were never delivered must not disappear silently
    for producer in {r.producer_id for r in _touching(d["intervals"], w)} - {ROLLUP}:
        rows = [r for r in _touching(d["intervals"], w) if r.producer_id == producer]
        known = [o.delivery for o in observations if o.delivery.producer_id == producer]
        if (_total(r.tokens for r in rows) != _total(r.tokens for r in known)
                or sum(r.requests for r in rows) != sum(r.requests for r in known)):
            raise UsageHold("MISSING_MEMBERSHIP")

    def verify_feed(_policy, receipt, feed) -> bool:
        return _matches(d["declared"][receipt], _total(o.delivery.tokens for o in feed),
                        sum(o.delivery.requests for o in feed), sum(o.delivery.failed_requests for o in feed))

    return resolve_event_window(policies, scope, w.start, w.end, observations, d["coverage"], verify_feed=verify_feed,
                                authority=lambda _policy, o: o.delivery.members, failed_by_outcome=FAILED)


def _require_one_place(cur, w, scope: dict, result) -> None:
    """The same event at another time or in another scope is a contradiction, not a second piece of work.

    Looks at everything stored, so it also finds the other claim in a different hour or billing period.
    """
    keys = [m.event.event_id for m in result.events]
    if not keys:
        return
    args = {**scope, "scope_id": w.policy.scope.scope_id, "ns": w.policy.event_namespace, "keys": keys,
            "a": w.start, "b": w.end}
    cur.execute("""SELECT 1 FROM usage_event_claim c
                   WHERE c.tenant_id = %(tenant_id)s AND c.event_namespace = %(ns)s AND c.event_id = ANY(%(keys)s)
                     AND (c.scope_id <> %(scope_id)s OR c.occurred_at < %(a)s OR c.occurred_at >= %(b)s)
                     AND NOT EXISTS (SELECT 1 FROM usage_observation n WHERE n.supersedes = c.observation_id) LIMIT 1""", args)
    if cur.fetchone():
        raise UsageHold("EVENT_CONFLICT")
    if ROLLUP in w.policy.required_producers:
        cur.execute("""SELECT 1 FROM request_usage WHERE request_id = ANY(%(keys)s) AND tenant_id = %(tenant_id)s
                       AND (ts < %(a)s OR ts >= %(b)s OR app_id <> %(app_id)s OR deployment_id <> %(deployment_id)s
                            OR api_key_id IS DISTINCT FROM %(api_key_id)s OR route_tier IS DISTINCT FROM %(route_tier)s)
                       LIMIT 1""", args)
        if cur.fetchone():
            raise UsageHold("EVENT_CONFLICT")


# ------------------------------------------------------------------ gates
def require_clear(cur, start: dt.datetime, end: dt.datetime, *, tenant_id: str | None = None,
                  deployments: list[str] | None = None) -> None:
    """Stop if a hold touches the tenant or an hour of a deployment whose energy and cost it shares."""
    cur.execute("""
        SELECT h.ts_start, h.tenant_id, h.app_id, h.deployment_id, h.reason FROM usage_hold h
        WHERE h.ts_start >= %(start)s AND h.ts_start < %(end)s
          AND (h.tenant_id = %(tenant)s OR h.deployment_id = ANY(%(deps)s)
               OR EXISTS (SELECT 1 FROM billable_usage_interval b
                          WHERE b.tenant_id = %(tenant)s AND b.deployment_id = h.deployment_id
                            AND b.ts_start >= date_trunc('hour', h.ts_start)
                            AND b.ts_start < date_trunc('hour', h.ts_start) + interval '1 hour'))
        ORDER BY h.tenant_id IS DISTINCT FROM %(tenant)s, h.ts_start, h.app_id""",
                {"start": start, "end": end, "tenant": tenant_id, "deps": deployments or []})
    rows = cur.fetchall()
    if not rows:
        return
    first = rows[0]
    who = first["app_id"] if tenant_id in (None, first["tenant_id"]) else "another tenant of the same deployment"
    raise UnresolvedUsage(f"{len(rows)} usage window(s) are not billable yet, first: {_utc(first['ts_start']):%Y-%m-%d %H:%M} UTC, "
                          f"{first['deployment_id']}, {who}: {first['reason']}. See /api/v1/usage/holds", start, end)


def allocation_is_stale(cur, start: dt.datetime, end: dt.datetime) -> bool:
    """True if energy was shared by other quantities than the current basis holds, or metered but never shared."""
    cur.execute("""
        WITH shared AS (SELECT deployment_id, ts_start, sum(useful_eot) AS eot, count(*) AS racks FROM deployment_energy
                        WHERE ts_start >= %(a)s AND ts_start < %(b)s GROUP BY 1, 2),
        basis AS (SELECT deployment_id, date_trunc('hour', ts_start) AS ts_start, sum(useful_eot) AS eot
                  FROM v_billable_usage_eot WHERE ts_start >= %(a)s AND ts_start < %(b)s + interval '1 hour'
                    AND date_trunc('hour', ts_start) >= %(a)s AND date_trunc('hour', ts_start) < %(b)s GROUP BY 1, 2)
        SELECT 1 FROM shared s LEFT JOIN basis b USING (deployment_id, ts_start)
        WHERE abs(coalesce(s.eot, 0) - coalesce(b.eot, 0)) > 0.01 * s.racks
        UNION ALL
        SELECT 1 FROM basis b WHERE NOT EXISTS (SELECT 1 FROM shared s WHERE (s.deployment_id, s.ts_start) = (b.deployment_id, b.ts_start))
          AND EXISTS (SELECT 1 FROM gpu_assignment ga JOIN gpu g USING (gpu_uuid)
                      JOIN meter m ON m.quantity = 'electric' AND ((m.level = 'node' AND m.node_id = g.node_id)
                                                                   OR (m.level = 'gpu' AND m.gpu_uuid = g.gpu_uuid))
                      JOIN meter_reading r ON r.meter_id = m.meter_id AND r.ts_start >= b.ts_start
                                          AND r.ts_start < b.ts_start + interval '1 hour'
                      WHERE ga.deployment_id = b.deployment_id AND ga.ts_start < b.ts_start + interval '1 hour'
                        AND (ga.ts_end IS NULL OR ga.ts_end > b.ts_start))
        LIMIT 1""", {"a": start, "b": end})
    return cur.fetchone() is not None
