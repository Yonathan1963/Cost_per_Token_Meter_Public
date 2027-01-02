# Application database session identity acceptance

**AS01-AS12 passed in the isolated role lab. F-01 remains open.**

Revision `dde8394ef2d3551c3c2d618736c8d3c5b78d00ad`. Database `ctm_role_validation` (OID 16384), PostgreSQL 16.16.
The harness used application pool and raw connection helpers with explicit lab logins.
The runs did not establish the identities of deployed services, exercise leader or lease locks,
validate migration or bootstrap paths, or authorize activation. ADR-003-D and ADR-003-E remain proposed.

## Identity and role scope

| Login | Login OID | Expected role | Role OID |
|---|---:|---|---:|
| `ctm_runtime_login` | 18432 | `ctm_runtime` | 16392 |
| `ctm_worker_login` | 18438 | `ctm_worker` | 16395 |
| `ctm_collector_login` | 18440 | `ctm_collector` | 16396 |

The session and current user names and OIDs matched the login. In 14I, MEMBER and USAGE
were true only for the expected role among the nine targets. SET and ADMIN were false for all nine.
Targets: `ctm_owner`, `ctm_migrator`, `ctm_runtime`, `ctm_worker`, `ctm_collector`, `ctm_usage_writer`, `ctm_grant_admin`, `ctm_exec_readiness`, `ctm_exec_authentication`.
These observations do not establish all effective object privileges.

## Acceptance criteria

| Case | Result | Evidence |
|---|---|---|
| AS01 | PASS | First runtime checkout matched the expected database and login (9M and 14F). |
| AS02 | PASS | Three checkouts reused the first backend (14F). |
| AS03 | PASS | After pool closure a second backend served two checkouts (14F). |
| AS04 | PASS | Worker pool identity matched (14G). |
| AS05 | PASS | Worker raw helper identity matched (14G). |
| AS06 | PASS | Worker pool and raw backends differed. Pool identity survived raw closure (14G). |
| AS07 | PASS | Collector pool identity matched (14H). |
| AS08 | PASS | Collector raw helper identity matched (14H). |
| AS09 | PASS | Collector pool and raw backends differed. Pool identity survived raw closure (14H). |
| AS10 | PASS | Three simultaneous pool logins had distinct OIDs and PIDs in two rounds (14I). |
| AS11 | PASS | All 19 checks rolled back to idle. The harness confirmed closure (14J-K). |
| AS12 | PASS | Four stable comparisons and the final Git and Docker metadata checks matched (14L-M). |

## Replay observations

Nine physical sessions, at most three concurrent. Each row represents one read-only observation
followed by rollback and an idle check. The two 14I rounds are listed by duty, not completion time.
The raw paths used the same login as the corresponding pool.

| # | Step | Login | Path | Backend PID |
|---:|---|---|---|---:|
| 1 | 14F | `ctm_runtime_login` | pool A | 8116 |
| 2 | 14F | `ctm_runtime_login` | pool A | 8116 |
| 3 | 14F | `ctm_runtime_login` | pool A | 8116 |
| 4 | 14F | `ctm_runtime_login` | pool B | 8117 |
| 5 | 14F | `ctm_runtime_login` | pool B | 8117 |
| 6 | 14G | `ctm_worker_login` | pool | 8118 |
| 7 | 14G | `ctm_worker_login` | raw | 8119 |
| 8 | 14G | `ctm_worker_login` | pool | 8118 |
| 9 | 14G | `ctm_worker_login` | pool | 8118 |
| 10 | 14H | `ctm_collector_login` | pool | 8120 |
| 11 | 14H | `ctm_collector_login` | raw | 8121 |
| 12 | 14H | `ctm_collector_login` | pool | 8120 |
| 13 | 14H | `ctm_collector_login` | pool | 8120 |
| 14 | 14I.1 | `ctm_runtime_login` | pool | 8123 |
| 15 | 14I.1 | `ctm_worker_login` | pool | 8125 |
| 16 | 14I.1 | `ctm_collector_login` | pool | 8124 |
| 17 | 14I.2 | `ctm_runtime_login` | pool | 8123 |
| 18 | 14I.2 | `ctm_worker_login` | pool | 8125 |
| 19 | 14I.2 | `ctm_collector_login` | pool | 8124 |

## Historical references and verification

9M first checkout PID 7665 and its digest are transcribed from the original run.
14F covers the first checkout again. Earlier runs are excluded from the 19 observations.

- 10N PIDs 7714, 7714, 7714, 7715, 7715
- 11O PIDs 7751, 7752, 7751, 7751
- 12O PIDs 7793, 7794, 7793, 7793
- 13O PIDs 8055, 8053, 8054

The offline documentation check recomputes 10N-13O observation hashes from the recorded
stable hashes and PID lists, then both 14N hashes. The 14L live replay supplied the stable
comparisons. The hashes check consistency of the recorded fields. They do not authenticate a server.
The stable digest includes the pinned harness definitions and normalized PID relationships.
The observation digest also binds the recorded PIDs.

| Evidence | SHA256 |
|---|---|
| 9M observation | `1bc10390cf58c8b12a7184602437e34c1085f488bb05693c6550f3fd8e51294c` |
| 10N stable | `2c04b1cc36868b7900dd7bd592007a4f1576f2e6c60965679515bb8fa82bfe3a` |
| 10N observation | `52c29a89b7ba3ea17c4e5789852e1adbbd491956029f4dec726f563b31bf343e` |
| 11O stable | `151ab24742b3abd721fe742e183945c26292f769726ccc09ac9b44bac7386a73` |
| 11O observation | `7a75fd6dbebb82d1cac4fecae92f4c4d9383c7a099a11f101e5f06f9a6fce5c8` |
| 12O stable | `c014a009df7271047b036bc4fb833ee0a0a132bfdf2696c81c1866620e6039a4` |
| 12O observation | `d0bd94882011a025a9c8a3929dadbfe3db880469ecb584d3a199fd1e0fd6b700` |
| 13O stable | `694f997bc5dda8c51b348f480163e18421a3199d3ae2d57140440413816a802c` |
| 13O observation | `e4c2a40c65467540f26c451221e42285310c48c5476c1d391b6d4995261d765e` |
| 14N stable | `afcd852063fe06ab13af4acb49108a7234bb3e4a59b2273cf9aec14c4c08cf8b` |
| 14N observation | `86d6d72186f7afac549d09d98e735e622af550880d157933c15449b728b36d96` |
| Local evidence JSON | `3fc715fa026fcbb70f3e519f65437b7d80421c7a54098388d7c2245eed15e0ee` |

## Architecture alignment

The role mapping and separate pool and raw observations support the tested portion of the design.
Deployment provenance, actual service sessions and simulator isolation remain separate checks.
The local JSON is a normalized summary of console results, kept outside the repository.

- [Role separation](../../decisions/ADR-003-database-role-separation-and-trusted-execution.md)
- [Static login mapping](../../decisions/ADR-003-C-static-runtime-login-mapping.md)
- [Configuration binding](../../decisions/ADR-003-D-provenance-based-configuration-binding.md)
- [Simulator isolation](../../decisions/ADR-003-E-simulator-database-isolation.md)
- [Database privileges](../../DATABASE-PRIVILEGE-DESIGN.md)
- [Runtime manifest](../../RUNTIME-LOGIN-MANIFEST-DESIGN.md)
- [Compose duties](../../COMPOSE-SERVICE-DUTY-DESIGN.md)
- [Database identity lab report](DATABASE-IDENTITY-LAB-ACCEPTANCE-REPORT.md)
