# F-01 regression report | Windows packaging on Python 3.11

**PASS for the tested candidate.** Both profiles installed the same 30 external wheels and the same project wheel. The validation profile explicitly requested PyYAML through the project extra. All 2,604 recorded file hashes per environment verified. Of those files, 2,593 matched byte for byte. The other 11 were Windows launchers whose only differences were the interpreter paths and embedded ZIP timestamps.

## Scope and inputs

| Item | Value |
|---|---|
| Report | FIX-02.3D.24Q3.5D.2B.3C.5E.2C.4G.7 |
| Series | 4G.1 through 4G.6-R1 |
| Repository | Cost_per_Token_Meter, main at `6f39142a882825b794038d9c002b21a4d3f88b19` plus the local TOML change |
| Candidate | `validation = ["PyYAML>=6.0.5,<7"]` under `[project.optional-dependencies]` |
| Target | CPython 3.11.9, Windows AMD64, pip 24.0 |
| Project wheel | `cost_per_token_meter-0.1.1-py3-none-any.whl` |
| Resolution | `resolve311-89fb119d6d1245db9f4b2a031f452b5e` |
| Base installation | `base-install311-aa8a1fc59a5e4a35965b86ec99b130e2` |
| Validation installation | `validation-install311-a5febfa5335e469a8de23ba19d878df9` |

The isolated build used Python 3.12 and a 351-file source copy containing the LF-normalized TOML candidate. The universal wheel declares Python >=3.11. The original eight base and two development requirements remained unchanged. The wheel metadata check confirmed one direct PyYAML requirement with the validation marker and bounds >=6.0.5,<7.

See the [dependency contract](../../VALIDATION-DEPENDENCY-CONTRACT.md), [Compose design](../../COMPOSE-RUNTIME-VALIDATION-DESIGN.md) and [Python 3.12 report](VALIDATION-PACKAGING-PY312-REPORT.md).

## Installation evidence

1. **4G.1 and 4G.1-R1.** The first preflight stopped at the existing py311 parent directory. The repeat verified that parent from 4B and checked all six planned targets individually. The interpreter accepted the universal project wheel.
2. **4G.2.** Two isolated environments started with the local pip 24.0 and setuptools 65.5.0 bundles. Both passed inventory, RECORD and pip checks. The lab retained the previous environments and inputs.
3. **4G.3A and 4G.3B.** Separate PyPI resolutions requested the base project and the project with the validation extra. Both selected PyYAML 6.0.5. The base dependency graph already included PyYAML via uvicorn[standard]. Import availability alone cannot establish that the extra was requested. The project metadata and pip reports provide that evidence.
4. **4G.3C.** The archive reused 25 verified wheels and added five CPython 3.11 wheels. The checks covered filenames, hashes, CRC, package metadata and supported tags. Both external requirements files had the same digest. Separate evidence files preserve the profile distinction.
5. **4G.4 and 4G.5.** Each offline plan and installation used 31 local wheels with pinned hashes. The four reports confirmed versions, local file sources, hashes and requested extras. Both environments passed pip check and independent inventory verification. Each contained 33 distributions including the two bootstrap packages.

The installation checks covered 12 local imports and five native extensions. Each extension loaded from its environment and had a hashed entry in the owning distribution's RECORD. The validation profile also passed safe YAML loading, alias handling, duplicate key position checks and malformed input rejection. The duplicate test checked source positions without claiming that the loader rejects duplicate keys automatically.

## Launcher investigation

**4G.6** stopped at `Scripts/ctm.exe` after both RECORD inventories passed. The original parser recognized LF and CRLF endings. **4G.6-D1** examined all 11 pairs. The paths were exact and quoted. The diagnostic classified the final two bytes as CRLF and stripped trailing line breaks to inspect the path. This obscured the complete separator.

**4G.6-R1** measured `0A 0D 0A` (LF followed by CRLF) in all 22 launchers. This explains the parser rejection. The tests did not establish which installer change produced that sequence. The repeat checked each binary prefix against the installed pip t64.exe reference, required the exact quoted interpreter for each environment and retained the common separator in the normalized representation.

The comparison verified a single uncompressed __main__.py member, identical payloads and matching local and central timestamps within each ZIP. It replaced the environment-specific interpreter path with a common placeholder and zeroed only the two verified timestamp fields in memory. All remaining ZIP bytes matched. No launcher was executed or rewritten.

The 11 pairs were ctm.exe, fastapi.exe, httpx.exe, idna.exe, pip.exe, pip3.exe, pip3.11.exe, dotenv.exe, uvicorn.exe, watchfiles.exe and websockets.exe. No unexplained differences remained among the hashed files.

## Cross-version results

