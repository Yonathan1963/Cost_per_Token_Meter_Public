-- =====================================================================
-- 0011 Frozen evidence (F-06, F-07): when an invoice becomes final, the
-- database itself stores what it was computed from. Nobody can hand in,
-- change or delete this evidence, and every reader can check it.
-- Additive. Invoices that are already final get no evidence: the live data
-- of today cannot prove what counted then.
-- =====================================================================

-- ---------- inputs ---------------------------------------------------------
-- Everything an invoice depends on, one row each. The fingerprint of a draft (0008) and
-- the evidence of a final invoice both come from here, so they cannot drift apart.
CREATE FUNCTION ctm_invoice_inputs(p_tenant text, p_start date, p_end date) RETURNS TABLE (kind text, content jsonb)
LANGUAGE sql STABLE SET timezone = 'UTC' AS $fn$
WITH period AS (
    SELECT p_start::timestamp AT TIME ZONE 'UTC' AS a, p_end::timestamp AT TIME ZONE 'UTC' AS b),
contract AS (
    SELECT * FROM tenant_contract WHERE tenant_id = p_tenant AND valid_from <= p_start ORDER BY valid_from DESC LIMIT 1),
used AS (
    SELECT u.* FROM billable_usage_interval u, period WHERE u.tenant_id = p_tenant AND u.ts_start >= a AND u.ts_start < b),
dep AS (SELECT DISTINCT deployment_id FROM used),
placed AS (
    SELECT ga.gpu_uuid, ga.deployment_id, ga.ts_start, ga.ts_end, n.rack_id
    FROM gpu_assignment ga JOIN dep USING (deployment_id) JOIN gpu g USING (gpu_uuid) JOIN node n USING (node_id), period
    WHERE ga.ts_start < b AND (ga.ts_end IS NULL OR ga.ts_end > a)),
energy AS (SELECT de.* FROM deployment_energy de JOIN dep USING (deployment_id), period WHERE de.ts_start >= a AND de.ts_start < b),
racks AS (SELECT rack_id FROM placed UNION SELECT rack_id FROM energy),
sites AS (SELECT DISTINCT site_id FROM rack JOIN racks USING (rack_id)),
-- the meters behind the energy and the PUE of these racks
meters AS (
    SELECT m.meter_id FROM meter m LEFT JOIN gpu g USING (gpu_uuid) LEFT JOIN node n ON n.node_id = coalesce(m.node_id, g.node_id)
    LEFT JOIN rack r ON r.rack_id = m.rack_id
    WHERE m.quantity = 'electric' AND (coalesce(m.rack_id, n.rack_id) IN (SELECT rack_id FROM racks)
       OR (m.level = 'facility' AND m.site_id IN (SELECT site_id FROM sites))
       OR (m.level = 'rack' AND r.site_id IN (SELECT site_id FROM sites)))),
three_part AS (SELECT EXISTS (SELECT 1 FROM contract WHERE tariff = 'three_part') AS yes)
SELECT 'currency', to_jsonb(currency) FROM tenant WHERE tenant_id = p_tenant
UNION ALL SELECT 'contract', to_jsonb(c) FROM contract c
UNION ALL SELECT 'usage', to_jsonb(u) - 'billable_id' - 'usage_id' FROM used u
UNION ALL SELECT 'energy', to_jsonb(e) FROM energy e
UNION ALL SELECT 'reading', jsonb_build_object('meter_id', r.meter_id, 'hour', date_trunc('hour', r.ts_start), 'quality', r.quality,
                                               'intervals', count(*), 'energy_kwh', sum(r.energy_kwh))
          FROM meter_reading r JOIN meters USING (meter_id), period WHERE r.ts_start >= a AND r.ts_start < b
          GROUP BY r.meter_id, date_trunc('hour', r.ts_start), r.quality
UNION ALL SELECT 'placement', to_jsonb(p) FROM placed p
UNION ALL (SELECT DISTINCT ON (r.deployment_id, r.token_class) 'price', to_jsonb(r)
           FROM rate_card r JOIN dep USING (deployment_id)
           WHERE r.rate_card_id = coalesce((SELECT rate_card_id FROM contract), 'standard') AND r.valid_from <= p_start
           ORDER BY r.deployment_id, r.token_class, r.valid_from DESC)
