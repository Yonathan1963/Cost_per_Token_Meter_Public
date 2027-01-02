# F-09: overlapping periods and corrections

28 December 2026 · [Findings](../../../validation/findings/FINDINGS.md#f-09) · Migration `0009_invoice_corrections.sql` · Tests `tests/test_invoice_corrections.py`

Two final invoices of a tenant can no longer charge the same period. The only exception is a correction that refers to the old invoice, as the owner decided on 28 December 2026.

## How a correction works

1. Open the final invoice and choose *Create correction*, or call `POST /api/v1/invoices/{id}/correction`.
2. The draft credits every line of the old invoice and charges the period again with the current usage, prices and energy. Its total is the difference.
3. Finalize it like any other draft. The old invoice does not change.

Example: an invoice charged USD 0.10 for 100 tokens, but it should have been 150. The correction credits USD 0.10 and charges USD 0.15. Its total is USD 0.05, and both invoices together charge USD 0.15.

The correction of `INV-x` is called `INV-x-C1`. If that is wrong too, `INV-x-C2` corrects `INV-x-C1`. Each invoice can be corrected once, so the chain has no branches. The CSV export has a new last column `corrects`.

## Rules in the database

They hold for the application, for direct SQL and for two sessions that finalize at the same time.

- An invoice without a reference becomes final only if no other final invoice of the tenant overlaps its period.
- A correction needs a final invoice of the same tenant, period and currency that has no correction yet.
- Its credit lines must be exactly the lines of the old invoice with the opposite sign.

## Cases

22 tests pass. They cover four kinds of overlap, adjacent periods, both tariffs, chains of three corrections, a full credit, outdated corrections (F-04), five manipulated corrections and two races between sessions. The buttons were tried in the browser with demo data.

## Limits

1. A correction has the same period as the old invoice. An invoice for a wrong period cannot be replaced by one for another period yet.
2. Final invoices that already overlapped before the upgrade stay as they are. This query, run as the database owner in one session, lists them:

   ```sql
   SELECT set_config('ctm.role', 'auditor', false);
   SELECT a.invoice_id, b.invoice_id AS overlaps
   FROM invoice a JOIN invoice b USING (tenant_id)
   WHERE a.status = 'final' AND b.status = 'final' AND a.corrects IS NULL AND b.corrects IS NULL
     AND a.invoice_id < b.invoice_id AND a.period_start < b.period_end AND a.period_end > b.period_start;
   ```

3. A correction is always created by a person. Late usage raises the alert `late_usage`, other late changes raise none.
4. If the currency of a tenant changed, the old invoice cannot be corrected until the currency is set back.
