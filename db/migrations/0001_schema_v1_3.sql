-- =====================================================================
-- Cost per Token: metering and billing database (PostgreSQL 15+)
-- Companion to "Special Edition: What Does a Token Really Cost?" v1.3
-- v1.3: cost-aware routing: routing columns in request_usage, route_policy,
--       shadow_eval, views v_router_input_hourly and v_route_mix_daily
-- v1.2: meter levels for feeders, UPS, busway tap-offs, PDU outlets, power shelves,
--       switches and CDUs; quantity electric or thermal (heat meters, kWh thermal)
-- Optional: TimescaleDB for the two large time series tables
--   (meter_reading, request_usage). Plain PostgreSQL works for a pilot rack.
-- Units: energy in kWh, power in W, money in the billing currency.
-- =====================================================================

-- ---------- 1. Where things are (asset model) ------------------------
CREATE TABLE site (
    site_id        text PRIMARY KEY,           -- e.g. 'FRA1'
    name           text NOT NULL,
    country        text,
    grid_zone      text                        -- for the price and the emission factor
);

CREATE TABLE rack (
    rack_id        text PRIMARY KEY,           -- e.g. 'FRA1-H2-R07'
    site_id        text NOT NULL REFERENCES site,
    room           text,
    contracted_kw  numeric(8,2),               -- capacity you pay for
    cost_center    text
);

CREATE TABLE node (
    node_id        text PRIMARY KEY,           -- hostname or serial
    rack_id        text NOT NULL REFERENCES rack,
    model          text,                       -- server model
    gpu_count      int,
    purchase_price numeric(12,2),
    in_service     date,
    depreciation_months int DEFAULT 48
);

CREATE TABLE gpu (
    gpu_uuid       text PRIMARY KEY,           -- from nvidia-smi / DCGM
    node_id        text NOT NULL REFERENCES node,
    slot           int,
    model          text                        -- e.g. 'H100 SXM'
);

-- ---------- 2. Meters and readings (M1 to M4) ------------------------
CREATE TABLE meter (
    meter_id       text PRIMARY KEY,
    level          text NOT NULL CHECK (level IN ('facility','feeder','ups','room','busway','rack','pdu_outlet',
                                                 'power_shelf','node','gpu','switch','cdu')),
    quantity       text NOT NULL DEFAULT 'electric' CHECK (quantity IN ('electric','thermal')),  -- v1.2
    site_id        text REFERENCES site,
    rack_id        text REFERENCES rack,
    node_id        text REFERENCES node,
    gpu_uuid       text REFERENCES gpu,
    protocol       text,                       -- 'modbus','snmp','redfish','ipmi','dcgm'
    accuracy_class text,                       -- e.g. 'IEC 62053-22 class 0.5S', 'PDU +/-1%'
    revenue_grade  boolean DEFAULT false       -- may it be used on an invoice?
);

-- One row per meter and interval. Store the counter delta, not only power.
CREATE TABLE meter_reading (
    meter_id       text NOT NULL REFERENCES meter,
    ts_start       timestamptz NOT NULL,
    ts_end         timestamptz NOT NULL,
    energy_kwh     numeric(14,6) NOT NULL,     -- counter delta for the interval
    power_w_avg    numeric(12,2),
    power_w_max    numeric(12,2),              -- for demand charges and bursts
    quality        text DEFAULT 'measured' CHECK (quality IN ('measured','estimated','gap_filled')),
    PRIMARY KEY (meter_id, ts_start)
);
-- SELECT create_hypertable('meter_reading','ts_start');   -- TimescaleDB, optional

-- ---------- 3. What runs where (deployments and placement) -----------
CREATE TABLE deployment (
    deployment_id  text PRIMARY KEY,           -- e.g. 'llm70b-fp8-v3'
    model_name     text NOT NULL,              -- as reported in gen_ai.response.model
    model_version  text,
    params_billion numeric(8,2),
    precision      text,                       -- 'BF16','FP8','FP4'
    engine         text,                       -- 'vLLM 0.x','TensorRT-LLM','SGLang'
    parallelism    text,                       -- 'TP8 x 3 replicas'
    valid_from     timestamptz NOT NULL,
    valid_to       timestamptz
);

-- Which GPU served which deployment when (from DCGM pod labels or the scheduler)
CREATE TABLE gpu_assignment (
    gpu_uuid       text NOT NULL REFERENCES gpu,
    deployment_id  text NOT NULL REFERENCES deployment,
    pod            text,
    namespace      text,
    ts_start       timestamptz NOT NULL,
    ts_end         timestamptz,
    PRIMARY KEY (gpu_uuid, ts_start)
);

