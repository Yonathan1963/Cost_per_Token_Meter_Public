# F-01 | K05 cold and warm measurement acceptance

**5 of 5 criteria passed** under the synthetic offline protocol in
[the resource matrix](COMPOSE-RESOURCE-ACCEPTANCE-MATRIX.md).
Base revision `1077f4cca5ab2e3fca522f0f52f81d0009d2f5d2` plus 27 local candidates.
Windows 11 build 26200, AMD64 Family 26 Model 36 Stepping 0, AuthenticAMD.
CPython 3.12.10 and PyYAML 6.0.5. No activation or D01-D18 coverage.

## Method and results

- K05-01 PASS. Two independent Python processes (-I -B) each ran one cold
  sample followed by three warm samples. Cold starts before test module
  import, excluding interpreter and harness startup. OS caches were uncontrolled.
- K05-02 PASS. Each sample used garbage collection followed by fresh
  tracemalloc tracing at depth one. Build time starts after test import and
  includes fixture construction and encoding. Lazy imports can occur here.
  Retained and build peak include traced imports. The peak was reset before
  evaluation. Extra peak measures the increase above the pre-call baseline
  during intake and evaluation. These values exclude untraced process memory.
- K05-03 PASS. Environment above. Durations use perf_counter_ns with tracing
  enabled. The external archive includes clock resolution and worker digest.
- K05-04 PASS. Every invocation used a fresh budget, 28 build visits and
  62 evaluation visits. All eight decisions were complete OFFLINE_PASS
  with no primary code and an empty ordered findings sequence.
- K05-05 PASS. Perturbing all six diagnostic values preserved acceptance.
  Changing the evaluation count from 62 to 63 failed the control comparison.
  No latency or memory threshold follows from this fixture.

## Raw diagnostic samples

| Process | Phase | Import ns | Build ns | Retained B | Build peak B | Eval ns | Extra peak B |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | cold | 265746400 | 116002500 | 8585754 | 9541249 | 1091900 | 11632 |
| 1 | warm 1 | 6800 | 1400700 | 16307 | 20847 | 932400 | 13098 |
| 1 | warm 2 | 2000 | 1198700 | 16299 | 20839 | 835500 | 12624 |
| 1 | warm 3 | 1700 | 1190600 | 16291 | 20831 | 842400 | 12249 |
| 2 | cold | 259539500 | 121053900 | 8585821 | 9541152 | 1153300 | 11239 |
| 2 | warm 1 | 5800 | 1424200 | 16307 | 20847 | 942000 | 13059 |
| 2 | warm 2 | 2400 | 1255000 | 16299 | 20839 | 846700 | 12467 |
| 2 | warm 3 | 2800 | 1236100 | 16291 | 20831 | 918600 | 12855 |

## SHA256 references

- Synthetic stream (1056 bytes) `66d0e67c69a3fb0fb294727c948eaf05468583bc510ec69ff7f67b9f9b3bc746`
- Functional projection `31e8f9dc9a6b599e63a08db8f28b9ce29ffcef6d6a234bdb31cd1cfdcd27dd30`
- External K05-8A-3bba7198e831498688e6f7b81aabeb34.json `ae58b0d72a5d7c60744fa68728d94c83d9401bb95d1feae41fdaa01930b5d68f`
- Measurement script CTM-4C.8A-R1.ps1 `29e3349c21e02cf507c7d921caafb17946f48ac35e35b00ee9cdc070fe3a0f9e`
