# F-10 step 2: protected operations

28 December 2026 · Branch `feat/f10-protected-operations` · Migration `0014` · **Implemented, tested in the lab**

After [step 1](DATABASE-ACCOUNTS-REPORT.md) the API could still write the billing basis and the usage
sources, and read all token hashes. It no longer has these rights. Database functions of the owner do
this work, and they check it themselves.

## What changed

| Operation | Now |
| --- | --- |
| Sign in | The API sends the hash of the token and gets the account back. It cannot read stored hashes. |
| Create or disable an account, confirm a source, allow an account, add or close a policy, decide a request conflict | The function asks for the token hash of an active operator. The audit log names that operator, whatever the caller claims. |
| Import a workbook | Also finance may do this. It confirms only the source `workbook`. |
| Claim a new source | Needs the token hash of the ingest account that sends. |
| Rebuild the billing basis | The application judges each window and names the reason of a hold. The database writes the result. It bills a window only if the stored evidence proves it. |
| Roll up single requests | Only the database writes `request_rollup` rows. |

The rule for the billing basis now exists twice on purpose: in Python, which explains, and in the
database, which decides. If they differ, the window is held (`UNVERIFIED_BASIS`). A window that the
application leaves out is held too (`NOT_JUDGED`).

## Result

| Attempt with the account of the service | API | Worker |
| --- | --- | --- |
| Read token hashes | refused | refused |
| Change or delete the billing basis, a hold or a change note | refused | refused |
| Confirm a source, add a policy or create an account without an operator token | refused | refused |
| The same with the token of finance or of a gateway | refused | refused |
| Bill a held window by accepting it | stays held | stays held |
| Replace a table with a temporary one of the same name | no effect | no effect |

An operator who gets disabled loses these decisions immediately. For everything else the API still
remembers a token for up to 30 seconds.

## Checked

- During the whole test suite, each judgment is repeated with all windows accepted. The database
  must hold exactly the windows that the application holds.
- `tests/test_service_accounts.py` contains the attempts of the table.
- Installation from the previous version with real processes and separate accounts: migrated, then
  sign-in, allocation, a new source with its confirmation, a new account, the worker and the audit check.
- New installation: the API creates the first operator with its own account.
- One month with 99,000 requests and 720 windows: the database part takes about 4 seconds.
- Real cluster with the PgBouncer pooler: [all checks passed](../CLUSTER-CHECK-REPORT.md).

## Limits

1. The API stores usage, so somebody with its database password can add false usage under a confirmed
   source, or change stored aggregates. The basis then follows this evidence. It never contains
   usage that the stored evidence does not show.
2. Somebody who controls the API process sees the tokens that people send, and can use them.
3. While no active operator exists, the account of the API can create the first one. This is needed
   for a new installation. Create the operator before you open the system to others.
4. A service still sets its own context, so row-level security separates tenants only as long as the
   API works correctly.
5. If separate accounts were already on, old API pods fail between the migration and their
   replacement. Installations with one account are not affected, but this protection does not apply to them.
