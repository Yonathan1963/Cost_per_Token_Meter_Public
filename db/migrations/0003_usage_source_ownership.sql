-- F-01 / FIX-02.3B.2 / PostgreSQL 16
-- Additive storage only. Run inside the existing migration transaction.
-- No extension installation, data backfill, invoice edits or reader cutover.
-- Existing global IDs are unique. These indexes let foreign keys enforce
-- app/tenant and key/app ownership even when legacy rows are updated.
CREATE UNIQUE INDEX ctm_app_tenant_ref ON app (tenant_id, app_id);
CREATE UNIQUE INDEX ctm_key_app_ref ON api_key (app_id, api_key_id);

CREATE TABLE usage_scope (
    scope_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id text NOT NULL REFERENCES tenant,
    app_id text NOT NULL,
    deployment_id text NOT NULL REFERENCES deployment,
    api_key_id text,
    route_tier text CHECK (route_tier IN ('T0','T1','T2','T3','T4')),
    CHECK (scope_id > 0 AND scope_id < 9223372036854775807),
    UNIQUE (tenant_id, scope_id),
    UNIQUE NULLS NOT DISTINCT (tenant_id, app_id, deployment_id, api_key_id, route_tier),
    FOREIGN KEY (tenant_id, app_id) REFERENCES app (tenant_id, app_id),
    FOREIGN KEY (app_id, api_key_id) REFERENCES api_key (app_id, api_key_id)
);
CREATE INDEX usage_scope_deployment ON usage_scope (deployment_id, scope_id);

-- A producer is a registry identity, never an untrusted source label.
-- Authentication and authorization of the caller belong to the writer.
CREATE TABLE usage_producer (
    tenant_id text NOT NULL REFERENCES tenant,
    producer_id text NOT NULL CHECK (btrim(producer_id) <> ''),
    source_kind text NOT NULL CHECK (source_kind IN ('gateway','requests','workbook','simulator')),
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (tenant_id, producer_id)
);

-- A singleton discrete range [id,id+1) overlaps only the same scope.
-- This keeps both GiST dimensions native, including in disposable schemas.
CREATE TABLE usage_source_policy (
    policy_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id text NOT NULL,
    scope_id bigint NOT NULL,
    revision bigint NOT NULL CHECK (revision > 0),
    mode text NOT NULL CHECK (mode IN ('single_source','event_identity')),
    valid_from timestamptz NOT NULL CHECK (isfinite(valid_from)),
    valid_to timestamptz,
    primary_producer text NOT NULL,
    event_namespace text,
    actor text NOT NULL CHECK (btrim(actor) <> ''),
    reason text NOT NULL CHECK (btrim(reason) <> ''),
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    closed_by text,
    closed_at timestamptz,
    close_reason text,
    CHECK (valid_to IS NULL OR (isfinite(valid_to) AND valid_to > valid_from)),
    CHECK ((mode = 'single_source' AND event_namespace IS NULL) OR
           (mode = 'event_identity' AND event_namespace IS NOT NULL AND btrim(event_namespace) <> '')),
    FOREIGN KEY (tenant_id, scope_id) REFERENCES usage_scope (tenant_id, scope_id),
    FOREIGN KEY (tenant_id, primary_producer) REFERENCES usage_producer,
    UNIQUE (scope_id, revision),
    UNIQUE (tenant_id, scope_id, policy_id),
    UNIQUE (tenant_id, scope_id, policy_id, mode, primary_producer),
    CONSTRAINT usage_policy_disjoint EXCLUDE USING gist (
        int8range(scope_id, scope_id, '[]') WITH &&,
        tstzrange(valid_from, valid_to, '[)') WITH &&
    )
);

-- The primary producer is an implicit mandatory feed. It is the only owner
-- in single_source. In event_identity it has no precedence over other feeds.
CREATE TABLE usage_policy_feed (
    tenant_id text NOT NULL,
    scope_id bigint NOT NULL,
    policy_id bigint NOT NULL,
    mode text NOT NULL,
    primary_producer text NOT NULL,
    producer_id text NOT NULL,
    feed_kind text NOT NULL,
    PRIMARY KEY (policy_id, producer_id),
    CHECK (producer_id <> primary_producer),
    CHECK ((mode = 'single_source' AND feed_kind = 'mirror') OR
           (mode = 'event_identity' AND feed_kind = 'required')),
    FOREIGN KEY (tenant_id, scope_id, policy_id, mode, primary_producer)
        REFERENCES usage_source_policy (tenant_id, scope_id, policy_id, mode, primary_producer),
    FOREIGN KEY (tenant_id, producer_id) REFERENCES usage_producer
);

