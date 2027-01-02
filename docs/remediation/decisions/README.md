# Architecture decisions

[Findings](../../validation/findings/FINDINGS.md) · [Regression reports](../regression/README.md) · [Architecture](../../en/architecture.md)

State on 28 December 2026. [ADR-004](ADR-004-billing-integrity-and-database-accounts.md) describes what the application does
today. The earlier records are kept unchanged. They were written before the corrections, and several proposed more than was
needed in the end.

| Record | Subject | What the application does today |
| --- | --- | --- |
| [ADR-001](ADR-001-usage-source-ownership.md) | Which usage source counts | **Implemented** with migrations 0005 and 0006: `single_source`, `event_identity`, and a hold if nothing decides |
| [ADR-002](ADR-002-usage-producer-authorization.md) | Who may send usage | **Implemented in another form** with migration 0013: accounts per source of a tenant. The tables of migration 0004 stay unused |
| [ADR-003](ADR-003-database-role-separation-and-trusted-execution.md) | Separate database roles | **Implemented in a smaller form** (F-10): the owner and three service accounts instead of seven roles |
| [ADR-003-A](ADR-003-A-readiness-execution.md) | Own role for the readiness check | **Not implemented.** The API reads the schema version with its own account |
| [ADR-003-B](ADR-003-B-database-backed-authentication.md) | Authentication in the database | **Partly implemented** with migration 0014: a database function looks up the token, and operator decisions check it again. The API still remembers a token for 30 seconds |
| [ADR-003-C](ADR-003-C-static-runtime-login-mapping.md) | Fixed mapping of the runtime login | **Not implemented** |
| [ADR-003-D](ADR-003-D-provenance-based-configuration-binding.md) | Check of the Compose configuration | **Offline only.** The modules `compose_*` and `runtime_*` are tested, but no service uses them |
| [ADR-003-E](ADR-003-E-simulator-database-isolation.md) | Simulator without database access | **Implemented** in Docker Compose: the simulator gets no database address or password |
| [ADR-003-F](ADR-003-F-bootstrap-lifecycle-and-recovery.md) | Creation of the first operator | **Partly implemented**: only the API creates it, through a database function, and only if no active operator exists. There is no permanent installation record. The modules `bootstrap_*` are tested, but no service uses them |
| [ADR-004](ADR-004-billing-integrity-and-database-accounts.md) | Billing integrity and database accounts | **Implemented** |

The other design documents in [docs/remediation](..) belong to these records and have the same historical status.
