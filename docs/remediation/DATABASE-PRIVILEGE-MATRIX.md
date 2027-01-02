# F-01 database privilege matrix

FIX-02.3D.22E | 2026-12-19 | Proposed implementation requirements

Basis: `2e4b6df70edc582a420e005cff72f62a9584568b` and
[ADR-003](decisions/ADR-003-database-role-separation-and-trusted-execution.md).
This document records observed operations and proposes permission boundaries.
No grants, provisioning, migration or deployment are authorized.

## Evidence and limits

D.22A identified 167 SQL call sites across 41 Python files. D.22B reviewed
24 flagged sites. D.22C inspected API checks. D.22D inspected the migrated
PostgreSQL 16.16 catalog in an isolated schema and verified rollback.
These checks do not prove effective permissions for separate service logins.
Dynamic statements, indirect calls and column sets need execution tests.

## Current registry gates

[API registry](../../src/ctm/api/main.py), lines 147-281. Each row describes
the list and upsert gates. DELETE requires operator and all key fields for
all 19 tables. A gate does not guarantee that the database accepts the change.

- G = operator, finance, auditor
- H = G plus tenant_admin and tenant_viewer
- O = operator
- F = operator and finance
- T = operator and tenant_admin

| Tables | List | Upsert | RLS |
| --- | --- | --- | --- |
| site, rack, node, gpu, gpu_assignment, meter, adapter_instance | G | O | Off |
| cost_pool, power_price, pue_reading | G | F | Off |
| deployment, characteristic_def | H | O | Off |
| token_weight, rate_card | H | F | Off |
| tenant | H | O | Forced |
| app, api_key, route_policy | H | T | Forced |
| tenant_contract | H | F | Forced |

The 14 tables without RLS require explicit review of shared data and field
visibility. Check list filters, metadata, input columns and RETURNING output
independently. Never expose a newly added column automatically. Review the
table-only column cache before sharing metadata across permission contexts.

The five forced-RLS tables have permissive policies addressed to PUBLIC.
That designation describes policy applicability. It does not grant SQL rights.

| Tables | Observed policy behavior |
| --- | --- |
| tenant, app | Global or matching tenant for existing rows. Additional ingest SELECT. The new-row check also includes ingest. |
| tenant_contract | Global or matching tenant for existing rows. The new-row check also includes ingest. |
| api_key | Global, ingest or matching tenant through app. |
| route_policy | Global or matching tenant through app. |

For the last two ALL policies, USING also supplies the omitted WITH CHECK.
Test old and new parent links independently. The current Principal.tx maps
ingest to system. Test the actual API context as well as a literal ingest
context. Never treat a client-supplied tenant or CTM setting as authority.

## Target role matrix

R = scoped read, I = insert, U = update, D = delete. These letters describe
operations required by a path. A controlled operation must pass through a
reviewed interface without giving its caller unrestricted table rights.
Deny unlisted access pending review. Each workload needs connection and
schema usage only where required. Restrict trusted schema creation to owners.

| Role | Required work | Exclusions |
| --- | --- | --- |
| ctm_owner | NOLOGIN owner of managed schema, tables, sequences, views and routines | No application session or service membership |
| ctm_migrator | Dedicated job, explicit owner authority for reviewed DDL, migration lock, schema_migrations R/I | No serving credentials or runtime pool |
| ctm_runtime | Scoped registry and reporting R, controlled API writes listed below | No raw authorization history, token export, grant administration or DDL |
| ctm_usage_writer | Controlled exact-pair authorization, receipt and evidence submission | No grant mutation, self-approval, unrestricted history DML or billing |
| ctm_grant_admin | Controlled binding creation, grant issue and one reasoned revocation | No usage submission, SQL role management or history deletion |
| ctm_worker | Scheduled rollup, allocation and quality operations within assigned windows | No principal or grant management, invoice issuance or raw history rewrite |
| ctm_collector | Meter ingestion, lease handling and bounded assignment maintenance | No usage, finance, grant or general registry administration |

Service roles must lack owner escalation, BYPASSRLS, administrative role
options, blanket table grants and TRUNCATE. Keep login mappings separate
from application roles. An operator identity does not confer database admin.

## Operation-level requirements

