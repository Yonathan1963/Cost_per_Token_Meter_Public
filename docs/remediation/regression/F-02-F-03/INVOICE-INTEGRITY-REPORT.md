# F-02 and F-03: invoice integrity

28 December 2026 · [Findings](../../../validation/findings/FINDINGS.md#f-02) · Migration `0007_invoice_integrity.sql` · Tests `tests/test_invoice_integrity.py`

The database now enforces both rules, for the application and for direct SQL. They replace the lab preview 0003. The preview's error codes `Z7101` to `Z7105` became one code, `CTM02`, with the reason in the message.

## Rules

| Finding | Rule |
| --- | --- |
| F-02 | A line can only be added, changed, moved or deleted if every invoice involved is a draft. A move checks both invoices. |
| F-02 | `invoice` and `invoice_line` cannot be truncated, because TRUNCATE skips the rules for rows. |
| F-03 | An invoice starts as a draft. The only other status is `final`. |
| F-03 | A draft becomes final only with a finalization time, at least one line, a valid amount in every line and a total equal to the sum of the lines. |

A change to a line locks its invoice. A finalization in another session waits, then checks the new lines. In the other order, the line change waits and is refused.

## Cases

Without migration 0007, 24 of the 29 tests fail. With it, all pass.

| Lab case | Covered by |
| --- | --- |
| HA-07.1i, i.e. add or move lines into a final invoice | Seven prohibited changes, each as `system`, `operator` and `finance`, plus a tenant |
| HA-07.1j, o1 controls | Drafts can still be edited, moved, emptied, deleted and finalized |
| HA-07.1k to m, i.e. line change against finalization | Insert, update, delete and move, each in both orders, in separate sessions |
| HA-07.1o1, p, i.e. closure rules | Missing amount, NaN, no lines, direct final insert, missing time, wrong or missing total. A zero line stays valid. |
| Not in the lab | TRUNCATE, temporary tables with the same names, both changes in one statement, two opposite moves, older snapshots |

## What changes for users

- An invoice without lines can no longer be finalized. This affects a tenant with the `token` tariff and no usage in the period.
- SQL scripts that finalize must set `finalized_at` and use the default isolation level READ COMMITTED.

## Limits

1. The migration does not check invoices that are already final. This query, run as the database owner in one session, must return no rows:

   ```sql
   SELECT set_config('ctm.role', 'auditor', false);
   SELECT i.invoice_id, i.total, sum(l.amount) AS lines
   FROM invoice i LEFT JOIN invoice_line l USING (invoice_id)
   WHERE i.status = 'final'
   GROUP BY i.invoice_id
   HAVING count(l.amount) = 0 OR count(*) <> count(l.amount) OR i.total IS DISTINCT FROM sum(l.amount);
   ```

2. The rules check that an invoice agrees with itself, not that its amounts are right. Direct SQL can still change a draft line and the total together, then finalize. Since migration 0008 such a draft must be created again, see [F-04](../F-04/DRAFT-BASIS-REPORT.md).
3. All services share one database account, which owns the tables and could switch the rules off.
4. The rules do not compare invoices with each other. See [F-09](../../../validation/findings/FINDINGS.md#f-09).
