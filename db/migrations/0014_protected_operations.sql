-- =====================================================================
-- 0014 Protected operations (F-10, step 2)
-- The accounts of the API and the worker lose their write access to the
-- billing basis, the source policies and the usage sources, and the API can
-- no longer read token hashes (src/ctm/accounts.py). These functions do that
-- work with the rights of the owner and check it themselves:
--   * decisions of an operator need the credential of an operator,
--   * the billing basis always follows from the stored evidence.
-- Additive. No data and no result changes.
-- =====================================================================

-- ---------- who calls ---------------------------------------------------
-- true for the owner of the tables: ctm migrate, ctm seed, and installations with one account.
CREATE FUNCTION ctm_owns_tables(p_account name) RETURNS boolean LANGUAGE sql STABLE AS
$fn$ SELECT pg_has_role(p_account, (SELECT relowner FROM pg_class WHERE oid = 'invoice'::regclass), 'MEMBER') $fn$;

CREATE FUNCTION ctm_authenticate(p_credential text)
RETURNS TABLE (principal_id text, name text, role text, tenant_id text)
LANGUAGE sql STABLE SECURITY DEFINER AS $fn$
    SELECT p.principal_id, p.name, p.role, p.tenant_id FROM principal p WHERE p.token_sha256 = p_credential AND NOT p.disabled
$fn$;

-- The account behind the credential, if it has one of these roles. It also becomes the actor of the audit log.
-- Only the owner of the tables may act without a credential. A NULL stands for that.
CREATE FUNCTION ctm_require_role(p_credential text, VARIADIC p_roles text[]) RETURNS text LANGUAGE plpgsql AS $fn$
DECLARE who text;
BEGIN
    IF p_credential IS NULL AND ctm_owns_tables(session_user) THEN
        RETURN NULL;
    END IF;
    SELECT a.principal_id INTO who FROM ctm_authenticate(p_credential) a WHERE a.role = ANY (p_roles);
    IF who IS NULL THEN
        RAISE EXCEPTION 'this needs an active account with the role %', array_to_string(p_roles, ' or ') USING ERRCODE = '42501';
    END IF;
    PERFORM set_config('ctm.actor', who, true);
    RETURN who;
END $fn$;