| Path | Observed or required dependencies | Target restriction |
| --- | --- | --- |
| Runtime readiness and metadata | schema_migrations R, information_schema.columns | Return required version and permitted metadata only |
| Authentication and principals | principal lookup, I and disable U | Narrow verifier, no general hash reads. Operator-only management with audit and principal locking |
| Registry | List R, upsert U or existence R then I, RETURNING, keyed D, characteristic_def R | Apply the gates above and explicit per-table field lists. Deny tenant moves and unauthorized parent changes |
| Parameters, alerts and reporting | parameter R/I, alert R/U, job_run R, meter and adapter status R, audit_log R | Scope by endpoint. Limit acknowledgment fields and audit projections |
| Ingestion | Legacy request_usage I and usage_interval I/U, api_key and app R | Transition to the trusted writer. No blanket legacy write permission for runtime |
| Writer and grant administration | principal, usage_scope, usage_producer, usage_producer_binding and usage_producer_grant lookup and locks | Separate submit and administer operations. Admin binding I and grant I/revocation U only through the approved path |
| Evidence | usage_observation, usage_observation_conflict, usage_event, usage_event_claim and usage_observation_authorization | Controlled append and replay lookup. Require exact attribution. Keep coverage and resolution mutations disabled until an authorized producer is specified |
| Worker rollup | request_usage R, usage_interval D/I | Restrict replacement to derived rows in the selected window. Preserve original evidence |
| Allocation | meter_reading, meter, rack, node, gpu, gpu_assignment, v_usage_eot R. pue_reading I/U/R, deployment_energy D/I, job_run I/U, audit append | Worker job or finance-gated invocation. No general worker credentials in API |
| Quality and leases | meter, meter_reading, node, pue_reading R, alert I/U, advisory locks | Dedicated worker session for leadership. Verify unlock on failure |
| Collector | adapter_instance and meter R, meter_counter_state locked R/I/U, meter_reading I, adapter_status I/U, gpu_assignment R/U/I | Scope by assigned resource, restrict updated fields and isolate lease connections |
| Costing and publication | rack, power_price, deployment_energy, pue_reading, meter, meter_reading, gpu, gpu_assignment, node, cost_pool, deployment, v_usage_energy, token_weight R. rate_card I/U | Finance-gated publication with current inputs |
| Invoice and trace | tenant, tenant_contract, usage_interval, v_usage_energy, rate_card, token_weight, power_price, deployment_energy, rack, gpu, node, meter, meter_reading, invoice and invoice_line R | Finance-gated generation and finalization. Current draft D/I and invoice U need controlled state checks. No general deletion of issued records |
| Workbook and seed | Import rebuilds meter and usage rows, writes registry data and invokes allocation. Seed includes principal bootstrap and meter_reading COPY FROM STDIN | Separate reviewed internal paths. Finance gates import and G gates export. Keep bootstrap credentials out of runtime |

## Indirect permissions and activation gates

1. Both v_usage_eot and v_usage_energy use security_invoker. Resolve their
   underlying relations, policy lookups and function calls recursively.
   Test each approved projection and direct base-table denial where required.
   Use a controlled interface if invoker access would expose excess data.
2. Review INSERT defaults for the observed sequences below. Determine identity
   versus explicit nextval per column before granting any sequence privilege.
   Do not grant blanket UPDATE or setval. Test COPY, UPSERT, RETURNING and
   locking statements under each actual login.
3. Audit triggers include registry writes, principal, invoice, parameter,
   usage_producer_binding and usage_producer_grant. The catalog did not list
   pue_reading under ctm_audit_trigger. Verify required audit coverage.
   Test ctm_audit_append and trigger execution without allowing forged log
   entries or direct audit history mutation. Review PUBLIC EXECUTE separately.
4. Verify invoice guards, policy-end guards, immutable history and grant
   lifecycle triggers. Keep migration 0004 default deny until approved
   interfaces and policies pass positive and negative tests.
5. Exercise two tenants, spoofed context, pooled reuse, concurrent disable
   and revocation, unauthorized mixed batches and rollback. Follow
   [ADR-002](decisions/ADR-002-usage-producer-authorization.md) and
   [M04-05 through M04-10](MIGRATION-0004-DESIGN.md). Check service secrets,
   pooler mappings and direct connections independently.
6. Preserve migrations 0001-0004 and historical evidence. Re-run the 141-test
   baseline separately. F-01 remains open pending end-to-end acceptance.

| Observed sequence | Consumer to verify |
| --- | --- |
| alert_alert_id_seq | Quality alerts |
| audit_log_audit_id_seq | Trusted audit append |
| job_run_run_id_seq | Allocation and import |
| usage_interval_usage_id_seq | Legacy import, ingestion and rollup |
| usage_observation_observation_id_seq | Observation submission |
| usage_observation_conflict_conflict_id_seq | Conflict retention |
| usage_binding_id_seq | Binding administration |
| usage_resolution_resolution_id_seq | Resolution path pending approval |
| usage_scope_scope_id_seq | Scope provisioning pending approval |
| usage_source_policy_policy_id_seq | Policy provisioning pending approval |

PostgreSQL 16 references: [CREATE VIEW](https://www.postgresql.org/docs/16/sql-createview.html)
and [CREATE POLICY](https://www.postgresql.org/docs/16/sql-createpolicy.html).
