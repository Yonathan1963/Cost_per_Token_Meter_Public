# K04-02 | UTF-8 byte admission and identity validation

Variant C approved for this criterion. Result PASS under the clarified interpretation.
The [original matrix](COMPOSE-RESOURCE-ACCEPTANCE-MATRIX.md) retains 40 cases.
These nine mandatory observations count as one case and preserve the original wording.
This decision resolves the open interpretation in the [input contract](../../K04-IDENTITY-EVIDENCE-INPUT-CONTRACT.md)
and applies the [resource decision](K04-RESOURCE-DECISION.md). It supplements
[ADR-003-D](../../decisions/ADR-003-D-provenance-based-configuration-binding.md), which remains proposed.

## Decision and rationale

For K04-02, valid multibyte text means well-formed UTF-8 at the byte gate.
Admission requires byte-exact reconstruction including LF. Identity labels
remain ASCII-constrained. Expanding their alphabet would change the identity
contract. A framing observation alone would leave schema enforcement untested.
Require both layers and a positive full-parser control. No field was added.
An exact-size Unicode identity document has no end-to-end approval here.
Parsing alone cannot establish provenance or authorize deployment.

## Evidence

Windows CPython 3.12.10, synthetic offline checks, two identical series in one process.
Base HEAD 1077f4cca5ab2e3fca522f0f52f81d0009d2f5d2 plus 25 verified local candidates.
Runner CTM-4C.7D.5.ps1. B = 16,777,216 raw bytes. Record limit 2,048 including LF.
The large fixtures use 3,000 bundles, zero sessions and 9,002 padded JSONL records.
7D.1 historical trace SHA256 593e32d3579eb7d9354d535044880313e4ca4ceee267ea1da554b2c21bc796ab
remains unchanged. The exact-size fixtures reuse its pinned hashes.

| Case | Boundary and observed measure | Bytes | Outcome | Count | Fixture SHA256 |
|---|---|---:|---|---:|---|
| K04-02a | B - 1, exact records | 16777215 | ADMIT | 9002 | 8efef4b6cfa63e62ac28843a82c70cd9f26d16d480feb221a1737d9874ebce13 |
| K04-02b | B, exact records | 16777216 | ADMIT | 9002 | 8893539886e1932b31cc470c55650d615f42cf26b2a38f5dd83afec649ee0753 |
| K04-02c | B + 1, decoder calls | 16777217 | BYTE_LIMIT | 0 | 07382fd827450a51e498e25b89abc32a0b46d680733e09ed554b134b076a8f52 |
| K04-02d | Split UTF-8 character, exact records | 16777216 | SPLIT_OK | 9002 | 8893539886e1932b31cc470c55650d615f42cf26b2a38f5dd83afec649ee0753 |
| K04-02e | Incomplete UTF-8, dispatches | 42 | UTF8 | 0 | 3d78b195e42dded552b6f9832807f1ae46fa5fe37a6d877edb23e0c009d2e02a |
| K04-02f | Non-ASCII origin, dispatches | 16777216 | FIELD | 0 | 8893539886e1932b31cc470c55650d615f42cf26b2a38f5dd83afec649ee0753 |
| K04-02g | ASCII, bundles compared field by field | 16777216 | PARSED | 3000 | ebf6577d108edac028924167e3c862eb278c09a902a9c99942f1216b255fb101 |
| K04-02h | Trailing record, dispatches | 1059 | TRAILING | 0 | 999ee4cb43c4462481c60a3564b10f0808fb6ada75bedf7d88c3507b6a47ccf2 |
| K04-02i | Clean recovery, additional visits | 1056 | OFFLINE_PASS | 62 | 66d0e67c69a3fb0fb294727c948eaf05468583bc510ec69ff7f67b9f9b3bc746 |

Case c contains B decoded characters. Its one excess byte causes rejection
before record decoding. Case d forces a read boundary between the two bytes
of U+00F6. Cases b, d and f use identical bytes. Cases c, e, f and h each
stop before orchestration without consuming visits. Case i repeats the clean
baseline after h with an independent budget, one dispatch and no findings.
Fixture hashes and deterministic observations matched across both series.

Series SHA256 b51f5e3a6fd2531186ce9dcffda1982ec20b8eb50c95ed6565c337c3bf697777

This report covers K04-02 only. K05 and D01-D18 remain open. No activation.
