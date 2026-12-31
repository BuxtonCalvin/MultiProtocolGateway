# Description: Tests for the Electrex maps.
# File: test_electrex_maps.py

"""
Tests for the Electrex maps.
"""

from __future__ import annotations

from pathlib import Path

from classes.protocol_settings import (
    WORD_ORDER_DCBA,
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "electrex"


def _entries(name: str, registry_type: Registry_Type) -> dict[int, registry_map_entry]:
    protocol: protocol_settings = protocol_settings(name)
    return {entry.register: entry for entry in protocol.get_registry_map(registry_type)}


def test_exa_anchors() -> None:
    rows: dict[int, registry_map_entry] = _entries("electrex_exa", Registry_Type.INPUT)
    assert rows[220].variable_name == "voltage_l1_n"
    assert rows[240].unit == "W"
    assert rows[276].variable_name == "active_power"
    assert rows[376].variable_name == "pulse_counter_total"
    assert len(rows) == 55
    text: str = (PROTOCOLS / "electrex_exa.input_registry_map.csv").read_text(encoding="utf-8")
    assert "qbs-attribution" not in text
    assert "PARTIAL MAP" not in text


def test_flash_96_anchors_scaling_and_startup() -> None:
    inputs: dict[int, registry_map_entry] = _entries("electrex_flash_96", Registry_Type.INPUT)
    setup: dict[int, registry_map_entry] = _entries("electrex_flash_96", Registry_Type.HOLDING)
    assert inputs[214].variable_name == "voltage_l1_n"
    assert inputs[327].unit_mod == 0.1
    assert inputs[327].unit == "kWh"
    assert inputs[345].data_type.name == "UINT64"
    assert inputs[373].variable_name == "apparent_energy_export_high_resolution"
    assert setup[73].read_at_startup
    assert setup[75].data_type.name == "UINT"


def test_est_anchors_and_byte_order() -> None:
    protocol: protocol_settings = protocol_settings("electrex_est")
    rows: dict[int, registry_map_entry] = _entries("electrex_est", Registry_Type.INPUT)
    assert len(rows) == 22
    assert rows[24].unit == "kvarh"
    assert rows[28].variable_name == "voltage_l1_n"
    assert protocol.word_order == WORD_ORDER_DCBA
    text: str = (PROTOCOLS / "electrex_est.input_registry_map.csv").read_text(encoding="utf-8")
    assert "qbs-attribution" not in text
    assert "PARTIAL MAP" not in text


def test_plus_has_no_second_protocol() -> None:
    assert not list(PROTOCOLS.glob("electrex_plus*"))
