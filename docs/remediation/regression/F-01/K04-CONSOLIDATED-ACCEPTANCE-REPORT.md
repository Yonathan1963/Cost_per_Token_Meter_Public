# F-01 | K04 bounded evidence intake acceptance

**10 of 10 K04 criteria passed.** The offline reader enforced byte, bundle and
session limits in the synthetic tests. Recovery matched the clean reference.
This report records the results separately from the [original matrix](COMPOSE-RESOURCE-ACCEPTANCE-MATRIX.md).
The earlier K01-K03 results account for 25 more cases, bringing the evidence
total to 35 of 40. K05 and D01-D18 remain open. No live identity, deployment,
database privilege or production readiness claim follows from these checks.

## Scope and decision

Windows CPython 3.12.10, base HEAD 1077f4cca5ab2e3fca522f0f52f81d0009d2f5d2
plus 26 verified working changes before report creation. CTM-4C.7D.6.ps1
replays the five synthetic series twice apiece and compares each trace with
its recorded digest. This replay covers K04 only.

The [resource decision](K04-RESOURCE-DECISION.md) sets B to 16,777,216 raw bytes,
including LF, and S to 12,288 sessions per invocation. Each record is limited
to 2,048 bytes. Each of at most 4,096 bundles permits at most 256 sessions.
The [input contract](../../K04-IDENTITY-EVIDENCE-INPUT-CONTRACT.md) separates
framing from field validation. The [approved UTF-8 clarification](K04-02-UTF8-DECISION-AND-EVIDENCE.md)
resolves the original open interpretation. All nine observations count together
as one criterion. [ADR-003-D](../../decisions/ADR-003-D-provenance-based-configuration-binding.md)
remains proposed.

## Findings by criterion

| ID | Series | Required behavior and measured result | Status |
|---|---|---|---|
| K04-01 | 7D.1 | B minus one admitted. All 3,000 bundles matched the expected values. | PASS |
| K04-02 | 7D.1 and 7D.5 | At B, all 9,002 lines round-tripped across a split UTF-8 character. The ASCII parser control passed. Non-ASCII origin produced FIELD. | PASS |
| K04-03 | 7D.1 | Known B plus one input stopped with BYTE_LIMIT before decoding or model construction. | PASS |
| K04-04 | 7D.1 | Streaming stopped at byte 16,777,217 with no further request or dispatch. Maximum request was 2,049 bytes. | PASS |
| K04-05 | 7D.2 | 4,096 bundles admitted. Bundle 4,097 stopped before its target constructor. | PASS |
| K04-06 | 7D.2 | 256 sessions admitted. Session 257 stopped before construction and the bundle stayed incomplete. | PASS |
| K04-07 | 7D.3 | S minus one admitted with exactly 12,287 session constructions. | PASS |
| K04-08 | 7D.3 | S admitted with exactly 12,288 session constructions across all layouts. | PASS |
| K04-09 | 7D.3 | S plus one stopped at 12,288 constructions, with no dispatch or final bundle. | PASS |
| K04-10 | 7D.4 | Clean and recovery fixtures matched. Both yielded OFFLINE_PASS with 62 evaluation visits after 28 setup visits. Overflow used zero evaluation visits. | PASS |

## Reading the evidence

Series 7D.2 and 7D.3 used reader caps of 97 and 4,096 bytes. The latter is
a ceiling on the test reader, not the size requested by the parser. In 7D.3
the 64, 1,024 and 4,000 bundle layouts keep local limits below their ceilings.
The excess record spans a chunk boundary. In 7D.4 a block may already contain
the footer at failure. Bytes delivered do not imply acceptance or dispatch.
The in-memory fixture generator is outside the reader boundary. No process
memory ceiling or cold-start result is inferred.

The tables below list one copy of each matching repeat. SHA256 values identify
the synthetic input bytes. In 7D.1 the models column counts model factory calls.
In 7D.2 through 7D.4 model columns count constructor calls, including the duty
target constructed during successful orchestration. In 7D.5 count means lines
for a, b and d, decoder calls for c, dispatches for e, f and h, bundles for g
and additional visits for i. Expected errors are successful negative checks.

## 7D.1 | Repeated PASS

Trace SHA256 `593e32d3579eb7d9354d535044880313e4ca4ceee267ea1da554b2c21bc796ab`

