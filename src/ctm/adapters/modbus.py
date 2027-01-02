"""Modbus TCP adapter for M1 (switchboard power analyzers), M2a (busway tap-off meters)
and M6 (heat meters / CDUs). Pure Python, no extra dependency.

source_ref of a meter, comma-separated key=value pairs, for example
    unit=1,addr=0,type=float64,scale=1,power_addr=4,power_type=float32
  unit         Modbus unit id (slave id)
  fc           3 = holding registers (default), 4 = input registers
  addr         first register of the energy counter (0-based protocol address)
  type         float32 | float64 | uint32 | uint64 | int32 (big-endian words, default float32)
  scale        multiply to get kWh (e.g. 0.001 for a counter in Wh)
  power_addr, power_type, power_scale   optional power register (scale to W)
Take the register map from the device manual. The addresses differ between
manufacturers and firmware versions.
"""
from __future__ import annotations

import datetime as dt
import socket
import struct

from .base import AdapterError, MeterAdapter, Sample, register

_TYPES = {"float32": (2, ">f"), "float64": (4, ">d"), "uint32": (2, ">I"), "uint64": (4, ">Q"), "int32": (2, ">i")}


def parse_ref(ref: str) -> dict:
    out = {}
    for part in (ref or "").split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    if "addr" not in out:
        raise AdapterError(f"modbus source_ref needs addr=..., got {ref!r}")
    return out


class ModbusTcpClient:
    def __init__(self, host: str, port: int = 502, timeout: float = 3.0):
        self.host, self.port, self.timeout = host, port, timeout
        self.sock: socket.socket | None = None
        self.tid = 0

    def _connect(self):
        if self.sock is None:
            self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)

    def _recv(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise AdapterError("modbus connection closed")
            buf += chunk
        return buf

    def read_registers(self, unit: int, fc: int, addr: int, count: int) -> list[int]:
        self._connect()
        self.tid = (self.tid + 1) & 0xFFFF
        pdu = struct.pack(">BHH", fc, addr, count)
        self.sock.sendall(struct.pack(">HHHB", self.tid, 0, len(pdu) + 1, unit) + pdu)
        try:
            tid, _, length, _unit = struct.unpack(">HHHB", self._recv(7))
            body = self._recv(length - 1)
        except Exception:
            self.close()
            raise
        if body[0] & 0x80:
            raise AdapterError(f"modbus exception code {body[1]} (unit {unit}, addr {addr})")
        n = body[1]
        return list(struct.unpack(">" + "H" * (n // 2), body[2:2 + n]))

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            finally:
                self.sock = None


def decode(regs: list[int], typ: str) -> float:
    words, fmt = _TYPES[typ]
    raw = b"".join(struct.pack(">H", r) for r in regs[:words])
    return float(struct.unpack(fmt, raw)[0])


@register
class ModbusAdapter(MeterAdapter):
    type = "modbus"
    description = "Modbus TCP (power analyzers, tap-off meters, heat meters)"
    meter_points = ("M1", "M2a", "M6")
    config_doc = {"host": "IP or name of the meter or gateway (required)", "port": "default 502",
                  "timeout_s": "default 3"}

    def __init__(self, adapter_id, config, meters):
        super().__init__(adapter_id, config, meters)
        if not self.config.get("host"):
            raise AdapterError("modbus adapter needs host")
        self.client = ModbusTcpClient(self.config["host"], int(self.config.get("port", 502)),
                                      float(self.config.get("timeout_s", 3)))

    def read(self, now: dt.datetime) -> list[Sample]:
        out = []
        for m in self.meters:
            ref = parse_ref(m["source_ref"])
            unit, fc = int(ref.get("unit", 1)), int(ref.get("fc", 3))
            typ = ref.get("type", "float32")
            regs = self.client.read_registers(unit, fc, int(ref["addr"]), _TYPES[typ][0])
            energy = decode(regs, typ) * float(ref.get("scale", 1))
            power = None
            if "power_addr" in ref:
                ptyp = ref.get("power_type", "float32")
                pregs = self.client.read_registers(unit, fc, int(ref["power_addr"]), _TYPES[ptyp][0])
                power = decode(pregs, ptyp) * float(ref.get("power_scale", 1))
            out.append(Sample(meter_id=m["meter_id"], ts=now, counter_kwh=energy, power_w=power))
        return out

    def close(self):
        self.client.close()