-- ---------- 4. Who used it (M5) ---------------------------------------
CREATE TABLE tenant (
    tenant_id      text PRIMARY KEY,           -- customer or internal department
    name           text NOT NULL,
    cost_center    text,
    billing_mode   text DEFAULT 'showback' CHECK (billing_mode IN ('showback','chargeback','external'))
);

CREATE TABLE app (
    app_id         text PRIMARY KEY,           -- the tool: 'coding-agent','chatbot','doc-batch'
    tenant_id      text NOT NULL REFERENCES tenant,
    name           text NOT NULL,
    owner          text
);

CREATE TABLE api_key (
    api_key_id     text PRIMARY KEY,           -- the key id, never the secret
    app_id         text NOT NULL REFERENCES app,
    created        timestamptz,
    revoked        timestamptz
);

-- One row per request, written by the gateway. Token classes as columns.
CREATE TABLE request_usage (
    request_id         text PRIMARY KEY,
    ts                 timestamptz NOT NULL,
    tenant_id          text NOT NULL REFERENCES tenant,
    app_id             text NOT NULL REFERENCES app,
    api_key_id         text REFERENCES api_key,
    deployment_id      text NOT NULL REFERENCES deployment,
    session_id         text,                   -- agent run or conversation, to see loops
    input_tokens       bigint DEFAULT 0,       -- not cached
    cache_write_tokens bigint DEFAULT 0,
    cache_read_tokens  bigint DEFAULT 0,
    output_tokens      bigint DEFAULT 0,
    reasoning_tokens   bigint DEFAULT 0,
    tool_calls         int DEFAULT 0,
    status             text NOT NULL,          -- 'ok','error','timeout','cancelled','quality_fail'
    is_retry           boolean DEFAULT false,
    ttft_ms            int,
    duration_ms        int,
    -- v1.3 routing (written by the router in the gateway)
    route_tier         text CHECK (route_tier IN ('T0','T1','T2','T3','T4')),
    route_reason       text,                   -- 'contract','cache_hit','classifier','escalation','budget','power_cap'
    router_version     text,
    escalated_from     text,                   -- request_id of the cheaper attempt, if this is an escalation
    deferred           boolean DEFAULT false,  -- moved to the batch queue
    shadow_sampled     boolean DEFAULT false   -- also sent to the reference model for quality checks
);
-- Non-LLM paths (rules, cache, gradient-boosted trees) are registered as deployments too,
-- with engine 'rules', 'cache' or 'gbdt', so that their energy and cost are measured the same way.
-- SELECT create_hypertable('request_usage','ts');   -- TimescaleDB, optional
CREATE INDEX ON request_usage (deployment_id, ts);
CREATE INDEX ON request_usage (tenant_id, ts);

-- ---------- 5. Prices, weights and costs -----------------------------
CREATE TABLE token_weight (                    -- EOT weights per deployment, calibrated
    deployment_id  text NOT NULL REFERENCES deployment,
    valid_from     timestamptz NOT NULL,
    w_input        numeric(6,4) NOT NULL DEFAULT 0.20,
    w_cache_write  numeric(6,4) NOT NULL DEFAULT 0.25,
    w_cache_read   numeric(6,4) NOT NULL DEFAULT 0.02,
    w_output       numeric(6,4) NOT NULL DEFAULT 1.00,
    w_reasoning    numeric(6,4) NOT NULL DEFAULT 1.00,
    method         text,                       -- 'calibrated 2027-01-15, Appendix D'
    PRIMARY KEY (deployment_id, valid_from)
);

CREATE TABLE power_price (                     -- delivered price per interval
    site_id        text NOT NULL REFERENCES site,
    ts_start       timestamptz NOT NULL,
    ts_end         timestamptz NOT NULL,
    energy_per_kwh numeric(10,6) NOT NULL,     -- commodity (fixed or spot)
    grid_per_kwh   numeric(10,6) NOT NULL,     -- transmission and distribution
    tax_per_kwh    numeric(10,6) NOT NULL,
    demand_per_kw_month numeric(10,4) DEFAULT 0,
    co2_kg_per_kwh numeric(8,4),
    PRIMARY KEY (site_id, ts_start)
);

CREATE TABLE pue_reading (
    site_id        text NOT NULL REFERENCES site,
    ts_start       timestamptz NOT NULL,
    pue            numeric(5,3) NOT NULL,      -- facility kWh / IT kWh, same interval
    PRIMARY KEY (site_id, ts_start)
);

CREATE TABLE cost_pool (                       -- monthly fixed costs from finance
    month          date NOT NULL,
    rack_id        text NOT NULL REFERENCES rack,
    item           text NOT NULL,              -- 'depreciation','facility','software','staff','security','wan'
    amount         numeric(12,2) NOT NULL,
    PRIMARY KEY (month, rack_id, item)
);

