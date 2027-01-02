"""One database account per service (F-10).

The owner of the tables can switch off triggers and row-level security. Only `ctm migrate` and `ctm seed` use the
owner; API, worker and collector get their own account with the rights listed here. The platform creates the
accounts (docs/en/operations.md). `ctm migrate` sets their rights after every run, so a new table needs an entry here.
"""
from __future__ import annotations

import logging

from psycopg import sql

from .config import settings

log = logging.getLogger("ctm.accounts")

REGISTRY = """site rack node gpu gpu_assignment meter adapter_instance cost_pool power_price pue_reading deployment
              characteristic_def token_weight rate_card tenant app api_key route_policy tenant_contract"""
# what judges and bills usage reads, in the API and in the worker. Only the functions of migration 0014 write the basis.
BASIS = {
    "SELECT": """request_usage usage_interval billable_usage_interval usage_hold usage_change usage_request_conflict usage_source
                 usage_scope usage_producer usage_source_policy usage_policy_feed usage_observation usage_observation_conflict
                 usage_event usage_event_claim usage_coverage usage_resolution v_billable_usage_eot v_billable_usage_energy
                 invoice invoice_line""",
}
ALLOCATION = {
    "SELECT": "deployment_energy job_run parameter alert",
    "INSERT": "deployment_energy pue_reading job_run audit_log alert",
    "UPDATE": "pue_reading job_run alert",
    "DELETE": "deployment_energy",
}


def _merge(*parts: dict[str, str]) -> dict[str, set[str]]:
    return {right: {t for p in parts for t in p.get(right, "").split()} for right in ("SELECT", "INSERT", "UPDATE", "DELETE")}


RIGHTS = {
    "api": _merge(BASIS, ALLOCATION, {
        "SELECT": f"""{REGISTRY} schema_migrations audit_log meter_reading meter_counter_state adapter_status invoice_evidence
                      rate_card_source usage_source_account""",
        "INSERT": f"""{REGISTRY} meter_reading parameter request_usage invoice invoice_line invoice_evidence rate_card_source
                      usage_interval usage_scope usage_producer usage_observation usage_observation_conflict usage_event
                      usage_event_claim usage_coverage usage_request_conflict""",
        "UPDATE": f"{REGISTRY} usage_interval invoice rate_card_source",
        "DELETE": f"{REGISTRY} meter_reading usage_interval invoice invoice_line",
    }),
    "worker": _merge(BASIS, ALLOCATION, {
        "SELECT": """schema_migrations rack node gpu gpu_assignment meter meter_reading pue_reading deployment cost_pool power_price
                     token_weight rate_card rate_card_source""",
        "UPDATE": "rate_card_source",
    }),
    "collector": _merge({
        "SELECT": "schema_migrations adapter_instance meter meter_reading meter_counter_state adapter_status gpu_assignment",
        "INSERT": "meter_reading meter_counter_state adapter_status gpu_assignment audit_log",
        "UPDATE": "meter_counter_state adapter_status gpu_assignment",
    }),
}
JUDGE = ("ctm_basis_begin", "ctm_basis_resolve", "ctm_rollup_requests")
FUNCTIONS = {  # they run with the rights of the owner and check what they do (migration 0014)
    "api": (*JUDGE, "ctm_authenticate", "ctm_first_operator", "ctm_principal_create", "ctm_principal_disable", "ctm_source_claim",
            "ctm_source_confirm", "ctm_source_account", "ctm_policy_add", "ctm_policy_close", "ctm_request_conflict_decide"),
    "worker": JUDGE,
}
AUDIT_CHAIN = ("audit_id", "hash")  # who writes audit entries must read the last hash, but not the entries themselves
COLUMNS = {"api": {"principal": ("principal_id", "name", "role", "tenant_id", "disabled", "created_at")},  # not the token hash
           "worker": {"audit_log": AUDIT_CHAIN}, "collector": {"audit_log": AUDIT_CHAIN}}
