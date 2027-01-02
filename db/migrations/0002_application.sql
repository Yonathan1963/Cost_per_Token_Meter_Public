-- =====================================================================
-- 0002 Application layer on top of the article schema v1.3
--   * versioned parameters (FR-05)
--   * extensible characterization of models and non-AI tools (tiers T0-T4)
--   * meter registry extensions (meter points M1..M6, adapters, counter state)
--   * aggregated usage records (gateway exports, workbook import)
--   * tenant contracts and principals (multi-tenancy, RLS)
--   * immutable, hash-chained audit log and job log (NFR-06)
-- All changes are additive ("expand" step), so the previous release keeps
-- working during a rolling update.
-- =====================================================================

-- ---------- Helper functions for tenant context ----------------------
-- The API sets these per transaction: SET LOCAL ctm.role / ctm.tenant_id / ctm.actor
CREATE OR REPLACE FUNCTION ctm_role() RETURNS text LANGUAGE sql STABLE AS
$$ SELECT coalesce(nullif(current_setting('ctm.role', true), ''), 'none') $$;

CREATE OR REPLACE FUNCTION ctm_tenant() RETURNS text LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('ctm.tenant_id', true), '') $$;

CREATE OR REPLACE FUNCTION ctm_actor() RETURNS text LANGUAGE sql STABLE AS
$$ SELECT coalesce(nullif(current_setting('ctm.actor', true), ''), current_user) $$;

-- Roles that see all tenants
CREATE OR REPLACE FUNCTION ctm_is_global() RETURNS boolean LANGUAGE sql STABLE AS
$$ SELECT ctm_role() IN ('system', 'operator', 'finance', 'auditor') $$;

-- ---------- 1. Versioned parameters ------------------------------------
-- Every value the calculation uses, with a scope and a valid-from date.
-- Never updated: a change is a new row (FR-05).
CREATE TABLE parameter (
    key          text        NOT NULL,          -- e.g. 'price.energy_per_kwh'
    scope        text        NOT NULL DEFAULT 'global',  -- 'global', 'site:FRA1', 'rack:FRA1-H2-R07'
    valid_from   timestamptz NOT NULL,
    value        numeric,
    text_value   text,
    unit         text,
    note         text,
    created_by   text        NOT NULL DEFAULT ctm_actor(),
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (key, scope, valid_from)
);

-- ---------- 2. Characterization of models and non-AI tools ------------
-- A deployment is anything that answers requests: LLM, SLM, tree model, rules engine,
-- cache, SQL lookup, search, calculator. Tier T0..T4 follows Table 13 of the article.
ALTER TABLE deployment ADD COLUMN IF NOT EXISTS tier        text CHECK (tier IN ('T0','T1','T2','T3','T4'));
ALTER TABLE deployment ADD COLUMN IF NOT EXISTS kind        text;  -- free text, see characteristic_def.applies_to_kinds
ALTER TABLE deployment ADD COLUMN IF NOT EXISTS description text;
ALTER TABLE deployment ADD COLUMN IF NOT EXISTS attributes  jsonb NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE app        ADD COLUMN IF NOT EXISTS attributes  jsonb NOT NULL DEFAULT '{}'::jsonb;

-- Definitions of characteristics. Add a row and the UI shows a new field,
-- the API validates it. No code change, no migration.
CREATE TABLE characteristic_def (
    key              text PRIMARY KEY,            -- e.g. 'context_window'
    entity           text NOT NULL DEFAULT 'deployment'
                     CHECK (entity IN ('deployment','app','meter','node','gpu')),
    label_en         text NOT NULL,
    label_de         text,
    datatype         text NOT NULL CHECK (datatype IN ('number','integer','text','boolean','enum')),
    unit             text,
    enum_values      text[],
    applies_to_kinds text[],                      -- NULL = all kinds
    required         boolean NOT NULL DEFAULT false,
    description      text,
    sort_order       int NOT NULL DEFAULT 100
);

-- ---------- 3. Meter registry extensions ------------------------------
ALTER TABLE meter ADD COLUMN IF NOT EXISTS name            text;
ALTER TABLE meter ADD COLUMN IF NOT EXISTS meter_point     text
      CHECK (meter_point IN ('M1','M2a','M2','M3','M4','M5','M6'));  -- M6 = MT, heat meter
