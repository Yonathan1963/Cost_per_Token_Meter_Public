# F-05: lock order of concurrent writers

28 December 2026 · [Findings](../../../validation/findings/FINDINGS.md#f-05) · Migration `0010_lock_order.sql` · Tests `tests/test_lock_order.py`

All writers now take their locks in one order, so they wait for each other instead of ending in a deadlock. Waiting is limited, and a finalization that the database aborts is repeated once.

## What went wrong

The audit chain has one lock for the whole database. It was taken only after a row was locked. Two sessions that changed the same rows could therefore wait for each other. The same happened between the application and direct SQL when both finalized one invoice.

The tests also showed two deadlocks that the lab had not covered:

- Two gateways that sent the same records in a different order. The API answered this with status 422, which means invalid data, so a gateway could drop the records.
- Two requests of one gateway with member events, for the same reason.

Two rollups of the same hours could also end in an error, because both inserted the same rows.

## The order

| Step | Lock | Who takes it |
| --- | --- | --- |
| 1 | Billing basis | Rollup, allocation, invoices, rate cards, usage decisions, workbook import, usage with member events |
| 2 | Audit chain | The database, before the first row of an audited table or of an invoice line changes |
| 3 | Rows | Everyone. Usage records, requests and meter states are sorted by key first. |

`src/ctm/engine/locks.py` describes the order for developers. The test suite fails if a code path takes the first lock after the second.

## Waiting and repeating

- A statement waits at most 30 seconds for a lock. `CTM_LOCK_TIMEOUT_S` changes this, 0 removes the limit.
- After a deadlock, a timeout or a serialization failure, the API answers with status **503** and `Retry-After: 5`. Nothing was saved, and the caller can repeat the call.
- Creating, correcting and finalizing an invoice and publishing a rate card are repeated once by the application, but only after the database confirmed the rollback.
- After a lost connection nothing is repeated, because nobody knows whether the first try was saved. Finalizing again is safe: a final invoice stays as it is, and the answer says that it is already final.
- The worker repeats its jobs in the next cycle anyway.

## Cases

16 tests pass. On the code before this change, seven of the eight tests with real concurrent writers fail. They cover:

- opposite orders of price changes, line edits, finalization by the application and by direct SQL, rollups and deliveries (HA-07.1z15 to z18)
- the real workbook import, the worker, price changes, usage and four finalizations at the same time
- a timeout that leaves the draft intact, a later success, and a repeated request that changes nothing (HA-07.1z59, z60)
- one deadlock that is repeated, two in a row that end with 503, and a lost connection

Throughput did not change measurably with four parallel writers: about 6,000 usage records and 1,600 audited changes per second, before and after.

## Limits

1. The order holds for single statements in direct SQL. A script that locks rows itself, for example with `SELECT ... FOR UPDATE`, or that changes rows of tables without audit in its own order can still cause a deadlock. The database then aborts one side, and nothing is saved.
2. Direct SQL has no time limit unless the session sets `lock_timeout`.
3. Audited changes run one after the other for the whole database. An allocation or invoice holds this lock until its commit, up to about 3 seconds for 28 days of the demo rack.
4. The repetition was tested with deadlocks that the test caused. None occurred on its own after the change.
