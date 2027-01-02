"""Verify a wheel installation with the target interpreter in isolated mode."""

import argparse
import base64
import hashlib
import importlib
import json
import re
import site
import subprocess
import sys
import sysconfig
import zipfile
from importlib import metadata
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

PROJECT = "cost-per-token-meter"


def require(condition, code):
    if not condition:
        raise SystemExit("STOP: " + code)


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def inventory(root):
    packages = {}
    owners = {}
    paths = {Path(sysconfig.get_path(key)).resolve() for key in ("purelib", "platlib")}
    require(all(p.is_relative_to(root) for p in paths), "SITE_PATH")
    for dist in metadata.distributions():
        name = canonical(dist.name)
        require(name not in packages and Path(dist.locate_file("")).resolve() in paths, "DIST_ORIGIN")
        packages[name] = dist
        files = dist.files
        require(files, "NO_RECORD")
        before = len(owners)
        for item in files:
            path = Path(dist.locate_file(item)).resolve()
            require(path.is_relative_to(root), "OUTSIDE_ENV")
            if not item.hash and path.suffix == ".pyc":
                continue
            require(path.is_file(), "MISSING_FILE")
            if not item.hash:
                continue
            require(path not in owners, "DUPLICATE_FILE")
            data = path.read_bytes()
            require(item.size is None or item.size == len(data), "RECORD_SIZE")
            digest = hashlib.new(item.hash.mode, data).digest()
            value = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
            require(value == item.hash.value, "RECORD_HASH")
            owners[path] = name
        require(len(owners) > before, "EMPTY_RECORD")
    return packages, owners


def verify_report(report, packages, wheel, digest, profile):
    require(report["version"] == "1", "REPORT_FORMAT")
    require(report["pip_version"] == packages["pip"].version, "PIP_VERSION")
    seen = set()
    for item in report["install"]:
        name = canonical(item["metadata"]["name"])
        require(name in packages and name not in seen, "REPORT_PACKAGE")
        seen.add(name)
        require(item["metadata"]["version"] == packages[name].version, "REPORT_VERSION")
        if name == PROJECT:
            expected = ["validation"] if profile == "validation" else []
            require(item.get("requested") is True and item.get("requested_extras", []) == expected,
                    "REQUESTED_EXTRAS")
            link = item["download_info"]
            url = urlsplit(link["url"])
            require(url.scheme == "file" and not url.netloc and
                    Path(url2pathname(url.path)).resolve() == wheel, "WHEEL_SOURCE")
            require(link["archive_info"]["hashes"]["sha256"] == digest, "WHEEL_HASH")
    require(PROJECT in seen, "PROJECT_MISSING")
    require(set(packages) - seen <= {"pip", "setuptools", "wheel"}, "UNREPORTED_PACKAGE")
    return len(seen)


def verify_origin(module, dist, owners, archive=None):
    imported = importlib.import_module(module)
    path = Path(imported.__file__).resolve()
    require(owners.get(path) == dist, "MODULE_ORIGIN")
    if archive is not None:
        member = module.replace(".", "/") + ("/__init__.py" if hasattr(imported, "__path__") else ".py")
        require(path.read_bytes() == archive.read(member), "MODULE_CONTENT")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("base", "validation"), required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--prefix", type=Path, required=True)
    args = parser.parse_args()
    root = Path(sys.prefix).resolve()
    require(sys.flags.isolated and sys.dont_write_bytecode and not site.ENABLE_USER_SITE, "ISOLATION")
    require(root != Path(sys.base_prefix).resolve() and root == args.prefix.resolve(), "PREFIX")
    wheel = args.wheel.resolve(strict=True)
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    packages, owners = inventory(root)
    report = json.loads(args.report.read_bytes())
    count = verify_report(report, packages, wheel, digest, args.profile)
    with zipfile.ZipFile(wheel) as archive:
        version = packages[PROJECT].version
        key = f"cost_per_token_meter-{version}.dist-info/METADATA"
        require(archive.namelist().count(key) == 1, "WHEEL_METADATA")
        path = Path(packages[PROJECT].locate_file(key)).resolve()
        require(owners.get(path) == PROJECT and path.read_bytes() == archive.read(key), "METADATA")
        for module in ("ctm", "ctm.runtime_manifest", "ctm.runtime_sources"):
            verify_origin(module, PROJECT, owners, archive)
    if args.profile == "validation" or "pyyaml" in packages:
        verify_origin("yaml", "pyyaml", owners)
        print("PyYAML", packages["pyyaml"].version, "origin PASS")
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-m", "pip", "--isolated", "--disable-pip-version-check",
         "--no-cache-dir", "check"], capture_output=True, timeout=180, check=False,
    )
    require(result.returncode == 0, "PIP_CHECK")
    print(args.profile, sys.version.split()[0], "report", count, "distributions", len(packages),
          "RECORD hashes", len(owners), "origins, metadata and pip check PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit("STOP: " + type(exc).__name__)
