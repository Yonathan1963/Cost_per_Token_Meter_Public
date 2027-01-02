# HA-07 diagnostic record

[Report](README.md) · [Script index](SCRIPTS.md)

| Stage | Observation | Follow-up |
|---|---|---|
| o → o1 | The harness requested review after printing a separate baseline label. | The corrected run verified 20 cases under rollback. |
| z → z1 | Finalization timed out in ctm_audit_append on advisory key 424242. | Coordinate writer release from a separate session. Verify the wait before comparing commit and rollback. |
| z10 → z10a | A competing finalizer raised BillingError after the first commit. | Assert rejection, one transition and stable timestamp. Verify takeover separately after rollback. |
| z14 → z14a | Importing the workbook module failed because sample_day.json was missing. | Verify the fixture hash and presence inside the container before importing. |
| z15–z18 | Opposite lock acquisition orders reproduced SQLSTATE 40P01. | Check both orders, identify blocker and waiter, verify unchanged sources after rollback and inspect remaining locks. |
| z22 → z22a | PostgreSQL received literal parameter placeholders in the lock check. | Bind both session IDs. The corrected run found zero advisory locks. |
| z29–z31 | Direct SQL bypassed application-side day locks. | Retest pending writers, a committed SQL final and post-commit release after adding database protection. |
| z34 → z34a | Windows CreateProcess failed with WinError 206. | Pass the program through standard input. The reduced client command measured 375 UTF-16 units. |
| z42 → z42a | The test harness referenced an undefined doc variable. | Check SQL and CTM snapshots against usage and energy separately. Verify source resets and digest stability. |
| z58–z61 | No natural retries occurred in the final load sample. | Keep that result partial. Report forced timeout, recovery, exhaustion and later requests separately. |

Do not treat an interrupted harness as a failed business assertion. Retain the original failing case, the corrected control and whether the transaction committed or rolled back.
