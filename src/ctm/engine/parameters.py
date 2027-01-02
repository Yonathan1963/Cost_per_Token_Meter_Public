"""Versioned parameters with scopes (global, site:<id>, rack:<id>).

The catalog below mirrors the sheet "Parameters" of the companion workbook
(cell references in `cell`). Values are sample values, not quotes.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class ParamDef:
    key: str
    default: float
    unit: str
    label_en: str
    label_de: str
    cell: str | None = None


CATALOG: list[ParamDef] = [
    ParamDef("price.energy_per_kwh", 0.075, "$/kWh", "Energy (commodity)", "Energie (Commodity)", "B6"),
    ParamDef("price.grid_per_kwh", 0.03, "$/kWh", "Grid fees", "Netzentgelte", "B7"),
    ParamDef("price.tax_per_kwh", 0.01, "$/kWh", "Taxes and levies", "Steuern und Umlagen", "B8"),
    ParamDef("price.demand_per_kw_month", 12, "$/kW-month", "Demand (capacity) charge", "Leistungspreis", "B10"),
    ParamDef("facility.pue", 1.3, "ratio", "PUE (if not measured by M1)", "PUE (falls nicht über M1 gemessen)", "B12"),
    ParamDef("emission.kg_co2_per_kwh", 0.35, "kg CO2e/kWh", "Grid emission factor", "Emissionsfaktor Netz", "B13"),
    ParamDef("weight.output", 1.0, "EOT/token", "Default weight output token", "Standardgewicht Output-Token", "B15"),
    ParamDef("weight.reasoning", 1.0, "EOT/token", "Default weight reasoning token", "Standardgewicht Reasoning-Token", "B16"),
    ParamDef("weight.input", 0.20, "EOT/token", "Default weight input token", "Standardgewicht Input-Token", "B17"),
    ParamDef("weight.cache_write", 0.25, "EOT/token", "Default weight cache write", "Standardgewicht Cache-Write", "B18"),
    ParamDef("weight.cache_read", 0.02, "EOT/token", "Default weight cache read", "Standardgewicht Cache-Read", "B19"),
    ParamDef("rack.gpu_servers", 4, "servers", "GPU servers in the rack", "GPU-Server im Rack", "B26"),
    ParamDef("rack.price_per_server", 280000, "$", "Price per GPU server", "Preis pro GPU-Server", "B27"),
    ParamDef("rack.network_share", 80000, "$", "Network share per rack", "Netzwerkanteil pro Rack", "B28"),
    ParamDef("rack.storage_share", 40000, "$", "Storage share per rack", "Storage-Anteil pro Rack", "B29"),
    ParamDef("rack.depreciation_months", 48, "months", "Depreciation period", "Abschreibungsdauer", "B30"),
    ParamDef("facility.capacity_per_kw_month", 170, "$/kW-month", "Facility capacity", "Facility-Kapazität", "B31"),
    ParamDef("rack.contracted_kw", 50, "kW", "Contracted IT capacity of the rack", "Vertraglich vereinbarte IT-Leistung", "B32"),
    ParamDef("cost.software_month", 2500, "$/month", "Software and licenses", "Software und Lizenzen", "B33"),
    ParamDef("cost.staff_month", 6000, "$/month", "Operations staff (share)", "Betriebspersonal (Anteil)", "B34"),
    ParamDef("cost.security_month", 1500, "$/month", "Security and compliance (share)", "Security und Compliance (Anteil)", "B35"),
    ParamDef("cost.wan_month", 800, "$/month", "Internet transit and WAN (share)", "Internet-Transit und WAN (Anteil)", "B36"),
    ParamDef("billing.days_per_month", 30, "days", "Days per month (0 = calendar days)", "Tage pro Monat (0 = Kalendertage)", "B38"),
    ParamDef("billing.margin", 0.25, "fraction", "Margin on full cost", "Marge auf Vollkosten", "B39"),
    ParamDef("quality.meter_gap_max", 0.10, "fraction", "Alert above this meter gap", "Alarm ab dieser Messlücke", None),
    ParamDef("quality.coverage_min", 0.995, "fraction", "Minimum share of measured intervals", "Mindestanteil gemessener Intervalle", None),
]
BY_KEY = {p.key: p for p in CATALOG}


class Resolver:
    """Resolves the value valid at a point in time for the most specific scope."""

    def __init__(self, rows: list[dict]):
        self._rows: dict[tuple[str, str], list[tuple[dt.datetime, float | None, str | None]]] = {}
        for r in rows:
            self._rows.setdefault((r["key"], r["scope"]), []).append(
                (r["valid_from"], None if r["value"] is None else float(r["value"]), r.get("text_value")))
        for v in self._rows.values():
            v.sort(key=lambda t: t[0])

    @classmethod
    def load(cls, cur) -> "Resolver":
        cur.execute("SELECT key, scope, valid_from, value, text_value FROM parameter")
        return cls(cur.fetchall())

    def get(self, key: str, at: dt.datetime, *, rack: str | None = None, site: str | None = None,
            default: float | None = None) -> float:
        scopes = ([f"rack:{rack}"] if rack else []) + ([f"site:{site}"] if site else []) + ["global"]
        for s in scopes:
            hist = self._rows.get((key, s))
            if not hist:
                continue
            val = None
            for vf, v, _ in hist:
                if vf <= at:
                    val = v
                else:
                    break
            if val is not None:
                return val
        if default is not None:
            return default
        if key in BY_KEY:
            return BY_KEY[key].default
        raise KeyError(key)
