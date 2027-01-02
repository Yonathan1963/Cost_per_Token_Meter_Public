"""Pure offline decisions for typed snapshots. No HTTP or database adapter.

An adapter must reject duplicate or extra fields and map failed queries and
construction errors to Gap.MISSING. Never infer NoMarker.ABSENT from errors.
The independent profile and reconciled facts require trusted upstream sources.
"""

from dataclasses import dataclass, fields

from .bootstrap_models import (
    Fact,
    Gap,
    ModelError,
    NoMarker,
    Present,
    Probe,
    Projection,
    Serving,
    State,
    _Record,
)


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Profile(_Record):
    """Explicit supported versions. No production defaults or implicit ranges."""

    projections: frozenset
    schemas: frozenset
    lifecycles: frozenset
    generation: int
    reconciled: Fact
    initialized_verified: Fact

    def __post_init__(self):
        _Record.__post_init__(self)
        for group in (self.projections, self.schemas, self.lifecycles):
            if not group or any(type(v) is not int for v in group):
                raise ModelError("VERSION_SET")


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class Result(_Record):
    lifecycle: Serving
    live: bool
    ready: bool
    can_reply: bool
    reason: str


def _missing(record: _Record) -> bool:
    return any(getattr(record, f.name) is Fact.MISSING for f in fields(record))


def lifecycle(
    snapshot: Projection | Gap, dependencies: Fact, profile: Profile
) -> Serving:
    """Apply S1 through S6 without consulting process health."""
    if type(snapshot) is not Projection or _missing(snapshot):
        return Serving.S1
    marker = snapshot.marker
    if type(marker) not in (Present, NoMarker):
        return Serving.S1
    if type(profile) is not Profile:
        return Serving.S1
    if (
        snapshot.projection_version not in profile.projections
        or snapshot.schema_version not in profile.schemas
        or (
            type(marker) is Present
            and marker.lifecycle_version not in profile.lifecycles
        )
    ):
        return Serving.S2
    if snapshot.generation != profile.generation or any(
        f is not Fact.YES
        for f in (
            snapshot.history_coherent,
            snapshot.writer_current,
            snapshot.status_current,
            snapshot.revision_consistent,
            profile.reconciled,
        )
    ):
        return Serving.S3
    if type(marker) is NoMarker or marker.state is State.PENDING:
        return Serving.S4
    if (
        marker.state is State.INITIALIZED
        and profile.initialized_verified is Fact.YES
        and dependencies is Fact.YES
    ):
        return Serving.S5
    return Serving.S6


def is_live(process: Fact) -> bool:
    return process is Fact.YES


def assess_readiness(probe: Probe, profile: Profile) -> Result:
    """Keep process health, response availability and eligibility separate."""
    if type(probe) is not Probe:
        return Result(
            lifecycle=Serving.S1,
            live=False,
            ready=False,
            can_reply=False,
            reason=Serving.S1.value,
        )
    status = lifecycle(probe.projection, probe.dependencies_healthy, profile)
    live = is_live(probe.process_healthy)
    reply = probe.responsive is Fact.YES
    reason = status.value
    if status is Serving.S5:
        if not live:
            reason = "PROCESS_UNHEALTHY"
        elif not reply:
            reason = "UNREACHABLE"
    return Result(
        lifecycle=status,
        live=live,
        ready=status is Serving.S5 and live and reply,
        can_reply=reply,
        reason=reason,
    )
