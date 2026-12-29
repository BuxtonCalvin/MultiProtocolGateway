# Description: Tests for the Trinity meter maps.
# File: test_trinity_maps.py

"""
Tests for the Trinity meter maps.
"""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from classes.protocol_settings import (
    Registry_Type,
    WriteMode,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "trinity"
HOLDING: Registry_Type = Registry_Type.HOLDING
ROWS: dict[str, int] = {
    "trinity_em9400": 50,
    "trinity_goblin": 50,
    "trinity_infinity": 12,
    "trinity_nf29": 32,
    "trinity_powerpro": 31,
    "trinity_xpert": 88,
}


def _entries(name: str) -> dict[str, registry_map_entry]:
    protocol: protocol_settings = protocol_settings(name)
    return {entry.variable_name: entry for entry in protocol.get_registry_map(HOLDING)}


def _decode(name: str, variable: str, raw: int) -> float | int | str:
    protocol: protocol_settings = protocol_settings(name)
    entry: registry_map_entry = _entries(name)[variable]
    packed: bytes = struct.pack(">I", raw & 0xFFFFFFFF)
    return protocol.process_registery({entry.register: packed}, [entry])[variable]


@pytest.mark.parametrize(("name", "rows"), list(ROWS.items()))
def test_rows_read_only_and_no_attribution(name: str, rows: int) -> None:
    entries: dict[str, registry_map_entry] = _entries(name)
    assert len(entries) == rows
    assert all(entry.write_mode == WriteMode.READ for entry in entries.values())
    assert not any(entry.read_at_startup for entry in entries.values())
    for suffix in ("holding_registry_map.csv", "json"):
        text: str = (PROTOCOLS / f"{name}.{suffix}").read_text(encoding="utf-8").lower()
        assert "qbs" not in text
        assert "creativecommons" not in text
        assert "partial map" not in text


@pytest.mark.parametrize(
    ("name", "variable", "address"),
    [
        ("trinity_em9400", "voltage_r_n", 199),
        ("trinity_em9400", "voltage_thd_r", 297),
        ("trinity_goblin", "frequency", 229),
        ("trinity_goblin", "current_h7_r", 305),
        ("trinity_infinity", "eb_kwh", 3029),
        ("trinity_infinity", "dg_kvah_time_minutes", 3069),
        ("trinity_nf29", "kva_total", 2999),
        ("trinity_nf29", "kvar_y", 3133),
        ("trinity_powerpro", "current_thd_b", 259),
        ("trinity_xpert", "frequency", 229),
        ("trinity_xpert", "dg_status", 381),
    ],
)
def test_anchor_addresses(name: str, variable: str, address: int) -> None:
    assert _entries(name)[variable].register == address


@pytest.mark.parametrize(
    ("name", "variable", "raw", "expected"),
    [
        ("trinity_nf29", "kva_total", 27899, 278.99),
        ("trinity_nf29", "frequency", 4833, 48.33),
        ("trinity_nf29", "power_factor_total", 987, 0.987),
        ("trinity_nf29", "power_factor_total", 1987, -0.987),
        ("trinity_xpert", "power_factor_r", 1987, -0.987),
        ("trinity_xpert", "voltage_h3_r", 250, 2.5),
        ("trinity_goblin", "power_factor_system", -950, -0.95),
        ("trinity_goblin", "voltage_thd_r", 25, 2.5),
        ("trinity_infinity", "eb_kwh", 27899, 278.99),
        ("trinity_powerpro", "power_factor", 987, 0.987),
        ("trinity_em9400", "voltage_r_n", 23000, 230),
        ("trinity_em9400", "voltage_y_n", 23000, 23000),
    ],
)
def test_scaling(name: str, variable: str, raw: int, expected: float) -> None:
    assert _decode(name, variable, raw) == pytest.approx(expected)


@pytest.mark.parametrize(("name", "limit"), [("trinity_nf29", 16), ("trinity_infinity", 16), ("trinity_goblin", 16), ("trinity_xpert", 40)])
def test_request_size(name: str, limit: int) -> None:
    protocol: protocol_settings = protocol_settings(name)
    assert all(count <= limit for _, count in protocol.registry_map_ranges[HOLDING])
