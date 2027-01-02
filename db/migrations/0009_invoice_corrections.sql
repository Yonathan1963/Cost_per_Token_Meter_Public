-- =====================================================================
-- 0009 Corrections (F-09): the periods of two final invoices of a tenant
-- overlap only if one corrects the other. A correction credits the lines of
-- the old invoice and charges the period again, so its total is the difference.
-- Additive. Final invoices are not touched, also not if they already overlap.
-- =====================================================================

ALTER TABLE invoice ADD COLUMN corrects text REFERENCES invoice;
CREATE UNIQUE INDEX invoice_corrected_once ON invoice (corrects) WHERE status = 'final';

ALTER TABLE invoice_line DROP CONSTRAINT invoice_line_line_type_check;
ALTER TABLE invoice_line ADD CONSTRAINT invoice_line_line_type_check
    CHECK (line_type IN ('usage', 'capacity', 'energy_adjustment', 'credit'));

CREATE FUNCTION ctm_invoice_overlap_guard() RETURNS trigger LANGUAGE plpgsql AS $fn$
DECLARE
    old_inv record;
    other   text;
    problem text;
BEGIN
    IF NEW.corrects IS DISTINCT FROM OLD.corrects THEN
        NEW.basis_digest := NULL;                                 -- edited by hand, see 0008
    END IF;
    IF NEW.status IS DISTINCT FROM 'final' OR OLD.status = 'final' THEN
        RETURN NEW;
    END IF;
    PERFORM pg_advisory_xact_lock(424242);                        -- one finalization after the other, see 0008
    IF NEW.corrects IS NULL THEN
        SELECT invoice_id INTO other FROM invoice
        WHERE tenant_id = NEW.tenant_id AND status = 'final' AND invoice_id <> NEW.invoice_id
          AND period_start < NEW.period_end AND period_end > NEW.period_start ORDER BY invoice_id LIMIT 1;
        IF other IS NOT NULL THEN
            problem := format('its period overlaps the final invoice %s; only a correction may do that', other);
        ELSIF EXISTS (SELECT 1 FROM invoice_line WHERE invoice_id = NEW.invoice_id AND line_type = 'credit') THEN
            problem := 'only a correction can have credit lines';
        END IF;
    ELSE
        SELECT * INTO old_inv FROM invoice WHERE invoice_id = NEW.corrects;
        problem := CASE
            WHEN old_inv.status IS DISTINCT FROM 'final' THEN format('%s is not final, so it needs no correction', NEW.corrects)
            WHEN (old_inv.tenant_id, old_inv.period_start, old_inv.period_end, old_inv.currency)
                 IS DISTINCT FROM (NEW.tenant_id, NEW.period_start, NEW.period_end, NEW.currency)
                THEN format('tenant, period and currency must be those of %s', NEW.corrects)
            WHEN EXISTS (SELECT 1 FROM invoice WHERE corrects = NEW.corrects AND status = 'final' AND invoice_id <> NEW.invoice_id)
                THEN format('%s already has a correction; correct that one', NEW.corrects)
            WHEN EXISTS (
                (SELECT deployment_id, app_id, token_class, -quantity, unit_price_per_million, -amount
                 FROM invoice_line WHERE invoice_id = NEW.corrects AND line_type <> 'credit'
                 EXCEPT ALL
                 SELECT deployment_id, app_id, token_class, quantity, unit_price_per_million, amount
                 FROM invoice_line WHERE invoice_id = NEW.invoice_id AND line_type = 'credit')
                UNION ALL
                (SELECT deployment_id, app_id, token_class, quantity, unit_price_per_million, amount
                 FROM invoice_line WHERE invoice_id = NEW.invoice_id AND line_type = 'credit'
                 EXCEPT ALL
                 SELECT deployment_id, app_id, token_class, -quantity, unit_price_per_million, -amount
                 FROM invoice_line WHERE invoice_id = NEW.corrects AND line_type <> 'credit'))
                THEN format('its credit lines do not match the lines of %s', NEW.corrects) END;
    END IF;
    IF problem IS NOT NULL THEN
        RAISE EXCEPTION 'invoice % cannot become final: %', NEW.invoice_id, problem USING ERRCODE = 'CTM04';
    END IF;
    RETURN NEW;
END $fn$;
-- Runs just before the check of the fingerprint (invoice_zz_basis_guard).
CREATE TRIGGER invoice_zy_overlap_guard BEFORE UPDATE ON invoice
    FOR EACH ROW EXECUTE FUNCTION ctm_invoice_overlap_guard();

-- A temporary table must not stand in for a real one (see 0007).
DO $$
BEGIN
    EXECUTE format('ALTER FUNCTION ctm_invoice_overlap_guard() SET search_path = %s, pg_temp',
                   (SELECT string_agg(quote_ident(s), ', ') FROM unnest(current_schemas(false)) s));
END $$;
