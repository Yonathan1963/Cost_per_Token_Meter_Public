"""Checks a running TEST installation: one line per finding F-01 to F-10 (docs/validation/findings/FINDINGS.md).

It runs inside a pod of the installation and reads this file from standard input, see deploy/lab/README.md:

    python - http://<release>-api    in an API pod: all checks, through the service and the pooler
    python - worker                  in a worker pod: only what its database account must not do
    python - collector               the same in a collector pod

It needs the public demo accounts and leaves its test tenants (check-...) in the database, so it cannot run
against an installation without demo mode. Statements that must be refused are always rolled back.
Only ASCII characters: Windows PowerShell replaces others when it passes the file on.
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor

import psycopg

URL = ""
RUN = dt.datetime.now(dt.timezone.utc).strftime("%m%d%H%M%S")
HOUR = dt.timedelta(hours=1)
DAY = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=40)     # the worker no longer recomputes this day
T0 = dt.datetime.combine(DAY, dt.time(10), dt.timezone.utc)
busy = 0


class Failed(Exception):
    pass


def check(condition, message):
    if not condition:
        raise Failed(message)


def call(method, path, role="finance", expect=200, body=None):
    """Repeats a 503, as every gateway must: the application then saved nothing."""
    global busy
    for attempt in range(6):
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Authorization": f"Bearer demo-{role}-token", "Content-Type": "application/json"}
        request = urllib.request.Request(URL + "/api/v1" + path, method=method, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=90) as r:
                status, text = r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            status, text = e.code, e.read().decode()
        if status != 503 or attempt == 5:
            break
        busy += 1
        time.sleep(2)
    check(status == expect, f"{method} {path} answered {status} instead of {expect}: {text[:200]}")
    try:
        return json.loads(text)
    except ValueError:
        raise Failed(f"{method} {path} did not answer with JSON: {text[:200]}") from None


class World:
    """One tenant with its own deployment. 100 output tokens cost USD 0.10."""

    def __init__(self, name, sources=("gateway",)):
        self.id = f"check-{RUN}-{name}-{uuid.uuid4().hex[:4]}"
        rows = [("deployment", {"deployment_id": self.id, "model_name": "check", "valid_from": "2026-01-01T00:00:00Z"}),
                ("tenant", {"tenant_id": self.id, "name": self.id}),
                ("app", {"app_id": self.id, "tenant_id": self.id, "name": self.id}),
                ("api_key", {"api_key_id": self.id, "app_id": self.id}),
                ("rate_card", {"rate_card_id": "standard", "deployment_id": self.id, "token_class": "output",
                               "price_per_million": 1000, "valid_from": "2026-01-01"})]
        for table, row in rows:
            call("POST", f"/registry/{table}", "operator", body=row)
        for source in sources:
            self.source(source, "confirm")
            self.source(source, "allow", account="demo-gateway")

    def source(self, source, action, **extra):
        call("POST", "/usage/sources", "operator", body={"tenant_id": self.id, "source": source, "action": action,
                                                         "reason": "cluster check", **extra})

    def usage(self, output, requests=2, source="gateway"):
        call("POST", "/ingest/usage", "ingest", body={"records": [{
            "ts_start": T0.isoformat(), "ts_end": (T0 + HOUR).isoformat(), "api_key_id": self.id, "deployment_id": self.id,
            "output": output, "requests": requests, "source": source}]})

    def requests(self, *outputs):
        call("POST", "/ingest/requests", "ingest", body={"requests": [{
            "request_id": f"{self.id}-{i}", "ts": (T0 + dt.timedelta(minutes=5 + i)).isoformat(), "api_key_id": self.id,
            "deployment_id": self.id, "output_tokens": n} for i, n in enumerate(outputs)]})

    def draft(self, days=1, expect=200):
        return call("POST", "/invoices", expect=expect, body={
            "tenant_id": self.id, "period_start": str(DAY - dt.timedelta(days=days - 1)), "period_end": str(DAY + dt.timedelta(days=1))})

    def refused_draft(self, reason, days=1):
        detail = str(self.draft(days, expect=422)["detail"])
        check(reason in detail, f"refused for another reason: {detail}")

    def finalize(self, invoice, expect=200):
        return call("POST", f"/invoices/{invoice}/finalize", expect=expect, body={})

    def final(self, output=100):
        self.usage(output)
        invoice = self.draft()["invoice_id"]
        self.finalize(invoice)
        return invoice


def same(value, expected, what):
    check(abs(float(value) - expected) < 1e-9, f"{what} is {value} instead of {expected}")


def refused(statements, states):
    """Every statement must fail with one of these SQLSTATEs. Nothing is kept, even if one succeeds."""
    with psycopg.connect(os.environ["CTM_DATABASE_URL"], prepare_threshold=None, connect_timeout=15) as conn:
        for statement in statements:
            try:
                conn.execute("SELECT set_config('ctm.role', 'system', true), set_config('ctm.actor', 'cluster-check', true)")
                conn.execute(statement)
            except psycopg.Error as e:
                conn.rollback()
                check(e.sqlstate in states, f"{statement!r} failed with {e.sqlstate}: {str(e).splitlines()[0]}")
            else:
                conn.rollback()
                raise Failed(f"the database accepted {statement!r} (rolled back)")
    return f"{len(statements)} forbidden statements refused"


# ---------------------------------------------------------------------------------------- the findings
def new_source():
    w = World("source", sources=())
    w.usage(100)
    w.refused_draft("CONFIRM")
    w.source("gateway", "confirm")
    same(w.draft()["total"], 0.10, "the invoice after the confirmation")
    return "held until an operator confirms it, then USD 0.10"


def two_feeds():
    w = World("feeds", sources=("gateway", "request_rollup"))
    w.usage(100)
    w.requests(50, 50)
    w.refused_draft("AMBIGUOUS_SOURCES")
    call("POST", "/usage/policies", "operator", body={
        "api_key_id": w.id, "deployment_id": w.id, "mode": "single_source", "primary": "gateway", "feeds": ["request_rollup"],
        "valid_from": T0.isoformat(), "valid_to": (T0 + HOUR).isoformat(), "reason": "cluster check"})
    call("POST", "/ingest/coverage", "ingest", body={"windows": [{
        "ts_start": T0.isoformat(), "ts_end": (T0 + HOUR).isoformat(), "api_key_id": w.id, "deployment_id": w.id, "source": "gateway",
        "evidence_ref": "cluster check", "output": 100, "requests": 2}]})
    same(w.draft()["total"], 0.10, "the invoice")
    return "same 100 tokens twice: held, then USD 0.10 (not 0.20)"


def final_lines():
    w = World("lines")
    invoice = w.final()
    result = refused([f"INSERT INTO invoice_line (invoice_id, line_no, amount) VALUES ('{invoice}', 99, 1)",
                      f"DELETE FROM invoice_line WHERE invoice_id = '{invoice}'",
                      f"UPDATE invoice SET total = 5 WHERE invoice_id = '{invoice}'"], ("CTM02", "P0001"))   # P0001: the older rule
    check(len(call("GET", f"/invoices/{invoice}")["lines"]) == 1, "the lines of the final invoice changed")
    return result


def wrong_total():
    w = World("total")
    w.usage(100)
    invoice = w.draft()["invoice_id"]
    return refused([f"UPDATE invoice SET total = 9, status = 'final', finalized_at = now() WHERE invoice_id = '{invoice}'"], ("CTM02",))


def stale_draft():
    w = World("stale")
    w.usage(100)
    invoice = w.draft()["invoice_id"]
    call("POST", "/registry/rate_card", body={"rate_card_id": "standard", "deployment_id": w.id, "token_class": "output",
                                              "price_per_million": 2000, "valid_from": "2026-01-01"})
    detail = str(w.finalize(invoice, expect=422)["detail"])
    check("create the draft again" in detail, f"refused for another reason: {detail}")
    again = w.draft()
    same(again["total"], 0.20, "the new draft")
    w.finalize(again["invoice_id"])
    return "old draft refused after a price change, new draft USD 0.20 final"


def parallel():
    worlds = [World(f"par{i}") for i in range(6)]
    for w in worlds:
        w.usage(100)
    drafts = [w.draft()["invoice_id"] for w in worlds]
    others = [World(f"feed{i}") for i in range(4)]
    before = busy

    def feed(w):
        for n in range(1, 11):
            w.usage(n)

    def allocate(_):
        for _ in range(3):
            call("POST", "/jobs/allocate", body={"start": str(DAY), "end": str(DAY + dt.timedelta(days=1))})
    with ThreadPoolExecutor(12) as pool:
        jobs = [pool.submit(feed, w) for w in others] + [pool.submit(allocate, i) for i in range(2)]
        jobs += [pool.submit(w.finalize, d) for w, d in zip(worlds, drafts, strict=True)]
        for job in jobs:
            job.result()
    for d in drafts:
        invoice = call("GET", f"/invoices/{d}")
        check(invoice["status"] == "final", f"{d} is not final")
        same(invoice["total"], 0.10, d)
    return f"6 finalizations, 40 deliveries and 6 allocations at once, {busy - before} repeated"


def frozen_trace():
    w = World("trace")
    invoice = w.final()
    w.usage(150, 3)
    call("POST", "/jobs/allocate", body={"start": str(DAY), "end": str(DAY + dt.timedelta(days=1))})
    frozen, live = (call("GET", f"/invoices/{invoice}/trace{q}", "auditor") for q in ("", "?live=true"))
    check(frozen["evidence"]["state"] == "frozen", f"the evidence is {frozen['evidence']['state']}")
    same(frozen["usage_rows"][0]["output_tokens"], 100, "the frozen usage")
    same(live["usage_rows"][0]["output_tokens"], 150, "the live usage")
    return "evidence keeps 100 tokens, live data shows 150"


def evidence():
    w = World("evidence")
    invoice = w.final()
    result = refused([f"INSERT INTO invoice_evidence (invoice_id, content, digest) VALUES ('{invoice}', '{{}}', 'x')",
                      f"UPDATE invoice_evidence SET created_at = now() WHERE invoice_id = '{invoice}'",
                      f"DELETE FROM invoice_evidence WHERE invoice_id = '{invoice}'"], ("CTM05", "42501"))
    v = call("GET", "/audit/verify", "auditor")
    check(v["valid"], f"the audit log is broken at {v['broken_at']}")
    found = v["invoice_evidence"]
    check(found["final"] == found["frozen"], f"invoices without intact evidence: {found}")
    return f"{result}, audit log valid ({v['entries']} entries)"


def overlap():
    w = World("overlap")
    first = w.final()
    w.refused_draft("periods must not overlap", days=2)
    w.usage(150, 3)
    correction = call("POST", f"/invoices/{first}/correction", body={})
    same(correction["total"], 0.05, "the correction")
    w.finalize(correction["invoice_id"])
    return "second invoice refused, correction charges only USD 0.05 more"


FORBIDDEN = ["ALTER TABLE invoice DISABLE TRIGGER ALL", "ALTER TABLE invoice NO FORCE ROW LEVEL SECURITY", "DELETE FROM audit_log",
             "UPDATE audit_log SET actor = 'x'", "SELECT token_sha256 FROM principal", "TRUNCATE invoice_evidence",
             "INSERT INTO billable_usage_interval DEFAULT VALUES", "UPDATE usage_source SET confirmed_at = now()",
             "CREATE TABLE cluster_check (x int)"]


def account(service):
    with psycopg.connect(os.environ["CTM_DATABASE_URL"], prepare_threshold=None, connect_timeout=15) as conn:
        who, = conn.execute("SELECT current_user").fetchone()
    check(who == f"ctm_{service}", f"this pod uses the database account {who}")
    return f"account {who}: {refused(FORBIDDEN, ('42501',))}"


def api_account():
    problem = call("GET", "/audit/verify", "auditor")["database_account"]
    check(problem is None, problem)
    return account("api")


def tenants():
    w = World("tenant")
    invoice = w.final()
    call("GET", f"/invoices/{invoice}", "cs", expect=404)
    call("GET", f"/invoices/{invoice}/trace", "cs", expect=404)
    call("POST", "/invoices", "cs", expect=403, body={"tenant_id": w.id, "period_start": str(DAY), "period_end": str(DAY)})
    return "another tenant does not see the invoice"


def services():
    status = call("GET", "/dashboard")["adapters"]
    check(status["total"] == status["healthy"] == 5, f"{status['healthy']} of {status['total']} adapters delivered in the last 5 minutes")
    done = [j for j in call("GET", "/jobs?limit=500") if j["actor"].startswith("worker") and j["status"] == "ok"]
    check(done, "the worker has not finished a run yet")
    age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(done[0]["finished"])
    check(age < dt.timedelta(minutes=10), f"the last run of the worker is {age} old")
    return "5 of 5 meter adapters deliver, the worker computes"


CHECKS = [("APP", "Collectors and worker", services), ("APP", "Tenants are separated", tenants),
          ("F-01", "New source", new_source), ("F-01", "Two feeds, same work", two_feeds),
          ("F-02", "Lines of a final invoice", final_lines), ("F-03", "Wrong total", wrong_total), ("F-04", "Outdated draft", stale_draft),
          ("F-05", "Parallel work", parallel), ("F-06", "Trace of a final invoice", frozen_trace), ("F-07", "Evidence", evidence),
          ("F-09", "Overlapping periods", overlap), ("F-10", "Database account", api_account)]


def main() -> int:
    global URL
    URL = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else ""
    checks = [("F-10", "Database account", lambda: account(URL))] if URL in ("worker", "collector") else CHECKS
    if not URL:
        print(__doc__)
        return 2
    host = psycopg.conninfo.conninfo_to_dict(os.environ["CTM_DATABASE_URL"]).get("host")
    print(f"Cluster check {RUN}, pod {os.environ.get('HOSTNAME')}, database {host}")
    if checks is CHECKS:
        try:
            with urllib.request.urlopen(URL + "/healthz/ready", timeout=40) as r:
                print(f"API ready: {r.read().decode()}")
        except OSError as e:                                              # without this every check would wait for its own timeout
            print(f"STOP: the API is not ready ({e.read().decode() if isinstance(e, urllib.error.HTTPError) else e})")
            return 1
    passed = 0
    for finding, title, run in checks:
        try:
            result, ok = run(), True
        except Exception as e:                                            # one failure must not hide the other results
            result, ok = str(e) or type(e).__name__, False
        passed += ok
        print(f"{'PASS' if ok else 'FAIL'}  {finding:<4}  {title:<25} {result}", flush=True)
    print(f"RESULT: {passed} of {len(checks)} passed")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
