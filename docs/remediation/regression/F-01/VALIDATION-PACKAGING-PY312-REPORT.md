# F-01 regression report | Windows packaging on Python 3.12

**PASS for the tested candidate.** Requesting the `validation` extra made PyYAML a direct requirement. Both profiles resolved the same 30 external wheels and installed the same 32 distributions including pip. Of 2,276 files with recorded hashes, 2,265 matched byte for byte. Only the expected interpreter paths and embedded ZIP timestamps differed in 11 Windows launchers.

| Scope | Recorded value |
|---|---|
| Report | FIX-02.3D.24Q3.5D.2B.3C.5E.2C.4F.1 |
| Test series | 4A through 4E.4-R1 |
| Repository | Cost_per_Token_Meter, `main` at `6f39142a882825b794038d9c002b21a4d3f88b19` plus the working-tree change below |
| Candidate | `validation = ["PyYAML>=6.0.5,<7"]` in `[project.optional-dependencies]` |
| Runtime | Windows, Python 3.12.10, pip 25.0.1 |
| Wheel | `cost_per_token_meter-0.1.1-py3-none-any.whl` |
| Evidence | Local packaging lab, installation reports and recorded test output |

The Git index retained the original TOML. The source copy used the LF-normalized candidate. The register below distinguishes these files from the Windows working copy.

## Purpose

The base environment already obtained PyYAML through the dependency graph of `uvicorn[standard]`. A successful import could therefore conceal a missing project declaration. The test checked metadata, requested extras and installed behavior separately. The explicit requirement protects the validator from future changes in transitive dependencies.

See the [dependency contract](../../VALIDATION-DEPENDENCY-CONTRACT.md) and [Compose validation design](../../COMPOSE-RUNTIME-VALIDATION-DESIGN.md).

## Build and recovery history

- **4A and 4B.** The lab verified 351 files from Git blobs and the LF candidate. Python 3.11.9 and 3.12.10 passed virtual environment and bundled pip checks. The build used a separate Python 3.12 environment.
- **4C.1.** The first attempt stopped on a Unicode decoding error during resolution. R1 read strict UTF-8 JSON, then stopped at wheel metadata validation. R2 checked a single root distribution separately from vendored metadata. It reverified four archived wheels and added the two missing wheels. Setuptools contained 12 nested metadata entries. Offline tool installation, inventory, imports and `pip check` passed.
- **4C.2.** A separate working copy matched all 351 files. The offline build exited with status 0. Wheel identity, ZIP CRC and RECORD checks passed for the 56-entry archive. The reference source and previous package inventories remained unchanged.
- **4C.3.** METADATA matched the project name, version 0.1.1 and Python requirement `>=3.11`. The candidate retained eight base and two dev requirements. Its sole validation dependency was PyYAML with bounds `>=6.0.5,<7`. The direct edge activated only for validation among the base, dev, validation and unrelated-extra controls.

| Build environment component | Version |
|---|---|
| pip | 25.0.1 |
| build | 1.6.1 |
| colorama | 0.4.6 |
| packaging | 26.4 |
| pyproject-hooks | 1.3.3 |
| setuptools | 84.2.1 |
| wheel | 0.48.0 |

## Ten metadata rejection controls

Each altered metadata copy was rejected as expected. The controller could import YAML during the missing-edge test. The original metadata passed again after the mutations.

| Case | Mutation | Observed rejection |
|---|---|---|
| 01 | Remove direct PyYAML requirement | DIRECT_COUNT |
| 02 | Duplicate direct requirement | DIRECT_COUNT |
| 03 | Make PyYAML unconditional | DIRECT_MARKER |
| 04 | Activate PyYAML for dev only | DIRECT_MARKER |
| 05 | Lower minimum version to 6 | DIRECT_SPEC |
| 06 | Remove upper bound | DIRECT_SPEC |
| 07 | Remove unconditional base requirements | DEPENDENCIES |
| 08 | Remove pytest from dev requirements | DEPENDENCIES |
| 09 | Remove validation extra declaration | EXTRAS |
| 10 | Duplicate validation extra declaration | EXTRAS |

