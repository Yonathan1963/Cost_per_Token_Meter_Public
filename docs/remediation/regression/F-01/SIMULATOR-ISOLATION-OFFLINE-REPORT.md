# Simulator database isolation | Offline evidence for F-01

## Scope

Base commit `f8dc8c7ccda389df436a2b25cfeee8653868fb65` plus the four working-tree candidates below.
The synthetic inventory uses the base revision. The separate file digests identify the changes under test.
ADR-003-D and ADR-003-E remain proposed. F-01 remains open. Activation is blocked.

| Candidate | SHA256 | Encoding |
| --- | --- | --- |
| src/ctm/cli.py | 8d3ebafcc081fc86cd22b5c20e5ebb75a92ec3c990cc2d63036d5906289caf0a | LF |
| docker-compose.yml | 41169e8e2dd85bc28cec28d8b1725448b3c9677c267622da17c78d144b063093 | LF |
| tests/test_simulator_cli.py | d405a53e3c746ed38c69272f9f9df1d31a68c59dc5178c7b2ed71bc3136b430c | raw |
| docs/remediation/decisions/ADR-003-E-simulator-database-isolation.md | 894dd1df140b68c3edf6c14d1500e78c123fdb4d33a04bd081d376a5cb2f2468 | raw |

## Prior observations from the Windows run logs

4C.14F.5 recorded Ruff and 576 passing offline tests. The mocked simulator startup and forced return
showed zero database URL lookups and no observed database calls. In-memory protocol and mock HTTP
push traces matched the earlier controls. The Compose graph retained one declaration. Uses dropped
from eight to six across five database-bound services. The simulator remains the sixth application service.
Both inheritance paths were removed. The worker overlap remains.

4C.14F.4C.2 used Helm 4.3.3. The default render omitted the simulator. The four enabled renders
showed only CTM_SIM_API_URL and CTM_SIM_INGEST_TOKEN as simulator environment keys.
The token was inline. No rendered network policy selected the simulator in those cases.
Cluster enforcement and effective runtime settings remain unverified.

- 4C.14F.5 SHA256 `fb450334c0ca995c1eb45b153cfd769d213dc5c2ead3c2908a29013dee8f50cc`
- 4C.14F.4C.2 SHA256 `f1e2a462c0082f83223ae35d1e7afd8da00c34bfcf948d1db9f9eac64d2413df`

## D18 replay at report generation

The four historical cases reproduce the original trace from 3d95279. The refresh exercises
a synthetic revision 4 inventory with simulator database access forbidden and five required services.
One synthetic replica per required service is in scope. All observed commands and paths are fixtures.

| Scenario | Expected and observed result |
| --- | --- |
| Missing sessions in both orders | REJECT with eight UNRESOLVED_SOURCE findings |
| Complete synthetic sessions in both orders | OFFLINE_PASS with zero findings |
| Original inherited binding under the new policy | REJECT with one UNEXPECTED_DATABASE_BINDING |
| Observed simulator raw path | REJECT with one UNEXPECTED_DATABASE_BINDING |
| Incorrect inventory digest | DUTY_INVENTORY_DRIFT with reason PIN |
| Complete evidence after errors | OFFLINE_PASS with zero findings |

The eight missing paths comprise pool for api, worker, collector, migrate and seed,
plus raw for worker, collector and migrate. Synthetic success demonstrates the positive control only.

- Historical D18 SHA256 `96801a798a7d0a61d5225d32fa193aa5949d87ca0e3b46634a3ecad4e42486e5`
- Synthetic inventory SHA256 `544812aca28c5133f6f33e63c5bd69b8144ca0904be0a37d26bbec5a56b60b45`
- 4C.14F.6 SHA256 `c64437ff6c0e36e99eed8146d361fd271c102b2f12a00ffd878eb6bf9cf82833`

## Outstanding evidence

Review the simulator policy and actual deployment configuration. Obtain trusted live identity
and session evidence for each required replica and path. Review ingest token handling and egress
controls separately. The mock push rollover test left a prior minute without a retry after the
minute changed in the observed window. Delivery reliability remains open.
