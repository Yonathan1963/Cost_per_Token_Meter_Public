-- =====================================================================
-- 0005 One billing basis for all consumers (F-01, ADR-001)
-- usage_interval stays the raw evidence. Invoices, allocation, costs and
-- exports read billable_usage_interval, which counts work once or not at all:
-- whatever cannot be decided is listed in usage_hold and blocks billing.
-- Additive: v_usage_eot and v_usage_energy stay for the previous release.
-- Final invoices are not touched.
-- =====================================================================

CREATE TABLE billable_usage_interval (
    billable_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usage_id           bigint REFERENCES usage_interval ON DELETE CASCADE,  -- NULL: merged from identified events
    ts_start           timestamptz NOT NULL,
    ts_end             timestamptz NOT NULL,
    tenant_id          text NOT NULL REFERENCES tenant,
    app_id             text NOT NULL REFERENCES app,
    api_key_id         text REFERENCES api_key,
    deployment_id      text NOT NULL REFERENCES deployment,
    route_tier         text,
    input_tokens       bigint NOT NULL,
    cache_write_tokens bigint NOT NULL,
    cache_read_tokens  bigint NOT NULL,
    output_tokens      bigint NOT NULL,
    reasoning_tokens   bigint NOT NULL,
    requests           bigint NOT NULL,
    failed_requests    bigint NOT NULL,
    source             text NOT NULL,             -- producer, or all merged producers
    basis              text NOT NULL CHECK (basis IN ('sole_source', 'single_source', 'event_identity')),
    policy_id          bigint REFERENCES usage_source_policy,
    CHECK (ts_end > ts_start),
    CHECK (failed_requests BETWEEN 0 AND requests),
    CHECK ((basis = 'sole_source') = (policy_id IS NULL)),
    CHECK ((basis = 'event_identity') = (usage_id IS NULL))
);
CREATE UNIQUE INDEX billable_usage_once ON billable_usage_interval (usage_id);
CREATE INDEX billable_usage_dep_ts ON billable_usage_interval (deployment_id, ts_start);
CREATE INDEX billable_usage_tenant_ts ON billable_usage_interval (tenant_id, ts_start);
CREATE INDEX billable_usage_ts ON billable_usage_interval (ts_start);

-- Current open decisions. Replaced together with the basis of the same hours.
CREATE TABLE usage_hold (
    hold_id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ts_start      timestamptz NOT NULL,
    ts_end        timestamptz NOT NULL CHECK (ts_end > ts_start),
    tenant_id     text NOT NULL REFERENCES tenant,
    app_id        text NOT NULL REFERENCES app,
    api_key_id    text REFERENCES api_key,
    deployment_id text NOT NULL REFERENCES deployment,
    route_tier    text,
    reason        text NOT NULL,
    policy_id     bigint REFERENCES usage_source_policy,
    detected_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX usage_hold_ts ON usage_hold (ts_start, deployment_id);
CREATE INDEX usage_interval_ts ON usage_interval (ts_start);

DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['billable_usage_interval', 'usage_hold'] LOOP
        EXECUTE format('REVOKE ALL ON TABLE %I FROM PUBLIC', t);
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY tenant_read ON %I FOR SELECT USING (ctm_is_global() OR tenant_id = ctm_tenant())', t);
        EXECUTE format('CREATE POLICY basis_write ON %I USING (ctm_role() IN (''system'', ''operator'', ''finance''))
                        WITH CHECK (ctm_role() IN (''system'', ''operator'', ''finance''))', t);
    END LOOP;
END $$;

-- What a producer declares when it closes a window. Checked against the stored rows.
ALTER TABLE usage_coverage ADD COLUMN declared jsonb;

-- Rebuild the part of [p_start, p_end) that no source policy governs.
-- One producer alone cannot be counted twice. Two producers that report
-- overlapping time for the same work scope may describe the same work, so
-- both stay out of the basis until a policy decides (AMBIGUOUS_SOURCES).
-- A missing API key or tier in one feed can hide the key of the other feed:
-- NULL therefore conflicts with every value.
CREATE FUNCTION ctm_basis_rebuild(p_start timestamptz, p_end timestamptz) RETURNS void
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
            THEN 'AMBIGUOUS_SOURCES' END AS reason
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
REVOKE ALL ON FUNCTION ctm_basis_rebuild(timestamptz, timestamptz) FROM PUBLIC;

-- Same arithmetic as v_usage_eot and v_usage_energy (0002), on the billing basis.
CREATE VIEW v_billable_usage_eot WITH (security_invoker = true) AS
SELECT u.*, t.eot,
       CASE WHEN u.requests = 0 THEN 0 ELSE t.eot * (1 - u.failed_requests::numeric / u.requests) END AS useful_eot
FROM billable_usage_interval u
LEFT JOIN LATERAL (
    SELECT tw.* FROM token_weight tw
    WHERE tw.deployment_id = u.deployment_id AND tw.valid_from <= u.ts_start
    ORDER BY tw.valid_from DESC LIMIT 1
) w ON true
CROSS JOIN LATERAL (
    SELECT u.input_tokens       * coalesce(w.w_input, 0.20)
         + u.cache_write_tokens * coalesce(w.w_cache_write, 0.25)
         + u.cache_read_tokens  * coalesce(w.w_cache_read, 0.02)
         + u.output_tokens      * coalesce(w.w_output, 1.0)
         + u.reasoning_tokens   * coalesce(w.w_reasoning, 1.0) AS eot
) t;

CREATE VIEW v_billable_usage_energy WITH (security_invoker = true) AS
WITH de AS (
    SELECT deployment_id, ts_start, sum(facility_kwh) AS facility_kwh, sum(useful_eot) AS useful_eot
    FROM deployment_energy GROUP BY 1, 2
)
SELECT e.billable_id, e.usage_id, e.ts_start, e.tenant_id, e.app_id, e.api_key_id, e.deployment_id, e.route_tier,
       e.requests, e.failed_requests, e.eot, e.useful_eot,
       CASE WHEN de.useful_eot > 0 THEN de.facility_kwh * e.useful_eot / de.useful_eot ELSE 0 END AS facility_kwh
FROM v_billable_usage_eot e
LEFT JOIN de ON de.deployment_id = e.deployment_id AND de.ts_start = date_trunc('hour', e.ts_start);
REVOKE ALL ON v_billable_usage_eot, v_billable_usage_energy FROM PUBLIC;

-- History: results stay visible after the upgrade, ambiguous hours are held.
SELECT ctm_basis_rebuild('-infinity', 'infinity');
