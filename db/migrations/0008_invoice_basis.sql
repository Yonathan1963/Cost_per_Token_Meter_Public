-- =====================================================================
-- 0008 Invoice basis (F-04): a draft remembers the inputs it was computed
-- from, and becomes final only while they are still the same.
-- Additive. Final invoices are not touched. Drafts from before this
-- migration have no fingerprint and must be created again.
-- =====================================================================

ALTER TABLE invoice ADD COLUMN basis_digest text;

-- Fingerprint of everything an invoice of this tenant and period depends on. One
-- statement, so all inputs come from the same moment. Row IDs and timestamps of the
-- calculation stay out: recomputing the same inputs gives the same fingerprint.
CREATE FUNCTION ctm_invoice_basis(p_tenant text, p_start date, p_end date) RETURNS text
LANGUAGE sql STABLE SET timezone = 'UTC' SET datestyle = 'ISO, YMD' AS $fn$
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
three_part AS (SELECT EXISTS (SELECT 1 FROM contract WHERE tariff = 'three_part') AS yes),
input(kind, content) AS (
    SELECT 'currency', to_jsonb(t) ->> 'currency' FROM tenant t WHERE tenant_id = p_tenant
    UNION ALL SELECT 'contract', c::text FROM contract c
    UNION ALL SELECT 'usage', (ts_start, ts_end, app_id, api_key_id, deployment_id, route_tier, input_tokens, cache_write_tokens,
                               cache_read_tokens, output_tokens, reasoning_tokens, requests, failed_requests, source, basis,
                               policy_id)::text FROM used
    UNION ALL SELECT 'energy', e::text FROM energy e
    UNION ALL SELECT 'reading', (r.meter_id, date_trunc('hour', r.ts_start), count(*), sum(r.energy_kwh))::text
              FROM meter_reading r JOIN meters USING (meter_id), period WHERE r.ts_start >= a AND r.ts_start < b
              GROUP BY r.meter_id, date_trunc('hour', r.ts_start)
    UNION ALL SELECT 'placement', p::text FROM placed p
    UNION ALL (SELECT DISTINCT ON (r.deployment_id, r.token_class) 'price', r::text
               FROM rate_card r JOIN dep USING (deployment_id)
               WHERE r.rate_card_id = coalesce((SELECT rate_card_id FROM contract), 'standard') AND r.valid_from <= p_start
               ORDER BY r.deployment_id, r.token_class, r.valid_from DESC)
    UNION ALL SELECT 'weight', (w.deployment_id, w.valid_from, w.w_input, w.w_cache_write, w.w_cache_read, w.w_output,
                                w.w_reasoning)::text FROM token_weight w JOIN dep USING (deployment_id), period WHERE w.valid_from <= b
    UNION ALL SELECT 'power', p::text FROM power_price p JOIN sites USING (site_id), period, three_part
              WHERE yes AND p.ts_start >= a AND p.ts_start < b
    UNION ALL SELECT 'parameter', (p.key, p.scope, p.valid_from, p.value)::text FROM parameter p, period, three_part
              WHERE (p.key IN ('facility.pue', 'emission.kg_co2_per_kwh', 'billing.days_per_month') OR p.key LIKE 'weight.%'
                     OR (yes AND p.key IN ('price.energy_per_kwh', 'price.grid_per_kwh', 'price.tax_per_kwh')))
                AND (p.scope = 'global' OR p.scope IN (SELECT 'site:' || site_id FROM sites)
                     OR p.scope IN (SELECT 'rack:' || rack_id FROM racks))
                AND p.valid_from <= b
                AND NOT EXISTS (SELECT 1 FROM parameter q WHERE (q.key, q.scope) = (p.key, p.scope)
                                AND q.valid_from > p.valid_from AND q.valid_from <= a))
SELECT 'v1:' || encode(sha256(convert_to(
    p_tenant || ' ' || p_start || ' ' || p_end || ' ' || coalesce(string_agg(h, '' ORDER BY h), ''), 'UTF8')), 'hex')
FROM (SELECT md5(kind || ' ' || coalesce(content, '')) AS h FROM input) x
$fn$;

-- A line that is changed by hand no longer follows from the inputs.
CREATE FUNCTION ctm_invoice_line_edited() RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    UPDATE invoice SET basis_digest = NULL WHERE basis_digest IS NOT NULL
       AND invoice_id IN (CASE WHEN TG_OP <> 'DELETE' THEN NEW.invoice_id END, CASE WHEN TG_OP <> 'INSERT' THEN OLD.invoice_id END);
    RETURN NULL;
END $fn$;
CREATE TRIGGER invoice_line_edited AFTER INSERT OR UPDATE OR DELETE ON invoice_line
    FOR EACH ROW EXECUTE FUNCTION ctm_invoice_line_edited();

CREATE FUNCTION ctm_invoice_basis_guard() RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    IF (NEW.tenant_id, NEW.period_start, NEW.period_end, NEW.currency, NEW.total)
       IS DISTINCT FROM (OLD.tenant_id, OLD.period_start, OLD.period_end, OLD.currency, OLD.total) THEN
        NEW.basis_digest := NULL;                                 -- the same for a header changed by hand
    END IF;
    IF NEW.status = 'final' AND OLD.status IS DISTINCT FROM 'final' THEN
        -- The lock of the audit chain. Whoever changes a price, contract, parameter or placement holds it until the
        -- commit, so such a change is either seen here or happens after the invoice is final.
        PERFORM pg_advisory_xact_lock(424242);
        IF NEW.basis_digest IS DISTINCT FROM ctm_invoice_basis(NEW.tenant_id, NEW.period_start, NEW.period_end) THEN
            RAISE EXCEPTION 'usage, prices or energy changed since draft % was created, or it was edited; create the draft again',
                NEW.invoice_id USING ERRCODE = 'CTM03';
        END IF;
    END IF;
    RETURN NEW;
END $fn$;
-- Triggers run in the order of their names: this one last, the others explain more.
CREATE TRIGGER invoice_zz_basis_guard BEFORE UPDATE ON invoice
    FOR EACH ROW EXECUTE FUNCTION ctm_invoice_basis_guard();

-- A temporary table must not stand in for a real one (see 0007).
DO $$
DECLARE
    path text := (SELECT string_agg(quote_ident(s), ', ') FROM unnest(current_schemas(false)) s);
    fn   text;
BEGIN
    FOREACH fn IN ARRAY ARRAY['ctm_invoice_basis(text, date, date)', 'ctm_invoice_line_edited()', 'ctm_invoice_basis_guard()'] LOOP
        EXECUTE format('ALTER FUNCTION %s SET search_path = %s, pg_temp', fn, path);
    END LOOP;
END $$;