| Measure per profile or profile pair | Python 3.11.9 | Python 3.12.10 |
|---|---:|---:|
| pip | 24.0 | 25.0.1 |
| Bootstrap distributions | 2 | 1 |
| Installed distributions | 33 | 32 |
| External wheels | 30 | 30 |
| PyYAML | 6.0.5 | 6.0.5 |
| Verified RECORD hashes per environment | 2,604 | 2,276 |
| Byte-identical files within each pair | 2,593 | 2,265 |
| Verified launcher pairs | 11 | 11 |
| Unexplained differences | 0 | 0 |

The extra bootstrap distribution on Python 3.11 was setuptools. External package versions matched across interpreters. Five artifacts changed with the interpreter tag. The other 25 were shared, including the compatible watchfiles ABI3 wheel. The normalized digests compare Base and Validation within each Python version.

## SHA256 register

| Evidence | SHA256 |
|---|---|
| Original TOML | `580212580ff9d5f86ddc343681dc3745480d21450cca1469bf5e02edf85cae27` |
| Candidate TOML on Windows | `cd1ada16a107a8cfc24edaefa1bba2487db0e6cfcf8eba784948cc087de6de4f` |
| Candidate TOML with LF | `3f3044691627a44477b7905901850a5f3189c9f806a87329424d7047b5aab244` |
| Project wheel | `9cee8d8f9881a81071d82f2b494fec89cc4a6176069e251f5c54770d48a7d1d1` |
| Project METADATA | `d76db90b94297078863bfb02021eb080e53e13b3a15f7121b3f952fb61f45cea` |
| 4G.2 bootstrap evidence | `00a2b9dd69aa771f32f7ddc6b3c5b6a0a31ceac2d972ea3b708b20711c59ef8a` |
| 4G.3A resolution evidence | `72767c798f02c7012945f7f61c56b1860793a83924c1f7ba4990bdf89e29cdb1` |
| 4G.3B four external inventories | `7a33ded8968d4dee61607da7a55be06286dbe970358f3846d1a6033d3d0a4be9` |
| 4G.3C both external requirements files | `5301c3726101fff4f2b59a43f42a9589decf9e2408629c66cda6482a6fe6c770` |
| 4G.4 base installation evidence | `71d18e9e46f098abf86f87b2bcb75b3ed4bc4212e926881a67bac9fdd26a2e38` |
| 4G.5 validation installation evidence | `f09996f19bbe77e332aeda8bb3529b22ee03c14a234b560313b3668c3e19e2bc` |
| 4G.6-R1 normalized Python 3.11 profile | `ccd8e6f66d3ca606bc0cc24aec3ba66a5d932f91dfc642f82c6439ecabd8bffa` |
| 4E.4-R1 normalized Python 3.12 profile | `f55dac4ae31799c108baeae2069f3d02b6e27c566a413868376ffe08df3991fd` |
| Python 3.12 report | `80f209955e27ec7ad797f28ea8970f70cb5d1ea370b3c6d2070c83b857b19b80` |
| Resolution report for base | `189446a93bff7ab3ac245ad9e587bfa65349a027656c0787073a92e7f696d047` |
| Resolution report for validation | `34f7b28245cdf19d00a1d81e9ddcba90716fcff99d91fbe47784866e0cdf70a0` |
| Archive evidence for base | `3d3ee6a154f95b5f70326769baba99c80bf1baa3ba9794cfedd89ecefede916c` |
| Archive evidence for validation | `89461a76628bd985c601a8a4084a7d67014c8d4cd6ec01a2afb1fdcf654ef106` |
| httptools-0.9.0-cp311-cp311-win_amd64.whl | `c4fa57d3c31889722f64bfa785545a5e603a893b6f29ac1a41bfa830abeaefd5` |
| psycopg_binary-3.3.10-cp311-cp311-win_amd64.whl | `628768934a5a18940f6aa0793815ed0592039372918180e2beec52ad411dc355` |
| pydantic_core-2.50.5-cp311-cp311-win_amd64.whl | `d4ebf349b1b60049e80df5d9ea6725b1b7e434a7d006474b0f664fa72a6b3c75` |
| pyyaml-6.0.5-cp311-cp311-win_amd64.whl | `7a96540ef91a14000deb0c261d0cd4e4c8c68615bcee32fbfbcdf3a61cee7b89` |
| websockets-17.4-cp311-cp311-win_amd64.whl | `e4beaef2f4796558e738e15ca0b8802e35f419a9fa374a978e41706f43c48b26` |

## Limits and disposition

The postcheck confirmed unchanged repository inputs, archives, prior environments and Python 3.11 profiles before report creation. The file comparison covers hashed RECORD entries. The evidence reflects these Windows installations and the recorded resolver inputs. Future resolutions may select different packages.

Application regression on Python 3.11, container builds, deployment validation and CI for this candidate remain separate checks. F-01 remains open.
