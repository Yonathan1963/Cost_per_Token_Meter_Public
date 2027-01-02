"""Offline API binding gate. The adapter supplies a complete provenance graph."""

from dataclasses import dataclass
from enum import Enum

from .bootstrap_models import Deployment, Fact, _Record


class Gate(Enum):
    BLOCK = "BLOCK"
    BINDING_CLEAR = "BINDING_CLEAR"


@dataclass(frozen=True, slots=True, kw_only=True, repr=False)
class Sources(_Record):
    resolved: Fact
    direct_absent: Fact
    inherited_absent: Fact
    indirect_absent: Fact
    masked_absent: Fact


def assess_deployment(api: Deployment, sources: Sources) -> Gate:
    """Empty values still count as present. Passing clears only this gate."""
    if (
        type(api) is Deployment
        and type(sources) is Sources
        and all(
            f is Fact.YES
            for f in (
                api.bootstrap_binding_absent,
                sources.resolved,
                sources.direct_absent,
                sources.inherited_absent,
                sources.indirect_absent,
                sources.masked_absent,
            )
        )
    ):
        return Gate.BINDING_CLEAR
    return Gate.BLOCK
