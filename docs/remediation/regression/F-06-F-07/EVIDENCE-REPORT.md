# F-06 and F-07: frozen evidence of final invoices

28 December 2026 · Findings [F-06](../../../validation/findings/FINDINGS.md#f-06), [F-07](../../../validation/findings/FINDINGS.md#f-07) · Migration `0011_invoice_evidence.sql` · Tests `tests/test_invoice_evidence.py`

When an invoice becomes final, the database stores what it was computed from. The trace of a final invoice shows this evidence, so later changes of usage, energy or prices no longer alter it.

## What is stored

One row per final invoice in `invoice_evidence`, written in the same transaction as the status:

- the invoice and its lines
- usage per hour, application, API key, deployment, route, source and billing basis
- allocated energy per hour and deployment
- meter readings per meter and quality: number and kWh
- contract, prices, weights, placement, power prices and parameters that applied

The evidence, the fingerprint of a draft (F-04) and the check at finalization use the same database function for their inputs. One statement compares the fingerprint and builds the evidence, so both see the same data.

## Why invalid evidence cannot get in

Nobody submits evidence, so there is no payload to validate. The table accepts rows only from the finalization inside the database, and refuses changes and deletions for every role.

The finalization also adds up the usage in the evidence and compares it with the quantities on the lines. Before, a session with direct SQL could edit a quantity and renew the fingerprint.

The SHA-256 digest of the evidence is also written to the audit chain. Changing evidence and digest together therefore does not help.

## What a reader sees

`GET /api/v1/invoices/{id}/trace` and the button *Trace* name the state in `evidence.state`:

| State | When | Rows |
| --- | --- | --- |
| `frozen` | Final invoice, all checks passed | The evidence |
| `live` | Draft, or a request with `?live=true` | Data of today |
| `unavailable` | Final before migration 0011 | None |
| `damaged` | A check failed; `reason` names it | None |

Every request checks the digest, the format, the invoice, the lines and the audit entry. *Verify hash chain* does this for all final invoices. Tenants see only their own evidence, without power prices and parameters of the site.

## Cases

47 tests pass. They cover:

- later changes of usage, energy, prices, weights, contract, parameters and readings, each through the API (HA-07.1z32, z33), and deleted raw data
- five roles that try to insert, change, delete or empty evidence
- twelve manipulations by the owner of the tables with the protection switched off: missing, duplicated and changed rows, payload with a matching digest, malformed content, deleted evidence (HA-07.1z36, z39), and evidence copied from another invoice
- rollback, a repeated finalization, tenant isolation, corrections, old invoices and other time zones (HA-07.1z60)
- one evidence and one audit entry per final invoice (HA-07.1z61)

For 28 days of the demo rack (190,080 readings, 21,600 usage records in the database) finalizing takes about 3.2 seconds, the trace 0.03 seconds, and the evidence needs about 130 KB.

## Limits

1. The owner of the tables can switch off all rules. If this person also recomputes the whole audit chain, nobody notices. Only a copy of the digests outside the database would show it.
2. The evidence proves what the invoice was computed from. It does not prove that a gateway or a meter reported the right values.
3. A session with direct SQL can still edit the price or amount of a draft line, adjust the total and renew the fingerprint. The evidence then holds the edited line next to the real price, so the difference is visible, but nothing reports it.
4. Usage is stored per hour and readings per meter for the whole period. Single records and intervals are only in the live data.
5. Invoices that were final before the upgrade stay without evidence. The data of today cannot prove what counted then.
