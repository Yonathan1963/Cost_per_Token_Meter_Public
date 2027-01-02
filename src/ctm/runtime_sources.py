"""Offline comparison of per-target source evidence supplied by adapters.

Adapters must preserve every declaration before merging. An independent
inventory supplies expected origins, including inspected empty layers.
This module cannot attest inventory completeness or authorize traffic.
"""

import re
from dataclasses import dataclass, field

from .runtime_manifest import Manifest, ManifestError, check_offline_candidate


@dataclass(frozen=True, slots=True)
class Source:
    """One inspected layer. References name the declaring layer directly."""

    origin: str
    declarations: tuple[bytes, ...] = field(default=(), repr=False)
    references: tuple[str, ...] = ()
    resolved: bool = False


def _label(value: object) -> bool:
    return type(value) is str and re.fullmatch("[a-z][a-z0-9_]{0,62}", value) is not None


def check_sources(
    sources: tuple[Source, ...],
    *,
    expected_origins: tuple[str, ...],
    expected_digest: str,
    effective_binding: tuple[str, str, str, str, str],
) -> Manifest:
    """Check one API target. Binding order is environment, cluster, DB, schema, login."""
    if (type(expected_origins) is not tuple or not expected_origins
            or not all(map(_label, expected_origins))
            or len(set(expected_origins)) != len(expected_origins)):
        raise ManifestError("SOURCE", "INVALID_INVENTORY")
    if type(sources) is not tuple:
        raise ManifestError("SOURCE", "INVALID_SOURCES")
    seen = set()
    declarations = []
    references = []
    for layer in sources:
        if type(layer) is not Source or not _label(layer.origin):
            raise ManifestError("SOURCE", "INVALID_ORIGIN")
        if layer.origin in seen:
            raise ManifestError("SOURCE", "DUPLICATE_ORIGIN")
        seen.add(layer.origin)
        if layer.resolved is not True:
            raise ManifestError("SOURCE", "UNRESOLVED")
        if (type(layer.declarations) is not tuple or type(layer.references) is not tuple
                or not all(map(_label, layer.references))):
            raise ManifestError("SOURCE", "INVALID_LAYER")
        declarations.extend((layer.origin, raw) for raw in layer.declarations)
        references.extend(layer.references)
    if seen != set(expected_origins):
        raise ManifestError("SOURCE", "INVENTORY_MISMATCH")
    if not declarations:
        raise ManifestError("SOURCE", "MISSING_BINDING")
    if len(declarations) != 1:
        raise ManifestError("SOURCE", "MULTIPLE_BINDINGS")
    owner, raw = declarations[0]
    if any(ref != owner for ref in references):
        raise ManifestError("SOURCE", "UNRESOLVED_REFERENCE")
    candidate = check_offline_candidate((raw,), expected_digest=expected_digest)
    target = (candidate.environment, candidate.cluster, candidate.database,
              candidate.schema, candidate.login)
    if (type(effective_binding) is not tuple or not all(map(_label, effective_binding))
            or effective_binding != target):
        raise ManifestError("SOURCE", "EFFECTIVE_MISMATCH")
    return candidate