## Resolution and installation

Both fresh virtual environments initially contained only pip. The resolution steps used PyPI with binary-only dry runs. The installation steps used local wheel references with `--no-index`, `--no-cache-dir`, `--only-binary=:all:`, `--require-hashes`, `--no-deps` and `--no-compile`. All dependencies were supplied explicitly. The resolution runs independently checked dependency selection.

| Observation | 4D base | 4E validation |
|---|---|---|
| Project extras in plan and install | None | validation only |
| PyYAML 6.0.5 | Transitive | Direct and transitive |
| External wheels | 30 downloaded and archived | 30 independently reverified and reused |
| Local project wheel | 1 | 1 |
| Distributions including pip | 32 | 32 |
| pytest and Ruff | Absent | Absent |
| pip check | PASS | PASS |
| Imports from intended environment | 12 | 12 |
| Verified RECORD hashes | 2,276 | 2,276 |

**4D.1 through 4D.3.** Each downloaded wheel passed SHA256, ZIP CRC and metadata checks. The installer verified local filenames, versions and hashes in both its plan and installation reports.

**4E.1 through 4E.3.** The validation resolution added and removed zero packages. No version or same-version artifact hash changed. The validation report independently supplied the expected filenames and SHA256 values. The requirements files were byte-identical because each contains only the 30 external packages. The separate local installation inputs and four pip reports establish the different project-extra requests.

Both runs checked imports of `ctm`, `ctm.runtime_manifest`, `ctm.runtime_sources`, `fastapi`, `uvicorn`, `psycopg`, `psycopg_pool`, `openpyxl`, `httpx`, `prometheus_client`, `python_multipart` and `yaml`. The validation profile also passed safe loading, anchor and alias handling, preservation of both duplicate-key source positions and malformed-input rejection. Duplicate-key enforcement remains a separate Compose validator responsibility.

## File comparison and recovery

**4E.4 stopped.** Package inventories, individual RECORD checks and all four local pip reports passed. The first comparator accounted for the interpreter path alone. It classified 2,265 files as identical, zero as path-only and 11 as unexplained. It stopped before producing a normalized result.

**4E.4-D1 diagnosed all 11 differences.** Every affected launcher contained the expected interpreter path. The path segment `validation` added six bytes relative to `base`. Every affected launcher also had different embedded ZIP timestamps. The diagnostic postcheck passed. D1 left the comparison open.

| Distribution | Launcher | Base bytes | Validation bytes |
|---|---|---:|---:|
| cost-per-token-meter | `Scripts/ctm.exe` | 108429 | 108435 |
| fastapi | `Scripts/fastapi.exe` | 108433 | 108439 |
| httpx | `Scripts/httpx.exe` | 108427 | 108433 |
| idna | `Scripts/idna.exe` | 108430 | 108436 |
| pip | `Scripts/pip.exe` | 108444 | 108450 |
| pip | `Scripts/pip3.12.exe` | 108444 | 108450 |
| pip | `Scripts/pip3.exe` | 108444 | 108450 |
| python-dotenv | `Scripts/dotenv.exe` | 108435 | 108441 |
| uvicorn | `Scripts/uvicorn.exe` | 108434 | 108440 |
| watchfiles | `Scripts/watchfiles.exe` | 108434 | 108440 |
| websockets | `Scripts/websockets.exe` | 108436 | 108442 |

**4E.4-R1 passed.** The rerun required the exact distribution and path pairs above, their observed sizes and the same set of differing files. It checked the raw files against the hashes from the installed file maps. Each launcher had to use the expected interpreter, the same shebang format, an identical binary stub, one uncompressed `__main__.py` with identical content and matching ZIP structure after timestamp normalization. Timestamps had to differ between profiles and agree within each archive's local and central headers. Any further difference stopped the comparison.

R1 substituted `<venv-python>` in the interpreter line and zeroed the four DOS time/date bytes in each of the two ZIP headers in memory. It retained every other launcher byte. It compared sorted triples of canonical distribution name, relative path and SHA256, using the original hashes for the 2,265 identical files. Both maps matched. The fingerprint hashes the compact ASCII JSON representation of those sorted triples with no trailing newline.

