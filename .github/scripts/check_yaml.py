"""Run isolated YAML event checks. The controller supplies packaging."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from packaging.specifiers import SpecifierSet
from packaging.version import Version

PROBE = r"""
import json
import site
import sys
from importlib import metadata
from pathlib import Path


def require(ok, code):
    if not ok:
        raise SystemExit(code)


root = Path(sys.prefix).resolve()
require(root == Path(sys.argv[1]).resolve() and root != Path(sys.base_prefix).resolve(), "PREFIX")
require(sys.flags.isolated and sys.dont_write_bytecode and not site.ENABLE_USER_SITE, "ISOLATION")
import yaml

dist = metadata.distribution("PyYAML")
origin = Path(yaml.__file__).resolve()
require(origin.is_relative_to(root) and yaml.__version__ == dist.version, "YAML_IDENTITY")
require(any(f.hash and Path(dist.locate_file(f)).resolve() == origin for f in dist.files), "OWNER")
sample = "defaults: &cfg\n  enabled: true\nservice: *cfg\n"
events = list(yaml.parse(sample, Loader=yaml.SafeLoader))
anchors = [e.anchor for e in events if isinstance(e, yaml.events.MappingStartEvent) and e.anchor]
aliases = [e.anchor for e in events if isinstance(e, yaml.events.AliasEvent)]
require(anchors == aliases == ["cfg"], "ALIAS_EVENT")
obj = yaml.safe_load(sample)
require(obj["service"] is obj["defaults"] and obj["service"]["enabled"] is True, "ALIAS_VALUE")
duplicate = "key: a\nkey: b\n"
events = list(yaml.parse(duplicate, Loader=yaml.SafeLoader))
scalars = [(e.value, e.start_mark.line, e.start_mark.column)
           for e in events if isinstance(e, yaml.events.ScalarEvent)]
require(scalars == [("key", 0, 0), ("a", 0, 5), ("key", 1, 0), ("b", 1, 5)], "KEY_MARKS")
try:
    list(yaml.parse("items: [1,", Loader=yaml.SafeLoader))
except yaml.parser.ParserError:
    pass
else:
    raise SystemExit("SYNTAX_ACCEPTED")
print(json.dumps([sys.version.split()[0], dist.version]))
"""


def check_version(value, mode):
    version = Version(value)
    if not SpecifierSet(">=6.0.5,<7").contains(version):
        raise SystemExit("STOP: YAML_RANGE")
    if mode == "minimum" and version != Version("6.0.5"):
        raise SystemExit("STOP: YAML_MINIMUM")
    return version


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, required=True)
    parser.add_argument("--mode", choices=("minimum", "ordinary"), required=True)
    args = parser.parse_args()
    root = args.prefix.absolute()
    interpreter = root / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    with tempfile.TemporaryDirectory() as work:
        result = subprocess.run(
            [interpreter, "-I", "-B", "-c", PROBE, str(root)],
            cwd=work, capture_output=True, timeout=60, check=False,
        )
    if result.returncode:
        reason = result.stderr.decode("utf-8", "replace").strip()
        known = {"PREFIX", "ISOLATION", "YAML_IDENTITY", "OWNER", "ALIAS_EVENT",
                 "ALIAS_VALUE", "KEY_MARKS", "SYNTAX_ACCEPTED"}
        raise SystemExit("STOP: " + (reason if reason in known else "YAML_PROBE"))
    python, raw = json.loads(result.stdout)
    version = check_version(raw, args.mode)
    print("Python", python, "PyYAML", version, args.mode, "origin, alias, key marks, syntax PASS")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit("STOP: " + type(exc).__name__)
