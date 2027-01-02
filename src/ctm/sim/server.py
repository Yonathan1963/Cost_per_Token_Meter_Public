"""Device simulator: the sample rack of the article behind real protocols.

  HTTP  :8081  Redfish  /redfish/v1/Chassis/{node}/EnvironmentMetrics           (M3)
                        /redfish/v1/PowerEquipment/RackPDUs/{A|B}/Mains/AC1      (M2)
  HTTP  :9400  DCGM exporter /metrics, with UUID, pod and namespace labels       (M4)
  TCP   :5020  Modbus TCP: unit 1 facility (M1), 2/3 busway feeds A/B (M2a), 4 heat meter (M6)
               holding registers 0-3 energy kWh float64, 4-5 power W float32
  UDP   :1161  SNMP v2c: 1.3.6.1.4.1.99999.1.2.{1,2} outlet energy Wh (Counter64),
                         1.3.6.1.4.1.99999.1.3.{1,2} outlet power W (Gauge32)   (M2 outlets)
  push         every minute aggregated gateway records to the API (M5), if CTM_SIM_API_URL is set

Use it to try the adapters without hardware, and as a reference for what the
adapters expect from real devices.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import socket
import socketserver
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

from ..adapters import snmp as ber
from . import model

log = logging.getLogger("ctm.sim")


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


# ------------------------------------------------------------------ Redfish
class RedfishHandler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # quiet
        pass

    def _json(self, code: int, doc: dict):
        body = json.dumps(doc).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("OData-Version", "4.0")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        t = now()
        parts = [p for p in self.path.split("?")[0].split("/") if p]
        if parts == ["redfish", "v1"]:
            return self._json(200, {"@odata.id": "/redfish/v1", "Name": "CTM simulator", "RedfishVersion": "1.17.0",
                                    "Chassis": {"@odata.id": "/redfish/v1/Chassis"},
                                    "PowerEquipment": {"@odata.id": "/redfish/v1/PowerEquipment"}})
        if len(parts) == 5 and parts[2] == "Chassis" and parts[4] == "EnvironmentMetrics":
            key = f"node:{parts[3]}"
            if key in model.PROFILES:
                return self._json(200, {
                    "@odata.id": self.path, "@odata.type": "#EnvironmentMetrics.v1_3_0.EnvironmentMetrics",
                    "Id": "EnvironmentMetrics", "Name": f"Environment metrics of {parts[3]}",
                    "PowerWatts": {"DataSourceUri": f"/redfish/v1/Chassis/{parts[3]}/Sensors/TotalPower",
                                   "Reading": round(model.power_kw(key, t) * 1000, 1)},
                    "EnergykWh": {"DataSourceUri": f"/redfish/v1/Chassis/{parts[3]}/Sensors/TotalEnergy",
                                  "Reading": round(model.counter_kwh(key, t), 4)}})
        if len(parts) == 7 and parts[2] == "PowerEquipment" and parts[3] == "RackPDUs" and parts[5] == "Mains":
            key = f"pdu:{parts[4]}"
            if key in model.PROFILES:
                return self._json(200, {
                    "@odata.id": self.path, "@odata.type": "#Circuit.v1_7_0.Circuit", "Id": parts[6],
                    "Name": f"Mains {parts[6]} of PDU {parts[4]}",
                    "PowerWatts": {"Reading": round(model.power_kw(key, t) * 1000, 1)},
                    "EnergykWh": {"Reading": round(model.counter_kwh(key, t), 4)}})
        return self._json(404, {"error": {"code": "Base.1.0.ResourceMissingAtURI", "message": self.path}})


# ------------------------------------------------------------------ DCGM exporter
class DcgmHandler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):  # noqa: N802
        if not self.path.startswith("/metrics"):
            self.send_response(404)
            self.end_headers()
            return
        t = now()
        lines = ["# HELP DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION Total energy consumption since boot (in mJ).",
                 "# TYPE DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION counter",
                 "# HELP DCGM_FI_DEV_POWER_USAGE Power draw (in W).", "# TYPE DCGM_FI_DEV_POWER_USAGE gauge"]
        for i, n in enumerate(model.NODES, start=1):
            dep = model.DEPLOYMENTS[n["deployment"]]["deployment_id"]
            for s in range(8):
                u = model.gpu_uuid(i, s)
                pod = f"{dep}-{i - 1 if i <= 3 else s}"
                lab = (f'gpu="{s}",UUID="{u}",device="nvidia{s}",modelName="NVIDIA H100 80GB HBM3",'
                       f'Hostname="{n["node_id"]}",pod="{pod}",namespace="inference",container="engine"')
                key = f"gpu:{u}"
                lines.append(f"DCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION{{{lab}}} {model.counter_kwh(key, t) * 3.6e9:.0f}")
                lines.append(f"DCGM_FI_DEV_POWER_USAGE{{{lab}}} {model.power_kw(key, t) * 1000:.3f}")
        body = ("\n".join(lines) + "\n").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


# ------------------------------------------------------------------ Modbus TCP
MODBUS_UNITS = {1: "facility", 2: "feed:A", 3: "feed:B", 4: "heat:rdhx"}


def modbus_registers(unit: int, t: dt.datetime) -> list[int]:
    key = MODBUS_UNITS[unit]
    raw = struct.pack(">d", model.counter_kwh(key, t)) + struct.pack(">f", model.power_kw(key, t) * 1000)
    return list(struct.unpack(">6H", raw))


class ModbusHandler(socketserver.BaseRequestHandler):
    def handle(self):
        sock = self.request
        sock.settimeout(30)
        while True:
            try:
                hdr = sock.recv(7)
                if len(hdr) < 7:
                    return
                tid, proto, length, unit = struct.unpack(">HHHB", hdr)
                pdu = sock.recv(length - 1)
            except OSError:
                return
            fc = pdu[0]
            if fc not in (3, 4) or unit not in MODBUS_UNITS:
                resp = struct.pack(">BB", fc | 0x80, 1 if fc not in (3, 4) else 0x0B)
            else:
                addr, count = struct.unpack(">HH", pdu[1:5])
                regs = modbus_registers(unit, now())
                if addr + count > len(regs):
                    resp = struct.pack(">BB", fc | 0x80, 2)
                else:
                    data = struct.pack(">" + "H" * count, *regs[addr:addr + count])
                    resp = struct.pack(">BB", fc, len(data)) + data
            sock.sendall(struct.pack(">HHHB", tid, proto, len(resp) + 1, unit) + resp)


class ThreadingTCP(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


# ------------------------------------------------------------------ SNMP v2c
SNMP_OIDS = {"1.3.6.1.4.1.99999.1.2.1": ("outlet:tor", "e"), "1.3.6.1.4.1.99999.1.2.2": ("outlet:mgmt", "e"),
             "1.3.6.1.4.1.99999.1.3.1": ("outlet:tor", "p"), "1.3.6.1.4.1.99999.1.3.2": ("outlet:mgmt", "p")}


def snmp_response(msg: bytes) -> bytes | None:
    try:
        community, tag, rid, _, vbs = ber.parse_message(msg)
    except Exception:
        return None
    if tag != ber.GET_REQUEST:
        return None
    t = now()
    out = b""
    for oid, _, _ in vbs:
        if oid in SNMP_OIDS:
            key, kind = SNMP_OIDS[oid]
            val = (ber.enc_int(int(model.counter_kwh(key, t) * 1000), ber.COUNTER64) if kind == "e"
                   else ber.enc_int(int(model.power_kw(key, t) * 1000), ber.GAUGE32))
        else:
            val = ber.tlv(0x80, b"")  # noSuchObject
        out += ber.tlv(ber.SEQUENCE, ber.enc_oid(oid) + val)
    pdu = ber.tlv(ber.GET_RESPONSE, ber.enc_int(rid) + ber.enc_int(0) + ber.enc_int(0) + ber.tlv(ber.SEQUENCE, out))
    return ber.tlv(ber.SEQUENCE, ber.enc_int(1) + ber.tlv(ber.OCTET_STRING, community.encode()) + pdu)


def snmp_loop(port: int):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("0.0.0.0", port))
    while True:
        data, addr = s.recvfrom(65535)
        r = snmp_response(data)
        if r:
            s.sendto(r, addr)


# ------------------------------------------------------------------ usage pusher (M5)
def push_loop(api_url: str, token: str):
    client = httpx.Client(timeout=10, headers={"Authorization": f"Bearer {token}"})
    # the demo history ends before the simulator starts: never send a minute that it may already contain
    last = now().replace(second=0, microsecond=0)
    while True:
        t = now().replace(second=0, microsecond=0) - dt.timedelta(minutes=1)
        if t > last:
            recs = [{**{k: v for k, v in u.items() if k not in ("ts_start", "ts_end")},
                     "ts_start": u["ts_start"].isoformat(), "ts_end": u["ts_end"].isoformat(), "source": "simulator"}
                    for u in model.usage_minute(t)]
            try:
                r = client.post(f"{api_url.rstrip('/')}/api/v1/ingest/usage", json={"records": recs})
                r.raise_for_status()
                last = t
            except Exception as e:
                log.warning("usage push failed: %s", e)
        time.sleep(5)


def serve():
    http_port = int(os.getenv("CTM_SIM_REDFISH_PORT", "8081"))
    dcgm_port = int(os.getenv("CTM_SIM_DCGM_PORT", "9400"))
    modbus_port = int(os.getenv("CTM_SIM_MODBUS_PORT", "5020"))
    snmp_port = int(os.getenv("CTM_SIM_SNMP_PORT", "1161"))
    threads = [
        threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", http_port), RedfishHandler).serve_forever, daemon=True),
        threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", dcgm_port), DcgmHandler).serve_forever, daemon=True),
        threading.Thread(target=ThreadingTCP(("0.0.0.0", modbus_port), ModbusHandler).serve_forever, daemon=True),
        threading.Thread(target=snmp_loop, args=(snmp_port,), daemon=True),
    ]
    api, token = os.getenv("CTM_SIM_API_URL"), os.getenv("CTM_SIM_INGEST_TOKEN")
    if api and token:
        threads.append(threading.Thread(target=push_loop, args=(api, token), daemon=True))
    for th in threads:
        th.start()
    log.info("simulator: redfish :%s, dcgm :%s, modbus :%s, snmp udp :%s, usage push %s",
             http_port, dcgm_port, modbus_port, snmp_port, "on" if api and token else "off")
    while True:
        time.sleep(3600)