-- The evidence path must retain unresolved records even without a policy.
CREATE TABLE usage_observation (
    observation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id text NOT NULL,
    scope_id bigint NOT NULL,
    producer_id text NOT NULL,
    record_id text NOT NULL CHECK (btrim(record_id) <> ''),
    revision bigint NOT NULL CHECK (revision > 0),
    supersedes bigint,
    ts_start timestamptz NOT NULL CHECK (isfinite(ts_start)),
    ts_end timestamptz NOT NULL CHECK (isfinite(ts_end) AND ts_end > ts_start),
    input_tokens bigint NOT NULL CHECK (input_tokens >= 0),
    cache_write_tokens bigint NOT NULL CHECK (cache_write_tokens >= 0),
    cache_read_tokens bigint NOT NULL CHECK (cache_read_tokens >= 0),
    output_tokens bigint NOT NULL CHECK (output_tokens >= 0),
    reasoning_tokens bigint NOT NULL CHECK (reasoning_tokens >= 0),
    requests bigint NOT NULL CHECK (requests >= 0),
    failed_requests bigint NOT NULL CHECK (failed_requests BETWEEN 0 AND requests),
    received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (tenant_id, scope_id) REFERENCES usage_scope (tenant_id, scope_id),
    FOREIGN KEY (tenant_id, producer_id) REFERENCES usage_producer,
    UNIQUE (tenant_id, producer_id, record_id, revision),
    UNIQUE (tenant_id, producer_id, record_id, observation_id),
    UNIQUE (tenant_id, scope_id, observation_id),
    UNIQUE (supersedes),
    CHECK (supersedes IS NULL OR supersedes < observation_id),
    FOREIGN KEY (tenant_id, producer_id, record_id, supersedes)
        REFERENCES usage_observation (tenant_id, producer_id, record_id, observation_id)
);
CREATE UNIQUE INDEX usage_observation_root ON usage_observation (tenant_id, producer_id, record_id)
    WHERE supersedes IS NULL;
CREATE INDEX usage_observation_window ON usage_observation (scope_id, ts_start, ts_end);

-- Record conflicting deliveries separately. Store normalized metering fields
-- only. The controlled writer must exclude request content and credentials.
CREATE TABLE usage_observation_conflict (
    conflict_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id text NOT NULL,
    scope_id bigint NOT NULL,
    observation_id bigint NOT NULL,
    reason text NOT NULL CHECK (btrim(reason) <> ''),
    received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    conflicting_values jsonb NOT NULL CHECK (jsonb_typeof(conflicting_values) = 'object'
                                             AND conflicting_values <> '{}'::jsonb),
    FOREIGN KEY (tenant_id, scope_id, observation_id)
        REFERENCES usage_observation (tenant_id, scope_id, observation_id)
);

-- Keep the event identity independent of scope so a scope disagreement is
-- detectable. Claims hold the producer-specific facts, including conflicts.
CREATE TABLE usage_event (
    tenant_id text NOT NULL REFERENCES tenant,
    event_namespace text NOT NULL CHECK (btrim(event_namespace) <> ''),
    event_id text NOT NULL CHECK (btrim(event_id) <> ''),
    PRIMARY KEY (tenant_id, event_namespace, event_id)
);
CREATE TABLE usage_event_claim (
    tenant_id text NOT NULL,
    scope_id bigint NOT NULL,
    observation_id bigint NOT NULL,
    event_namespace text NOT NULL,
    event_id text NOT NULL,
    occurred_at timestamptz NOT NULL CHECK (isfinite(occurred_at)),
    outcome text NOT NULL CHECK (btrim(outcome) <> ''),
    input_tokens bigint NOT NULL CHECK (input_tokens >= 0),
    cache_write_tokens bigint NOT NULL CHECK (cache_write_tokens >= 0),
    cache_read_tokens bigint NOT NULL CHECK (cache_read_tokens >= 0),
    output_tokens bigint NOT NULL CHECK (output_tokens >= 0),
    reasoning_tokens bigint NOT NULL CHECK (reasoning_tokens >= 0),
    PRIMARY KEY (observation_id, event_namespace, event_id),
    FOREIGN KEY (tenant_id, scope_id, observation_id)
        REFERENCES usage_observation (tenant_id, scope_id, observation_id),
    FOREIGN KEY (tenant_id, event_namespace, event_id) REFERENCES usage_event
);
CREATE INDEX usage_event_claim_lookup ON usage_event_claim (tenant_id, event_namespace, event_id);

