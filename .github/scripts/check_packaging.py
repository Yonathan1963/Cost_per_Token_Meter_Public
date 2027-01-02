"""Check the reviewed CTM dependency contract without installing packages."""

import argparse
import hashlib
import io
import sys
import tomllib
import zipfile
from collections import Counter
from email.parser import BytesParser
from pathlib import Path

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name, parse_wheel_filename
from packaging.version import Version

NAME = "cost-per-token-meter"
BASE = (
    "fastapi>=0.110", "uvicorn[standard]>=0.29", "psycopg[binary]>=3.1",
    "psycopg-pool>=3.2", "openpyxl>=3.1", "httpx>=0.27",
    "prometheus-client>=0.20", "python-multipart>=0.0.9",
)
EXTRAS = {"dev": ("pytest>=8", "ruff>=0.4"), "validation": ("PyYAML>=6.0.5,<7",)}


class ContractError(ValueError):
    """Fixed diagnostic codes keep raw input out of CI logs."""


def require(condition, code):
    if not condition:
        raise ContractError(code)


def expected():
    entries = [Requirement(item) for item in BASE]
    for group, items in EXTRAS.items():
        entries.extend(Requirement(f'{item}; extra == "{group}"') for item in items)
    return Counter(entries)


def check_source(raw):
    project = tomllib.loads(raw.decode("utf-8"))["project"]
    require(canonicalize_name(project["name"]) == NAME, "SOURCE_NAME")
    require(SpecifierSet(project["requires-python"]) == SpecifierSet(">=3.11"), "PYTHON")
    require(Counter(map(Requirement, project["dependencies"])) == Counter(map(Requirement, BASE)),
            "SOURCE_BASE")
    groups = project["optional-dependencies"]
    require(set(groups) == set(EXTRAS), "SOURCE_EXTRAS")
    for group, items in EXTRAS.items():
        require(Counter(map(Requirement, groups[group])) == Counter(map(Requirement, items)),
                "SOURCE_" + group.upper())
    return Version(project["version"])


def check_edges(edges):
    direct = [r for r in edges if canonicalize_name(r.name) == "pyyaml"]
    require(len(direct) == 1, "DIRECT_COUNT")
    edge = direct[0]
    require(not edge.url and not edge.extras and edge.specifier == SpecifierSet(">=6.0.5,<7"),
            "DIRECT_SPEC")
    require(edge.marker is not None, "DIRECT_MARKER")
    for extra in ("", "dev", "validation", "other"):
        require(edge.marker.evaluate({"extra": extra}) == (extra == "validation"), "DIRECT_MARKER")
    require(Counter(edges) == expected(), "DEPENDENCIES")


def check_metadata(raw, version):
    msg = BytesParser().parsebytes(raw, headersonly=True)
    require(not msg.defects, "MALFORMED")
    for key in ("Metadata-Version", "Name", "Version", "Requires-Python"):
        require(len(msg.get_all(key, [])) == 1 and msg[key].strip(), "HEADER_COUNT")
    require(canonicalize_name(msg["Name"]) == NAME, "NAME")
    require(Version(msg["Version"]) == version, "VERSION")
    require(SpecifierSet(msg["Requires-Python"]) == SpecifierSet(">=3.11"), "PYTHON")
    groups = [canonicalize_name(g, validate=True) for g in msg.get_all("Provides-Extra", [])]
    require(Counter(groups) == Counter(EXTRAS.keys()), "EXTRA_COUNT")
    edges = [Requirement(value) for value in msg.get_all("Requires-Dist", [])]
    check_edges(edges)
    return edges


def read_wheel(path, version):
    name, v, _, _ = parse_wheel_filename(path.name)
    require(name == NAME and v == version, "WHEEL_ID")
    data = path.read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        roots = [n for n in archive.namelist() if n.count("/") == 1 and n.endswith(".dist-info/METADATA")]
        require(roots == [f"cost_per_token_meter-{version}.dist-info/METADATA"], "METADATA_PATH")
        require(archive.testzip() is None, "WHEEL_CRC")
        raw = archive.read(roots[0])
    edges = check_metadata(raw, version)
    print("Wheel SHA256", hashlib.sha256(data).hexdigest())
    print("METADATA SHA256", hashlib.sha256(raw).hexdigest())
    return raw, edges


def negative_control(edges):
    import yaml

    require(callable(yaml.parse), "YAML_IMPORT")
    reduced = [edge for edge in edges if canonicalize_name(edge.name) != "pyyaml"]
    try:
        check_edges(reduced)
    except ContractError as error:
        if str(error) != "DIRECT_COUNT":
            raise
    else:
        raise ContractError("NEGATIVE_ACCEPTED")
    check_edges(edges)
    print("Missing direct edge rejected with DIRECT_COUNT while yaml is importable PASS")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--wheel-dir", type=Path, required=True)
    parser.add_argument("--installed-metadata", type=Path, action="append", default=[])
    parser.add_argument("--negative-control", action="store_true")
    args = parser.parse_args()
    version = check_source(args.source.read_bytes())
    wheels = list(args.wheel_dir.glob("*.whl"))
    require(len(wheels) == 1 and wheels[0].is_file(), "WHEEL_COUNT")
    raw, edges = read_wheel(wheels[0], version)
    print("Source and wheel contract PASS | base 8 dev 2 validation 1")
    if args.negative_control:
        negative_control(edges)
    for index, path in enumerate(args.installed_metadata, 1):
        installed = path.read_bytes()
        check_metadata(installed, version)
        require(installed == raw, "INSTALLED_METADATA")
        print("Installed METADATA", index, "byte match PASS")


if __name__ == "__main__":
    try:
        main()
    except ContractError as exc:
        sys.exit("STOP: " + str(exc))
    except Exception as exc:
        sys.exit("STOP: " + type(exc).__name__)
