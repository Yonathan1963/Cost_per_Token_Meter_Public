"""Unit tests without a database."""
import datetime as dt
import socket
import threading

import pytest

from ctm.adapters import dcgm, modbus, redfish, snmp
from ctm.adapters.base import Sample
from ctm.collector import to_readings
from ctm.engine.parameters import Resolver
from ctm.sim import model, server

UTC = dt.timezone.utc


def test_counter_delta_and_hour_split():
    prev = {"ts": dt.datetime(2026, 12, 1, 9, 59, tzinfo=UTC), "counter_kwh": 100.0, "power_w": 6000}
    s = Sample("m", dt.datetime(2026, 12, 1, 10, 1, tzinfo=UTC), counter_kwh=100.2, power_w=6000)
    rows = to_readings("m", prev, s, 60)
    assert [r[1].minute for r in rows] == [59, 0]          # split at 10:00
    assert sum(r[3] for r in rows) == pytest.approx(0.2)
    assert rows[0][3] == pytest.approx(0.1) and rows[0][6] == "measured"


def test_counter_reset_is_estimated():
    prev = {"ts": dt.datetime(2026, 12, 1, 10, 0, tzinfo=UTC), "counter_kwh": 5000.0, "power_w": 6000}
    s = Sample("m", dt.datetime(2026, 12, 1, 10, 1, tzinfo=UTC), counter_kwh=0.05, power_w=6000)
    (row,) = to_readings("m", prev, s, 60)
    assert row[6] == "estimated" and row[3] == pytest.approx(0.1)


def test_power_only_and_gap_flags():
    prev = {"ts": dt.datetime(2026, 12, 1, 10, 0, tzinfo=UTC), "counter_kwh": None, "power_w": 1000}
    (row,) = to_readings("m", prev, Sample("m", dt.datetime(2026, 12, 1, 10, 30, tzinfo=UTC), power_w=3000), 60)
    assert row[6] == "estimated" and row[3] == pytest.approx(1.0)
    prev = {"ts": dt.datetime(2026, 12, 1, 10, 0, tzinfo=UTC), "counter_kwh": 1.0, "power_w": None}
    (row,) = to_readings("m", prev, Sample("m", dt.datetime(2026, 12, 1, 10, 10, tzinfo=UTC), counter_kwh=2.0), 60)
    assert row[6] == "gap_filled"


def test_simulator_matches_workbook_hourly_energy():
    day = dt.datetime(2026, 12, 3, tzinfo=UTC)
    for h, row in enumerate(model.SAMPLE["rack"]):
        a, b = day + dt.timedelta(hours=h), day + dt.timedelta(hours=h + 1)
        pdu = sum(model.counter_kwh(f"pdu:{f}", b) - model.counter_kwh(f"pdu:{f}", a) for f in "AB")
        assert pdu == pytest.approx(row["rack_kwh"], rel=2e-3)


def test_resolver_scopes_and_versions():
    t = lambda d: dt.datetime(2026, 12, d, tzinfo=UTC)  # noqa: E731
    r = Resolver([{"key": "facility.pue", "scope": "global", "valid_from": t(1), "value": 1.3},
                  {"key": "facility.pue", "scope": "global", "valid_from": t(10), "value": 1.25},
                  {"key": "facility.pue", "scope": "rack:R1", "valid_from": t(5), "value": 1.4}])
    assert r.get("facility.pue", t(2)) == 1.3
    assert r.get("facility.pue", t(11)) == 1.25
    assert r.get("facility.pue", t(6), rack="R1") == 1.4
    assert r.get("facility.pue", t(2), rack="R1") == 1.3
    assert r.get("billing.margin", t(2)) == 0.25          # catalog default


def test_redfish_parsing():
    assert redfish.parse_resource({"EnergykWh": {"Reading": 12.5}, "PowerWatts": {"Reading": 900}}) == (12.5, 900.0)
    assert redfish.parse_resource({"Reading": 3.2, "ReadingUnits": "kW.h"}) == (3.2, None)
    assert redfish.parse_resource({"PowerControl": [{"PowerConsumedWatts": 410}]}) == (None, 410.0)


def test_prometheus_parsing():
    text = '# HELP x\nDCGM_FI_DEV_TOTAL_ENERGY_CONSUMPTION{gpu="0",UUID="GPU-1",pod="p"} 3600000000\n'
    ((name, labels, value),) = dcgm.parse_prometheus(text)
    assert name.endswith("CONSUMPTION") and labels["UUID"] == "GPU-1" and value / 3.6e9 == 1.0


def _free_port(kind=socket.SOCK_STREAM):
    s = socket.socket(socket.AF_INET, kind)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_modbus_against_simulator():
    port = _free_port()
    srv = server.ThreadingTCP(("127.0.0.1", port), server.ModbusHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        a = modbus.ModbusAdapter("mb", {"host": "127.0.0.1", "port": port},
                                 [{"meter_id": "fac", "source_ref": "unit=1,addr=0,type=float64,power_addr=4,power_type=float32"}])
        (s,) = a.read(dt.datetime.now(UTC))
        assert s.counter_kwh > 1000 and s.power_w > 10000
        a.close()
    finally:
        srv.shutdown()


def test_snmp_ber_roundtrip_with_simulator():
    port = _free_port(socket.SOCK_DGRAM)
    threading.Thread(target=server.snmp_loop, args=(port,), daemon=True).start()
    import time
    time.sleep(0.2)
    a = snmp.SnmpAdapter("sn", {"host": "127.0.0.1", "port": port, "energy_scale": 0.001},
                         [{"meter_id": "tor", "source_ref": "1.3.6.1.4.1.99999.1.2.1,1.3.6.1.4.1.99999.1.3.1"}])
    (s,) = a.read(dt.datetime.now(UTC))
    assert s.counter_kwh > 1000 and s.power_w == pytest.approx(450, abs=30)


def test_every_file_names_the_same_version():
    import pathlib
    import re

    from ctm import __version__
    root = pathlib.Path(__file__).resolve().parents[1]
    places = {"pyproject.toml": r'^version = "(.+)"', "Dockerfile": r"^ARG VERSION=(.+)", "CHANGELOG.md": r"^## \[(\d.*?)\]",
              "deploy/helm/cost-per-token-meter/Chart.yaml": r'^(?:version|appVersion): "?([\d.]+)',
              "README.md": r"^Version (\S+) is a", "README.de.md": r"^Version (\S+) ist ein"}
    for file, pattern in places.items():
        found = re.findall(pattern, (root / file).read_text(encoding="utf-8"), re.M)
        assert found and set(found[:1] if file == "CHANGELOG.md" else found) == {__version__}, file
