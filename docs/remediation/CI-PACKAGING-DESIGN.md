# F-01 | Packaging checks in GitHub CI

**Decision for FIX-02.3D.24Q3.5D.2B.3C.5E.2C.4H.2** - Option C selected.
The workflow change is pending. All 18 CI criteria below start as **NOT RUN**.

The [validation dependency contract](VALIDATION-DEPENDENCY-CONTRACT.md) defines
the installation profiles. This design assigns checks to jobs. It covers the
local candidate on main at `6f39142a882825b794038d9c002b21a4d3f88b19` with
`validation = ["PyYAML>=6.0.5,<7"]` added to the optional dependencies.

## Why the workflow needs a separate check

The 4H.1 inventory found an editable dev install in the Python 3.12 test job.
It found no direct command for wheel metadata or YAML events. Static inspection
cannot establish what indirect calls execute. Both Windows profiles resolved
PyYAML 6.0.5 even without an explicit request in Base. Uvicorn's standard
extra can make YAML importable when the project's direct declaration is missing.
CI must check the declaration and the installed behavior independently.

## Job responsibilities

Retain the existing push and pull request triggers and the existing job IDs.
Four job definitions produce five expected job results per complete run.

| Job | Python | Responsibilities |
|---|---|---|
| test | 3.12 | In a clean environment install `python -m pip install -e ".[dev,validation]"`. Run pip check and the YAML event probe. Preserve Ruff, PostgreSQL service, non-superuser role setup and full pytest execution. |
| packaging | 3.11 and 3.12 | Use a two-entry Python matrix. Build once per interpreter and test the resulting wheel in fresh environments. No database or application services. |
| image | Existing | Preserve the Docker build and application smoke test. |
| helm | Existing | Preserve all existing chart lint commands. |

Keep both packaging results visible if one fails. Set matrix fail-fast to
false. Every required check must propagate failure. Preserve existing job
permissions and service boundaries. Leave the Dockerfile and release workflow
unchanged. The Python 3.11 job covers packaging compatibility only.

## Execution plan for each packaging matrix entry

1. Check out the tested revision. Build a single wheel from a disposable
   source copy using an isolated build. Provision the harness explicitly
   with the build frontend and the packaging library. Keep harness dependencies
   separate from target installations.
2. Check the source declarations and the wheel against independently reviewed
   expectations. Compare parsed names, extras, markers and constraints.
   The original TOML blob SHA256 was
   `580212580ff9d5f86ddc343681dc3745480d21450cca1469bf5e02edf85cae27`.
   Use the reviewed dependency list in the harness so a shallow checkout
   can run without fetching a historical commit.
3. Use fresh environments without system site packages for Base, editable
   Dev, Validation minimum and Validation ordinary. Run the core import
   smoke test in Base and verify pytest and Ruff in Dev. The combined
   editable profile belongs to the separate test job.
4. Request the exact local wheel with the validation extra in both validation
   environments. Apply a PyYAML 6.0.5 constraint only to the minimum install.
   Resolve the ordinary install independently. Record both results even if
   the same version wins. Never silently substitute a different minimum.
5. For wheel installations run isolated Python outside the checkout, without
   source path injection. Verify module ownership and distribution metadata
   in the target environment. Run the negative fixture against a copy of
   metadata in memory. Keep the installed files intact.

## Acceptance matrix

Each packaging entry must produce a result for each ID. A negative test
passes only when the expected rejection occurs for the intended reason.

| ID | Required observation |
|---|---|
| CI-P01 | A clean build produces exactly one project wheel with the expected name, version and Python requirement. Record its SHA256. |
| CI-P02 | The wheel has one matching root dist-info METADATA file. The harness parses all requirement fields without ambiguity. |
| CI-P03 | Exactly one normalized validation extra exists. Reject duplicate or conflicting declarations. |
| CI-P04 | Exactly one direct PyYAML requirement exists and is active for validation. |
| CI-P05 | The requirement specifies exactly >=6.0.5 and <7. Reject missing or changed bounds. |
| CI-P06 | The direct PyYAML requirement is inactive for the empty extra. |
| CI-P07 | The direct PyYAML requirement is inactive for dev alone. |
| CI-P08 | All eight reviewed base requirements retain their names, extras, markers and version constraints. |
| CI-P09 | The dev additions remain pytest>=8 and ruff>=0.4. No other dev additions are present. |
| CI-P10 | With YAML still importable, removing the direct PyYAML edge from a metadata copy triggers the specific missing-edge failure. The original passes. |
| CI-P11 | Both validation install reports identify the built wheel by hash and show the explicit validation request. |
| CI-P12 | Installed wheel metadata agrees with the checked wheel. Project imports and the yaml module resolve to their expected installed distributions in the applicable environments. |
| CI-P13 | Run python -m pip check in each installation profile, including combined CI. Require exit zero. |
| CI-P14 | The minimum profile installs PyYAML exactly 6.0.5 and passes CI-P16 through CI-P18. |
| CI-P15 | Ordinary resolution selects a version within the contract and passes CI-P16 through CI-P18. Record whether it equals the minimum. |
| CI-P16 | yaml.parse with SafeLoader preserves the expected anchor and its alias event. |
| CI-P17 | Two occurrences of the same mapping key have distinct expected source positions. Verify both before mapping construction. |
| CI-P18 | A malformed synthetic document raises the expected YAML parsing error. An import failure cannot satisfy this check. |

The combined test job also runs CI-P16 through CI-P18. Once the Compose
adapter exists, require its tests to be collected and executed without skips.
Add isolated missing-module and broken-import cases at that point. Core
imports must still succeed. Validation must stop before calling Compose.
The validator must never install dependencies at runtime.

## Evidence and acceptance

Record the event, tested revision, run ID, attempt, job conclusions and
per-interpreter results. For a push, verify the run head SHA against the
exact pushed commit. Identify the tested revision separately for pull
requests. Require successful test, both packaging entries, image and helm.
A failed check blocks acceptance. Missing, cancelled or skipped required
evidence remains BLOCKED. Keep sanitized failure details and rerun corrected
checks in fresh environments.

Record platform, interpreter, pip, tool versions, profile, requested extras,
resolved versions and artifact hashes. Exclude credentials, index URLs,
raw environment dumps and unsanitized pip reports. Review build and runtime
dependency closure and replay approved artifacts separately before claiming
reproducibility. Compatibility jobs can resolve newer permitted dependencies.

The [Python 3.11](regression/F-01/VALIDATION-PACKAGING-PY311-REPORT.md) and
[Python 3.12](regression/F-01/VALIDATION-PACKAGING-PY312-REPORT.md) reports
document Windows-specific comparisons. Launcher sizes, historical resolved
versions and local paths are outside the portable CI checks. This decision
leaves C04 and F-01 open.
