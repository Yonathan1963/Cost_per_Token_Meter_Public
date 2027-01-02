-- ADR-002: stage producer authorization without activating ingestion.
-- The migration runner owns the transaction and selects the target schema.
-- No policies or backfill. Controlled writers and privileges follow separately.

CREATE TABLE usage_producer_binding (
    binding_id bigint GENERATED ALWAYS AS IDENTITY (SEQUENCE NAME usage_binding_id_seq) PRIMARY KEY,
    principal_id text NOT NULL REFERENCES principal (principal_id) ON DELETE RESTRICT,
    tenant_id text NOT NULL,
    producer_id text NOT NULL,
    CHECK (binding_id > 0 AND binding_id < 9223372036854775807),
    UNIQUE (principal_id, tenant_id, producer_id),
    UNIQUE (binding_id, tenant_id, producer_id),
    FOREIGN KEY (tenant_id, producer_id)
        REFERENCES usage_producer (tenant_id, producer_id) ON DELETE RESTRICT
);
CREATE INDEX usage_binding_producer_idx ON usage_producer_binding (tenant_id, producer_id);

CREATE TABLE usage_producer_grant (
    binding_id bigint NOT NULL REFERENCES usage_producer_binding (binding_id) ON DELETE RESTRICT,
    revision bigint NOT NULL CHECK (revision > 0),
    valid_from timestamptz NOT NULL,
    valid_to timestamptz,
    granted_at timestamptz NOT NULL,
    granted_by text NOT NULL CHECK (granted_by ~ '[^[:space:]]'),
    reason text NOT NULL CHECK (reason ~ '[^[:space:]]'),
    revoked_at timestamptz,
    revoked_by text,
    revocation_reason text,
    effective_window tstzrange GENERATED ALWAYS AS (
        CASE WHEN revoked_at <= valid_from THEN 'empty'::tstzrange
             ELSE tstzrange(valid_from, LEAST(valid_to, revoked_at), '[)')
        END
    ) STORED NOT NULL,
    PRIMARY KEY (binding_id, revision),
    CHECK (isfinite(granted_at) AND isfinite(valid_from) AND valid_from >= granted_at),
    CHECK (valid_to IS NULL OR (isfinite(valid_to) AND valid_to > valid_from)),
    CHECK (revoked_at IS NULL OR (isfinite(revoked_at) AND revoked_at >= granted_at)),
    CHECK ((revoked_at IS NULL AND revoked_by IS NULL AND revocation_reason IS NULL)
        OR (revoked_at IS NOT NULL AND revoked_by IS NOT NULL AND revoked_by ~ '[^[:space:]]'
            AND revocation_reason IS NOT NULL AND revocation_reason ~ '[^[:space:]]')),
    CONSTRAINT usage_grant_disjoint EXCLUDE USING gist (
        int8range(binding_id, binding_id, '[]') WITH &&,
        effective_window WITH &&
    )
);

CREATE TABLE usage_observation_authorization (
    observation_id bigint PRIMARY KEY,
    tenant_id text NOT NULL,
    producer_id text NOT NULL,
    record_id text NOT NULL,
    binding_id bigint NOT NULL,
    revision bigint NOT NULL,
    authorized_at timestamptz NOT NULL CHECK (isfinite(authorized_at)),
    FOREIGN KEY (tenant_id, producer_id, record_id, observation_id)
        REFERENCES usage_observation (tenant_id, producer_id, record_id, observation_id) ON DELETE RESTRICT,
    FOREIGN KEY (binding_id, tenant_id, producer_id)
        REFERENCES usage_producer_binding (binding_id, tenant_id, producer_id) ON DELETE RESTRICT,
    FOREIGN KEY (binding_id, revision)
        REFERENCES usage_producer_grant (binding_id, revision) ON DELETE RESTRICT
);
CREATE INDEX usage_authorization_grant_idx ON usage_observation_authorization (binding_id, revision);

-- Force default deny even for the ordinary table owner. No CTM role alone
-- may administer grants. The actor setting is audit metadata only.
ALTER TABLE usage_producer_binding ENABLE ROW LEVEL SECURITY;
ALTER TABLE usage_producer_binding FORCE ROW LEVEL SECURITY;
ALTER TABLE usage_producer_grant ENABLE ROW LEVEL SECURITY;
ALTER TABLE usage_producer_grant FORCE ROW LEVEL SECURITY;
ALTER TABLE usage_observation_authorization ENABLE ROW LEVEL SECURITY;
ALTER TABLE usage_observation_authorization FORCE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE usage_producer_binding, usage_producer_grant, usage_observation_authorization FROM PUBLIC;
REVOKE ALL ON SEQUENCE usage_binding_id_seq FROM PUBLIC;