UNION ALL SELECT 'weight', to_jsonb(w) - 'method' FROM token_weight w JOIN dep USING (deployment_id), period WHERE w.valid_from <= b
UNION ALL SELECT 'power', to_jsonb(p) FROM power_price p JOIN sites USING (site_id), period, three_part
          WHERE yes AND p.ts_start >= a AND p.ts_start < b
UNION ALL SELECT 'parameter', jsonb_build_object('key', p.key, 'scope', p.scope, 'valid_from', p.valid_from, 'value', p.value)
          FROM parameter p, period, three_part
          WHERE (p.key IN ('facility.pue', 'emission.kg_co2_per_kwh', 'billing.days_per_month') OR p.key LIKE 'weight.%'
                 OR (yes AND p.key IN ('price.energy_per_kwh', 'price.grid_per_kwh', 'price.tax_per_kwh')))
            AND (p.scope = 'global' OR p.scope IN (SELECT 'site:' || site_id FROM sites)
                 OR p.scope IN (SELECT 'rack:' || rack_id FROM racks))
            AND p.valid_from <= b
            AND NOT EXISTS (SELECT 1 FROM parameter q WHERE (q.key, q.scope) = (p.key, p.scope)
                            AND q.valid_from > p.valid_from AND q.valid_from <= a)
$fn$;

CREATE FUNCTION ctm_sha256(p text) RETURNS text LANGUAGE sql IMMUTABLE AS
$$ SELECT encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;

CREATE FUNCTION ctm_invoice_fingerprint(p_tenant text, p_start date, p_end date, p_hashes text[]) RETURNS text
LANGUAGE sql STABLE SET datestyle = 'ISO, YMD' AS
$$ SELECT 'v2:' || ctm_sha256(concat_ws(' ', p_tenant, p_start, p_end, array_to_string(p_hashes, ''))) $$;

CREATE OR REPLACE FUNCTION ctm_invoice_basis(p_tenant text, p_start date, p_end date) RETURNS text LANGUAGE sql STABLE AS $fn$
SELECT ctm_invoice_fingerprint(p_tenant, p_start, p_end, array_agg(h ORDER BY h))
FROM (SELECT md5(kind || ' ' || content::text) AS h FROM ctm_invoice_inputs(p_tenant, p_start, p_end)) x
$fn$;

