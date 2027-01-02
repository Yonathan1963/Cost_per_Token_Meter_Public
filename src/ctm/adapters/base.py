"""Pluggable meter adapters.

An adapter reads one group of devices over one protocol and returns samples:
a cumulative energy counter (preferred) and/or an instantaneous power value per
meter. The collector turns counters into interval energy (meter_reading).

Write your own adapter:

    from ctm.adapters.base import MeterAdapter, Sample, register

    @register
    class MyPduAdapter(MeterAdapter):
        type = "my-pdu"
        description = "Reads my PDU over its JSON API"
        meter_points = ("M2",)

        def read(self, now):
            return [Sample(meter_id=m["meter_id"], ts=now, counter_kwh=..., power_w=...)
                    for m in self.meters]

Packages can also register adapters through the entry point group
``ctm.adapters`` (see docs/en/adapters.md).
"""
from __future__ import annotations

import abc
import datetime as dt
import logging
from dataclasses import dataclass, field
from importlib.metadata import entry_points
from typing import ClassVar

log = logging.getLogger("ctm.adapters")


@dataclass
class Sample:
    meter_id: str
    ts: dt.datetime
    counter_kwh: float | None = None      # cumulative energy counter (kWh, thermal kWh for heat meters)
    power_w: float | None = None          # instantaneous power (W)
    quality: str = "measured"
    labels: dict = field(default_factory=dict)  # e.g. pod/namespace from DCGM, used for gpu_assignment


class AdapterError(Exception):
    pass


class MeterAdapter(abc.ABC):
    type: ClassVar[str] = ""
    description: ClassVar[str] = ""
    meter_points: ClassVar[tuple[str, ...]] = ()
    # documentation of the config keys: {key: "meaning"}
    config_doc: ClassVar[dict[str, str]] = {}

    def __init__(self, adapter_id: str, config: dict, meters: list[dict]):
        self.adapter_id = adapter_id
        self.config = config or {}
        self.meters = meters          # rows of table meter with adapter_id = this adapter

    @abc.abstractmethod
    def read(self, now: dt.datetime) -> list[Sample]:
        """Read all meters of this adapter once."""

    def close(self) -> None:  # noqa: B027 - optional hook
        pass


REGISTRY: dict[str, type[MeterAdapter]] = {}


def register(cls: type[MeterAdapter]) -> type[MeterAdapter]:
    if not cls.type:
        raise ValueError("adapter class needs a type")
    REGISTRY[cls.type] = cls
    return cls


def load_plugins() -> None:
    """Import the built-in adapters and any adapter published under the entry point group 'ctm.adapters'."""
    from . import dcgm, modbus, redfish, simulated, snmp  # noqa: F401
    try:
        for ep in entry_points(group="ctm.adapters"):
            try:
                ep.load()
                log.info("loaded adapter plugin %s", ep.name)
            except Exception:  # pragma: no cover
                log.exception("adapter plugin %s failed to load", ep.name)
    except Exception:  # pragma: no cover
        pass


def create(adapter_type: str, adapter_id: str, config: dict, meters: list[dict]) -> MeterAdapter:
    if adapter_type not in REGISTRY:
        load_plugins()
    if adapter_type not in REGISTRY:
        raise AdapterError(f"unknown adapter type {adapter_type!r}; known: {sorted(REGISTRY)}")
    return REGISTRY[adapter_type](adapter_id, config, meters)
