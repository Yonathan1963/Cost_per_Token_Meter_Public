# F-04: drafts and their inputs

28 December 2026 · [Findings](../../../validation/findings/FINDINGS.md#f-04) · Migration `0008_invoice_basis.sql` · Tests `tests/test_invoice_basis.py`

A draft now stores a fingerprint (SHA-256) of everything it was computed from. The database computes the fingerprint again when the invoice becomes final and refuses if it differs. This also holds for direct SQL, and for changes that leave the rounded amount the same.

## What the fingerprint covers

| Input | Detail |
| --- | --- |
| Usage | Every row of the billing basis in the period, with its source and policy |
| Contract | The one valid on the first day, and the currency of the tenant |
| Prices | The rate card of the contract, valid on the first day |
| Weights | The token weights of the deployments used, and the default weights |
| Energy | The shares per hour and rack, the meter readings behind them, the placement of the GPUs, the PUE and emission parameters |
| Power prices | Only for the `three_part` tariff, for the sites involved |

Inputs that do not affect the invoice do not stop it, for example a price for the next month or a parameter of another site.

Changing a line, the total, the period or the currency by hand removes the fingerprint. Such a draft must be created again.

## How it behaves

- Creating and finalizing an invoice first share the energy again, so late or corrected meter readings count. Before, only changed usage caused this.
- Prices, contracts, parameters, weights, power prices and placements cannot change while an invoice is being closed. One session waits for the other: a change that commits first stops the finalization, a later one does not touch the final invoice.
- Usage and meter readings can still arrive during that moment. They then count as later than the invoice. Late usage raises the alert `late_usage`.
- A final invoice is never recomputed. A correction is a separate invoice, see [F-09](../../../validation/findings/FINDINGS.md#f-09).

## Cases

41 tests pass. 17 kinds of input change (HA-07.1t to y, z1 to z5) are refused by the application and by direct SQL, and the draft stays. After creating the draft again, it can be finalized. Six kinds of change run against finalization in two sessions, in both orders. The other tests cover hand edits, unrelated changes, repeated calculation, other time zones, and a price that changes while the draft is created.

With 190,300 meter readings and 21,625 usage rows in 31 days, an invoice for 28 days takes 2.9 s to create and 2.4 s to finalize. Before, it was 1.7 s and 1.2 s.

## What changes for users

- **Drafts from before the upgrade must be created again.**
- A period that is still running usually cannot be finalized, because new readings keep changing it.

## Limits

1. There is no alert if a price, contract or meter reading is changed after the invoice is final. Only late usage raises one.
2. If raw meter readings are deleted, the stored shares before the first remaining reading are kept. If the usage of such an hour changes later, its energy is shared again without readings and becomes 0. Delete readings only after the invoices of their period are final.
3. Direct SQL can compute and store a matching fingerprint for an edited draft. All services share one database account, so the database cannot tell who does this. Since migration 0011 edited quantities are refused anyway, see the [F-06 and F-07 report](../F-06-F-07/EVIDENCE-REPORT.md). Edited prices or amounts are not.
4. Default values in the program code are not part of the fingerprint. They only apply if the parameter table has no value.
