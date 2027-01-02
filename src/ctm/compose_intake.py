"""Decode bounded v1 evidence. Parsing establishes neither trust nor coverage."""

import json

from .compose_duties import DutyTarget
from .compose_framing import iter_records
from .compose_identity import (
    MAX_EVIDENCE_BUNDLES,
    MAX_SESSIONS,
    CatalogIdentity,
    IdentityEvidence,
    ResolvedIdentity,
    SessionIdentity,
)

MAX_TOTAL_SESSIONS = 12_288
_FIELDS = {
    "header": {"version"},
    "bundle_begin": {"scope"},
    "resolved": {"origin", "identity_ref", "login"},
    "catalog": {"origin", "cluster_id", "login", "login_oid", "capability", "capability_oid"},
    "session": {"origin", "cluster_id", "path", "session_id", "session_user",
                "session_oid", "current_user", "current_oid"},
    "bundle_end": set(),
    "footer": {"bundles", "sessions"},
}
_SCOPE = {"target", "kind", "consumer", "duty", "replica", "revision", "inventory_digest", "capture"}


class IntakeError(ValueError):
    """Fixed diagnostic. Never include a record or decoder exception."""


def _require(ok, code):
    if not ok:
        raise IntakeError(code)


def _depth(line):
    quoted = escaped = False
    depth = 0
    for char in line:
        if escaped:
            escaped = False
        elif quoted and char == "\\":
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif not quoted:
            _require(char not in "[]", "JSON")
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
            _require(0 <= depth <= 3, "DEPTH")


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, "DUPLICATE_KEY")
        _require(type(value) in (str, int, dict), "JSON")
        result[key] = value
    return result


def _decode(line):
    _depth(line)
    try:
        obj = json.loads(line, object_pairs_hook=_pairs)
    except IntakeError:
        raise
    except ValueError:
        pass
    else:
        _require(type(obj) is dict, "SCHEMA")
        tag = obj.pop("type", None)
        _require(type(tag) is str and tag in _FIELDS and obj.keys() == _FIELDS[tag], "SCHEMA")
        return tag, obj
    raise IntakeError("JSON")


def _make(cls, **values):
    try:
        return cls(**values)
    except ValueError:
        pass
    raise IntakeError("FIELD")


def _scope(value):
    _require(type(value) is dict and value.keys() == _SCOPE, "SCOPE")
    target = value["target"]
    _require(type(target) is dict and target.keys() == {"environment", "cluster", "database", "schema"}, "TARGET")
    return {**value, "target": _make(DutyTarget, **target)}


def parse_evidence(source) -> tuple[IdentityEvidence, ...]:
    """Return all bundles only after matching the footer and consuming EOF."""
    bundles = []
    total = 0
    state = "start"
    for line in iter_records(source):
        _require(state != "done", "TRAILING")
        tag, fields = _decode(line)
        if state == "start":
            _require(tag == "header" and fields["version"] == 1, "HEADER")
            state = "between"
        elif state == "between":
            if tag == "footer":
                _require(fields == {"bundles": len(bundles), "sessions": total}, "TOTALS")
                state = "done"
                continue
            _require(tag == "bundle_begin", "ORDER")
            _require(len(bundles) < MAX_EVIDENCE_BUNDLES, "BUNDLE_LIMIT")
            scope = _scope(fields["scope"])
            sessions = []
            catalog = None
            state = "open"
        elif state == "open":
            _require(tag == "resolved", "ORDER")
            resolved = _make(ResolvedIdentity, **scope, **fields)
            state = "resolved"
        elif tag == "catalog" and state == "resolved":
            catalog = _make(CatalogIdentity, **scope, **fields)
            state = "children"
        elif tag == "session":
            _require(len(sessions) < MAX_SESSIONS, "SESSION_LIMIT")
            _require(total < MAX_TOTAL_SESSIONS, "TOTAL_SESSION_LIMIT")
            total += 1
            sessions.append(_make(SessionIdentity, **scope, **fields))
            state = "children"
        elif tag == "bundle_end":
            bundles.append(_make(IdentityEvidence, resolved=resolved, catalog=catalog, sessions=tuple(sessions)))
            state = "between"
        else:
            raise IntakeError("ORDER")
    _require(state == "done", "INCOMPLETE")
    return tuple(bundles)