ALTER TABLE meter ADD COLUMN IF NOT EXISTS parent_meter_id text REFERENCES meter;
ALTER TABLE meter ADD COLUMN IF NOT EXISTS feed            text;      -- 'A','B'
ALTER TABLE meter ADD COLUMN IF NOT EXISTS adapter_id      text;      -- which adapter instance reads it
ALTER TABLE meter ADD COLUMN IF NOT EXISTS source_ref      text;      -- Redfish URI, OID, register, metric label
ALTER TABLE meter ADD COLUMN IF NOT EXISTS valid_from      timestamptz NOT NULL DEFAULT '2000-01-01';
ALTER TABLE meter ADD COLUMN IF NOT EXISTS valid_to        timestamptz;
ALTER TABLE meter ADD COLUMN IF NOT EXISTS attributes      jsonb NOT NULL DEFAULT '{}'::jsonb;

CREATE INDEX IF NOT EXISTS meter_reading_ts_idx ON meter_reading (ts_start);

-- Adapter instances: one per device group and protocol (see docs/en/adapters.md)
CREATE TABLE adapter_instance (
    adapter_id   text PRIMARY KEY,
    adapter_type text NOT NULL,                 -- registry key, e.g. 'redfish', 'dcgm', 'modbus', 'snmp', 'sim'
    name         text,
    config       jsonb NOT NULL DEFAULT '{}'::jsonb,
    interval_s   int   NOT NULL DEFAULT 60 CHECK (interval_s >= 1),
    enabled      boolean NOT NULL DEFAULT true,
    created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE adapter_status (
    adapter_id     text PRIMARY KEY REFERENCES adapter_instance ON DELETE CASCADE,
    owner          text,                        -- pod that holds the lease
    last_run       timestamptz,
    last_ok        timestamptz,
    last_error     text,
    samples_total  bigint NOT NULL DEFAULT 0
);

-- Last cumulative counter per meter, so that a collector fail-over continues without a gap
CREATE TABLE meter_counter_state (
    meter_id     text PRIMARY KEY REFERENCES meter,
    ts           timestamptz NOT NULL,
    counter_kwh  numeric(18,6),
    power_w      numeric(12,2)
);

-- ---------- 4. Aggregated usage (M5) ----------------------------------
-- Gateways often export per-minute or per-hour aggregates. The workbook does too.
-- Per-request rows in request_usage are rolled up into this table by the worker.
CREATE TABLE usage_interval (
    usage_id           bigserial PRIMARY KEY,
    ts_start           timestamptz NOT NULL,
    ts_end             timestamptz NOT NULL,
    tenant_id          text NOT NULL REFERENCES tenant,
    app_id             text NOT NULL REFERENCES app,
    api_key_id         text REFERENCES api_key,
    deployment_id      text NOT NULL REFERENCES deployment,
    route_tier         text CHECK (route_tier IN ('T0','T1','T2','T3','T4')),
    input_tokens       bigint NOT NULL DEFAULT 0,
    cache_write_tokens bigint NOT NULL DEFAULT 0,
    cache_read_tokens  bigint NOT NULL DEFAULT 0,
    output_tokens      bigint NOT NULL DEFAULT 0,
    reasoning_tokens   bigint NOT NULL DEFAULT 0,
    requests           bigint NOT NULL DEFAULT 0,
    failed_requests    bigint NOT NULL DEFAULT 0,
    source             text NOT NULL DEFAULT 'gateway',  -- 'gateway','request_rollup','workbook','simulator'
    CHECK (ts_end > ts_start),
    CHECK (failed_requests <= requests)
);
CREATE UNIQUE INDEX usage_interval_natural_key ON usage_interval
    (ts_start, ts_end, deployment_id, app_id, api_key_id, route_tier, source) NULLS NOT DISTINCT;
CREATE INDEX usage_interval_dep_ts ON usage_interval (deployment_id, ts_start);
CREATE INDEX usage_interval_tenant_ts ON usage_interval (tenant_id, ts_start);

-- ---------- 5. Tenants, contracts, principals -------------------------
ALTER TABLE tenant ADD COLUMN IF NOT EXISTS currency text NOT NULL DEFAULT 'USD';

CREATE TABLE tenant_contract (
    tenant_id                  text NOT NULL REFERENCES tenant,
    valid_from                 date NOT NULL,
    tariff                     text NOT NULL DEFAULT 'token' CHECK (tariff IN ('token','three_part')),
    reserved_gpus              numeric(8,2) NOT NULL DEFAULT 0,      -- capacity part of the three-part tariff
    capacity_fee_per_gpu_month numeric(12,2) NOT NULL DEFAULT 0,
    base_energy_price_per_kwh  numeric(10,6),                       -- energy adjustment reference
    rate_card_id               text NOT NULL DEFAULT 'standard',
    PRIMARY KEY (tenant_id, valid_from)
);

CREATE TABLE principal (
    principal_id  text PRIMARY KEY,
    name          text NOT NULL,
    role          text NOT NULL CHECK (role IN ('operator','finance','auditor','tenant_admin','tenant_viewer','ingest')),
    tenant_id     text REFERENCES tenant,
    token_sha256  text UNIQUE NOT NULL,          -- only the hash of the bearer token is stored
    disabled      boolean NOT NULL DEFAULT false,
    created_at    timestamptz NOT NULL DEFAULT now(),
    CHECK (role NOT IN ('tenant_admin','tenant_viewer') OR tenant_id IS NOT NULL)
);

-- ---------- 6. Invoices: line types for the three-part tariff ---------
ALTER TABLE invoice      ADD COLUMN IF NOT EXISTS currency     text NOT NULL DEFAULT 'USD';
ALTER TABLE invoice      ADD COLUMN IF NOT EXISTS total        numeric(14,2);
ALTER TABLE invoice      ADD COLUMN IF NOT EXISTS created_at   timestamptz NOT NULL DEFAULT now();
ALTER TABLE invoice      ADD COLUMN IF NOT EXISTS finalized_at timestamptz;
ALTER TABLE invoice      ADD COLUMN IF NOT EXISTS calc_run_id  bigint;
ALTER TABLE invoice_line ADD COLUMN IF NOT EXISTS line_type    text NOT NULL DEFAULT 'usage'
      CHECK (line_type IN ('usage','capacity','energy_adjustment'));
ALTER TABLE invoice_line ADD COLUMN IF NOT EXISTS description  text;

-- A final invoice can't be changed any more
CREATE OR REPLACE FUNCTION ctm_invoice_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_TABLE_NAME = 'invoice' THEN
        IF OLD.status = 'final' THEN
            RAISE EXCEPTION 'invoice % is final and cannot be changed', OLD.invoice_id;
        END IF;
    ELSE
        IF EXISTS (SELECT 1 FROM invoice i WHERE i.invoice_id = OLD.invoice_id AND i.status = 'final') THEN
            RAISE EXCEPTION 'invoice % is final and its lines cannot be changed', OLD.invoice_id;
        END IF;
    END IF;
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END $$;
CREATE TRIGGER invoice_guard BEFORE UPDATE OR DELETE ON invoice
    FOR EACH ROW EXECUTE FUNCTION ctm_invoice_guard();
CREATE TRIGGER invoice_line_guard BEFORE UPDATE OR DELETE ON invoice_line
    FOR EACH ROW EXECUTE FUNCTION ctm_invoice_guard();

-- ---------- 7. Jobs, alerts -------------------------------------------
CREATE TABLE job_run (
    run_id     bigserial PRIMARY KEY,
    job        text NOT NULL,                    -- 'allocate','pue','rollup','quality','cost','invoice','import'
    started    timestamptz NOT NULL DEFAULT now(),
    finished   timestamptz,
    status     text NOT NULL DEFAULT 'running' CHECK (status IN ('running','ok','failed')),
    actor      text NOT NULL DEFAULT ctm_actor(),
    params     jsonb,
    result     jsonb
);

CREATE TABLE alert (
    alert_id     bigserial PRIMARY KEY,
    ts           timestamptz NOT NULL DEFAULT now(),
    kind         text NOT NULL,                  -- 'meter_gap','coverage','facility_gap','adapter'
    severity     text NOT NULL DEFAULT 'warning' CHECK (severity IN ('info','warning','critical')),
    entity       text,
    day          date,
    message      text NOT NULL,
    acknowledged boolean NOT NULL DEFAULT false,
    UNIQUE (kind, entity, day)
);

-- ---------- 8. Immutable, hash-chained audit log (NFR-06) -------------
CREATE TABLE audit_log (
    audit_id   bigserial PRIMARY KEY,
    ts         timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor      text NOT NULL,
    action     text NOT NULL,                    -- INSERT, UPDATE, DELETE, or a job name
    entity     text NOT NULL,
    old_row    jsonb,
    new_row    jsonb,
    prev_hash  text,
    hash       text NOT NULL
);

CREATE OR REPLACE FUNCTION ctm_audit_append(p_action text, p_entity text, p_old jsonb, p_new jsonb)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    v_prev text;
    v_ts   timestamptz := clock_timestamp();
    v_actor text := ctm_actor();
BEGIN
    -- serialize writers so that the chain has no forks
    PERFORM pg_advisory_xact_lock(424242);
    SELECT hash INTO v_prev FROM audit_log ORDER BY audit_id DESC LIMIT 1;
    INSERT INTO audit_log (ts, actor, action, entity, old_row, new_row, prev_hash, hash)
    VALUES (v_ts, v_actor, p_action, p_entity, p_old, p_new, v_prev,
            encode(sha256(convert_to(coalesce(v_prev,'') || '|' || to_char(v_ts AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US') || '|' || v_actor || '|' ||
                   p_action || '|' || p_entity || '|' || coalesce(p_old::text,'') || '|' ||
                   coalesce(p_new::text,''), 'UTF8')), 'hex'));
END $$;

CREATE OR REPLACE FUNCTION ctm_audit_trigger() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    v_old jsonb := CASE WHEN TG_OP IN ('UPDATE','DELETE') THEN to_jsonb(OLD) - 'token_sha256' END;
    v_new jsonb := CASE WHEN TG_OP IN ('INSERT','UPDATE') THEN to_jsonb(NEW) - 'token_sha256' END;
BEGIN
    PERFORM ctm_audit_append(TG_OP, TG_TABLE_NAME, v_old, v_new);
    RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION ctm_audit_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only';
END $$;
CREATE TRIGGER audit_log_immutable BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION ctm_audit_immutable();

DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['parameter','token_weight','power_price','cost_pool','rate_card','deployment',
                             'characteristic_def','route_policy','tenant','tenant_contract','app','api_key',
                             'meter','adapter_instance','principal','invoice','site','rack','node','gpu',
                             'gpu_assignment']
    LOOP
        EXECUTE format('CREATE TRIGGER %I AFTER INSERT OR UPDATE OR DELETE ON %I
                        FOR EACH ROW EXECUTE FUNCTION ctm_audit_trigger()', t || '_audit', t);
    END LOOP;
END $$;

-- ---------- 9. Row-level security (NFR-05) ----------------------------
-- Global roles see everything; tenant roles only rows of their tenant.
-- FORCE makes the policies apply to the table owner too.
DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['tenant','app','request_usage','usage_interval','invoice','tenant_contract']
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (ctm_is_global() OR tenant_id = ctm_tenant())
                        WITH CHECK (ctm_is_global() OR ctm_role() = ''ingest'' OR tenant_id = ctm_tenant())', t);
    END LOOP;
END $$;
-- ingest principals (gateways) may write usage of any tenant, but read none
CREATE POLICY ingest_write ON usage_interval FOR INSERT WITH CHECK (ctm_role() = 'ingest');
CREATE POLICY ingest_write ON request_usage  FOR INSERT WITH CHECK (ctm_role() = 'ingest');

ALTER TABLE api_key ENABLE ROW LEVEL SECURITY;
ALTER TABLE api_key FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON api_key USING (ctm_is_global() OR ctm_role() = 'ingest'
    OR EXISTS (SELECT 1 FROM app a WHERE a.app_id = api_key.app_id AND a.tenant_id = ctm_tenant()));

ALTER TABLE invoice_line ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoice_line FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON invoice_line USING (ctm_is_global()
    OR EXISTS (SELECT 1 FROM invoice i WHERE i.invoice_id = invoice_line.invoice_id AND i.tenant_id = ctm_tenant()));

ALTER TABLE route_policy ENABLE ROW LEVEL SECURITY;
ALTER TABLE route_policy FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON route_policy USING (ctm_is_global()
    OR EXISTS (SELECT 1 FROM app a WHERE a.app_id = route_policy.app_id AND a.tenant_id = ctm_tenant()));

-- The ingest role must resolve api keys -> app -> tenant, and see the tenant/app ids
CREATE POLICY ingest_read ON app    FOR SELECT USING (ctm_role() = 'ingest');
CREATE POLICY ingest_read ON tenant FOR SELECT USING (ctm_role() = 'ingest');

-- Views of the article schema run with the rights of the caller, so RLS applies (PG 15+)
ALTER VIEW v_request_eot          SET (security_invoker = true);
ALTER VIEW v_request_energy       SET (security_invoker = true);
ALTER VIEW v_kpi_deployment_daily SET (security_invoker = true);
ALTER VIEW v_tenant_app_monthly   SET (security_invoker = true);
ALTER VIEW v_meter_gap_daily      SET (security_invoker = true);
ALTER VIEW v_router_input_hourly  SET (security_invoker = true);
ALTER VIEW v_route_mix_daily      SET (security_invoker = true);

-- ---------- 10. Views on aggregated usage -----------------------------
-- EOT per usage row with the weights valid at its start; useful = share of successful requests
-- (the workbook rule: EOT x (1 - failed / requests)).
CREATE VIEW v_usage_eot WITH (security_invoker = true) AS
SELECT u.*,
       ( u.input_tokens       * w.w_input
       + u.cache_write_tokens * w.w_cache_write
       + u.cache_read_tokens  * w.w_cache_read
       + u.output_tokens      * w.w_output
       + u.reasoning_tokens   * w.w_reasoning ) AS eot,
       CASE WHEN u.requests = 0 THEN 0 ELSE
       ( u.input_tokens       * w.w_input
       + u.cache_write_tokens * w.w_cache_write
       + u.cache_read_tokens  * w.w_cache_read
       + u.output_tokens      * w.w_output
       + u.reasoning_tokens   * w.w_reasoning ) * (1 - u.failed_requests::numeric / u.requests) END AS useful_eot
FROM usage_interval u
LEFT JOIN LATERAL (
    SELECT tw.* FROM token_weight tw
    WHERE tw.deployment_id = u.deployment_id AND tw.valid_from <= u.ts_start
    ORDER BY tw.valid_from DESC LIMIT 1
) w0 ON true
CROSS JOIN LATERAL (
    SELECT coalesce(w0.w_input, 0.20) AS w_input, coalesce(w0.w_cache_write, 0.25) AS w_cache_write,
           coalesce(w0.w_cache_read, 0.02) AS w_cache_read, coalesce(w0.w_output, 1.0) AS w_output,
           coalesce(w0.w_reasoning, 1.0) AS w_reasoning
) w;

-- Facility energy per usage row: the deployment's facility kWh of that hour, shared by useful EOT
CREATE VIEW v_usage_energy WITH (security_invoker = true) AS
WITH de AS (
    SELECT deployment_id, ts_start, sum(facility_kwh) AS facility_kwh, sum(useful_eot) AS useful_eot
    FROM deployment_energy GROUP BY 1, 2
)
SELECT e.usage_id, e.ts_start, e.tenant_id, e.app_id, e.api_key_id, e.deployment_id, e.route_tier,
       e.requests, e.failed_requests, e.eot, e.useful_eot,
       CASE WHEN de.useful_eot > 0 THEN de.facility_kwh * e.useful_eot / de.useful_eot ELSE 0 END AS facility_kwh
FROM v_usage_eot e
LEFT JOIN de ON de.deployment_id = e.deployment_id AND de.ts_start = date_trunc('hour', e.ts_start);