-- ---------- 6. Results: allocation, rating, invoice ------------------
-- Energy per deployment and interval, written by the allocation job.
CREATE TABLE deployment_energy (
    deployment_id  text NOT NULL REFERENCES deployment,
    rack_id        text NOT NULL REFERENCES rack,
    ts_start       timestamptz NOT NULL,
    gpu_kwh        numeric(14,6),
    node_overhead_kwh numeric(14,6),
    residual_kwh   numeric(14,6),
    it_kwh         numeric(14,6),
    facility_kwh   numeric(14,6),
    useful_eot     numeric(20,2),
    PRIMARY KEY (deployment_id, rack_id, ts_start)
);

CREATE TABLE rate_card (
    rate_card_id   text NOT NULL,
    deployment_id  text NOT NULL REFERENCES deployment,
    token_class    text NOT NULL CHECK (token_class IN ('input','cache_write','cache_read','output','reasoning')),
    price_per_million numeric(12,6) NOT NULL,
    valid_from     date NOT NULL,
    PRIMARY KEY (rate_card_id, deployment_id, token_class, valid_from)
);

CREATE TABLE invoice (
    invoice_id     text PRIMARY KEY,
    tenant_id      text NOT NULL REFERENCES tenant,
    period_start   date NOT NULL,
    period_end     date NOT NULL,
    status         text DEFAULT 'draft'
);

CREATE TABLE invoice_line (
    invoice_id     text NOT NULL REFERENCES invoice,
    line_no        int NOT NULL,
    deployment_id  text REFERENCES deployment,
    app_id         text REFERENCES app,
    token_class    text,
    quantity       bigint,
    unit_price_per_million numeric(12,6),
    amount         numeric(14,2),
    info_kwh       numeric(14,4),              -- shown, not billed (or billed in a two-part tariff)
    info_co2_kg    numeric(14,4),
    PRIMARY KEY (invoice_id, line_no)
);

-- =====================================================================
-- 7. Views: the numbers you look at every day
-- =====================================================================

-- Output-equivalent tokens per request (EOT), useful = status 'ok'
CREATE VIEW v_request_eot AS
SELECT r.*,
       ( r.input_tokens       * w.w_input
       + r.cache_write_tokens * w.w_cache_write
       + r.cache_read_tokens  * w.w_cache_read
       + r.output_tokens      * w.w_output
       + r.reasoning_tokens   * w.w_reasoning ) AS eot,
       (r.status = 'ok') AS useful
FROM request_usage r
JOIN LATERAL (
    SELECT * FROM token_weight tw
    WHERE tw.deployment_id = r.deployment_id AND tw.valid_from <= r.ts
    ORDER BY tw.valid_from DESC LIMIT 1
) w ON true;

-- Energy per request: share of the deployment's facility kWh in that hour, by useful EOT.
-- Failed requests get no energy: their energy is carried by the useful tokens (waste is visible
-- as a higher J per useful EOT, not as a separate line).
CREATE VIEW v_request_energy AS
SELECT e.request_id, e.ts, e.tenant_id, e.app_id, e.deployment_id, e.eot, e.useful,
       CASE WHEN e.useful AND d.useful_eot > 0
            THEN d.facility_kwh * e.eot / d.useful_eot ELSE 0 END AS facility_kwh
FROM v_request_eot e
JOIN deployment_energy d
  ON d.deployment_id = e.deployment_id
 AND d.ts_start = date_trunc('hour', e.ts);

-- Daily KPI per deployment: J per useful EOT and the waste ratio
CREATE VIEW v_kpi_deployment_daily AS
SELECT deployment_id,
       date_trunc('day', ts)                                   AS day,
       sum(eot) FILTER (WHERE useful)                          AS useful_eot,
       sum(eot) FILTER (WHERE NOT useful) / NULLIF(sum(eot),0) AS waste_ratio,
       sum(facility_kwh)                                       AS facility_kwh,
       sum(facility_kwh) * 3600000 / NULLIF(sum(eot) FILTER (WHERE useful),0) AS joule_per_useful_eot
FROM v_request_energy
GROUP BY 1, 2;

-- Monthly energy and tokens per tenant and tool ("which tool consumed what")
CREATE VIEW v_tenant_app_monthly AS
SELECT tenant_id, app_id, deployment_id,
       date_trunc('month', ts) AS month,
       count(*)                AS requests,
       sum(eot) FILTER (WHERE useful) AS useful_eot,
       sum(facility_kwh)       AS facility_kwh
FROM v_request_energy
GROUP BY 1, 2, 3, 4;

