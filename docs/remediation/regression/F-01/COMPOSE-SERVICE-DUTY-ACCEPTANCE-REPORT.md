# F-01 | Compose service duty offline acceptance

**18 of 18 criteria passed. Activation remains blocked.** The committed
Compose source passed structural validation. The synthetic review left
the simulator's database need unresolved, so the evaluator stopped at scope
validation. This is the expected D18 outcome.

## Scope and method

[Service duty design](../../COMPOSE-SERVICE-DUTY-DESIGN.md) defines the cases.
[ADR-003-D](../../decisions/ADR-003-D-provenance-based-configuration-binding.md)
remains proposed. F-01 and C04 remain open.

- Revision `3d952791847aa5209d4c6a16b279ea1cfd16fc02`
- Normalized 28-file manifest SHA256 `cb77accb1f4e47c9347406d01d80d64d0a9348d5f29eb9f7882c67a9cc6cd74c`
- Compose blob content SHA256 `955acc5f14343d774ee0f1bf1c77ea21e751799078008fe95e38270cb70bccf6`
- Windows, CPython 3.12.10, PyYAML 6.0.5. Five isolated processes
  repeated the same test definitions twice per group. The 51 configurations
  include controls and recovery, yielding 102 evaluations per replay.
- Synthetic inputs exercise the offline adapter. PASS means the observed
  decision or exception matched the case, including expected refusals.
  The replay checks repeatability using the original fixture logic.

## Observations

| Case | Observed outcome | Result |
| --- | --- | --- |
| D01 | Two replicas shared one approved login. Removing a replica's proof gave UNRESOLVED_SOURCE. | PASS |
| D02 | Distinct duty logins passed in both orders. Sharing a login raised two findings. | PASS |
| D03 | Equal values at distinct origins triggered BindingError MULTIPLE_BINDINGS. | PASS |
| D04 | An extra service without a database key triggered UNKNOWN_DUTY. | PASS |
| D05 | An identical inventory entry triggered DutyError AMBIGUOUS_DUTY. | PASS |
| D06 | An absent worker binding triggered MISSING_DATABASE_BINDING. | PASS |
| D07 | A forbidden simulator inherited a URL through a merge and triggered UNEXPECTED_DATABASE_BINDING. | PASS |
| D08 | An enabled simulator with unresolved need triggered ScopeError UNRESOLVED_SOURCE. | PASS |
| D09 | API and worker sharing a login produced two CROSS_DUTY_LOGIN findings. | PASS |
| D10 | Different worker and collector labels resolving to one login produced two CROSS_DUTY_LOGIN findings. | PASS |
| D11 | A shared origin without sessions produced three UNRESOLVED_SOURCE findings. | PASS |
| D12 | Unapproved raw access produced UNEXPECTED_DATABASE_BINDING once per channel and twice together. | PASS |
| D13 | The pool proof left the missing collector raw path UNRESOLVED_SOURCE. | PASS |
| D14 | A stale pin, profile change and unreviewed activation each produced DUTY_INVENTORY_DRIFT. | PASS |
| D15 | Command drift and substituting create-principal for seed produced DUTY_INVENTORY_DRIFT. | PASS |
| D16 | Visit 100,000 succeeded. Attempt 100,001 raised GRAPH_VISIT_LIMIT with the counter at 100,000. | PASS |
| D17 | UNKNOWN_DUTY preceded MISSING_DATABASE_BINDING in both orders. Both findings remained visible. | PASS |
| D18 | Six services passed structure checks. The unresolved simulator blocked approval in both orders. | PASS |

## D18 evidence boundary

One declaration generated eight uses across api, worker, collector,
migrate, seed and simulator. Worker and simulator each had an overlapping
route. The graph came from the committed YAML. Commands, entrypoint checks,
duties, plans and identity records were synthetic assumptions.

| Trial | Visits before and after evaluation | Outcome |
| --- | --- | --- |
| Main | 709 to 761 | ScopeError UNRESOLVED_SOURCE |
| Reversed | 709 to 761 | ScopeError UNRESOLVED_SOURCE |
| Invalid pin | 709 to 710 | DUTY_INVENTORY_DRIFT / PIN |
| Separate session control | 709 to 1,016 | REJECT with nine UNRESOLVED_SOURCE findings |

The control assumed a required simulator pool path solely to reach session
checks. Six pool and three raw proofs were missing in that fixture. The main
trial stopped earlier. No live session count or real simulator need follows
from the control. No actual credential resolution, Compose rendering, role
membership check, PostgreSQL connection or activation occurred.

## Replay evidence

External replay script CTM-4C.13G.1.ps1 SHA256
`1baffe4499dcc3713a395514340e694f28c807687bb24ad4b5ce17dfa0cbc0a4`.

| Group | Configurations | Trace SHA256 |
| --- | ---: | --- |
| `D01-D02` | 8 | `0c681a3662d72633f731e5c0b4fed7433e829ca840b0d6f6e91ba5a78d17ae4e` |
| `D03-D08` | 7 | `be7bca8a0f911464a4bb65e3e5d899df101d788f400f229571ac7cb0f6ef9096` |
| `D09-D13` | 20 | `e8441ad9d3bae0bc79d1b8c5549e2e289123e56f0a6bd263a02647215793d22b` |
| `D14-D17` | 12 | `2bd70e3c076f46dd00f87b12fce3e4bcce6d113204c4bff2d54141487e95a635` |
| `D18` | 4 | `96801a798a7d0a61d5225d32fa193aa5949d87ca0e3b46634a3ecad4e42486e5` |

Aggregate SHA256 `bf9cc755bdbf313f5d1460205cbe9f778967ec2027a2f32271a7051e9b9cc513` covers the ordered array of
[group name, configuration count, trace SHA256] rows serialized as compact JSON.

## Remaining work

Review simulator access and bootstrap isolation, reconcile rendered configuration
with source origins, then verify trusted target mappings, actual pool and raw
sessions, role membership, drift and recovery before deployment review.