UNUSED = {"shadow_eval", "usage_resolution_input",  # no code uses them
          "usage_producer_binding", "usage_producer_grant", "usage_observation_authorization"}  # migration 0004


def name(service: str) -> str:
    return settings.db_account_prefix + service


def apply(conn) -> list[str]:
    """Give the existing service accounts exactly the listed rights. Returns the accounts that do not exist."""
    schema = conn.execute("SELECT current_schema() AS s").fetchone()["s"]
    database = sql.Identifier(conn.info.dbname)
    known = {r["rolname"] for r in conn.execute("SELECT rolname FROM pg_roles WHERE rolname = ANY(%s)", ([name(s) for s in RIGHTS],))}
    with conn.transaction():
        for service, rights in RIGHTS.items():
            if name(service) not in known:
                continue
            role, where = sql.Identifier(name(service)), sql.Identifier(schema)
            for kind in ("TABLES", "SEQUENCES", "FUNCTIONS"):
                conn.execute(sql.SQL("REVOKE ALL ON ALL {} IN SCHEMA {} FROM {}").format(sql.SQL(kind), where, role))
            # CloudNativePG lets nobody but the owner connect to the database
            conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(database, role))
            conn.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(where, role))
            for right, tables in rights.items():
                if tables:
                    conn.execute(sql.SQL("GRANT {} ON {} TO {}").format(
                        sql.SQL(right), sql.SQL(", ").join(sql.Identifier(schema, t) for t in sorted(tables)), role))
            for table, columns in COLUMNS[service].items():
                conn.execute(sql.SQL("GRANT SELECT ({}) ON {} TO {}").format(
                    sql.SQL(", ").join(map(sql.Identifier, columns)), sql.Identifier(schema, table), role))
            sequences = conn.execute("""SELECT s.relname FROM pg_class s JOIN pg_depend d ON d.objid = s.oid AND d.deptype = 'a'
                                        JOIN pg_class t ON t.oid = d.refobjid
                                        WHERE s.relkind = 'S' AND t.relname = ANY(%s)
                                          AND s.relnamespace = current_schema()::regnamespace""",
                                     (sorted(rights["INSERT"]),)).fetchall()
            for r in sequences:
                conn.execute(sql.SQL("GRANT USAGE ON SEQUENCE {} TO {}").format(sql.Identifier(schema, r["relname"]), role))
            for f in FUNCTIONS.get(service, ()):
                conn.execute(sql.SQL("GRANT EXECUTE ON FUNCTION {} TO {}").format(sql.Identifier(schema, f), role))
    missing = [name(s) for s in RIGHTS if name(s) not in known]
    if missing and settings.db_accounts_required:
        raise RuntimeError(f"database accounts are missing: {', '.join(missing)}")
    if missing:
        log.warning("database accounts %s do not exist: these services can only use the owner account (F-10)", ", ".join(missing))
    return missing


def problem(cur) -> str | None:
    """Why the database rules do not bind the account of this connection. None if they do."""
    cur.execute("""SELECT current_user AS who, r.rolsuper OR r.rolbypassrls AS super,
                          pg_has_role(current_user, (SELECT relowner FROM pg_class WHERE oid = to_regclass('invoice')), 'MEMBER') AS owner
                   FROM pg_roles r WHERE r.rolname = current_user""")
    r = cur.fetchone()
    if r["super"]:
        return f"the database account {r['who']} is a superuser or bypasses row-level security"
    if r["owner"]:
        return f"the database account {r['who']} owns the tables and can switch off their rules (F-10)"
    return None


def warn(service: str) -> None:
    """At the start of a service. Never stops it: installations with one account keep working."""
    from . import db
    try:
        with db.tx(actor=service) as cur:
            found = problem(cur)
    except Exception:
        log.exception("could not check the database account")
        return
    if found:
        log.warning("%s; use a separate account for the %s", found, service)
