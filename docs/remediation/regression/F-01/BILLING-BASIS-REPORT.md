# F-01 billing basis: integration report

28 December 2026 · Merged with `d19db26`, completed by branch `fix/f01-acceptance` · **Closed by the owner's decision after the review and the F-08 cluster test**

Rollup, invoice, allocation, costs, rate card, trace and exports now read one
billing basis. Work that several feeds report is counted once, or it is held
and blocks the invoice. The engine modules of migrations 0003 and 0004 had been
tested before, but nothing in the product called them.

## What changed

| Part | Change |
| --- | --- |
| Migration 0005 | `billable_usage_interval` (what counts), `usage_hold` (what is undecided, with the reason), declared totals in `usage_coverage`, views `v_billable_usage_eot` and `v_billable_usage_energy`. History is judged during the upgrade. Final invoices are not touched. |
| `engine/usage_basis.py` | Builds the basis from policies, completion statements and evidence. |
| Migration 0006 | `usage_change` notes evidence that arrived after its hour was judged. `usage_request_conflict` keeps a request delivered twice with different content. A trigger refuses to finalize an invoice, also by direct SQL, while usage of its period is held or not judged. |
| Worker | Recomputes older hours with such notes, up to 48 per run. Raises `late_usage` if the usage of a final invoice changed. |
| Billing | Generation and finalization refresh the basis. A hold stops both. A draft whose usage, prices or energy changed cannot be finalized. |
| Migration 0013, `engine/usage_sources.py` | Every source of a tenant is registered with its accounts. A new source is held until an operator confirms it. Sources that already had data at the upgrade are confirmed. |
| Costing | A rate card is not published while usage of one of its deployments is held. |
| API | `POST /ingest/coverage`, `GET`/`POST /usage/policies`, `POST /usage/policies/{id}/close`, `GET /usage/holds`, `GET`/`POST /usage/sources`, member events in `POST /ingest/usage`. |

## Rules

| Situation | Result |
| --- | --- |
| New source of a tenant, not confirmed | HOLD `UNCONFIRMED_SOURCE`, also with a policy that needs this source. |
| Another account sends under the name of a source | Rejected with status 403, nothing is saved. |
| One confirmed feed for a scope | Counts. |
| Two feeds overlap, no policy | HOLD `AMBIGUOUS_SOURCES`, also with equal totals. |
| `single_source` | The owner counts, the mirror is evidence. |
| `event_identity` | The union of the events, by event ID. |
| Policy, but no completion statement for the hour | HOLD. |

## Result on the reproduced cases

| Case | Before | Without a policy | With event identity | Correct |
| --- | ---: | --- | ---: | ---: |
| B01 full overlap | USD 0.20 | HOLD | USD 0.10 | USD 0.10 |
| B02 partial overlap | USD 0.20 | HOLD | USD 0.15 | USD 0.15 |
| B03 independent | USD 0.20 | HOLD | USD 0.20 | USD 0.20 |

B03 is held without a policy on purpose. Totals alone cannot show that two
overlapping feeds describe different work.

## Acceptance cases

Automated in `tests/test_usage_basis.py`, `tests/test_usage_acceptance.py` and `tests/test_usage_sources.py`, on
PostgreSQL 16 and Python 3.12. The energy and cost cases use a metered fixture with
12 facility kWh and USD 100 per hour. Expected values come from the matrix.

| Status | Cases |
| --- | --- |
| Covered | B01-B03, E01-E11, S01-S05, S07, S08, X01-X04, X07, X08, X10-X13, X15 |
| Covered with a limit | X05 (reserved names rejected; the simulator has no reserved name), X06 (replay and one conflicting pair, both sessions at once), X09 (see limit 2), X14 (stale and forged results, held scope, separate valid batch; see limit 3) |
| Covered since migration 0013 | S06, with an exception for sources from before the upgrade (see limit 1) |

E07: the application cannot see that a producer substituted one event for another with
equal totals. The union then counts the event that the producer named.

Two defects outside the matrix were found with the metered fixture and fixed. An
invoice for hours that were metered but never allocated showed 0 kWh and an energy
adjustment of 0. A price list computed earlier could be published after its basis changed.

A manual upgrade from 0004 with 21,615 usage rows (30 days of demo data) produced no
holds, and allocating 31 days took 2.2 s. These figures come from one test container
and are not a capacity statement.

The same upgrade up to migration 0013, on 28 December 2026, took 0.9 s and also produced no holds. All
21,620 rows kept counting.

## Deviations from the matrix and known limits

1. Sources that already had data when migration 0013 ran are confirmed without a person
   (`confirmed_by = 'migration'`), because every existing installation would otherwise stop
   billing after the upgrade. The owner decided this on 28 December 2026. The workbook import
   and the demo data confirm their own sources.
2. Resolved with [F-10](../F-10/DATABASE-ACCOUNTS-REPORT.md): all services shared one database account, so
   whoever could run SQL with the operator or finance role could edit the basis itself. Now only database
   functions write it. Helm installations need `database.separateAccounts=true` for this.
3. A published rate card stays valid if its basis changes afterwards. Since migration 0012 the
   worker computes the prices again every hour and raises the alert `stale_rate_card` if one
   differs by more than 1 percent. Rate cards from before this migration and direct SQL
   writes to `rate_card` are not checked.
4. With `single_source`, independent work in a mirror is found only if the mirror
   reports more than the owner (S04).
5. The first `ingest` account that sends under a new name claims it, so check the account
   before you confirm. At the upgrade, every active `ingest` account keeps access to the
   existing sources, because the old data does not show who sent it; revoke what is not needed.
   An operator can send under every name. The tables of migration 0004 stay unused.
6. A `request_id` is unique across tenants. A second tenant with the same ID is held,
   not billed, and must send the request under another ID.
7. Decisions are not versioned: the basis holds the current state, and
   `usage_resolution` stays empty. For a final invoice, the frozen evidence shows what
   counted (F-06).
