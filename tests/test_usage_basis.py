"""F-01: work reported by several feeds is billed once or held, never twice (ADR-001, migration 0005).

The IDs in the comments are cases of docs/remediation/regression/F-01/F-01-TEST-MATRIX.md.
"""
import datetime as dt
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

UTC = dt.timezone.utc
HOUR = dt.timedelta(hours=1)
DAY = dt.date(2026, 11, 3)
T10 = dt.datetime(2026, 11, 3, 10, tzinfo=UTC)
NS = "gateway-request"
NIL = {"input": 0, "cache_write": 0, "cache_read": 0, "output": 0, "reasoning": 0}


class World:
    """One tenant with one app and one deployment. Output costs 1000 USD per million tokens."""

    day = DAY

    def __init__(self):
        from fastapi.testclient import TestClient

        from ctm import db, seed
        from ctm.api.main import app
        from ctm.engine import locks
        self.db, self.id = db, uuid.uuid4().hex[:8]
        self.tenant, self.app, self.dep, self.key = (f"{x}-{self.id}" for x in ("t", "a", "d", "k"))
        with db.tx(actor="test") as cur:
            locks.basis(cur)
            cur.execute("INSERT INTO deployment (deployment_id, model_name, valid_from) VALUES (%s, 'm', '2026-01-01')", (self.dep,))
            cur.execute("""INSERT INTO rate_card (rate_card_id, deployment_id, token_class, price_per_million, valid_from)
                           VALUES ('standard', %s, 'output', 1000, '2026-01-01')""", (self.dep,))
            self.add_tenant(cur, self.tenant, self.app, self.key)
            for role in ("operator", "ingest", "auditor", "finance"):
                seed.ensure_principal(cur, f"{role}-{self.id}", role, role, None, f"{role}-{self.id}")
            seed.ensure_principal(cur, f"viewer-{self.id}", "v", "tenant_viewer", self.tenant, f"viewer-{self.id}")
            self.confirm(cur, self.tenant)
        self.client = TestClient(app)

    def confirm(self, cur, tenant, sources=("gateway", "request_rollup")):
        """What an operator does once for each source of a tenant."""
        from ctm.engine import usage_sources
        for source in sources:
            usage_sources.confirm(cur, tenant, source, reason="test")
            cur.execute("INSERT INTO usage_source_account VALUES (%s, %s, %s)", (tenant, source, f"ingest-{self.id}"))

    def add_tenant(self, cur, tenant, app, key):
        cur.execute("INSERT INTO tenant (tenant_id, name) VALUES (%s, %s)", (tenant, tenant))
        cur.execute("INSERT INTO app (app_id, tenant_id, name) VALUES (%s, %s, %s)", (app, tenant, app))
        cur.execute("INSERT INTO api_key (api_key_id, app_id) VALUES (%s, %s)", (key, app))

    def call(self, method, path, role="ingest", expect=200, **body):
        r = self.client.request(method, f"/api/v1{path}", headers={"Authorization": f"Bearer {role}-{self.id}"},
                                **({"json": body} if body else {}))
        assert r.status_code == expect, r.text
        return r.json()

    def scope(self):
        return {"api_key_id": self.key, "deployment_id": self.dep}

    # ------------------------------------------------------------ feeds
    def request(self, rid, minute, output=50, status="ok", start=T10):
        with self.db.tx(actor="test") as cur:
            cur.execute("""INSERT INTO request_usage (request_id, ts, tenant_id, app_id, api_key_id, deployment_id, status,
                                                      output_tokens) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                        (f"{rid}-{self.id}", start + dt.timedelta(minutes=minute), self.tenant, self.app, self.key, self.dep, status,
                         output))

    def aggregate(self, output, requests, source="gateway", start=T10, end=None, expect=200, **extra):
        rec = {"ts_start": start.isoformat(), "ts_end": (end or start + HOUR).isoformat(), "output": output, "requests": requests,
               "source": source, **self.scope(), **extra}
        return self.call("POST", "/ingest/usage", expect=expect, records=[rec])

    def event(self, eid, minute, output=50, status="ok", start=T10):
        ts = start + dt.timedelta(minutes=minute)
        return {"event_id": f"{eid}-{self.id}", "ts": ts.isoformat(), "output": output, "status": status}

    def identified(self, events, record="r1", revision=1, source="gateway", expect=200, **kw):
        return self.aggregate(sum(e["output"] for e in events), len(events), source, expect=expect, record_id=f"{record}-{self.id}",
                              revision=revision, event_namespace=NS, events=events,
                              failed=sum(e["status"] != "ok" for e in events), **kw)

    # ------------------------------------------------------------ decisions
    def policy(self, mode, feeds, start=T10, end=T10 + HOUR, expect=200, **extra):
        return self.call("POST", "/usage/policies", "operator", expect, **{
            "mode": mode, "primary": "gateway", "feeds": feeds, "reason": "test", "valid_from": start.isoformat(),
            "valid_to": end.isoformat() if end else None, "event_namespace": NS if mode == "event_identity" else None,
            **self.scope(), **extra})

    def complete(self, source, output, requests, start=T10, expect=200, **extra):
        return self.call("POST", "/ingest/coverage", expect=expect, windows=[{
            "ts_start": start.isoformat(), "ts_end": (start + HOUR).isoformat(), "source": source, "output": output,
            "requests": requests, "evidence_ref": "test", **self.scope(), **extra}])

    # ------------------------------------------------------------ results
    def invoice(self, tenant=None):
        from ctm.engine import billing
        with self.db.tx(actor="test") as cur:
            return billing.generate(cur, tenant or self.tenant, self.day, self.day + dt.timedelta(days=1))

    def held(self, reason, tenant=None):
        from ctm.engine import allocation
        from ctm.engine.usage_basis import UnresolvedUsage
        with pytest.raises(UnresolvedUsage, match=reason):
            self.invoice(tenant)
        with self.db.tx(actor="test") as cur:
            allocation.allocate(cur, T10 - 10 * HOUR, T10 + 14 * HOUR, actor="test")
        return True

    def basis(self):
        with self.db.tx() as cur:
            cur.execute("SELECT * FROM billable_usage_interval WHERE tenant_id = %s ORDER BY ts_start", (self.tenant,))
            return cur.fetchall()


@pytest.fixture
def w(database):
    return World()


def money(x):
    return pytest.approx(x, abs=1e-9)


# ------------------------------------------------------------------ without a decision: hold instead of a double count
@pytest.mark.parametrize("requests_first", [True, False])
def test_two_feeds_without_policy_are_held_in_any_order(w, requests_first):      # B01 without evidence, E05
    feeds = [lambda: [w.request("a", 5), w.request("b", 15)], lambda: w.aggregate(100, 2)]
    for f in feeds if requests_first else reversed(feeds):
        f()
    w.held("AMBIGUOUS_SOURCES")
    assert w.basis() == []


@pytest.mark.parametrize("aggregate", [(100, 2), (150, 3)])                       # equal or larger totals: neither can tell
def test_overlap_cannot_be_read_from_totals(w, aggregate):
    w.request("a", 5)
    w.request("b", 15)
    w.aggregate(*aggregate)
    w.held("AMBIGUOUS_SOURCES")


def test_minute_feed_and_missing_key_are_still_ambiguous(w):
    w.request("a", 5)
    rec = {"ts_start": T10.isoformat(), "ts_end": (T10 + dt.timedelta(minutes=1)).isoformat(), "output": 50, "requests": 1,
           "tenant_id": w.tenant, "app_id": w.app, "deployment_id": w.dep}
    w.call("POST", "/ingest/usage", records=[rec])
    w.held("AMBIGUOUS_SOURCES")


def test_one_feed_repeating_itself_is_held(w):
    w.aggregate(100, 2)
    w.aggregate(50, 1, end=T10 + dt.timedelta(minutes=30))
    w.held("OVERLAPPING_INTERVALS")


def test_one_feed_and_separate_hours_bill_as_before(w):
    w.request("a", 5)
    w.request("b", 15)
    w.aggregate(100, 2, start=T10 + HOUR)
    assert w.invoice()["total"] == money(0.20)
    assert {b["basis"] for b in w.basis()} == {"sole_source"}


# ------------------------------------------------------------------ single_source
def test_owner_counts_and_mirror_does_not(w):                                    # S01
    w.policy("single_source", ["request_rollup"])
    w.request("a", 5)
    w.request("b", 15)
    w.aggregate(100, 2)
    w.held("OWNER_INCOMPLETE")                                                    # nobody has closed the hour yet
    w.complete("gateway", 100, 2)
    assert w.invoice()["total"] == money(0.10)
    assert [(b["basis"], b["source"]) for b in w.basis()] == [("single_source", "gateway")]


def test_owner_missing_is_not_replaced_by_the_mirror(w):                          # S02, S04
    w.policy("single_source", ["request_rollup"])
    w.request("a", 5)
    w.held("OWNER_INCOMPLETE")
    w.complete("gateway", 0, 0)                                                   # zero is a statement, but the mirror saw work
    w.held("UNVERIFIED_MIRROR")


def test_declared_totals_must_match_and_can_be_withdrawn(w):
    w.policy("single_source", ["request_rollup"])
    w.aggregate(100, 2)
    w.complete("gateway", 150, 3)
    w.held("UNVERIFIED_COVERAGE")
    w.complete("gateway", 100, 2)
    assert w.invoice()["total"] == money(0.10)
    w.complete("gateway", 0, 0, state="invalidated")
    w.held("OWNER_INCOMPLETE")


def test_unknown_producer_under_policy_is_held(w):                               # S06
    w.policy("single_source", ["request_rollup"])
    w.aggregate(100, 2)
    w.aggregate(100, 2, source="other")
    w.complete("gateway", 100, 2)
    w.held("UNAUTHORIZED_PRODUCER")


def test_interval_across_the_policy_window_is_held(w):                            # S07
    w.policy("single_source", ["request_rollup"])
    w.aggregate(100, 2, start=T10 - dt.timedelta(minutes=30))
    w.complete("gateway", 100, 2)
    w.held("AMBIGUOUS_INTERVAL")


def test_request_feed_can_be_the_owner(w):                                        # S01 reversed
    w.policy("single_source", ["gateway"], primary="request_rollup")
    w.request("a", 5)
    w.request("b", 15)
    w.aggregate(100, 2)
    w.complete("request_rollup", 100, 2)
    assert w.invoice()["total"] == money(0.10)
    assert w.basis()[0]["source"] == "request_rollup"


def test_zero_usage_needs_a_confirmation(w):                                      # S03
    w.policy("single_source", ["request_rollup"])
    w.aggregate(100, 2, start=T10 + HOUR)
    w.held("OWNER_INCOMPLETE")
    w.complete("gateway", 0, 0)
    assert w.invoice()["total"] == money(0.10)


def test_overlapping_owner_intervals_are_held(w):                                 # S05
    w.policy("single_source", ["request_rollup"])
    w.aggregate(100, 2)
    w.aggregate(100, 2)                                                           # identical replay
    w.complete("gateway", 100, 2)
    assert w.invoice()["total"] == money(0.10)
    w.aggregate(50, 1, end=T10 + HOUR / 2)
    w.held("OWNER_OVERLAP")


def test_owner_changes_within_the_hour(w):                                        # S07
    half = T10 + HOUR / 2
    with w.db.tx(actor="test") as cur:
        w.confirm(cur, w.tenant, ["other"])
    w.policy("single_source", ["other"], end=half)
    w.policy("single_source", ["gateway"], start=half, primary="other")
    for source, start in (("gateway", T10), ("other", T10), ("gateway", half), ("other", half)):
        w.aggregate(50 if source == "gateway" else 40, 1, source, start=start, end=start + HOUR / 2)
    w.complete("gateway", 50, 1, ts_end=half.isoformat())
    w.complete("other", 40, 1, start=half, ts_end=(T10 + HOUR).isoformat())
    w.held("UNVERIFIED_MIRROR")                                                   # the new mirror saw more than the new owner
    w.aggregate(40, 1, start=half, end=T10 + HOUR)
    assert w.invoice()["total"] == money(0.09)


# ------------------------------------------------------------------ event_identity
@pytest.mark.parametrize("ids,total", [("ab", 0.10), ("bc", 0.15), ("cd", 0.20)])  # E01 same, E02 partial, E03 disjoint
def test_union_of_identified_events(w, ids, total):
    w.policy("event_identity", ["request_rollup"])
    w.request("a", 5)
    w.request("b", 15)
    minutes = {"a": 5, "b": 15, "c": 25, "d": 35}
    w.identified([w.event(i, minutes[i]) for i in ids])
    w.held("FEED_INCOMPLETE")
    w.complete("gateway", 100, 2)
    w.complete("request_rollup", 100, 2)
    inv = w.invoice()
    assert inv["total"] == money(total)
    (b,) = w.basis()
    assert (b["output_tokens"], b["basis"], b["source"]) == (round(total * 1e6 / 1000), "event_identity", "gateway+request_rollup")


def test_repeats_minutes_and_unequal_events(w):                                   # E04, E08, E09, E10
    w.policy("event_identity", ["request_rollup"])
    w.request("b", 15, 80)
    w.request("c", 25, 20)
    w.request("d", 25, 20)                                                        # same time and size as c, but its own work
    for _ in range(2):
        for eid, minute, output in (("a", 5, 50), ("b", 15, 80)):
            start = T10 + dt.timedelta(minutes=minute)
            w.identified([w.event(eid, minute, output)], record=eid, start=start, end=start + dt.timedelta(minutes=1))
    w.complete("gateway", 130, 2)
    w.complete("request_rollup", 120, 3)
    assert [w.invoice()["total"] for _ in range(2)] == [money(0.17)] * 2


def test_two_sessions_send_the_same_events(w):                                    # X06
    w.policy("event_identity", ["request_rollup"])
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: w.identified([w.event("a", 5), w.event("b", 15)]), range(8)))
    w.complete("gateway", 100, 2)
    w.complete("request_rollup", 0, 0)
    assert w.invoice()["total"] == money(0.10)


def test_same_event_with_other_facts_is_held(w):                                  # E06
    w.policy("event_identity", ["request_rollup"])
    w.request("a", 5, 50)
    w.identified([w.event("a", 5, 60)])
    w.complete("gateway", 60, 1)
    w.complete("request_rollup", 50, 1)
    w.held("EVENT_CONFLICT")


def test_aggregate_without_members_is_held(w):                                    # E05, second variant
    w.policy("event_identity", ["request_rollup"])
    w.request("a", 5)
    w.aggregate(50, 1)
    w.complete("gateway", 50, 1)
    w.complete("request_rollup", 50, 1)
    w.held("MISSING_MEMBERSHIP")


def test_replay_correction_and_changed_payload(w):                                # E11
    w.policy("event_identity", ["request_rollup"])
    first = [w.event("a", 5), w.event("b", 15)]
    w.identified(first)
    assert "conflicts" not in w.identified(first)
    w.complete("request_rollup", 0, 0)
    w.complete("gateway", 100, 2)
    assert w.invoice()["total"] == money(0.10)
    w.identified([w.event("a", 5), w.event("b", 15, 70)], revision=2)             # corrected
    w.held("UNVERIFIED_COVERAGE")                                                 # the old statement no longer fits
    w.complete("gateway", 120, 2)
    assert w.invoice()["total"] == money(0.12)
    r = w.identified([w.event("a", 5, 999)], revision=2)                          # same revision, other content
    assert r["accepted"] == 0 and r["conflicts"]
    w.held("DELIVERY_CONFLICT")


def test_event_in_two_hours_is_held_in_both(w):
    w.policy("event_identity", ["request_rollup"], end=T10 + 2 * HOUR)
    w.identified([w.event("a", 5)])
    w.identified([w.event("a", 5, start=T10 + HOUR)], record="r2", start=T10 + HOUR)
    for t in (T10, T10 + HOUR):
        w.complete("gateway", 50, 1, start=t)
        w.complete("request_rollup", 0, 0, start=t)
    w.held("EVENT_CONFLICT")
    assert w.basis() == [] and len(w.call("GET", f"/usage/holds?start={DAY}&end={DAY + dt.timedelta(days=1)}", "viewer")) == 2


def test_failed_events_keep_their_outcome(w):
    w.policy("event_identity", ["request_rollup"])
    w.request("a", 5, status="error")
    w.identified([w.event("a", 5, status="error"), w.event("b", 15)])
    w.complete("gateway", 100, 2, failed=1)
    w.complete("request_rollup", 50, 1, failed=1)
    w.invoice()
    assert (w.basis()[0]["requests"], w.basis()[0]["failed_requests"]) == (2, 1)


# ------------------------------------------------------------------ consumers
def test_hold_stops_other_tenants_of_the_deployment_without_naming_them(w):       # X01
    other = (f"t2-{w.id}", f"a2-{w.id}", f"k2-{w.id}")
    with w.db.tx(actor="test") as cur:
        w.add_tenant(cur, *other)
    with w.db.tx(actor="test") as cur:
        w.confirm(cur, other[0])
    w.request("a", 5)
    w.aggregate(100, 2)
    w.call("POST", "/ingest/usage", records=[{"ts_start": T10.isoformat(), "ts_end": (T10 + HOUR).isoformat(), "output": 100, "requests": 2,
                                              "api_key_id": other[2], "deployment_id": w.dep}])
    w.held("another tenant of the same deployment", tenant=other[0])


def test_draft_is_not_finalized_after_its_basis_changed(w):                       # X07
    from ctm.engine import billing
    from ctm.engine.usage_basis import UnresolvedUsage
    w.aggregate(100, 2)
    draft = w.invoice()["invoice_id"]
    w.aggregate(150, 3)
    with pytest.raises(billing.BillingError, match="changed since draft"), w.db.tx(actor="test") as cur:
        billing.finalize(cur, draft)
    draft = w.invoice()["invoice_id"]
    w.request("a", 5)
    with pytest.raises(UnresolvedUsage, match="AMBIGUOUS_SOURCES"), w.db.tx(actor="test") as cur:
        billing.finalize(cur, draft)
    with w.db.tx() as cur:
        cur.execute("SELECT status FROM invoice WHERE invoice_id = %s", (draft,))
        assert cur.fetchone()["status"] == "draft"


def test_rate_card_is_not_published_from_held_usage(w):                           # X14
    from ctm.engine import costing
    from ctm.engine.usage_basis import UnresolvedUsage
    w.request("a", 5)
    w.aggregate(100, 2)
    w.held("AMBIGUOUS_SOURCES")
    result = {"start": T10.isoformat(), "end": (T10 + HOUR).isoformat(),
              "deployments": [{"deployment_id": w.dep}], "price_list": []}
    with pytest.raises(UnresolvedUsage), w.db.tx(actor="test") as cur:
        costing.publish_rate_card(cur, result, "standard", DAY)


def test_holds_and_basis_are_isolated_by_tenant(w):                                  # X04
    w.request("a", 5)
    w.aggregate(100, 2)
    w.held("AMBIGUOUS_SOURCES")
    other = World()
    period = f"?start={DAY}&end={DAY + dt.timedelta(days=1)}"
    assert {h["tenant_id"] for h in w.call("GET", f"/usage/holds{period}", "viewer")} == {w.tenant}
    assert other.call("GET", f"/usage/holds{period}", "viewer") == []
    with w.db.tx(role="tenant_viewer", tenant_id=w.tenant) as cur:
        with pytest.raises(Exception, match="row-level security"):
            cur.execute("""INSERT INTO usage_hold (ts_start, ts_end, tenant_id, app_id, deployment_id, reason)
                           VALUES (%s, %s, %s, %s, %s, 'x')""", (T10, T10 + HOUR, w.tenant, w.app, w.dep))


def test_finance_bills_through_the_api_and_keeps_the_reasons(w):
    """The finance role alone, without a worker run: a late request is rolled up, and a refusal leaves its holds."""
    period = {"tenant_id": w.tenant, "period_start": str(DAY), "period_end": str(DAY + dt.timedelta(days=1))}
    w.request("a", 5)
    inv = w.call("POST", "/invoices", "finance", **period)
    assert inv["total"] == money(0.05)
    w.aggregate(100, 2)
    assert "AMBIGUOUS_SOURCES" in w.call("POST", f"/invoices/{inv['invoice_id']}/finalize", "finance", 422)["detail"]
    holds = w.call("GET", f"/usage/holds?start={DAY}&end={DAY + dt.timedelta(days=1)}", "finance")
    assert {h["reason"] for h in holds if h["tenant_id"] == w.tenant} == {"AMBIGUOUS_SOURCES"}
    w.policy("single_source", ["request_rollup"])
    w.complete("gateway", 100, 2)
    assert w.call("POST", "/invoices", "finance", **period)["total"] == money(0.10)


# ------------------------------------------------------------------ API rules and upgrade
def test_api_permissions_and_rejections(w):                                         # S06, X05, E07
    w.policy("single_source", ["request_rollup"])
    w.policy("single_source", ["request_rollup"], expect=422)                     # overlapping policy
    w.call("POST", "/usage/policies", "ingest", 403, mode="single_source")
    w.call("GET", "/usage/policies", "viewer", 403)
    assert any(p["app_id"] == w.app and p["feeds"] == ["request_rollup"] for p in w.call("GET", "/usage/policies", "auditor"))
    for source in ("request_rollup", "workbook"):
        w.aggregate(1, 1, source=source, expect=422)
    w.aggregate(1, 1, end=T10 + 25 * HOUR, expect=422)
    w.complete("gateway", 1, 1, start=T10 + 5 * HOUR, expect=422)                 # no policy for this hour
    w.identified([w.event("a", 5)], expect=422, start=T10 + 3 * HOUR)             # member outside its interval


def test_open_policy_can_be_closed(w):
    future = dt.datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + 48 * HOUR
    pid = w.policy("single_source", ["request_rollup"], start=future, end=None)["policy_id"]
    body = {"valid_to": (future + HOUR).isoformat(), "reason": "contract ends"}
    w.call("POST", f"/usage/policies/{pid}/close", "operator", **body)
    w.call("POST", f"/usage/policies/{pid}/close", "operator", 404, **body)      # closed once, not open any more
    w.call("POST", "/usage/policies/999999999/close", "operator", 404, **body)


def test_upgrade_judges_existing_history(w):                                       # X10, legacy data
    """The last statement of migration 0005 on data that was stored before it."""
    w.aggregate(100, 2, start=T10 + 2 * HOUR)
    w.request("a", 5)
    w.aggregate(100, 2)
    from ctm.engine.rollup import rollup_requests
    with w.db.tx(actor="test") as cur:
        rollup_requests(cur, T10, T10 + HOUR)
        cur.execute("SELECT ctm_basis_rebuild('-infinity', 'infinity')")
        cur.execute("SELECT reason, count(*) AS n FROM usage_hold WHERE tenant_id = %s GROUP BY 1", (w.tenant,))
        assert cur.fetchall() == [{"reason": "AMBIGUOUS_SOURCES", "n": 1}]
    assert [b["ts_start"] for b in w.basis()] == [T10 + 2 * HOUR]
