-- =====================================================================
-- 0012 Origin of published prices (F-01, limit 3): remember from which
-- period a rate card was derived, so that the worker can warn if the same
-- calculation gives other prices today. Additive. Rate cards that are
-- already published are not checked, because their period is unknown.
-- =====================================================================
CREATE TABLE rate_card_source (
    rate_card_id text NOT NULL,
    valid_from   date NOT NULL,
    period_start timestamptz NOT NULL,
    period_end   timestamptz NOT NULL CHECK (period_end > period_start),
    prices       jsonb NOT NULL,         -- [[deployment_id, token_class, price_per_million], ...] as published
    published_at timestamptz NOT NULL DEFAULT now(),
    checked_at   timestamptz,
    PRIMARY KEY (rate_card_id, valid_from)
);
REVOKE ALL ON rate_card_source FROM PUBLIC;
