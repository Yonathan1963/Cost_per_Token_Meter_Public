# Validation extra and CI installation contract

FIX-02.3D.24Q3.5D.2B.3C.5E.2C.2 | F-01 | Option C selected

Status: proposed packaging and acceptance rules. Documentation only.
See [Compose runtime validation](COMPOSE-RUNTIME-VALIDATION-DESIGN.md).
Baseline commit: 4abe1f45e620601571145136e4292bb112cbda28.

## Evidence from 5E.2B and 5E.2C.1

| Committed file | SHA-256 of Git blob contents |
| --- | --- |
| pyproject.toml | 580212580ff9d5f86ddc343681dc3745480d21450cca1469bf5e02edf85cae27 |
| .github/workflows/ci.yml | 660296c26678d42f8717c1f1ec0641688bd0035e57c980b575f144c6ff4c2c74 |
| Dockerfile | 58bb6f73842f2eadfd8f6b7cc08b1f6167439570b7b7a64665f4842b9c373ad6 |

The project uses setuptools.build_meta, setuptools>=69 and Python >=3.11.
It has eight base requirements including uvicorn[standard]>=0.29.
The dev extra declares pytest>=8 and ruff>=0.4. No validation extra or
direct PyYAML declaration was found. The source scan found zero static
yaml imports. The Windows regression environment reported Python 3.12.10
and PyYAML 6.0.5. Local metadata showed an active dependency through
uvicorn[standard]. This does not establish installation history.

The test job requests an editable dev install at line 28. The earlier
-c hits belong to psql or Python. The Docker build wheels the base
project at line 7. The inventory suppressed installation arguments at
line 18. No conclusion about final image dependencies follows from it.

## Packaging decision

Add one key to the existing project.optional-dependencies table in 5E.2C.3.
Keep the existing dev group, base requirements, build backend, Python
floor and tool settings unchanged. The validation extra belongs to the
same distribution. It does not create a separate lightweight distribution.

Candidate entry for testing:

```toml
validation = ["PyYAML>=6.0.5,<7"]
```

The lower bound reflects the observed lab version. The upper bound is
a proposed compatibility boundary. Confirm artifact availability and
compatibility on the intended platforms before accepting the bounds.
A failed resolution blocks acceptance. Review any change to the bounds
explicitly. Do not silently downgrade or use an unreviewed index.

## Installation profiles

| Profile | Installation from an isolated source copy | Required observation |
| --- | --- | --- |
| Base | python -m pip install . | Existing core smoke tests pass |
| Development | python -m pip install -e ".[dev]" | Existing development tools remain available |
| Validation | python -m pip install ".[validation]" | Installed distribution declares the extra and parser tests pass |
| Combined CI | python -m pip install -e ".[dev,validation]" | Lint, parser checks and complete existing test suite pass |

Use a fresh virtual environment per profile without system site packages.
Keep the Windows regression environment intact. Build from the same
verified revision in a disposable copy. Run installed-package checks
outside the checkout with isolated Python and no source path injection.
Run python -m pip check in each environment. Record the interpreter,
platform, installer, resolved versions and artifact hashes separately.
Exclude credentials, index URLs and raw environment contents.

## Independent acceptance checks

1. Parse pyproject.toml and compare it with the baseline. Permit only
   the new validation entry in the packaging change. Check normalized
   extra names and reject duplicate or conflicting requirements.
2. Build the project wheel. Inspect its METADATA using a test harness
   with explicitly available requirement parsing tools. Require exactly
   one normalized Provides-Extra entry for validation. Require a direct
   PyYAML Requires-Dist edge with the agreed version bounds, active for
   validation and inactive for base and dev. Verify the existing base
   and dev metadata independently. Check the installed metadata too.
3. Exercise a negative fixture with the direct edge removed while yaml
   remains importable. The metadata check must fail. An import or a
   successful pip check alone cannot establish the direct declaration.
4. Verify the installed PyYAML distribution version and module origin.
   Parse a synthetic document with yaml.parse and SafeLoader. Require
   two distinct positions for a duplicate key and a preserved alias.
   Test the minimum version and the ordinary resolver selection. Record
   when they coincide. Include Python 3.11 and the CI Python 3.12 line.
5. Keep parser imports local to the optional adapter. Once it exists,
   simulate missing yaml in an isolated subprocess without uninstalling
   packages. Core imports must work. Validation must stop with a fixed
   unavailable result before invoking Compose. Reject broken imports
   separately. Never install dependencies during validation.
6. Base and dev profiles may include PyYAML through Uvicorn. Do not
   require its absence or infer installation of the validation extra
   from the presence of the module.

## CI, release and recovery

In 5E.2C.5 update the test job to request the combined profile. Require
a clean wheel metadata check, pip check and the event smoke test as
explicit failing checks. Once adapter tests exist, require their
collection and execution without skips. Preserve Ruff, existing database
role setup, integration tests, image smoke test and Helm lint. Run the
minimum Python compatibility probe separately from the main test job.
Verify job conclusions against the exact pushed commit.

Leave the application Dockerfile unchanged in this phase. A deployment
validator running in a separate environment must request validation
explicitly. Any future image-based validator needs its own build and
installed-package evidence.

The proposed range permits different resolutions over time. Before
claiming reproducible validation, capture and review the complete
dependency closure, including build tools, versions and artifact hashes
per platform. Verify a fresh replay from those approved artifacts.
Keep compatibility testing separate from that pinned replay.

On failure retain sanitized evidence, withhold approval and repeat in
a fresh environment after correction. Do not modify the working lab,
database roles or running services. Missing evidence is BLOCKED.
No packaging check closes C04 or F-01.
