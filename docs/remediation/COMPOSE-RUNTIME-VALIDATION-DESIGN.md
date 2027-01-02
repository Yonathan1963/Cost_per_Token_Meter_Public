# Compose runtime login validation

FIX-02.3D.24Q3.5D.2B.3C.5E.2A | F-01 | Option C selected | Proposed implementation contract

Base 4d109ba0ca8e76ecd0ade91b76c11c53c47f6f33.
See [ADR-003-C](decisions/ADR-003-C-static-runtime-login-mapping.md),
[manifest v1](RUNTIME-LOGIN-MANIFEST-DESIGN.md) and the
[C04 supplement](regression/F-01/PRINCIPAL-AUTHENTICATION-TEST-MATRIX.md).
This record defines an offline check. It grants no privileges and changes no deployment.

## Evidence and scope

5E.1 identified one tracked docker-compose.yml with Git blob content SHA-256
955acc5f14343d774ee0f1bf1c77ea21e751799078008fe95e38270cb70bccf6.
The lexical scan found anchors at lines 7 and 10 and eight merge uses.
Trace migrate, seed, api, worker, collector and simulator independently.
A shared anchor is a review signal. The scan does not establish a shared
database session. The observed shell and root file checks cover one invocation only.

The local lab reported Python 3.12.10, PyYAML 6.0.5 and Compose 5.8.1.
5E.2B must verify dependency declarations, installation scope and CI
availability before choosing packaging. No automatic installation or upgrade.

## Inputs and trust boundary

Use an independently reviewed, ordered inventory per API target. Bind the
project directory, approved file bytes and order, active profiles, service
consumers, interpolation sources, override channels, permitted endpoint
labels and approved manifest digest. Include explicitly inspected empty
layers. Use opaque lower-case origin IDs compatible with runtime_sources.
Record protected provenance separately by origin, document and line/column.
Never derive expected origins from the observed list itself.

Freeze inputs once. Both passes consume the same bytes and invocation plan.
Reject stale snapshots, path escapes, duplicate origins, unapproved sources
and unresolved inputs. Missing tooling or incomplete evidence blocks a pass.
Prevent implicit project discovery and ambient environment inheritance.
Account for shell, .env, explicit env files, COMPOSE_* controls, CLI flags,
service env_file and image defaults separately. An interpolation source
and a container environment assignment have different roles.

## Pass A - preserve the original declarations

1. Read bounded UTF-8 bytes. Use yaml.parse with SafeLoader and event marks.
   Preserve mapping pairs, sequence entries, scalar style, anchor definitions,
   aliases and merge sites before constructing dictionaries. Never construct
   arbitrary YAML objects. Reject extra documents, invalid encoding, complex
   keys, unsupported tags and duplicate decoded keys at every mapping level.
2. Scope anchors to one document. Reject redefinitions, forward or missing
   references, cycles and invalid merge operands. Distinguish a plain merge
   key from a quoted literal. Track edges without recursively copying trees.
   Proposed lab ceilings per file are 1 MiB, 50000 events, depth 64 and
   1000 alias uses. Cap aggregate graph visits at 100000 per invocation.
   Reject excess with a fixed code. Exercise every limit at and above it.
3. Resolve anchor references before interpolation. Keep interpolation per
   file before cross-file merging. Preserve original protected assignments
   even when a later layer would remove or replace them. Never implement
   a silent last-value-wins rule for identity-bearing fields.
4. Inspect environment mappings and KEY=value sequences, splitting at the
   first equals sign. Detect repeated protected names in either syntax.
   For v1 accept only literal keys and reviewed explicit values or resolved
   fixture substitutions. Block bare inheritance, nulls, unknown expansion,
   dynamic names and unsupported transformations affecting identity.
5. Inventory CTM_DATABASE_URL and any additional connection inputs, command
   overrides and secret references. Block unsupported include, extends,
   reset/override tags, external files and uninspected routes before rendering.
   An adapter may support these later with explicit tests and provenance.

## Distinguish declarations, uses and credentials

| Observation | Decision |
| --- | --- |
| One API assignment referenced by two replicas | One origin and two uses |
| A second explicit assignment with identical bytes | Reject MULTIPLE_BINDINGS |
| Later override changes the API login | Reject before rendering |
| Unrelated setting changes while the same login is inherited | Preserve the reference and compare effective output |
| Worker inherits the API credential | Reject CROSS_DUTY_LOGIN even with one declaration |
| Consumer has no reviewed duty or ambiguous endpoint | Block UNRESOLVED_SOURCE |

Track every edge to the original definition. A second path to the same
definition is a use. A second definition is a declaration. Do not equate
two origins by comparing their values. Require a reviewed service-to-duty
inventory even for demo and bootstrap paths. Evaluate each enabled profile
and record disabled consumers separately. Do not infer identity from service names.

## Pass B - compare independent Compose output

Initially use synthetic fixtures only in a disposable directory with a
minimal environment, explicit project name, file list, profiles and controlled
interpolation inputs. Invoke docker compose config --format json with an
argument vector, bounded output and timeout. Never invoke up, run, build,
pull or any network-dependent resolution. Reject external references in A.
Capture both streams privately. Never print raw output, parser exceptions,
URLs, tokens, environment values or secret material. Do not use --environment.
Diagnostic modes disabling interpolation or normalization cannot certify
the effective configuration.

Require successful exit, valid unambiguous JSON, expected service set and
resolved identity per duty. Block unexplained warnings or defaults.
Compare against A and trusted inventory. Never use rendered JSON alone
to conclude that the source had no duplicates. In the first fixture scope
allow only a single explicit reviewed database endpoint, database and login.
Reject alternate connection parameters, ambiguous encodings or missing
components. Resolve cluster labels through independent inventory. Schema
and environment need separate corroboration when absent from the model.
Never manufacture observed fields by copying the expected manifest.

## Bridge to the existing validators

Keep raw connection assignments separate from manifest JSON. First check
the assignment graph and duty separation. Then supply actual approved-format
manifest bytes from the declaration origin to Source.declarations. Do not
convert a URL into a manifest or synthesize missing input. Preserve repeated
declarations. Flatten proven aliases into direct origin references and retain
the full chain in evidence. Set resolved=True only after completing checks.
Call check_sources with the independently approved origin tuple, digest and
observed (environment, cluster, database, schema, login) binding. Propagate
fixed errors. A matching digest alone does not establish provenance.

## Acceptance and next steps

- 5E.2B verifies parser availability and clean CI dependency installation.
- 5E.3A-C implement event inspection, provenance and adapter integration.
- 5E.4A-B test positive controls, duplicates, alias limits, sequence syntax,
  conflicting overlays in both orders, profile changes and redaction.
- 5E.5A compares controlled fixtures with the CLI. Require zero invocations
  for rejected source inputs. Test missing CLI, timeout and output mismatch.
- 5E.5B reviews the project snapshot separately. A redacted fixture cannot
  prove live routing. Missing evidence remains BLOCKED.
- 5E.6 records sanitized stage, reason, origin IDs, locations, versions,
  expected and actual decisions, and recovery results.

Use PASS for matched offline evidence, REJECT for a demonstrated violation
and BLOCKED for missing evidence. Only PASS may proceed to catalog checks.
No offline result activates traffic. C04.01-.04 receive partial evidence
only. Catalog, session, TCP, drift and recovery tests remain separate.
C04 and F-01 remain open.

## References

- https://pyyaml.org/wiki/PyYAMLDocumentation
- https://docs.docker.com/reference/compose-file/fragments/
- https://docs.docker.com/reference/compose-file/interpolation/
- https://docs.docker.com/reference/cli/docker/compose/config/