-- ---------- evidence -------------------------------------------------------
CREATE TABLE invoice_evidence (
    invoice_id text PRIMARY KEY REFERENCES invoice,
    content    jsonb NOT NULL,           -- format 1: invoice, lines, inputs; usage per hour, readings per meter
    digest     text NOT NULL,            -- SHA-256 of content::text, also in the audit chain
    created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE invoice_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoice_evidence FORCE ROW LEVEL SECURITY;
CREATE POLICY evidence_read ON invoice_evidence FOR SELECT USING (ctm_is_global()
    OR EXISTS (SELECT 1 FROM invoice i WHERE i.invoice_id = invoice_evidence.invoice_id AND i.tenant_id = ctm_tenant()));
CREATE POLICY evidence_write ON invoice_evidence FOR INSERT WITH CHECK (ctm_is_global());
REVOKE ALL ON invoice_evidence FROM PUBLIC;
CREATE INDEX audit_log_evidence ON audit_log ((new_row ->> 'invoice_id')) WHERE entity = 'invoice_evidence';

-- Only the finalization below may write: there, this trigger runs inside another trigger.
CREATE FUNCTION ctm_invoice_evidence_guard() RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    IF TG_OP <> 'INSERT' OR pg_trigger_depth() < 2 THEN
        RAISE EXCEPTION 'the evidence of an invoice is written once, when it becomes final, and never changes' USING ERRCODE = 'CTM05';
    END IF;
    RETURN NULL;
END $fn$;
CREATE TRIGGER invoice_evidence_guard BEFORE INSERT OR UPDATE OR DELETE OR TRUNCATE ON invoice_evidence
    FOR EACH STATEMENT EXECUTE FUNCTION ctm_invoice_evidence_guard();

CREATE FUNCTION ctm_invoice_lines(p_invoice text) RETURNS jsonb LANGUAGE sql STABLE AS $fn$
SELECT coalesce(jsonb_agg(jsonb_build_object('line_no', line_no, 'line_type', line_type, 'deployment_id', deployment_id, 'app_id', app_id,
    'token_class', token_class, 'quantity', quantity, 'unit_price_per_million', unit_price_per_million, 'amount', amount,
    'info_kwh', info_kwh, 'info_co2_kg', info_co2_kg, 'description', description) ORDER BY line_no), '[]')
FROM invoice_line WHERE invoice_id = p_invoice
$fn$;

-- Replaces the last check of 0008: compare and freeze in one statement, so that both see the same inputs.
CREATE FUNCTION ctm_invoice_freeze() RETURNS trigger LANGUAGE plpgsql SET timezone = 'UTC' AS $fn$
DECLARE
    fingerprint text;
    evidence    jsonb;
    hash        text;
BEGIN
    WITH i AS MATERIALIZED (SELECT kind, content FROM ctm_invoice_inputs(NEW.tenant_id, NEW.period_start, NEW.period_end)),
    usage_hour AS (
        SELECT date_trunc('hour', u.ts_start) AS ts_start, date_trunc('hour', u.ts_start) + interval '1 hour' AS ts_end,
               u.app_id, u.api_key_id, u.deployment_id, u.route_tier, u.source, u.basis, u.policy_id, count(*) AS intervals,
               sum(u.input_tokens) AS input_tokens, sum(u.cache_write_tokens) AS cache_write_tokens,
               sum(u.cache_read_tokens) AS cache_read_tokens, sum(u.output_tokens) AS output_tokens,
               sum(u.reasoning_tokens) AS reasoning_tokens, sum(u.requests) AS requests, sum(u.failed_requests) AS failed_requests
        FROM i CROSS JOIN LATERAL jsonb_populate_record(NULL::billable_usage_interval, i.content) u
        WHERE i.kind = 'usage' GROUP BY 1, 2, 3, 4, 5, 6, 7, 8, 9),
    reading AS (
        SELECT m.meter_id, m.meter_point, m.level, i.content ->> 'quality' AS quality, sum((i.content ->> 'intervals')::bigint) AS intervals,
               sum((i.content ->> 'energy_kwh')::numeric) AS energy_kwh
        FROM i JOIN meter m ON m.meter_id = i.content ->> 'meter_id' WHERE i.kind = 'reading' GROUP BY 1, 2, 3, 4),
    part(name, content) AS (
        SELECT kind, jsonb_agg(content ORDER BY content) FROM i WHERE kind NOT IN ('usage', 'reading') GROUP BY kind
        UNION ALL SELECT 'usage', jsonb_agg(to_jsonb(u) ORDER BY u.ts_start, to_jsonb(u)) FROM usage_hour u
        UNION ALL SELECT 'reading', jsonb_agg(to_jsonb(r) ORDER BY r.meter_point, r.meter_id, r.quality) FROM reading r)
    SELECT (SELECT ctm_invoice_fingerprint(NEW.tenant_id, NEW.period_start, NEW.period_end,
                                           array_agg(md5(kind || ' ' || content::text) ORDER BY md5(kind || ' ' || content::text))) FROM i),
           jsonb_build_object('format', 1, 'invoice', to_jsonb(NEW), 'lines', ctm_invoice_lines(NEW.invoice_id),
                              'inputs', (SELECT jsonb_object_agg(name, coalesce(content, '[]')) FROM part))
    INTO fingerprint, evidence;

    IF NEW.basis_digest IS DISTINCT FROM fingerprint THEN
        RAISE EXCEPTION 'usage, prices or energy changed since draft % was created, or it was edited; create the draft again',
            NEW.invoice_id USING ERRCODE = 'CTM03';
    END IF;
    -- A second opinion that does not trust the fingerprint: the quantities on the lines are those of the usage.
    IF EXISTS (
        SELECT 1 FROM (
            SELECT deployment_id, token_class, sum(quantity) AS q FROM invoice_line
            WHERE invoice_id = NEW.invoice_id AND line_type = 'usage' GROUP BY 1, 2) l
        FULL JOIN (
            SELECT u.deployment_id, c.token_class, sum(c.n) AS q
            FROM jsonb_to_recordset(evidence -> 'inputs' -> 'usage') u(deployment_id text, input_tokens numeric, cache_write_tokens numeric,
                                                                       cache_read_tokens numeric, output_tokens numeric, reasoning_tokens numeric)
            CROSS JOIN LATERAL (VALUES ('input', input_tokens), ('cache_write', cache_write_tokens), ('cache_read', cache_read_tokens),
                                       ('output', output_tokens), ('reasoning', reasoning_tokens)) c(token_class, n)
            GROUP BY 1, 2) b USING (deployment_id, token_class)
        WHERE coalesce(l.q, 0) <> coalesce(b.q, 0))
    THEN
        RAISE EXCEPTION 'the quantities of draft % are not those of the usage; create the draft again', NEW.invoice_id USING ERRCODE = 'CTM03';
    END IF;

    hash := ctm_sha256(evidence::text);
    INSERT INTO invoice_evidence (invoice_id, content, digest) VALUES (NEW.invoice_id, evidence, hash);
    PERFORM ctm_audit_append('FREEZE', 'invoice_evidence', NULL, jsonb_build_object('invoice_id', NEW.invoice_id, 'digest', hash));
    RETURN NULL;
END $fn$;
CREATE TRIGGER invoice_freeze AFTER UPDATE ON invoice FOR EACH ROW
    WHEN (NEW.status = 'final' AND OLD.status IS DISTINCT FROM 'final') EXECUTE FUNCTION ctm_invoice_freeze();

CREATE OR REPLACE FUNCTION ctm_invoice_basis_guard() RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    IF (NEW.tenant_id, NEW.period_start, NEW.period_end, NEW.currency, NEW.total)
       IS DISTINCT FROM (OLD.tenant_id, OLD.period_start, OLD.period_end, OLD.currency, OLD.total) THEN
        NEW.basis_digest := NULL;                                 -- edited by hand; ctm_invoice_freeze refuses it
    END IF;
    RETURN NEW;
END $fn$;

-- NULL: the evidence is complete and unchanged. Otherwise the reason why it cannot be used.
CREATE FUNCTION ctm_invoice_evidence_problem(p_invoice text) RETURNS text LANGUAGE plpgsql STABLE SET timezone = 'UTC' AS $fn$
DECLARE
    e      invoice_evidence;
    logged text[] := (SELECT array_agg(new_row ->> 'digest') FROM audit_log
                      WHERE entity = 'invoice_evidence' AND new_row ->> 'invoice_id' = p_invoice);
    inv    jsonb := (SELECT to_jsonb(i) FROM invoice i WHERE invoice_id = p_invoice);
BEGIN
    SELECT * INTO e FROM invoice_evidence WHERE invoice_id = p_invoice;
    RETURN CASE
        WHEN e.invoice_id IS NULL AND logged IS NULL THEN 'missing'     -- final before this migration
        WHEN e.invoice_id IS NULL THEN 'the evidence was removed'
        WHEN e.digest <> ctm_sha256(e.content::text) THEN 'the content does not match its digest'
        WHEN e.content -> 'format' IS DISTINCT FROM '1' THEN 'unknown format'
        WHEN NOT inv @> (e.content -> 'invoice') THEN 'the invoice differs from its evidence'
        WHEN e.content -> 'lines' IS DISTINCT FROM ctm_invoice_lines(p_invoice) THEN 'the lines differ from the evidence'
        WHEN logged IS DISTINCT FROM ARRAY[e.digest] THEN 'the audit log does not confirm the evidence' END;
END $fn$;

-- A temporary table must not stand in for a real one (see 0007).
DO $$
DECLARE
    path text := (SELECT string_agg(quote_ident(s), ', ') FROM unnest(current_schemas(false)) s);
    fn   text;
BEGIN
    FOREACH fn IN ARRAY ARRAY['ctm_invoice_inputs(text, date, date)', 'ctm_invoice_fingerprint(text, date, date, text[])',
                              'ctm_invoice_basis(text, date, date)', 'ctm_invoice_lines(text)', 'ctm_invoice_freeze()',
                              'ctm_invoice_evidence_problem(text)', 'ctm_invoice_basis_guard()'] LOOP
        EXECUTE format('ALTER FUNCTION %s SET search_path = %s, pg_temp', fn, path);
    END LOOP;
END $$;
