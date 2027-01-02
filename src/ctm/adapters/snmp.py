"""SNMP v2c adapter for M2 (rack PDUs, branch circuit monitors). Pure Python GET, no extra dependency.

source_ref of a meter: 'energy_oid[,power_oid]', for example
    1.3.6.1.4.1.99999.1.2.1,1.3.6.1.4.1.99999.1.3.1
config: host, port (161), community_env (env var with the community string),
        energy_scale (to kWh, e.g. 0.001 for Wh), power_scale (to W).
Take the OIDs from the MIB of your PDU. SNMPv3 is recommended in production;
for v3 use an SNMP proxy or contribute an adapter based on pysnmp.
"""
from __future__ import annotations

import datetime as dt
import os
import random
import socket

from .base import AdapterError, MeterAdapter, Sample, register

# ---------------------------------------------------------------- minimal BER
INTEGER, OCTET_STRING, NULL, OID, SEQUENCE = 0x02, 0x04, 0x05, 0x06, 0x30
COUNTER32, GAUGE32, TIMETICKS, COUNTER64 = 0x41, 0x42, 0x43, 0x46
GET_REQUEST, GET_RESPONSE = 0xA0, 0xA2


def _len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def tlv(tag: int, value: bytes) -> bytes:
    return bytes([tag]) + _len(len(value)) + value


def enc_int(v: int, tag: int = INTEGER) -> bytes:
    n = max(1, (v.bit_length() + 8) // 8) if tag == INTEGER else max(1, (v.bit_length() + 7) // 8)
    b = v.to_bytes(n, "big", signed=(tag == INTEGER))
    if tag != INTEGER and b[0] & 0x80:
        b = b"\x00" + b
    return tlv(tag, b)


def enc_oid(oid: str) -> bytes:
    parts = [int(x) for x in oid.strip(".").split(".")]
    body = bytes([40 * parts[0] + parts[1]])
    for p in parts[2:]:
        chunk = [p & 0x7F]
        p >>= 7
        while p:
            chunk.insert(0, 0x80 | (p & 0x7F))
            p >>= 7
        body += bytes(chunk)
    return tlv(OID, body)


def dec(buf: bytes, i: int = 0) -> tuple[int, bytes, int]:
    tag = buf[i]
    n = buf[i + 1]
    i += 2
    if n & 0x80:
        k = n & 0x7F
        n = int.from_bytes(buf[i:i + k], "big")
        i += k
    return tag, buf[i:i + n], i + n


def dec_seq(body: bytes) -> list[tuple[int, bytes]]:
    out, i = [], 0
    while i < len(body):
        tag, val, i = dec(body, i)
        out.append((tag, val))
    return out


def dec_oid(b: bytes) -> str:
    parts = [b[0] // 40, b[0] % 40]
    v = 0
    for x in b[1:]:
        v = (v << 7) | (x & 0x7F)
        if not x & 0x80:
            parts.append(v)
            v = 0
    return ".".join(map(str, parts))


def get_request(community: str, request_id: int, oids: list[str]) -> bytes:
    vbs = b"".join(tlv(SEQUENCE, enc_oid(o) + tlv(NULL, b"")) for o in oids)
    pdu = tlv(GET_REQUEST, enc_int(request_id) + enc_int(0) + enc_int(0) + tlv(SEQUENCE, vbs))
    return tlv(SEQUENCE, enc_int(1) + tlv(OCTET_STRING, community.encode()) + pdu)


def parse_message(msg: bytes) -> tuple[str, int, int, int, list[tuple[str, int, bytes]]]:
    """-> (community, pdu_tag, request_id, error_status, [(oid, tag, raw value)])"""
    _, body, _ = dec(msg)
    items = dec_seq(body)
    community = items[1][1].decode(errors="replace")
    pdu_tag, pdu_body = items[2]
    f = dec_seq(pdu_body)
    req_id = int.from_bytes(f[0][1], "big", signed=True)
    err = int.from_bytes(f[1][1], "big", signed=True)
    vbs = []
    for _, vb in dec_seq(f[3][1]):
        (t1, oid_raw), (t2, val) = dec_seq(vb)
        vbs.append((dec_oid(oid_raw), t2, val))
    return community, pdu_tag, req_id, err, vbs


def value_of(tag: int, raw: bytes) -> float | None:
    if tag in (INTEGER,):
        return float(int.from_bytes(raw, "big", signed=True))
    if tag in (COUNTER32, GAUGE32, TIMETICKS, COUNTER64):
        return float(int.from_bytes(raw, "big", signed=False))
    if tag == OCTET_STRING:
        try:
            return float(raw.decode())
        except ValueError:
            return None
    return None  # noSuchObject, noSuchInstance, NULL


def snmp_get(host: str, port: int, community: str, oids: list[str], timeout: float = 2.0) -> dict[str, float | None]:
    rid = random.randint(1, 2**31 - 1)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        s.sendto(get_request(community, rid, oids), (host, port))
        data, _ = s.recvfrom(65535)
    _, tag, req_id, err, vbs = parse_message(data)
    if tag != GET_RESPONSE or req_id != rid:
        raise AdapterError("unexpected SNMP response")
    if err:
        raise AdapterError(f"SNMP error-status {err}")
    return {oid: value_of(t, v) for oid, t, v in vbs}


@register
class SnmpAdapter(MeterAdapter):
    type = "snmp"
    description = "SNMP v2c GET (rack PDUs, branch circuit monitoring)"
    meter_points = ("M2", "M2a")
    config_doc = {"host": "PDU address (required)", "port": "default 161",
                  "community_env": "env var with the community string (default CTM_SNMP_COMMUNITY, fallback 'public')",
                  "energy_scale": "factor to kWh (default 1)", "power_scale": "factor to W (default 1)"}

    def read(self, now: dt.datetime) -> list[Sample]:
        host = self.config.get("host")
        if not host:
            raise AdapterError("snmp adapter needs host")
        community = os.getenv(self.config.get("community_env", "CTM_SNMP_COMMUNITY"), "public")
        refs = {m["meter_id"]: [o.strip() for o in m["source_ref"].split(",")] for m in self.meters}
        oids = [o for v in refs.values() for o in v]
        vals = snmp_get(host, int(self.config.get("port", 161)), community, oids, float(self.config.get("timeout_s", 2)))
        es, ps = float(self.config.get("energy_scale", 1)), float(self.config.get("power_scale", 1))
        out = []
        for meter_id, o in refs.items():
            e = vals.get(o[0])
            p = vals.get(o[1]) if len(o) > 1 else None
            out.append(Sample(meter_id=meter_id, ts=now, counter_kwh=None if e is None else e * es,
                              power_w=None if p is None else p * ps))
        return out