| case | bytes | status | decoded | models | dispatch | visit_delta | reads | delivered | max_request | fixtureSHA |
|---|---|---|---|---|---|---|---|---|---|---|
| K04-01 | 16777215 | ADMIT | 9002 | 9000 | 0 | 0 | 0 | 0 | 0 | ce684e30ae103ec4f7d621c82a62dce8f4a46eed1a126910126a73acc058237d |
| ASCII-control | 16777216 | ADMIT | 9002 | 9000 | 0 | 0 | 0 | 0 | 0 | ebf6577d108edac028924167e3c862eb278c09a902a9c99942f1216b255fb101 |
| K04-02-frame | 16777216 | ADMIT | 9002 | 0 | 0 | 0 | 18005 | 16777216 | 2049 | 8893539886e1932b31cc470c55650d615f42cf26b2a38f5dd83afec649ee0753 |
| K04-02-schema | 16777216 | FIELD | 9000 | 8999 | 0 | 0 | 0 | 0 | 0 | 8893539886e1932b31cc470c55650d615f42cf26b2a38f5dd83afec649ee0753 |
| K04-03 | 16777217 | BYTE_LIMIT | 0 | 0 | 0 | 0 | 0 | 0 | 0 | f3a2395f86f348d3cc62d89c66d838b2b4664753b7ff31a2fc234343b9ddf387 |
| K04-04 | 16777217 | BYTE_LIMIT | 9001 | 9000 | 0 | 0 | 18004 | 16777217 | 2049 | f3a2395f86f348d3cc62d89c66d838b2b4664753b7ff31a2fc234343b9ddf387 |

## 7D.2 | Repeated PASS

Trace SHA256 `20dff4ca29172013cfa1322360b3214616cfb0d137d14fba6792f922dd0971fc`

| case | chunk_cap | bytes | delivered | reads | target | resolved | catalog | session | bundle | result | fixtureSHA |
|---|---|---|---|---|---|---|---|---|---|---|---|
| control | 97 | 1674233 | 1674233 | 17262 | 4096 | 4096 | 0 | 0 | 4096 | ADMIT | 6642eb292e6de10b165b685c7e1dac1e095651b422a2eae7dd24da092a9f08b5 |
| control | 4096 | 1674233 | 1674233 | 821 | 4096 | 4096 | 0 | 0 | 4096 | ADMIT | 6642eb292e6de10b165b685c7e1dac1e095651b422a2eae7dd24da092a9f08b5 |
| K04-05 | 97 | 1674642 | 1674492 | 17263 | 4096 | 4096 | 0 | 0 | 4096 | BUNDLE_LIMIT | 774c6fb30d15b2f4f9c68fef870ace657b745529221e55bd9f9177e35f3c9b18 |
| K04-05 | 4096 | 1674642 | 1674492 | 820 | 4096 | 4096 | 0 | 0 | 4096 | BUNDLE_LIMIT | 774c6fb30d15b2f4f9c68fef870ace657b745529221e55bd9f9177e35f3c9b18 |
| K04-06a | 97 | 45299 | 45299 | 468 | 1 | 1 | 0 | 256 | 1 | ADMIT | 3629d157537031a05f3aa86cdba61ee93488e538679ead1e960454a4fb275055 |
| K04-06a | 4096 | 45299 | 45299 | 25 | 1 | 1 | 0 | 256 | 1 | ADMIT | 3629d157537031a05f3aa86cdba61ee93488e538679ead1e960454a4fb275055 |
| K04-06b | 97 | 45475 | 45408 | 469 | 1 | 1 | 0 | 256 | 0 | SESSION_LIMIT | 9535b327b96d4313ab8d4dc7c8ad1f59c58c8e565fb2dc186956643a37855182 |
| K04-06b | 4096 | 45475 | 45408 | 24 | 1 | 1 | 0 | 256 | 0 | SESSION_LIMIT | 9535b327b96d4313ab8d4dc7c8ad1f59c58c8e565fb2dc186956643a37855182 |

## 7D.3 | Repeated PASS

Trace SHA256 `6771e2435b36117d898294c5860759236eb5eeaf1ed60e862abd39e8f67521d4`