-- Meter gap: how much rack energy the node meters do not explain (should be small and stable)
CREATE VIEW v_meter_gap_daily AS
SELECT COALESCE(m.rack_id, n.rack_id) AS rack_id, date_trunc('day', mr.ts_start) AS day,
       sum(mr.energy_kwh) FILTER (WHERE m.level = 'rack') AS rack_kwh,
       sum(mr.energy_kwh) FILTER (WHERE m.level = 'node') AS node_kwh,
       1 - sum(mr.energy_kwh) FILTER (WHERE m.level = 'node')
         / NULLIF(sum(mr.energy_kwh) FILTER (WHERE m.level = 'rack'),0) AS gap_ratio
FROM meter_reading mr
JOIN meter m USING (meter_id)
LEFT JOIN node n ON n.node_id = m.node_id
WHERE m.level IN ('rack','node')
GROUP BY 1, 2;

-- =====================================================================
-- 8. The allocation job (run hourly, after the meters for the hour are in)
--    Simplified: one rack, GPU energy per deployment from gpu_assignment.
-- =====================================================================
-- INSERT INTO deployment_energy (...)
-- WITH gpu_e AS (
--   SELECT ga.deployment_id, m.rack_id, date_trunc('hour', mr.ts_start) h, sum(mr.energy_kwh) kwh
--   FROM meter_reading mr JOIN meter m USING (meter_id)
--   JOIN gpu_assignment ga ON ga.gpu_uuid = m.gpu_uuid
--        AND mr.ts_start >= ga.ts_start AND (ga.ts_end IS NULL OR mr.ts_start < ga.ts_end)
--   WHERE m.level = 'gpu' GROUP BY 1,2,3),
-- node_e AS ( ... node kWh per deployment via the GPUs of each node ... ),
-- rack_e AS ( ... rack PDU kWh per hour ... )
-- SELECT deployment_id, rack_id, h,
--        gpu_kwh, node_kwh - gpu_kwh, residual * node_kwh / sum(node_kwh) OVER (PARTITION BY rack_id, h),
--        ..., it_kwh * pue, useful_eot
-- FROM ...;
-- The workbook sheet "Allocation" shows the same arithmetic cell by cell.

-- =====================================================================
-- 9. Cost-aware routing (v1.3)
-- =====================================================================
-- What each tool is allowed to use, and the quality it must reach
CREATE TABLE route_policy (
    policy_id      text PRIMARY KEY,
    app_id         text NOT NULL REFERENCES app,
    task_type      text NOT NULL,              -- 'tabular_decision','classify','extract','answer','generate','agent'
    quality_metric text,                       -- 'accuracy','f1','judge_score','exact_match'
    quality_target numeric(6,4),               -- e.g. 0.95
    allowed_tiers  text[] NOT NULL,            -- e.g. '{T1,T3}'
    deterministic_required boolean DEFAULT false,  -- regulated decisions: same input, same output, exact explanation
    max_latency_ms int,
    can_defer      boolean DEFAULT false,
    max_defer_hours int DEFAULT 0,
    valid_from     timestamptz NOT NULL,
    valid_to       timestamptz
);

-- Shadow evaluation: a sample of routed requests also answered by the reference model
CREATE TABLE shadow_eval (
    request_id     text PRIMARY KEY REFERENCES request_usage,
    reference_deployment_id text NOT NULL REFERENCES deployment,
    agreement      boolean,                    -- same decision as the reference
    score          numeric(6,4),               -- task metric, if available
    ts             timestamptz NOT NULL
);

-- What the router reads every hour: energy and energy cost per useful EOT per deployment
CREATE VIEW v_router_input_hourly AS
SELECT de.deployment_id, de.rack_id, de.ts_start,
       de.facility_kwh * 3600000 / NULLIF(de.useful_eot,0)          AS joule_per_useful_eot,
       de.facility_kwh * (p.energy_per_kwh + p.grid_per_kwh + p.tax_per_kwh)
                       / NULLIF(de.useful_eot,0) * 1000000            AS energy_cost_per_m_eot,
       p.energy_per_kwh + p.grid_per_kwh + p.tax_per_kwh              AS price_per_kwh
FROM deployment_energy de
JOIN rack r   ON r.rack_id = de.rack_id
LEFT JOIN power_price p ON p.site_id = r.site_id AND p.ts_start = de.ts_start;

-- Route mix per tool and day: which tier did the work, how often it escalated, what it used
CREATE VIEW v_route_mix_daily AS
SELECT e.app_id, date_trunc('day', e.ts) AS day, e.route_tier,
       count(*)                                         AS requests,
       avg((e.escalated_from IS NOT NULL)::int)         AS escalation_share,
       avg(e.deferred::int)                             AS deferred_share,
       sum(en.facility_kwh)                             AS facility_kwh,
       sum(en.facility_kwh) * 3600000 / NULLIF(count(*) FILTER (WHERE e.useful),0) AS joule_per_useful_request
FROM v_request_eot e
JOIN v_request_energy en USING (request_id)
GROUP BY 1, 2, 3;
