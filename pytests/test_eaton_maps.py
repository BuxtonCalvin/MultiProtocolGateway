# Description: Tests for the sourced Eaton maps.
# File: test_eaton_maps.py

"""
Tests for the sourced Eaton maps.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "eaton"


def _entries(name: str, registry_type: Registry_Type) -> dict[str, registry_map_entry]:
    protocol: protocol_settings = protocol_settings(name)
    return {entry.variable_name: entry for entry in protocol.get_registry_map(registry_type)}


@pytest.mark.parametrize("name", ["eaton_93pm", "eaton_bladeups"])
def test_ups_card_maps(name: str) -> None:
    inputs: dict[str, registry_map_entry] = _entries(name, Registry_Type.INPUT)
    alarms: dict[str, registry_map_entry] = _entries(name, Registry_Type.DISCRETE)
    assert inputs["vendorname"].register == 1032
    assert inputs["vendorname"].read_at_startup
    assert inputs["macvoutc"].register == 4050
    assert alarms["autilityoutoflimits"].register == 1057
    assert len(alarms) == 9
    text: str = (PROTOCOLS / f"{name}.input_registry_map.csv").read_text(encoding="utf-8")
    assert f"qbs-attribution:{name}" in text
    assert "PARTIAL MAP" in text


def test_em20() -> None:
    entries: dict[str, registry_map_entry] = _entries("eaton_em20", Registry_Type.HOLDING)
    assert entries["active_energy_count"].register == 514
    assert entries["ct_primary"].register == 3584
    assert entries["ct_primary"].read_at_startup
    assert entries["demand_kw_raw"].register == 4608
    text: str = (PROTOCOLS / "eaton_em20.holding_registry_map.csv").read_text(encoding="utf-8").lower()
    assert "qbs" not in text


@pytest.mark.parametrize(
    ("name", "anchors"),
    [
        ("eaton_iq100", {"meter_serial_number": 8, "volts_a_n": 999, "amps_a": 1011, "w_hours_received": 1099, "power_and_energy_format": 30005}),
        ("eaton_iq250_iq260", {"meter_name": 0, "volts_a_n": 999, "w_hours_received": 1499, "meter_status": 4500, "volts_a_n_maximum": 8999}),
        ("eaton_power_xpert_meter_pxm_1000", {"basic_parameter_mode": 4125, "frequency": 16384, "current_i1": 16402, "energy_imp": 16456}),
    ],
)
def test_sourced_meter_anchors(name: str, anchors: dict[str, int]) -> None:
    entries: dict[str, registry_map_entry] = _entries(name, Registry_Type.HOLDING)
    for variable, register in anchors.items():
        assert entries[variable].register == register
    text: str = (PROTOCOLS / f"{name}.holding_registry_map.csv").read_text(encoding="utf-8")
    assert "qbs" not in text.lower() and "PARTIAL MAP" not in text


@pytest.mark.parametrize(
    ("name", "static_name", "raw_format", "energy_name", "expected"),
    [
        ("eaton_iq100", "power_and_energy_format", 0x8331, "w_hours_received", 0.1),
        ("eaton_iq250_iq260", "power_and_energy_format", 0x8662, "w_hours_received", 10.0),
        ("eaton_power_xpert_meter_pxm_1000", "energy_display_mode", 0, "energy_imp", 0.1),
        ("eaton_power_xpert_meter_pxm_1000", "energy_display_mode", 1, "energy_imp", 0.001),
    ],
)
def test_energy_scaling(name: str, static_name: str, raw_format: int, energy_name: str, expected: float) -> None:
    protocol: protocol_settings = protocol_settings(name)
    entries: dict[str, registry_map_entry] = {e.variable_name: e for e in protocol.get_registry_map(Registry_Type.HOLDING)}
    static: registry_map_entry = entries[static_name]
    energy: registry_map_entry = entries[energy_name]
    assert static.read_at_startup
    registers: dict[int, int] = {energy.register: 0, energy.register + 1: 10000, static.register: raw_format}
    decoded = protocol.process_registery(registers, [static, energy])
    assert decoded[energy_name] == pytest.approx(10000 * expected)