CREATE FUNCTION ctm_usage_auth_immutable() RETURNS trigger LANGUAGE plpgsql AS $guard$
BEGIN
    RAISE EXCEPTION 'Immutable authorization history' USING ERRCODE = '23514';
END;
$guard$;

CREATE TRIGGER usage_binding_immutable BEFORE UPDATE OR DELETE OR TRUNCATE
    ON usage_producer_binding FOR EACH STATEMENT EXECUTE FUNCTION ctm_usage_auth_immutable();
CREATE TRIGGER usage_grant_retain BEFORE DELETE OR TRUNCATE
    ON usage_producer_grant FOR EACH STATEMENT EXECUTE FUNCTION ctm_usage_auth_immutable();
CREATE TRIGGER usage_authorization_immutable BEFORE UPDATE OR DELETE OR TRUNCATE
    ON usage_observation_authorization FOR EACH STATEMENT EXECUTE FUNCTION ctm_usage_auth_immutable();

-- The future administrator must lock principals and bindings in order
-- before DML. Use the same binding lock for revision allocation.
CREATE FUNCTION ctm_usage_grant_guard() RETURNS trigger LANGUAGE plpgsql AS $guard$
DECLARE
    actor_id text := current_setting('ctm.actor', true);
BEGIN
    IF actor_id IS NULL OR actor_id !~ '[^[:space:]]' THEN
        RAISE EXCEPTION 'Missing grant actor' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.granted_at IS NOT NULL OR NEW.granted_by IS NOT NULL OR NEW.revoked_at IS NOT NULL
           OR NEW.revoked_by IS NOT NULL OR NEW.revocation_reason IS NOT NULL THEN
            RAISE EXCEPTION 'Reserved grant metadata' USING ERRCODE = '23514';
        END IF;
        PERFORM 1 FROM usage_producer_binding WHERE binding_id = NEW.binding_id FOR UPDATE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Unknown binding' USING ERRCODE = '23503';
        END IF;
        IF EXISTS (SELECT 1 FROM usage_producer_grant
                   WHERE binding_id = NEW.binding_id AND revision >= NEW.revision) THEN
            RAISE EXCEPTION 'Non-increasing grant revision' USING ERRCODE = '23514';
        END IF;
        NEW.granted_at := clock_timestamp();
        NEW.granted_by := actor_id;
        -- Omit valid_from for immediate activation.
        NEW.valid_from := COALESCE(NEW.valid_from, NEW.granted_at);
    ELSE
        IF OLD.revoked_at IS NOT NULL OR NEW.revoked_at IS NOT NULL OR NEW.revoked_by IS NOT NULL
           OR NEW.revocation_reason IS NULL OR NEW.revocation_reason !~ '[^[:space:]]'
           OR ROW(NEW.binding_id, NEW.revision, NEW.valid_from, NEW.valid_to,
                  NEW.granted_at, NEW.granted_by, NEW.reason)
              IS DISTINCT FROM
              ROW(OLD.binding_id, OLD.revision, OLD.valid_from, OLD.valid_to,
                  OLD.granted_at, OLD.granted_by, OLD.reason) THEN
            RAISE EXCEPTION 'Only one reasoned revocation is allowed' USING ERRCODE = '23514';
        END IF;
        NEW.revoked_at := clock_timestamp();
        NEW.revoked_by := actor_id;
    END IF;
    RETURN NEW;
END;
$guard$;

CREATE TRIGGER usage_grant_lifecycle BEFORE INSERT OR UPDATE ON usage_producer_grant
    FOR EACH ROW EXECUTE FUNCTION ctm_usage_grant_guard();

-- Attribution time must come from the controlled writer's single server
-- decision timestamp after locks. No receipt insert path is enabled here.
CREATE TRIGGER usage_binding_audit AFTER INSERT ON usage_producer_binding
    FOR EACH ROW EXECUTE FUNCTION ctm_audit_trigger();
CREATE TRIGGER usage_grant_audit AFTER INSERT OR UPDATE ON usage_producer_grant
    FOR EACH ROW EXECUTE FUNCTION ctm_audit_trigger();
REVOKE ALL ON FUNCTION ctm_usage_auth_immutable(), ctm_usage_grant_guard() FROM PUBLIC;
