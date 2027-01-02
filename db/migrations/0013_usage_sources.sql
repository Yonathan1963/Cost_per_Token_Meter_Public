-- =====================================================================
-- 0013 Usage sources (F-01, S06 and limit 5): a source is a name under which
-- usage of a tenant arrives. A new one is held until an operator confirms it,
-- and only its own accounts may send under its name.
-- Everything that delivered before this migration stays confirmed. All ingest
-- accounts that exist now may go on sending for it. No result changes.
-- =====================================================================
CREATE TABLE usage_source (
    tenant_id    text NOT NULL REFERENCES tenant,
    source       text NOT NULL CHECK (btrim(source) <> ''),
    first_seen   timestamptz NOT NULL DEFAULT now(),
    confirmed_at timestamptz,
    confirmed_by text,
    reason       text,
    PRIMARY KEY (tenant_id, source),
    CHECK (confirmed_at IS NULL OR (btrim(coalesce(confirmed_by, '')) <> '' AND btrim(coalesce(reason, '')) <> ''))
);
CREATE TABLE usage_source_account (
    tenant_id    text NOT NULL,
    source       text NOT NULL,
    principal_id text NOT NULL REFERENCES principal ON DELETE CASCADE,
    PRIMARY KEY (tenant_id, source, principal_id),
    FOREIGN KEY (tenant_id, source) REFERENCES usage_source
);

DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['usage_source', 'usage_source_account'] LOOP
        EXECUTE format('REVOKE ALL ON TABLE %I FROM PUBLIC', t);
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY registry_read ON %I FOR SELECT USING (ctm_is_global())', t);
        EXECUTE format('CREATE POLICY registry_write ON %I USING (ctm_role() IN (''system'', ''operator''))
                        WITH CHECK (ctm_role() IN (''system'', ''operator''))', t);
    END LOOP;
END $$;

INSERT INTO usage_source (tenant_id, source, confirmed_at, confirmed_by, reason)
SELECT tenant_id, source, now(), 'migration', 'in use before sources had to be confirmed'
FROM (SELECT tenant_id, source FROM usage_interval UNION SELECT tenant_id, producer_id FROM usage_producer
      UNION SELECT tenant_id, 'request_rollup' FROM request_usage) s;
INSERT INTO usage_source_account (tenant_id, source, principal_id)
SELECT s.tenant_id, s.source, p.principal_id FROM usage_source s CROSS JOIN principal p
WHERE p.role = 'ingest' AND NOT p.disabled AND s.source <> 'workbook';

-- As in 0005, with the reason UNCONFIRMED_SOURCE.
CREATE OR REPLACE FUNCTION ctm_basis_rebuild(p_start timestamptz, p_end timestamptz) RETURNS void
LANGUAGE plpgsql SET search_path FROM CURRENT AS $fn$
BEGIN
    DELETE FROM billable_usage_interval WHERE ts_start >= p_start AND ts_start < p_end;
    DELETE FROM usage_hold WHERE ts_start >= p_start AND ts_start < p_end;

    WITH near AS MATERIALIZED (
        SELECT u.*, max(ts_end) OVER (PARTITION BY tenant_id, app_id, deployment_id, api_key_id, route_tier, source
                                      ORDER BY ts_start, ts_end, usage_id
                                      ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) > ts_start AS repeats
        FROM usage_interval u
        WHERE ts_start >= p_start - interval '1 day' AND ts_start < p_end
    ), shared AS (
        SELECT tenant_id, app_id, deployment_id FROM near GROUP BY 1, 2, 3 HAVING count(DISTINCT source) > 1
    ), judged AS (
        SELECT n.*, CASE
            WHEN n.repeats THEN 'OVERLAPPING_INTERVALS'
            WHEN (n.tenant_id, n.app_id, n.deployment_id) IN (SELECT tenant_id, app_id, deployment_id FROM shared)
             AND EXISTS (SELECT 1 FROM usage_interval o
                         WHERE o.deployment_id = n.deployment_id AND o.app_id = n.app_id AND o.tenant_id = n.tenant_id
                           AND o.source <> n.source
                           AND o.ts_start > n.ts_start - interval '1 day' AND o.ts_start < n.ts_end AND o.ts_end > n.ts_start
                           AND (o.api_key_id = n.api_key_id OR o.api_key_id IS NULL OR n.api_key_id IS NULL)
                           AND (o.route_tier = n.route_tier OR o.route_tier IS NULL OR n.route_tier IS NULL))
            THEN 'AMBIGUOUS_SOURCES'
            WHEN NOT EXISTS (SELECT 1 FROM usage_source s WHERE (s.tenant_id, s.source) = (n.tenant_id, n.source)
                             AND s.confirmed_at IS NOT NULL)
            THEN 'UNCONFIRMED_SOURCE' END AS reason
        FROM near n
        WHERE n.ts_start >= p_start
          AND NOT EXISTS (SELECT 1 FROM usage_scope s JOIN usage_source_policy p USING (tenant_id, scope_id)
                          WHERE s.tenant_id = n.tenant_id AND s.app_id = n.app_id AND s.deployment_id = n.deployment_id
                            AND s.api_key_id IS NOT DISTINCT FROM n.api_key_id
                            AND s.route_tier IS NOT DISTINCT FROM n.route_tier
                            AND p.valid_from < n.ts_end AND coalesce(p.valid_to, 'infinity') > n.ts_start)
    ), held AS (
        INSERT INTO usage_hold (ts_start, ts_end, tenant_id, app_id, api_key_id, deployment_id, route_tier, reason)
        SELECT min(ts_start), max(ts_end), tenant_id, app_id, api_key_id, deployment_id, route_tier, reason
        FROM judged WHERE reason IS NOT NULL
        GROUP BY date_trunc('hour', ts_start), tenant_id, app_id, api_key_id, deployment_id, route_tier, reason
    )
    INSERT INTO billable_usage_interval (usage_id, ts_start, ts_end, tenant_id, app_id, api_key_id, deployment_id, route_tier,
        input_tokens, cache_write_tokens, cache_read_tokens, output_tokens, reasoning_tokens, requests, failed_requests,
        source, basis)
    SELECT usage_id, ts_start, ts_end, tenant_id, app_id, api_key_id, deployment_id, route_tier,
        input_tokens, cache_write_tokens, cache_read_tokens, output_tokens, reasoning_tokens, requests, failed_requests,
        source, 'sole_source'
    FROM judged WHERE reason IS NULL;
END $fn$;
