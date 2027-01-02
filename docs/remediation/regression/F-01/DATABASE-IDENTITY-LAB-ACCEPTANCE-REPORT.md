# F-01 database identity lab acceptance

**4C.15G.5N.3 | PASS within the role-validation lab**
Source revision 8fb699f817f73a51183b887d2d2ad6642f58bc08

The archived run used 13 read-only connections to ctm_role_validation.
Five service logins ran in forward and reverse order. A separate collector
session examined the catalog. Two migrator sessions checked the ledgers.
All 13 connections recorded rollback and closure.

## Effective role checks

Each login had MEMBER and USAGE for its assigned role only among the
16 other roles checked. The denial column counts the other four service
roles. SET and ADMIN count positive results across all 16 targets.

| Login | Assigned role | Other service roles denied | SET | ADMIN |
|---|---|---:|---:|---:|
| ctm_collector_login | ctm_collector | 4 | 0 | 0 |
| ctm_runtime_login | ctm_runtime | 4 | 0 | 0 |
| ctm_usage_writer_login | ctm_usage_writer | 4 | 0 | 0 |
| ctm_grant_admin_login | ctm_grant_admin | 4 | 0 | 0 |
| ctm_worker_login | ctm_worker | 4 | 0 | 0 |

The five direct service grants had INHERIT enabled and SET and ADMIN
disabled. The two grants from ctm_migrator_login through ctm_migrator
to ctm_owner allowed SET only. Both transactions used SET LOCAL ROLE.
Rollback restored current_user to the session login (OID 16400) twice.

## Migration evidence

P03 fresh installation and P04 upgrade matched the same four version,
name and checksum tuples in both orders. The offline review checked
the archived tuple digest and compared the four checksums with Git.

Ledger SHA256 39f5fa3fc203de41976b67a1ce4b49547c7013d241029922f355d5b2a124becb

## Scope and remaining work

The role mappings and migration path agree with the reviewed design
references below. Reference checks cover selected terms and mappings.
The lab results do not establish live Compose identities, pool or raw
connection behavior, or complete application privilege coverage.
F-01 remains open. ADR-003-D and ADR-003-E remain proposed.
No activation is authorized by this report.

- [DATABASE-PRIVILEGE-DESIGN](../../DATABASE-PRIVILEGE-DESIGN.md)
- [ROLE-PROVISIONING-AND-MIGRATION-DESIGN](../../ROLE-PROVISIONING-AND-MIGRATION-DESIGN.md)
- [COMPOSE-SERVICE-DUTY-DESIGN](../../COMPOSE-SERVICE-DUTY-DESIGN.md)
- [RUNTIME-LOGIN-MANIFEST-DESIGN](../../RUNTIME-LOGIN-MANIFEST-DESIGN.md)

## External evidence

Archive SHA256 f9f525dea519690de3df12fbecca311e4129af874934b95884506350f61a2bc9

Evidence SHA256 8092e214084fdda96ffad884b5223fdd7e9b4b826f6a96a02d36d4d660996f3d