| case | bundles | supplied | chunk_cap | bytes | delivered | reads | target | resolved | catalog | session | bundle | result | fixtureSHA |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| K04-07 | 64 | 12287 | 97 | 2175446 | 2175446 | 22429 | 64 | 64 | 0 | 12287 | 64 | ADMIT | 52469b373d88fd8eabf890e6a07729cc8c8685dc0b1812834a7fd1c3b9c2b004 |
| K04-07 | 64 | 12287 | 4096 | 2175446 | 2175446 | 1132 | 64 | 64 | 0 | 12287 | 64 | ADMIT | 52469b373d88fd8eabf890e6a07729cc8c8685dc0b1812834a7fd1c3b9c2b004 |
| K04-07 | 1024 | 12287 | 97 | 2551631 | 2551631 | 26307 | 1024 | 1024 | 0 | 12287 | 1024 | ADMIT | c954fa75a998eb4ecb04e5bed28790e4a4528f5fb58d8e8a386ae94688ef8d7d |
| K04-07 | 1024 | 12287 | 4096 | 2551631 | 2551631 | 1318 | 1024 | 1024 | 0 | 12287 | 1024 | ADMIT | c954fa75a998eb4ecb04e5bed28790e4a4528f5fb58d8e8a386ae94688ef8d7d |
| K04-07 | 4000 | 12287 | 97 | 3768624 | 3768624 | 38853 | 4000 | 4000 | 0 | 12287 | 4000 | ADMIT | a8220d2b0ea3402961175e07a8971014b22c6ef787719b6710e5da32df3c9802 |
| K04-07 | 4000 | 12287 | 4096 | 3768624 | 3768624 | 2017 | 4000 | 4000 | 0 | 12287 | 4000 | ADMIT | a8220d2b0ea3402961175e07a8971014b22c6ef787719b6710e5da32df3c9802 |
| K04-08 | 64 | 12288 | 97 | 2175621 | 2175621 | 22431 | 64 | 64 | 0 | 12288 | 64 | ADMIT | e392f05a7cb60b1e115004b829bbdc206b60f5a64c44c91123c7934aa6d26c07 |
| K04-08 | 64 | 12288 | 4096 | 2175621 | 2175621 | 1132 | 64 | 64 | 0 | 12288 | 64 | ADMIT | e392f05a7cb60b1e115004b829bbdc206b60f5a64c44c91123c7934aa6d26c07 |
| K04-08 | 1024 | 12288 | 97 | 2551805 | 2551805 | 26309 | 1024 | 1024 | 0 | 12288 | 1024 | ADMIT | 01ca8e2e7fd7aa020c3523f414bb6ec366886338bc8fd013697aeaf7257d4396 |
| K04-08 | 1024 | 12288 | 4096 | 2551805 | 2551805 | 1318 | 1024 | 1024 | 0 | 12288 | 1024 | ADMIT | 01ca8e2e7fd7aa020c3523f414bb6ec366886338bc8fd013697aeaf7257d4396 |
| K04-08 | 4000 | 12288 | 97 | 3768797 | 3768797 | 38855 | 4000 | 4000 | 0 | 12288 | 4000 | ADMIT | 8962c4a3763040a01a065a11b941af891d819fe6a6423a855e643a67cbd08e85 |
| K04-08 | 4000 | 12288 | 4096 | 3768797 | 3768797 | 2017 | 4000 | 4000 | 0 | 12288 | 4000 | ADMIT | 8962c4a3763040a01a065a11b941af891d819fe6a6423a855e643a67cbd08e85 |
| K04-09 | 64 | 12289 | 97 | 2175797 | 2175727 | 22431 | 64 | 64 | 0 | 12288 | 63 | TOTAL_SESSION_LIMIT | 290ba65877f1600ba6784260dadd2dbc1d2ed4d2c8ab8d9bcf69f2400deb869a |
| K04-09 | 64 | 12289 | 4096 | 2175797 | 2175727 | 1132 | 64 | 64 | 0 | 12288 | 63 | TOTAL_SESSION_LIMIT | 290ba65877f1600ba6784260dadd2dbc1d2ed4d2c8ab8d9bcf69f2400deb869a |
| K04-09 | 1024 | 12289 | 97 | 2551980 | 2551908 | 26309 | 1024 | 1024 | 0 | 12288 | 1023 | TOTAL_SESSION_LIMIT | 6bea7339fee26758095fe9a2200c5635df25f3fe41aa5e5ffe9b9241e96ffa35 |
| K04-09 | 1024 | 12289 | 4096 | 2551980 | 2551908 | 1318 | 1024 | 1024 | 0 | 12288 | 1023 | TOTAL_SESSION_LIMIT | 6bea7339fee26758095fe9a2200c5635df25f3fe41aa5e5ffe9b9241e96ffa35 |
| K04-09 | 4000 | 12289 | 97 | 3768970 | 3768898 | 38855 | 4000 | 4000 | 0 | 12288 | 3999 | TOTAL_SESSION_LIMIT | a882cf05260f6501ec3c6be41b0d0cace9a81ad9ffb7595dcb7f005d042ec751 |
| K04-09 | 4000 | 12289 | 4096 | 3768970 | 3768898 | 2017 | 4000 | 4000 | 0 | 12288 | 3999 | TOTAL_SESSION_LIMIT | a882cf05260f6501ec3c6be41b0d0cace9a81ad9ffb7595dcb7f005d042ec751 |