-- Coverage is explicit. Missing rows never prove zero usage. Policies define
-- expected feeds independently of received observations.
CREATE TABLE usage_coverage (
    tenant_id text NOT NULL,
    scope_id bigint NOT NULL,
    policy_id bigint NOT NULL,
    producer_id text NOT NULL,
    ts_start timestamptz NOT NULL CHECK (isfinite(ts_start)),
    ts_end timestamptz NOT NULL CHECK (isfinite(ts_end) AND ts_end > ts_start),
    revision bigint NOT NULL CHECK (revision > 0),
    state text NOT NULL CHECK (state IN ('pending','complete','invalidated')),
    evidence_ref text,
    CHECK (state <> 'complete' OR (evidence_ref IS NOT NULL AND btrim(evidence_ref) <> '')),
    PRIMARY KEY (policy_id, producer_id, ts_start, ts_end, revision),
    FOREIGN KEY (tenant_id, scope_id, policy_id)
        REFERENCES usage_source_policy (tenant_id, scope_id, policy_id),
    FOREIGN KEY (tenant_id, producer_id) REFERENCES usage_producer
);

-- A stored decision is historical evidence. No implicit latest-row selection
-- or billing eligibility is granted by this migration.
CREATE TABLE usage_resolution (
    resolution_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id text NOT NULL,
    scope_id bigint NOT NULL,
    policy_id bigint,
    ts_start timestamptz NOT NULL CHECK (isfinite(ts_start)),
    ts_end timestamptz NOT NULL CHECK (isfinite(ts_end) AND ts_end > ts_start),
    revision bigint NOT NULL CHECK (revision > 0),
    state text NOT NULL CHECK (state IN ('accepted','hold','stale')),
    reason text NOT NULL CHECK (btrim(reason) <> ''),
    decided_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (state <> 'accepted' OR policy_id IS NOT NULL),
    UNIQUE (scope_id, ts_start, ts_end, revision),
    UNIQUE (tenant_id, scope_id, resolution_id),
    FOREIGN KEY (tenant_id, scope_id) REFERENCES usage_scope (tenant_id, scope_id),
    FOREIGN KEY (tenant_id, scope_id, policy_id)
        REFERENCES usage_source_policy (tenant_id, scope_id, policy_id)
);
CREATE TABLE usage_resolution_input (
    tenant_id text NOT NULL,
    scope_id bigint NOT NULL,
    resolution_id bigint NOT NULL,
    observation_id bigint NOT NULL,
    PRIMARY KEY (resolution_id, observation_id),
    FOREIGN KEY (tenant_id, scope_id, resolution_id)
        REFERENCES usage_resolution (tenant_id, scope_id, resolution_id),
    FOREIGN KEY (tenant_id, scope_id, observation_id)
        REFERENCES usage_observation (tenant_id, scope_id, observation_id)
);

-- Fail closed during staging. No tenant or ingest DML policy, no public
-- grants. Follow the established CTM transaction context for system inserts.
-- Object owners remain trusted. RLS does not constrain a privileged DDL owner.
DO $guard$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'usage_scope','usage_producer','usage_source_policy','usage_policy_feed',
        'usage_observation','usage_observation_conflict','usage_event',
        'usage_event_claim','usage_coverage','usage_resolution','usage_resolution_input'
    ] LOOP
        EXECUTE format('REVOKE ALL ON TABLE %I FROM PUBLIC', t);
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY registry_read ON %I FOR SELECT USING (ctm_is_global())', t);
        EXECUTE format('CREATE POLICY registry_append ON %I FOR INSERT WITH CHECK (ctm_role() = %L)', t, 'system');
    END LOOP;
END;
$guard$;

-- Only a prospective, one-time end date is mutable. Later writer integration
-- must invalidate dependent future calculations in the same transaction.
CREATE FUNCTION ctm_policy_end_guard() RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.closed_by IS NOT NULL OR NEW.closed_at IS NOT NULL OR NEW.close_reason IS NOT NULL THEN
            RAISE EXCEPTION 'closure metadata is reserved for a policy change';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.valid_to IS NOT NULL OR NEW.valid_to IS NULL
       OR NEW.valid_to <= clock_timestamp()
       OR NULLIF(btrim(NEW.close_reason), '') IS NULL
       OR (to_jsonb(NEW) - ARRAY['valid_to','close_reason']) IS DISTINCT FROM
          (to_jsonb(OLD) - ARRAY['valid_to','close_reason']) THEN
        RAISE EXCEPTION 'only prospective closure of an open policy is allowed';
    END IF;
    NEW.closed_at := clock_timestamp();
    NEW.closed_by := ctm_actor();
    RETURN NEW;
END;
$fn$;
CREATE TRIGGER ctm_policy_end BEFORE INSERT OR UPDATE ON usage_source_policy
    FOR EACH ROW EXECUTE FUNCTION ctm_policy_end_guard();
CREATE POLICY registry_end ON usage_source_policy FOR UPDATE
    USING (ctm_role() = 'system' AND valid_to IS NULL)
    WITH CHECK (ctm_role() = 'system' AND valid_to IS NOT NULL);
