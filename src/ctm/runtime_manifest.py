"""Offline v1 document checks. No deployment approval or database access."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass, fields


class ManifestError(ValueError):
    """Fixed diagnostic codes only."""

    def __init__(self, stage: str, reason: str):
        self.stage = stage
        self.reason = reason
        super().__init__(f"{stage}/{reason}")


@dataclass(frozen=True, slots=True)
class Manifest:
    version: int
    environment: str
    cluster: str
    database: str
    schema: str
    login: str
    capability: str
    executor: str
    function: str
    template_revision: str

    def digest(self) -> str:
        data = json.dumps(asdict(self), sort_keys=True, ensure_ascii=True,
                          separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ManifestError("FORMAT", "DUPLICATE_KEY")
        result[key] = value
    return result


def _invalid_number(_):
    raise ManifestError("FORMAT", "INVALID_NUMBER")


def parse_manifest(raw: bytes) -> Manifest:
    """Parse one bounded document without defaults or merged inputs."""
    if type(raw) is not bytes or not 1 <= len(raw) <= 4096:
        raise ManifestError("FORMAT", "INVALID_INPUT")
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                         parse_constant=_invalid_number, parse_float=_invalid_number)
    except ManifestError:
        raise
    except (ValueError, RecursionError):
        raise ManifestError("FORMAT", "INVALID_JSON") from None
    if type(obj) is not dict or any(type(v) not in (str, int) for v in obj.values()):
        raise ManifestError("FORMAT", "INVALID_SHAPE")
    names = {field.name for field in fields(Manifest)}
    if obj.keys() - names:
        raise ManifestError("FIELD", "UNKNOWN_FIELD")
    if names - obj.keys():
        raise ManifestError("FIELD", "MISSING_FIELD")
    if obj["version"] != 1:
        raise ManifestError("FORMAT", "INVALID_VERSION")
    for key, value in obj.items():
        if key not in ("version", "function"):
            if type(value) is not str or not re.fullmatch("[a-z][a-z0-9_]{0,62}", value):
                raise ManifestError("FIELD", "INVALID_IDENTIFIER")
    if obj["schema"].startswith("pg_") or obj["schema"] in ("information_schema", "public"):
        raise ManifestError("FIELD", "RESERVED_SCHEMA")
    fixed = {"capability": "ctm_runtime", "executor": "ctm_exec_authentication",
             "function": "ctm_authenticate_principal(text)"}
    if any(obj[key] != value for key, value in fixed.items()):
        raise ManifestError("FIELD", "INVALID_CONSTANT")
    return Manifest(**obj)


def check_offline_candidate(documents: tuple[bytes, ...], *, expected_digest: str) -> Manifest:
    """Compare unmerged declarations to an independently supplied digest.

    The caller must establish source completeness and approval provenance.
    This result cannot authorize installation or traffic.
    """
    if type(documents) is not tuple or not documents:
        raise ManifestError("SOURCE", "MISSING_BINDING")
    if len(documents) != 1:
        raise ManifestError("SOURCE", "MULTIPLE_BINDINGS")
    candidate = parse_manifest(documents[0])
    if type(expected_digest) is not str or candidate.digest() != expected_digest:
        raise ManifestError("APPROVAL", "DIGEST_MISMATCH")
    return candidate
