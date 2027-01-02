-- =====================================================================
-- 0006 Usage settlement (F-01): notice late evidence, guard finalization in
-- the database, keep contradicting deliveries of single requests.
-- Additive. Final invoices are not touched.
-- =====================================================================

-- Evidence that arrived after the billing basis of its hour was built.
-- Append-only for writers, so concurrent feeds never wait for each other.
-- resolve() removes the rows it has seen; a row that is left means "not judged".
CREATE TABLE usage_change (
    change_id     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    hour          timestamptz NOT NULL,
    tenant_id     text NOT NULL,
    deployment_id text NOT NULL
);
CREATE INDEX usage_change_hour ON usage_change (hour);

-- The same request_id with other content. The stored request stays; its hour is
-- held until an operator keeps it or replaces it.
CREATE TABLE usage_request_conflict (
    conflict_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_id    text NOT NULL REFERENCES request_usage,
    ts            timestamptz NOT NULL,
    tenant_id     text NOT NULL REFERENCES tenant,
    app_id        text NOT NULL REFERENCES app,
    api_key_id    text REFERENCES api_key,
    deployment_id text NOT NULL REFERENCES deployment,
    route_tier    text,
    claimed       jsonb NOT NULL,           -- metering fields of the second delivery
    received_at   timestamptz NOT NULL DEFAULT now(),
    decision      text CHECK (decision IN ('keep', 'replace')),
    decided_by    text,
    decided_at    timestamptz,
    reason        text,
    CHECK ((decision IS NULL) = (decided_at IS NULL)),
    CHECK (decision IS NULL OR btrim(coalesce(reason, '')) <> ''),
    UNIQUE (request_id, claimed)
);

ALTER TABLE usage_change ENABLE ROW LEVEL SECURITY;
ALTER TABLE usage_change FORCE ROW LEVEL SECURITY;
CREATE POLICY change_append ON usage_change FOR INSERT WITH CHECK (true);
CREATE POLICY change_read   ON usage_change FOR SELECT USING (ctm_is_global());
CREATE POLICY change_settle ON usage_change FOR DELETE USING (ctm_role() IN ('system', 'operator', 'finance'));
ALTER TABLE usage_request_conflict ENABLE ROW LEVEL SECURITY;
ALTER TABLE usage_request_conflict FORCE ROW LEVEL SECURITY;
CREATE POLICY registry_read  ON usage_request_conflict FOR SELECT USING (ctm_is_global());
CREATE POLICY registry_write ON usage_request_conflict USING (ctm_role() = 'system') WITH CHECK (ctm_role() = 'system');
REVOKE ALL ON usage_change, usage_request_conflict FROM PUBLIC;

-- ---------- record changes ---------------------------------------------
-- request_rollup rows are derived from request_usage, which records them.
CREATE FUNCTION ctm_change_interval() RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    INSERT INTO usage_change (hour, tenant_id, deployment_id)
    SELECT DISTINCT h, tenant_id, deployment_id FROM changed,
           generate_series(date_trunc('hour', ts_start), ts_end - interval '1 microsecond', interval '1 hour') h
    WHERE source <> 'request_rollup';
    RETURN NULL;
END $fn$;
CREATE FUNCTION ctm_change_request() RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    INSERT INTO usage_change (hour, tenant_id, deployment_id)
    SELECT DISTINCT date_trunc('hour', ts), tenant_id, deployment_id FROM changed;
    RETURN NULL;
END $fn$;
CREATE FUNCTION ctm_change_scope_window() RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    INSERT INTO usage_change (hour, tenant_id, deployment_id)
    SELECT DISTINCT h, s.tenant_id, s.deployment_id FROM changed c JOIN usage_scope s USING (scope_id),
           generate_series(date_trunc('hour', c.ts_start), c.ts_end - interval '1 microsecond', interval '1 hour') h;
    RETURN NULL;
END $fn$;
CREATE FUNCTION ctm_change_observation_conflict() RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    INSERT INTO usage_change (hour, tenant_id, deployment_id)
    SELECT DISTINCT date_trunc('hour', o.ts_start), s.tenant_id, s.deployment_id
    FROM changed c JOIN usage_observation o USING (observation_id) JOIN usage_scope s ON s.scope_id = o.scope_id;
    RETURN NULL;