**Normalized profile SHA256**

`f55dac4ae31799c108baeae2069f3d02b6e27c566a413868376ffe08df3991fd`

The final postcheck verified stable file maps, inventories, repository inputs and archives. The fingerprint covers the 2,276 hashed RECORD entries per profile. Unhashed entries and files outside the distribution records are outside its scope.

## Evidence register

The identifiers refer to local lab runs. Each installation evidence file pins its plan and installation JSON hashes. Archive evidence binds each external wheel filename to its digest.

| Run | Identifier |
|---|---|
| Build tool resolution | `resolution-fa7856fee4d4434cbcae0b2adeb733fa` |
| Project wheel | `w42-34b7be1cbbbf` |
| Base resolution | `base312-dd4d418902784231bb7c65ecdac3d7b5` |
| Base installation | `install312-6c4e01736fe348c5bba2109ff57188a2` |
| Validation resolution | `validation312-e494fc835279421d849a1b27f6539fa6` |
| Validation installation | `validation-install312-f892e1d1d6cc4df68ff216fd6a350e46` |

| Artifact | SHA256 |
|---|---|
| Original TOML | `580212580ff9d5f86ddc343681dc3745480d21450cca1469bf5e02edf85cae27` |
| Working TOML | `cd1ada16a107a8cfc24edaefa1bba2487db0e6cfcf8eba784948cc087de6de4f` |
| Candidate TOML (LF) | `3f3044691627a44477b7905901850a5f3189c9f806a87329424d7047b5aab244` |
| Source manifest | `b1948596532ef5e7f240438b6b23dcd8ad2ea744148358fd967b3ab0c8faaa47` |
| Build resolution report | `0669675eec200e154add9b5e865287516b9399c4afddc2a57e03bef6a06543e5` |
| Build lock | `daf900c0494883aa4bf374414c9d785ccb10306325ee80385fc90a0be1bad06c` |
| Build evidence | `48e4fae5102d67b9b73b171f9564974b965d9370907bd86626a9f890aabd7ab5` |
| Build log | `3fe2520a459d884572d81efdb8094db705ea11a339959b5110f36042a4f398f8` |
| Project wheel | `9cee8d8f9881a81071d82f2b494fec89cc4a6176069e251f5c54770d48a7d1d1` |
| Wheel evidence | `534819986050ccd21ec7d4925fab8b6796718fed965ff4b0e8144cd1c190f3cd` |
| Wheel METADATA | `d76db90b94297078863bfb02021eb080e53e13b3a15f7121b3f952fb61f45cea` |
| Base resolution report | `fcbfe36075b24b8b028762764d9bf16d43edf47048ba50b1a15e93426db1bebf` |
| Base resolution evidence | `2decef8f556000bb0d8d10046d3986c09e7a56c439547d1c70f18c89acf0cd4a` |
| Base archive evidence | `737e4cfe11647bb86a2d88df1d5c79707b08f134a7e68548d8abfb35482d63da` |
| Base installation evidence | `47d9fe0d65b664923f173b8b4438b1086a6b06f6c236801185732b3338494071` |
| Validation resolution report | `489eb41ddb3f4ac0ca068ca8f5d6dd7ac1a1c4369f2102bf5400046d1548258b` |
| Validation resolution evidence | `30bd9261d177f6c95daa2d7f47e4178288d10b816593e3ba853fb5cfda858fae` |
| Validation archive evidence | `79c118d1eaeadba9d4c6472f12da61ae26873ebc1d5da62cd4557df202cfc952` |
| Validation installation evidence | `6ef1cd736c216ea5f9541b11f153e3b38632173385d7ab1ed6574d9f03cc85d9` |
| Both external requirements files | `f69e4ea1a077c054849e50aceda92f562dfa9b892990ed0be02eb383e09bf4e3` |

## Remaining coverage

This result applies to the recorded Windows Python 3.12 candidate and package versions. Python 3.11 installation, Linux and CI profiles, future dependency resolutions and end-to-end Compose validation require separate evidence. F-01 remains open.