-- ---------- accounts ----------------------------------------------------
CREATE FUNCTION ctm_principal_create(p_credential text, p_id text, p_name text, p_role text, p_tenant text, p_token_sha256 text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER AS $fn$
BEGIN
    PERFORM ctm_require_role(p_credential, 'operator');
    INSERT INTO principal (principal_id, name, role, tenant_id, token_sha256) VALUES (p_id, p_name, p_role, p_tenant, p_token_sha256);
END $fn$;

CREATE FUNCTION ctm_principal_disable(p_credential text, p_id text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER AS $fn$
BEGIN
    PERFORM ctm_require_role(p_credential, 'operator');
    UPDATE principal SET disabled = true WHERE principal_id = p_id;
END $fn$;

-- The operator of CTM_BOOTSTRAP_TOKEN. Needs no credential, and does nothing once an active operator exists.
CREATE FUNCTION ctm_first_operator(p_token_sha256 text) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER AS $fn$
BEGIN
    IF EXISTS (SELECT 1 FROM principal WHERE role = 'operator' AND NOT disabled) THEN
        RETURN false;
    END IF;
    INSERT INTO principal (principal_id, name, role, token_sha256)
    VALUES ('bootstrap-operator', 'Bootstrap operator', 'operator', p_token_sha256) ON CONFLICT (principal_id) DO NOTHING;
    RETURN FOUND;
END $fn$;

-- ---------- usage sources (0013) ----------------------------------------
-- A new source, or one without account and confirmation, belongs to the ingest account that sends first.
CREATE FUNCTION ctm_source_claim(p_credential text, p_tenant text, p_source text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER AS $fn$
DECLARE
    who text := ctm_require_role(p_credential, 'ingest', 'operator');
    p   record;
BEGIN
    PERFORM pg_advisory_xact_lock(7310003);
    SELECT * INTO p FROM principal WHERE principal_id = who AND role = 'ingest';
    IF p.tenant_id <> p_tenant THEN
        RAISE EXCEPTION 'account % belongs to another tenant than %', who, p_tenant USING ERRCODE = '42501';
    END IF;
    IF EXISTS (SELECT 1 FROM usage_source s WHERE (s.tenant_id, s.source) = (p_tenant, p_source)
               AND (s.confirmed_at IS NOT NULL OR EXISTS (
                    SELECT 1 FROM usage_source_account a WHERE (a.tenant_id, a.source) = (p_tenant, p_source)))) THEN
        RAISE EXCEPTION 'source % of tenant % is already taken', p_source, p_tenant USING ERRCODE = '42501';
    END IF;
    PERFORM ctm_audit_append('INSERT', 'usage_source', NULL,
                             jsonb_build_object('tenant_id', p_tenant, 'source', p_source, 'account', p.principal_id));
    INSERT INTO usage_source (tenant_id, source) VALUES (p_tenant, p_source) ON CONFLICT DO NOTHING;
    IF p.principal_id IS NOT NULL THEN
        INSERT INTO usage_source_account VALUES (p_tenant, p_source, p.principal_id);
    END IF;
END $fn$;

-- From now on the usage of this source counts, also what is already stored. Idempotent.
CREATE FUNCTION ctm_source_confirm(p_credential text, p_tenant text, p_source text, p_reason text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER AS $fn$
DECLARE context text := ctm_role();
BEGIN
    IF p_source = 'workbook' THEN                                 -- finance may import workbooks
        PERFORM ctm_require_role(p_credential, 'operator', 'finance');
    ELSE
        PERFORM ctm_require_role(p_credential, 'operator');
    END IF;
    IF EXISTS (SELECT 1 FROM usage_source WHERE tenant_id = p_tenant AND source = p_source AND confirmed_at IS NOT NULL) THEN
        RETURN;
    END IF;
    PERFORM pg_advisory_xact_lock(7310003);
    PERFORM ctm_audit_append('UPDATE', 'usage_source', NULL, jsonb_build_object(
        'tenant_id', p_tenant, 'source', p_source, 'confirmed_by', ctm_actor(), 'reason', p_reason));
    PERFORM set_config('ctm.role', 'system', true);               -- finance has no right to sources otherwise
    INSERT INTO usage_source (tenant_id, source, confirmed_at, confirmed_by, reason)
    VALUES (p_tenant, p_source, now(), ctm_actor(), p_reason)
    ON CONFLICT (tenant_id, source) DO UPDATE SET confirmed_at = EXCLUDED.confirmed_at,
        confirmed_by = EXCLUDED.confirmed_by, reason = EXCLUDED.reason;
    INSERT INTO usage_change (hour, tenant_id, deployment_id)
    SELECT date_trunc('hour', ts_start), tenant_id, deployment_id FROM usage_interval WHERE tenant_id = p_tenant AND source = p_source
    UNION
    SELECT date_trunc('hour', ts_start), tenant_id, deployment_id FROM usage_hold
    WHERE tenant_id = p_tenant AND reason = 'UNCONFIRMED_SOURCE';
    PERFORM set_config('ctm.role', context, true);
END $fn$;

CREATE FUNCTION ctm_source_account(p_credential text, p_tenant text, p_source text, p_account text, p_allowed boolean, p_reason text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER AS $fn$
BEGIN
    PERFORM ctm_require_role(p_credential, 'operator');
    PERFORM pg_advisory_xact_lock(7310003);
    IF NOT EXISTS (SELECT 1 FROM usage_source WHERE tenant_id = p_tenant AND source = p_source) THEN
        RAISE EXCEPTION 'no such source' USING ERRCODE = 'CTM01';
    END IF;
    IF p_allowed AND NOT EXISTS (SELECT 1 FROM principal WHERE principal_id = p_account AND role = 'ingest') THEN
        RAISE EXCEPTION 'no ingest account with this ID' USING ERRCODE = 'CTM01';
    END IF;
    PERFORM ctm_audit_append('UPDATE', 'usage_source', NULL, jsonb_build_object(
        'tenant_id', p_tenant, 'source', p_source, 'account', p_account, 'allowed', p_allowed, 'reason', p_reason));
    IF p_allowed THEN
        INSERT INTO usage_source_account VALUES (p_tenant, p_source, p_account) ON CONFLICT DO NOTHING;
    ELSE
        DELETE FROM usage_source_account WHERE (tenant_id, source, principal_id) = (p_tenant, p_source, p_account);
    END IF;
END $fn$;

-- ---------- decisions about usage ----------------------------------------
CREATE FUNCTION ctm_policy_add(p_credential text, p_scope bigint, p_mode text, p_primary text, p_feeds text[], p_namespace text,
                               p_from timestamptz, p_to timestamptz, p_reason text)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER AS $fn$
DECLARE
    s  usage_scope;
    id bigint;
BEGIN
    PERFORM ctm_require_role(p_credential, 'operator');
    PERFORM pg_advisory_xact_lock(7310003);
    SELECT * INTO STRICT s FROM usage_scope WHERE scope_id = p_scope;
    INSERT INTO usage_source_policy (tenant_id, scope_id, revision, mode, valid_from, valid_to, primary_producer, event_namespace,
                                     actor, reason)
    VALUES (s.tenant_id, p_scope, (SELECT coalesce(max(revision), 0) + 1 FROM usage_source_policy WHERE scope_id = p_scope),
            p_mode, p_from, p_to, p_primary, p_namespace, ctm_actor(), p_reason)
    RETURNING policy_id INTO id;
    INSERT INTO usage_policy_feed (tenant_id, scope_id, policy_id, mode, primary_producer, producer_id, feed_kind)
    SELECT s.tenant_id, p_scope, id, p_mode, p_primary, f, CASE p_mode WHEN 'single_source' THEN 'mirror' ELSE 'required' END
    FROM unnest(p_feeds) f;
    PERFORM ctm_audit_append('INSERT', 'usage_source_policy', NULL, jsonb_build_object(
        'policy_id', id, 'mode', p_mode, 'primary', p_primary, 'feeds', p_feeds, 'reason', p_reason, 'tenant_id', s.tenant_id,
        'app_id', s.app_id, 'deployment_id', s.deployment_id, 'api_key_id', s.api_key_id, 'route_tier', s.route_tier));
    RETURN id;
END $fn$;

-- Returns false if there is no open policy with this ID.
CREATE FUNCTION ctm_policy_close(p_credential text, p_policy bigint, p_to timestamptz, p_reason text)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER AS $fn$
BEGIN
    PERFORM ctm_require_role(p_credential, 'operator');
    PERFORM pg_advisory_xact_lock(7310003);
    UPDATE usage_source_policy SET valid_to = p_to, close_reason = p_reason WHERE policy_id = p_policy;
    IF NOT FOUND THEN
        RETURN false;
    END IF;
    PERFORM ctm_audit_append('UPDATE', 'usage_source_policy', NULL,
                             jsonb_build_object('policy_id', p_policy, 'valid_to', p_to, 'reason', p_reason));
    RETURN true;
END $fn$;

-- ---------- billing basis -------------------------------------------------
-- A note stays until ctm_basis_resolve() of the transaction that marked it has judged the hour.
ALTER TABLE usage_change ADD COLUMN resolving xid8;
CREATE POLICY change_mark ON usage_change FOR UPDATE USING (ctm_role() IN ('system', 'operator', 'finance'));

CREATE FUNCTION ctm_whole_hours(p_start timestamptz, p_end timestamptz) RETURNS void LANGUAGE plpgsql IMMUTABLE AS $fn$
BEGIN
    IF p_start IS NULL OR p_end IS NULL OR NOT isfinite(p_start) OR NOT isfinite(p_end)
       OR extract(epoch FROM p_start) % 3600 <> 0 OR extract(epoch FROM p_end) % 3600 <> 0 THEN
        RAISE EXCEPTION 'usage is judged in whole UTC hours' USING ERRCODE = 'CTM01';
    END IF;
END $fn$;

-- request_rollup rows are derived from request_usage, by nobody else.
CREATE FUNCTION ctm_rollup_requests(p_start timestamptz, p_end timestamptz) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET timezone = 'UTC' AS $fn$
DECLARE n bigint;
BEGIN
    PERFORM ctm_whole_hours(p_start, p_end);
    PERFORM pg_advisory_xact_lock(7310003);                       -- ctm_basis_resolve() reads the same rows
    DELETE FROM usage_interval WHERE source = 'request_rollup' AND ts_start >= p_start AND ts_start < p_end;
    INSERT INTO usage_interval (ts_start, ts_end, tenant_id, app_id, api_key_id, deployment_id, route_tier,
                                input_tokens, cache_write_tokens, cache_read_tokens, output_tokens, reasoning_tokens,
                                requests, failed_requests, source)
    SELECT date_trunc('hour', ts), date_trunc('hour', ts) + interval '1 hour', tenant_id, app_id, api_key_id,
           deployment_id, route_tier, sum(input_tokens), sum(cache_write_tokens), sum(cache_read_tokens),
           sum(output_tokens), sum(reasoning_tokens), count(*), count(*) FILTER (WHERE status <> 'ok'), 'request_rollup'
    FROM request_usage WHERE ts >= p_start AND ts < p_end
    GROUP BY 1, 2, 3, 4, 5, 6, 7;
    GET DIAGNOSTICS n = ROW_COUNT;
    RETURN n;
END $fn$;

-- keep: the stored request counts. replace: the later delivery counts.
CREATE FUNCTION ctm_request_conflict_decide(p_credential text, p_conflict bigint, p_decision text, p_reason text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET timezone = 'UTC' AS $fn$
DECLARE
    c   usage_request_conflict;
    old request_usage;
    new request_usage;
    h   timestamptz;
BEGIN
    PERFORM ctm_require_role(p_credential, 'operator');
    PERFORM pg_advisory_xact_lock(7310003);
    SELECT * INTO c FROM usage_request_conflict WHERE conflict_id = p_conflict AND decision IS NULL FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no open conflict with this ID' USING ERRCODE = 'CTM01';
    END IF;
    IF p_decision = 'replace' THEN
        SELECT * INTO STRICT old FROM request_usage WHERE request_id = c.request_id;
        IF old.tenant_id <> c.tenant_id THEN
            RAISE EXCEPTION 'this request_id belongs to another tenant: send the request again under a unique ID'
                USING ERRCODE = 'CTM01';
        END IF;
        new := jsonb_populate_record(NULL::request_usage, c.claimed);
        UPDATE request_usage SET ts = new.ts, tenant_id = new.tenant_id, app_id = new.app_id, deployment_id = new.deployment_id,
            api_key_id = new.api_key_id, route_tier = new.route_tier, status = new.status, input_tokens = new.input_tokens,
            cache_write_tokens = new.cache_write_tokens, cache_read_tokens = new.cache_read_tokens,
            output_tokens = new.output_tokens, reasoning_tokens = new.reasoning_tokens
        WHERE request_id = c.request_id;
        FOR h IN SELECT DISTINCT date_trunc('hour', t) FROM unnest(ARRAY[old.ts, new.ts]) t ORDER BY 1 LOOP
            PERFORM ctm_rollup_requests(h, h + interval '1 hour');
        END LOOP;
    END IF;
    UPDATE usage_request_conflict SET decision = p_decision, decided_by = ctm_actor(), decided_at = now(), reason = p_reason
    WHERE conflict_id = p_conflict;
    PERFORM ctm_audit_append('UPDATE', 'usage_request_conflict', NULL, jsonb_build_object(
        'conflict_id', p_conflict, 'request_id', c.request_id, 'decision', p_decision, 'reason', p_reason));
END $fn$;

-- First step of a rebuild: mark the notes, then complete the rollup. Evidence that commits later leaves a new note.
CREATE FUNCTION ctm_basis_begin(p_start timestamptz, p_end timestamptz) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET timezone = 'UTC' AS $fn$
DECLARE h timestamptz;
BEGIN
    PERFORM ctm_whole_hours(p_start, p_end);
    PERFORM pg_advisory_xact_lock(7310003);
    UPDATE usage_change SET resolving = pg_current_xact_id() WHERE hour >= p_start AND hour < p_end;
    -- requests that arrived after the worker passed their hour must not be missing from the basis
    FOR h IN SELECT q.h FROM (SELECT date_trunc('hour', ts) AS h, count(*) AS n FROM request_usage
                              WHERE ts >= p_start AND ts < p_end GROUP BY 1) q
             WHERE q.n > coalesce((SELECT sum(requests) FROM usage_interval WHERE source = 'request_rollup' AND ts_start = q.h), 0)
             ORDER BY 1 LOOP
        PERFORM ctm_rollup_requests(h, h + interval '1 hour');
    END LOOP;
END $fn$;

-- Bill one window of a policy if the stored evidence proves it. Returns false and changes nothing if not.
-- The application judges first and names the reason (engine/usage_basis.py). This is the same rule, for whoever calls.
CREATE FUNCTION ctm_basis_accept(p_policy bigint, a timestamptz, b timestamptz) RETURNS boolean LANGUAGE plpgsql AS $fn$
DECLARE
    p        record;
    feeds    text[];
    required text[];
    ok       boolean;
BEGIN
    SELECT q.policy_id, q.mode, q.primary_producer, q.event_namespace, s.* INTO STRICT p
    FROM usage_source_policy q JOIN usage_scope s USING (tenant_id, scope_id) WHERE q.policy_id = p_policy;
    feeds := ARRAY(SELECT producer_id FROM usage_policy_feed WHERE policy_id = p_policy);
    required := CASE p.mode WHEN 'single_source' THEN ARRAY[p.primary_producer] ELSE p.primary_producer || feeds END;
    IF EXISTS (SELECT 1 FROM unnest(required) r WHERE NOT EXISTS (
                   SELECT 1 FROM usage_source s WHERE s.tenant_id = p.tenant_id AND s.source = r AND s.confirmed_at IS NOT NULL)) THEN
        RETURN false;
    END IF;

    WITH reported AS (                                            -- aggregates of this scope that touch the window
        SELECT u.*, coalesce(max(ts_end) OVER (PARTITION BY source ORDER BY ts_start, ts_end, usage_id
                                               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) > ts_start, false) AS repeats
        FROM usage_interval u
        WHERE u.tenant_id = p.tenant_id AND u.app_id = p.app_id AND u.deployment_id = p.deployment_id
          AND u.api_key_id IS NOT DISTINCT FROM p.api_key_id AND u.route_tier IS NOT DISTINCT FROM p.route_tier
          AND u.ts_start > a - interval '1 day' AND u.ts_start < b AND u.ts_end > a
    ), stated AS (                                                -- the latest statement of each required producer
        SELECT DISTINCT ON (producer_id) producer_id, state, declared FROM usage_coverage
        WHERE policy_id = p_policy AND ts_start = a AND ts_end = b AND producer_id = ANY (required)
        ORDER BY producer_id, revision DESC
    ), observed AS (
        SELECT o.* FROM usage_observation o
        WHERE p.mode = 'event_identity' AND o.scope_id = p.scope_id AND o.ts_start < b AND o.ts_end > a
          AND NOT EXISTS (SELECT 1 FROM usage_observation n WHERE n.supersedes = o.observation_id)
    ), event AS (
        SELECT o.producer_id, c.event_id, c.occurred_at, c.outcome, c.input_tokens, c.cache_write_tokens, c.cache_read_tokens,
               c.output_tokens, c.reasoning_tokens
        FROM observed o JOIN usage_event_claim c USING (observation_id)
        UNION ALL
        SELECT 'request_rollup', request_id, ts, status, coalesce(input_tokens, 0), coalesce(cache_write_tokens, 0),
               coalesce(cache_read_tokens, 0), coalesce(output_tokens, 0), coalesce(reasoning_tokens, 0)
        FROM request_usage r
        WHERE p.mode = 'event_identity' AND r.tenant_id = p.tenant_id AND r.app_id = p.app_id AND r.deployment_id = p.deployment_id
          AND r.api_key_id IS NOT DISTINCT FROM p.api_key_id AND r.route_tier IS NOT DISTINCT FROM p.route_tier
          AND r.ts >= a AND r.ts < b
    ), counted AS (                                               -- what the required producers delivered
        SELECT source AS producer_id, requests, failed_requests, input_tokens, cache_write_tokens, cache_read_tokens,
               output_tokens, reasoning_tokens
        FROM reported WHERE p.mode = 'single_source'
        UNION ALL
        SELECT producer_id, 1, (outcome <> 'ok')::int, input_tokens, cache_write_tokens, cache_read_tokens, output_tokens,
               reasoning_tokens
        FROM event
    ), total AS (
        SELECT r AS producer_id, coalesce(sum(requests), 0) AS requests, coalesce(sum(failed_requests), 0) AS failed_requests,
               coalesce(sum(input_tokens), 0) AS input_tokens, coalesce(sum(cache_write_tokens), 0) AS cache_write_tokens,
               coalesce(sum(cache_read_tokens), 0) AS cache_read_tokens, coalesce(sum(output_tokens), 0) AS output_tokens,
               coalesce(sum(reasoning_tokens), 0) AS reasoning_tokens
        FROM unnest(p.primary_producer || feeds) r LEFT JOIN counted c ON c.producer_id = r GROUP BY r
    )
    SELECT NOT EXISTS (                                           -- every required producer closed the window with these totals
               SELECT 1 FROM unnest(required) r LEFT JOIN stated s ON s.producer_id = r LEFT JOIN total t ON t.producer_id = r
               WHERE s.state IS DISTINCT FROM 'complete' OR s.declared IS DISTINCT FROM (to_jsonb(t) - 'producer_id'))
       AND NOT EXISTS (
               SELECT 1 FROM reported
               WHERE least(input_tokens, cache_write_tokens, cache_read_tokens, output_tokens, reasoning_tokens, failed_requests,
                           requests - failed_requests) < 0
                  OR (p.mode = 'single_source' AND (ts_start < a OR ts_end > b OR source <> ALL (p.primary_producer || feeds)
                                                    OR (repeats AND source = p.primary_producer))))
       AND NOT EXISTS (                                           -- a mirror that saw more work disproves the owner
               SELECT 1 FROM total m JOIN total o ON o.producer_id = p.primary_producer
               WHERE p.mode = 'single_source' AND m.producer_id = ANY (feeds)
                 AND (m.requests > o.requests OR m.input_tokens > o.input_tokens OR m.cache_write_tokens > o.cache_write_tokens
                      OR m.cache_read_tokens > o.cache_read_tokens OR m.output_tokens > o.output_tokens
                      OR m.reasoning_tokens > o.reasoning_tokens))
       AND NOT EXISTS (                                           -- each observation is complete, undisputed and in place
               SELECT 1 FROM observed o
               WHERE o.ts_start < a OR o.ts_end > b OR o.producer_id = 'request_rollup' OR o.producer_id <> ALL (required)
                  OR EXISTS (SELECT 1 FROM usage_observation_conflict x WHERE x.observation_id = o.observation_id)
                  OR (SELECT (count(*), count(*) FILTER (WHERE outcome <> 'ok'), sum(input_tokens), sum(cache_write_tokens),
                              sum(cache_read_tokens), sum(output_tokens), sum(reasoning_tokens),
                              bool_and(event_namespace = p.event_namespace AND occurred_at >= o.ts_start AND occurred_at < o.ts_end))
                             IS DISTINCT FROM
                             (o.requests, o.failed_requests, o.input_tokens::numeric, o.cache_write_tokens::numeric,
                              o.cache_read_tokens::numeric, o.output_tokens::numeric, o.reasoning_tokens::numeric, true)
                      FROM usage_event_claim c WHERE c.observation_id = o.observation_id))
       AND NOT EXISTS (
               SELECT 1 FROM event WHERE producer_id <> ALL (required)
                                      OR outcome NOT IN ('ok', 'error', 'timeout', 'cancelled', 'quality_fail'))
       AND NOT EXISTS (                                           -- all producers describe an event in the same way
               SELECT 1 FROM event GROUP BY event_id
               HAVING count(DISTINCT (occurred_at, outcome, input_tokens, cache_write_tokens, cache_read_tokens, output_tokens,
                                      reasoning_tokens)) > 1)
       AND NOT EXISTS (                                           -- an aggregate without its events must not disappear
               SELECT 1 FROM (
                   SELECT source, sum(requests) AS n, sum(input_tokens) AS i, sum(cache_write_tokens) AS w,
                          sum(cache_read_tokens) AS r, sum(output_tokens) AS o, sum(reasoning_tokens) AS t
                   FROM reported WHERE p.mode = 'event_identity' AND source <> 'request_rollup' GROUP BY source) x
               LEFT JOIN total t ON t.producer_id = x.source
               WHERE (x.n, x.i, x.w, x.r, x.o, x.t) IS DISTINCT FROM (t.requests, t.input_tokens, t.cache_write_tokens,
                                                                      t.cache_read_tokens, t.output_tokens, t.reasoning_tokens))
       AND NOT EXISTS (                                           -- the same event at another time or in another scope
               SELECT 1 FROM event e JOIN usage_event_claim c
                    ON (c.tenant_id, c.event_namespace, c.event_id) = (p.tenant_id, p.event_namespace, e.event_id)
               WHERE (c.scope_id <> p.scope_id OR c.occurred_at < a OR c.occurred_at >= b)
                 AND NOT EXISTS (SELECT 1 FROM usage_observation n WHERE n.supersedes = c.observation_id))
       AND NOT EXISTS (
               SELECT 1 FROM event e JOIN request_usage r ON r.request_id = e.event_id
               WHERE 'request_rollup' = ANY (required) AND r.tenant_id = p.tenant_id
                 AND (r.ts < a OR r.ts >= b OR r.app_id <> p.app_id OR r.deployment_id <> p.deployment_id
                      OR r.api_key_id IS DISTINCT FROM p.api_key_id OR r.route_tier IS DISTINCT FROM p.route_tier))
    INTO ok;
    IF NOT ok THEN
        RETURN false;
    END IF;

    IF p.mode = 'single_source' THEN
        INSERT INTO billable_usage_interval (usage_id, ts_start, ts_end, tenant_id, app_id, api_key_id, deployment_id, route_tier,
            input_tokens, cache_write_tokens, cache_read_tokens, output_tokens, reasoning_tokens, requests, failed_requests,
            source, basis, policy_id)
        SELECT usage_id, ts_start, ts_end, tenant_id, app_id, api_key_id, deployment_id, route_tier,
            input_tokens, cache_write_tokens, cache_read_tokens, output_tokens, reasoning_tokens, requests, failed_requests,
            source, 'single_source', p_policy
        FROM usage_interval u
        WHERE u.tenant_id = p.tenant_id AND u.app_id = p.app_id AND u.deployment_id = p.deployment_id
          AND u.api_key_id IS NOT DISTINCT FROM p.api_key_id AND u.route_tier IS NOT DISTINCT FROM p.route_tier
          AND u.ts_start >= a AND u.ts_start < b AND u.source = p.primary_producer;
    ELSE
        INSERT INTO billable_usage_interval (ts_start, ts_end, tenant_id, app_id, api_key_id, deployment_id, route_tier,
            input_tokens, cache_write_tokens, cache_read_tokens, output_tokens, reasoning_tokens, requests, failed_requests,
            source, basis, policy_id)
        SELECT a, b, p.tenant_id, p.app_id, p.api_key_id, p.deployment_id, p.route_tier, sum(input_tokens), sum(cache_write_tokens),
            sum(cache_read_tokens), sum(output_tokens), sum(reasoning_tokens), count(*), count(*) FILTER (WHERE outcome <> 'ok'),
            (SELECT string_agg(r, '+' ORDER BY r COLLATE "C") FROM unnest(required) r), 'event_identity', p_policy
        FROM (
            SELECT c.event_id, c.outcome, c.input_tokens, c.cache_write_tokens, c.cache_read_tokens, c.output_tokens, c.reasoning_tokens
            FROM usage_observation o JOIN usage_event_claim c USING (observation_id)
            WHERE o.scope_id = p.scope_id AND o.ts_start < b AND o.ts_end > a
              AND NOT EXISTS (SELECT 1 FROM usage_observation n WHERE n.supersedes = o.observation_id)
            UNION                                                 -- equal descriptions of one event become one row
            SELECT request_id, status, coalesce(input_tokens, 0), coalesce(cache_write_tokens, 0), coalesce(cache_read_tokens, 0),
                   coalesce(output_tokens, 0), coalesce(reasoning_tokens, 0)
            FROM request_usage r
            WHERE r.tenant_id = p.tenant_id AND r.app_id = p.app_id AND r.deployment_id = p.deployment_id
              AND r.api_key_id IS NOT DISTINCT FROM p.api_key_id AND r.route_tier IS NOT DISTINCT FROM p.route_tier
              AND r.ts >= a AND r.ts < b) e
        HAVING count(*) > 0;
    END IF;
    RETURN true;
END $fn$;

-- Second step: rebuild the basis and the holds of whole hours. The caller names the policy windows that it wants to
-- hold, with the reason, and those that it accepts (reason NULL). A window without a judgment, or without proof, is held.
CREATE FUNCTION ctm_basis_resolve(p_start timestamptz, p_end timestamptz, p_policies bigint[], p_from timestamptz[], p_reasons text[])
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET timezone = 'UTC' AS $fn$
DECLARE
    changed text[];
    horizon timestamptz;
    w       record;
    n       bigint;
BEGIN
    PERFORM ctm_whole_hours(p_start, p_end);
    PERFORM pg_advisory_xact_lock(7310003);
    WITH seen AS (DELETE FROM usage_change WHERE hour >= p_start AND hour < p_end AND resolving = pg_current_xact_id()
                  RETURNING tenant_id)
    SELECT array_agg(DISTINCT tenant_id) INTO changed FROM seen;
    PERFORM ctm_basis_rebuild(p_start, p_end);

    -- nothing is expected from the future, but whatever is already stored must be decided
    SELECT greatest(now(), max(ts_end)) INTO horizon FROM usage_interval WHERE ts_start >= p_start AND ts_start < p_end;
    FOR w IN
        SELECT p.policy_id, s.*, greatest(h, p.valid_from) AS a, least(h + interval '1 hour', p.valid_to) AS b,
               d.policy_id IS NOT NULL AS judged, d.reason
        FROM generate_series(p_start, least(p_end, date_trunc('hour', horizon + interval '1 hour' - interval '1 microsecond'))
                                      - interval '1 hour', interval '1 hour') h
        JOIN usage_source_policy p ON p.valid_from < h + interval '1 hour' AND (p.valid_to IS NULL OR p.valid_to > h)
        JOIN usage_scope s USING (tenant_id, scope_id)
        LEFT JOIN unnest(p_policies, p_from, p_reasons) d(policy_id, a, reason)
             ON d.policy_id = p.policy_id AND d.a = greatest(h, p.valid_from)
        ORDER BY p.scope_id, a
    LOOP
        IF NOT w.judged THEN
            w.reason := 'NOT_JUDGED';
        ELSIF w.reason IS NULL AND NOT ctm_basis_accept(w.policy_id, w.a, w.b) THEN
            w.reason := 'UNVERIFIED_BASIS';
        END IF;
        IF w.reason IS NOT NULL THEN
            INSERT INTO usage_hold (ts_start, ts_end, tenant_id, app_id, api_key_id, deployment_id, route_tier, reason, policy_id)
            VALUES (w.a, w.b, w.tenant_id, w.app_id, w.api_key_id, w.deployment_id, w.route_tier, w.reason, w.policy_id);
        END IF;
    END LOOP;

    -- two contents for one request_id: hold the hour of both, in the tenant that sent the second one
    WITH place AS (
        SELECT date_trunc('hour', ts) AS h, tenant_id, app_id, api_key_id, deployment_id, route_tier
        FROM usage_request_conflict WHERE decision IS NULL AND ts >= p_start AND ts < p_end
        UNION
        SELECT date_trunc('hour', r.ts), r.tenant_id, r.app_id, r.api_key_id, r.deployment_id, r.route_tier
        FROM usage_request_conflict c JOIN request_usage r USING (request_id, tenant_id)
        WHERE c.decision IS NULL AND r.ts >= p_start AND r.ts < p_end
    ), gone AS (
        DELETE FROM billable_usage_interval b USING place p
        WHERE b.ts_start < p.h + interval '1 hour' AND b.ts_end > p.h
          AND (b.tenant_id, b.app_id, b.deployment_id) = (p.tenant_id, p.app_id, p.deployment_id)
          AND b.api_key_id IS NOT DISTINCT FROM p.api_key_id AND b.route_tier IS NOT DISTINCT FROM p.route_tier)
    INSERT INTO usage_hold (ts_start, ts_end, tenant_id, app_id, api_key_id, deployment_id, route_tier, reason)
    SELECT h, h + interval '1 hour', tenant_id, app_id, api_key_id, deployment_id, route_tier, 'DELIVERY_CONFLICT' FROM place;

    -- a final invoice never changes. If its usage did, somebody has to decide about a correction
    INSERT INTO alert (kind, severity, entity, day, message)
    SELECT 'late_usage', 'critical', i.invoice_id, i.period_start,
           'usage changed after this invoice became final; check whether a correction is needed'
    FROM invoice i
    WHERE i.status = 'final' AND i.tenant_id = ANY (changed) AND i.period_start::timestamp AT TIME ZONE 'UTC' < p_end
      AND i.period_end::timestamp AT TIME ZONE 'UTC' > p_start
      AND NOT EXISTS (SELECT 1 FROM invoice c WHERE c.corrects = i.invoice_id AND c.status = 'final')
      AND EXISTS (
          SELECT 1 FROM (
              SELECT deployment_id, token_class, sum(quantity) AS q FROM invoice_line
              WHERE invoice_id = i.invoice_id AND line_type = 'usage' GROUP BY 1, 2) l
          FULL JOIN (
              SELECT u.deployment_id, c.token_class, sum(c.n) AS q FROM billable_usage_interval u
              CROSS JOIN LATERAL (VALUES ('input', input_tokens), ('cache_write', cache_write_tokens),
                  ('cache_read', cache_read_tokens), ('output', output_tokens), ('reasoning', reasoning_tokens)) c(token_class, n)
              WHERE u.tenant_id = i.tenant_id AND u.ts_start >= i.period_start::timestamp AT TIME ZONE 'UTC'
                AND u.ts_start < i.period_end::timestamp AT TIME ZONE 'UTC'
              GROUP BY 1, 2) b USING (deployment_id, token_class)
          WHERE coalesce(l.q, 0) <> coalesce(b.q, 0))
    ON CONFLICT (kind, entity, day) DO NOTHING;

    INSERT INTO alert (kind, severity, entity, day, message)
    SELECT 'usage_hold', 'critical', app_id || ' / ' || deployment_id, (ts_start AT TIME ZONE 'UTC')::date,
           'usage not billable until resolved: ' || string_agg(DISTINCT reason, ', ')
    FROM usage_hold WHERE ts_start >= p_start AND ts_start < p_end GROUP BY 3, 4
    ON CONFLICT (kind, entity, day) DO UPDATE SET message = EXCLUDED.message, acknowledged = false
    WHERE alert.message <> EXCLUDED.message;

    SELECT count(*) INTO n FROM usage_hold WHERE ts_start >= p_start AND ts_start < p_end;
    RETURN n;
END $fn$;

-- ---------- rows that only these functions write --------------------------
CREATE POLICY derived_insert ON usage_interval AS RESTRICTIVE FOR INSERT
    WITH CHECK (source <> 'request_rollup' OR ctm_owns_tables(current_user));
CREATE POLICY derived_update ON usage_interval AS RESTRICTIVE FOR UPDATE
    USING (source <> 'request_rollup' OR ctm_owns_tables(current_user));
-- a workbook import replaces its own rows, nothing else is ever removed
CREATE POLICY derived_delete ON usage_interval AS RESTRICTIVE FOR DELETE
    USING (source = 'workbook' OR ctm_owns_tables(current_user));

-- The notes of 0006 are written with the rights of the owner, so nobody can add or leave out a note.
ALTER FUNCTION ctm_change_interval() SECURITY DEFINER;
ALTER FUNCTION ctm_change_request() SECURITY DEFINER;
ALTER FUNCTION ctm_change_scope_window() SECURITY DEFINER;
ALTER FUNCTION ctm_change_observation_conflict() SECURITY DEFINER;
ALTER FUNCTION ctm_change_policy() SECURITY DEFINER;

-- A temporary table must not stand in for a real one (see 0007). Now for every function that reads a table.
DO $$
DECLARE
    path text := (SELECT string_agg(quote_ident(s), ', ') FROM unnest(current_schemas(false)) s);
    fn   regprocedure;
BEGIN
    FOR fn IN SELECT p.oid FROM pg_proc p JOIN pg_language l ON l.oid = p.prolang
              WHERE p.pronamespace = current_schema()::regnamespace AND p.proname LIKE 'ctm\_%'
                AND (l.lanname = 'plpgsql' OR p.proname IN ('ctm_owns_tables', 'ctm_authenticate'))
    LOOP
        EXECUTE format('ALTER FUNCTION %s SET search_path = %s, pg_temp', fn, path);
        IF (SELECT prorettype <> 'trigger'::regtype AND proname <> 'ctm_audit_append' AND proname NOT LIKE 'ctm\_invoice%'
            FROM pg_proc WHERE oid = fn) THEN
            EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC', fn);  -- ctm migrate grants them, see accounts.py
        END IF;
    END LOOP;
END $$;
GRANT EXECUTE ON FUNCTION ctm_owns_tables(name) TO PUBLIC;       -- for the rules of usage_interval