END $fn$;
-- A policy can be open ended: only hours that hold usage of its scope need a new decision.
CREATE FUNCTION ctm_change_policy() RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    INSERT INTO usage_change (hour, tenant_id, deployment_id)
    SELECT DISTINCT date_trunc('hour', u.ts_start), s.tenant_id, s.deployment_id
    FROM changed c JOIN usage_scope s USING (scope_id)
    JOIN usage_interval u ON u.tenant_id = s.tenant_id AND u.app_id = s.app_id AND u.deployment_id = s.deployment_id
                         AND u.api_key_id IS NOT DISTINCT FROM s.api_key_id AND u.route_tier IS NOT DISTINCT FROM s.route_tier
                         AND u.ts_end > c.valid_from AND u.ts_start < coalesce(c.valid_to, 'infinity');
    RETURN NULL;
END $fn$;

DO $$
DECLARE r record;
BEGIN
    FOR r IN SELECT * FROM (VALUES
        ('usage_interval', 'INSERT', 'ctm_change_interval'), ('usage_interval', 'UPDATE', 'ctm_change_interval'),
        ('usage_interval', 'DELETE', 'ctm_change_interval'),
        ('request_usage', 'INSERT', 'ctm_change_request'), ('request_usage', 'UPDATE', 'ctm_change_request'),
        ('request_usage', 'DELETE', 'ctm_change_request'),
        ('usage_request_conflict', 'INSERT', 'ctm_change_request'), ('usage_request_conflict', 'UPDATE', 'ctm_change_request'),
        ('usage_observation', 'INSERT', 'ctm_change_scope_window'), ('usage_coverage', 'INSERT', 'ctm_change_scope_window'),
        ('usage_observation_conflict', 'INSERT', 'ctm_change_observation_conflict'),
        ('usage_source_policy', 'INSERT', 'ctm_change_policy')) v(t, op, fn)
    LOOP
        EXECUTE format('CREATE TRIGGER %I AFTER %s ON %I REFERENCING %s TABLE AS changed FOR EACH STATEMENT EXECUTE FUNCTION %I()',
                       'usage_change_' || lower(r.op), r.op, r.t, CASE r.op WHEN 'DELETE' THEN 'OLD' ELSE 'NEW' END, r.fn);
    END LOOP;
END $$;

-- ---------- finalization ------------------------------------------------
-- The application checks first and explains more. This holds for direct SQL too.
CREATE FUNCTION ctm_invoice_usage_guard() RETURNS trigger LANGUAGE plpgsql AS $fn$
DECLARE
    a timestamptz := NEW.period_start::timestamp AT TIME ZONE 'UTC';
    b timestamptz := NEW.period_end::timestamp AT TIME ZONE 'UTC';
BEGIN
    IF NEW.status IS DISTINCT FROM 'final' OR (TG_OP = 'UPDATE' AND OLD.status = 'final') THEN
        RETURN NEW;
    END IF;
    IF NOT ctm_is_global() THEN
        RAISE EXCEPTION 'role % may not finalize an invoice', ctm_role() USING ERRCODE = 'CTM01';
    END IF;
    IF EXISTS (
        WITH open AS (
            SELECT date_trunc('hour', ts_start) AS hour, tenant_id, deployment_id FROM usage_hold WHERE ts_start >= a AND ts_start < b
            UNION ALL
            SELECT hour, tenant_id, deployment_id FROM usage_change WHERE hour >= a AND hour < b)
        SELECT 1 FROM open o WHERE o.tenant_id = NEW.tenant_id OR EXISTS (
            SELECT 1 FROM billable_usage_interval u WHERE u.tenant_id = NEW.tenant_id AND u.deployment_id = o.deployment_id
              AND u.ts_start >= o.hour AND u.ts_start < o.hour + interval '1 hour'))
    THEN
        RAISE EXCEPTION 'invoice % cannot be final: usage of its period is held or not judged yet', NEW.invoice_id
            USING ERRCODE = 'CTM01';
    END IF;
    RETURN NEW;
END $fn$;
CREATE TRIGGER invoice_usage_guard BEFORE INSERT OR UPDATE ON invoice
    FOR EACH ROW EXECUTE FUNCTION ctm_invoice_usage_guard();
