# F-01 usage resolution engine

FIX-02.3C.23 | 19 December 2026 | **F-01 remains open**

The local Windows run passed 124 of 124 synthetic tests in 0.019 seconds.
The suite covers ten engine modules and a test-only composition fixture.
It checks token counts and holds. Invoice amounts and database behavior
remain outside this run.

## Evidence and scope

- Tested files committed through `03f224b9b14084d56d109af52365b85fe2fd235b` on main.
- Local environment used Windows PowerShell 5.1, isolated Python 3.12.10 and Ruff 0.17.8.
- FIX-02.3C.21 ran unittest discovery for `tests/test_usage_*.py` with local source imports.
  Each installation ran Ruff on its added files. The final run reported no skips or failures.
- FIX-02.3C.22 verified the test file digest in the working tree, index and commit.
  Local and remote main matched and the working tree was clean.
- GitHub CI run 50475215938 of the development repository
  passed test, image and helm. The 124 count comes from the local run.
  CI reported Node.js 20 deprecation warnings for checkout v4, setup-python v5 and setup-helm v4.
- The [migration checks](MIGRATION-0003-REPORT.md), original 17 baseline tests and
  [historical reproduction](baseline-reproduction/REPRODUCTION-REPORT.md) are separate evidence.

## Local test inventory

Each suffix identifies `tests/test_usage_<suffix>.py` and the corresponding
`src/ctm/engine/usage_<suffix>.py` where applicable. Pipeline is test-only.

| Suffix | Behavior | Passed | Commit |
| --- | --- | ---: | --- |
| resolution | Event union and claim provenance | 10 | `37cf664` |
| policy | Policy selection and source routing | 13 | `d3d54cd` |
| coverage | Completion evidence and revisions | 10 | `7f5930e` |
| manifest | Membership and class totals | 12 | `137a72e` |
| replay | Delivery replay and conflicts | 10 | `0929399` |
| corrections | Correction lineage | 12 | `483278f` |
| single_source | Owner and mirror handling | 12 | `49557ef` |
| event_window | Event windows and required feeds | 12 | `5b415c6` |
| event_batch | Cross-window conflicts | 12 | `773142d` |
| schedule | Independent window planning | 12 | `3b47065` |
| pipeline | Combined policy transition | 9 | `03f224b` |

## Results with synthetic evidence

Each event contributes 50 output tokens. Both producers supply trusted
membership and completion evidence. Both delivery orders and their retries
produce the same union. The original aggregate-only inputs lack these proofs.

| Matrix reference | Gateway | Requests | Unique events | Output tokens |
| --- | --- | --- | --- | ---: |
| E01 | AB | AB | AB | 100 |
| E02 | AB | BC | ABC | 150 |
| E03 | AB | CD | ABCD | 200 |

The unequal case uses A = 50, B = 80 and C = 20. The union contains 150
tokens and retains both observation references for B.

In the combined fixture, the owner corrects 90 tokens to 40 for 10:00-10:30 UTC.
The mirror adds zero. At 10:30 UTC the policy switches to event identity.
AB and BC supply 150 unique tokens through 11:00 UTC. The test sum is **190**.
The fixture selects active chain tips and routes both halves in test code.
It also checks an unresolved conflict, a missing predecessor, missing owner
or feed, coverage recovery, an unsplit crossing and equal-total substitution.

## Remaining integration gates

1. Load complete active scopes, policies and contractual boundaries independently
   of deliveries. Validate exact dimensions, producer authority and completion
   evidence. Missing inventory entries cannot be inferred by the planner.
2. Persist conflicts and holds. Check all competing claims and revisions under
   concurrency. Define approval of corrections and post-final adjustments.
3. Connect the shared basis to billing, allocation, costing, publication, API
   and workbook consumers. Verify legacy data and compare shadow results.
4. Execute the [acceptance matrix](F-01-TEST-MATRIX.md) separately, including
   monetary results, isolation, concurrency and recovery. Preserve B01-B03.
   This report changes no matrix verdict and authorizes no activation.

See [ADR-001](../../decisions/ADR-001-usage-source-ownership.md) and the
[implementation design](../../F-01-IMPLEMENTATION-DESIGN.md).