## 7D.4 | Repeated PASS

Trace SHA256 `9fb5653d6955bf50c19bcf20f99daf9534aff3ac9ab100701271f226c4eaa7ac`

| case | chunk | bytes | delivered | reads | target | resolved | catalog | sessions | bundles | dispatch | before | visits | status | fixtureSHA |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline | 97 | 968 | 968 | 11 | 2 | 1 | 1 | 2 | 1 | 1 | 28 | 62 | OFFLINE_PASS | 7864bd6b24dbd2b80604e1a68b96d4402894305b96eeb173afcd029aee984af5 |
| overflow | 97 | 2208759 | 2208690 | 22770 | 64 | 64 | 64 | 12288 | 63 | 0 | 28 | 0 | TOTAL_SESSION_LIMIT | a8e7872d49b8930b1ac5a2cb2aa5ff48c2805a65c7eaf8fc95d8737c090e7369 |
| recovery | 97 | 968 | 968 | 11 | 2 | 1 | 1 | 2 | 1 | 1 | 28 | 62 | OFFLINE_PASS | 7864bd6b24dbd2b80604e1a68b96d4402894305b96eeb173afcd029aee984af5 |
| baseline | 4096 | 968 | 968 | 2 | 2 | 1 | 1 | 2 | 1 | 1 | 28 | 62 | OFFLINE_PASS | 7864bd6b24dbd2b80604e1a68b96d4402894305b96eeb173afcd029aee984af5 |
| overflow | 4096 | 2208759 | 2208759 | 1136 | 64 | 64 | 64 | 12288 | 63 | 0 | 28 | 0 | TOTAL_SESSION_LIMIT | a8e7872d49b8930b1ac5a2cb2aa5ff48c2805a65c7eaf8fc95d8737c090e7369 |
| recovery | 4096 | 968 | 968 | 2 | 2 | 1 | 1 | 2 | 1 | 1 | 28 | 62 | OFFLINE_PASS | 7864bd6b24dbd2b80604e1a68b96d4402894305b96eeb173afcd029aee984af5 |

## 7D.5 | Repeated PASS

Trace SHA256 `b51f5e3a6fd2531186ce9dcffda1982ec20b8eb50c95ed6565c337c3bf697777`

| case | bytes | fixtureSHA | result | count | verdict |
|---|---|---|---|---|---|
| K04-02a | 16777215 | 8efef4b6cfa63e62ac28843a82c70cd9f26d16d480feb221a1737d9874ebce13 | ADMIT | 9002 | PASS |
| K04-02b | 16777216 | 8893539886e1932b31cc470c55650d615f42cf26b2a38f5dd83afec649ee0753 | ADMIT | 9002 | PASS |
| K04-02c | 16777217 | 07382fd827450a51e498e25b89abc32a0b46d680733e09ed554b134b076a8f52 | BYTE_LIMIT | 0 | PASS |
| K04-02d | 16777216 | 8893539886e1932b31cc470c55650d615f42cf26b2a38f5dd83afec649ee0753 | SPLIT_OK | 9002 | PASS |
| K04-02e | 42 | 3d78b195e42dded552b6f9832807f1ae46fa5fe37a6d877edb23e0c009d2e02a | UTF8 | 0 | PASS |
| K04-02f | 16777216 | 8893539886e1932b31cc470c55650d615f42cf26b2a38f5dd83afec649ee0753 | FIELD | 0 | PASS |
| K04-02g | 16777216 | ebf6577d108edac028924167e3c862eb278c09a902a9c99942f1216b255fb101 | PARSED | 3000 | PASS |
| K04-02h | 1059 | 999ee4cb43c4462481c60a3564b10f0808fb6ada75bedf7d88c3507b6a47ccf2 | TRAILING | 0 | PASS |
| K04-02i | 1056 | 66d0e67c69a3fb0fb294727c948eaf05468583bc510ec69ff7f67b9f9b3bc746 | OFFLINE_PASS | 62 | PASS |
