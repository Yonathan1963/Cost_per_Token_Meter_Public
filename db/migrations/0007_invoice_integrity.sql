-- =====================================================================
-- 0007 Invoice integrity (F-02, F-03): the lines of a final invoice cannot
-- change in any way, and only a consistent draft can become final.
-- Rules only. Stored invoices are not touched or checked.
-- =====================================================================

-- ---------- lines (F-02) -------------------------------------------------
-- Checks the invoice a line leaves and the one it goes to. The lock makes line
-- writers and finalization wait for each other. The order avoids deadlocks
-- between two moves.
CREATE FUNCTION ctm_invoice_line_guard() RETURNS trigger LANGUAGE plpgsql AS $fn$
DECLARE
    ids    text[] := CASE TG_OP WHEN 'INSERT' THEN ARRAY[NEW.invoice_id]
                                WHEN 'DELETE' THEN ARRAY[OLD.invoice_id]
                                ELSE ARRAY[OLD.invoice_id, NEW.invoice_id] END;
    parent record;
    seen   text[] := '{}';
BEGIN
    FOR parent IN SELECT invoice_id, status FROM invoice WHERE invoice_id = ANY (ids) ORDER BY invoice_id FOR NO KEY UPDATE LOOP
        IF parent.status = 'final' THEN
            RAISE EXCEPTION 'invoice % is final and its lines cannot be changed', parent.invoice_id USING ERRCODE = 'CTM02';
        ELSIF parent.status IS DISTINCT FROM 'draft' THEN
            RAISE EXCEPTION 'invoice % is not a draft', parent.invoice_id USING ERRCODE = 'CTM02';
        END IF;
        seen := seen || parent.invoice_id;
    END LOOP;
    IF NOT ids <@ seen THEN
        RAISE EXCEPTION 'the invoice of this line does not exist or is not visible' USING ERRCODE = 'CTM02';
    END IF;
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END $fn$;
DROP TRIGGER invoice_line_guard ON invoice_line;
CREATE TRIGGER invoice_line_guard BEFORE INSERT OR UPDATE OR DELETE ON invoice_line
    FOR EACH ROW EXECUTE FUNCTION ctm_invoice_line_guard();

-- TRUNCATE does not run row triggers.
CREATE FUNCTION ctm_invoice_no_truncate() RETURNS trigger LANGUAGE plpgsql AS $fn$
BEGIN
    RAISE EXCEPTION '% cannot be truncated; delete drafts instead', TG_TABLE_NAME USING ERRCODE = 'CTM02';
END $fn$;
CREATE TRIGGER invoice_no_truncate BEFORE TRUNCATE ON invoice
    FOR EACH STATEMENT EXECUTE FUNCTION ctm_invoice_no_truncate();
CREATE TRIGGER invoice_line_no_truncate BEFORE TRUNCATE ON invoice_line
    FOR EACH STATEMENT EXECUTE FUNCTION ctm_invoice_no_truncate();

-- ---------- header (F-03) ------------------------------------------------
-- invoice_guard already protects a header that is final. This one guards the way there.
CREATE FUNCTION ctm_invoice_validity_guard() RETURNS trigger LANGUAGE plpgsql AS $fn$
DECLARE
    line_sum numeric;
    n        bigint;
    priced   bigint;
    problem  text;
BEGIN
    IF NEW.status = 'draft' THEN
        RETURN NEW;
    ELSIF NEW.status IS DISTINCT FROM 'final' THEN
        problem := 'the status must be draft or final';
    ELSIF TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM 'draft' THEN
        problem := 'an invoice must be a draft first';
    ELSIF current_setting('transaction_isolation') <> 'read committed' THEN
        -- an older snapshot would hide a line that was committed while this transaction waited
        problem := 'finalize in a READ COMMITTED transaction';
    ELSE
        SELECT sum(amount), count(*), count(amount) FILTER (WHERE amount <> 'NaN') INTO line_sum, n, priced
        FROM invoice_line WHERE invoice_id = NEW.invoice_id;
        problem := CASE
            WHEN NEW.finalized_at IS NULL THEN 'finalized_at is missing'
            WHEN n = 0 THEN 'it has no lines'
            WHEN priced < n THEN 'a line has no valid amount'
            WHEN NEW.total IS DISTINCT FROM line_sum THEN
                format('the total is %s, but the lines add up to %s', coalesce(NEW.total::text, 'missing'), line_sum) END;
    END IF;
    IF problem IS NOT NULL THEN
        RAISE EXCEPTION 'invoice % cannot be saved as %: %', NEW.invoice_id, coalesce(NEW.status, 'NULL'), problem
            USING ERRCODE = 'CTM02';
    END IF;
    RETURN NEW;
END $fn$;
CREATE TRIGGER invoice_validity_guard BEFORE INSERT OR UPDATE ON invoice
    FOR EACH ROW EXECUTE FUNCTION ctm_invoice_validity_guard();

-- A temporary table named "invoice" must not stand in for the real one.
DO $$
DECLARE
    path text := (SELECT string_agg(quote_ident(s), ', ') FROM unnest(current_schemas(false)) s);
    fn   text;
BEGIN
    FOREACH fn IN ARRAY ARRAY['ctm_invoice_line_guard', 'ctm_invoice_validity_guard', 'ctm_invoice_usage_guard'] LOOP
        EXECUTE format('ALTER FUNCTION %I() SET search_path = %s, pg_temp', fn, path);
    END LOOP;
END $$;
