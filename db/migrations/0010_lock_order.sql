-- =====================================================================
-- 0010 Lock order (F-05): every transaction takes its locks in the order
--   1. billing basis (application only, see engine/locks.py)
--   2. audit chain
--   3. rows
-- The audit trigger took the second lock only after a row was locked. Two
-- transactions that changed the same rows could then wait for each other.
-- Additive. No data is changed.
-- =====================================================================

CREATE FUNCTION ctm_audit_lock() RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    PERFORM pg_advisory_xact_lock(424242);                        -- the same lock as in ctm_audit_append
    RETURN NULL;
END $fn$;

-- All audited tables, and the invoice lines: a changed line locks and changes its invoice.
DO $$
DECLARE t regclass;
BEGIN
    FOR t IN SELECT tgrelid FROM pg_trigger WHERE tgfoid = 'ctm_audit_trigger'::regproc AND NOT tgisinternal
             UNION SELECT 'invoice_line'::regclass
    LOOP
        EXECUTE format('CREATE TRIGGER a_audit_lock BEFORE INSERT OR UPDATE OR DELETE ON %s
                        FOR EACH STATEMENT EXECUTE FUNCTION ctm_audit_lock()', t);
    END LOOP;
END $$;
