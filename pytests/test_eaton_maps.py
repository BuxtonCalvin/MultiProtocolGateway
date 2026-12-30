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
    assert entries["totalenergy"].register == 66
    assert entries["totalenergy"].data_type.name == "FLOAT32"
    assert entries["demandtotalwatts"].register == 42
    assert entries["ct_primary"].register == 3584
    assert entries["ct_primary"].read_at_startup
    text: str = (PROTOCOLS / "eaton_em20.holding_registry_map.csv").read_text(encoding="utf-8")
    assert "qbs-attribution:eaton_em20" in text
    assert "PARTIAL MAP" in text


def test_pxm2000() -> None:
    entries: dict[str, registry_map_entry] = _entries("eaton_pxm2000", Registry_Type.INPUT)
    assert entries["vendor_name"].register == 1032
    assert entries["vendor_name"].read_at_startup
    assert entries["vab"].register == 4002
    assert entries["forward_real_energy"].register == 7004
    assert entries["forward_real_energy"].unit == "Wh"
    assert entries["frequency"].register == 11000
    text: str = (PROTOCOLS / "eaton_pxm2000.input_registry_map.csv").read_text(encoding="utf-8")
    assert "qbs-attribution" not in text
    assert "PARTIAL MAP" not in text


def test_pxm4000() -> None:
    entries: dict[str, registry_map_entry] = _entries("eaton_pxm4000", Registry_Type.HOLDING)
    assert entries["ia"].register == 4610
    assert entries["product_id"].register == 4606
    assert entries["product_id"].read_at_startup
    assert entries["forward_real_energy"].register == 6306
    assert entries["net_reactive_energy"].register == 6326
    assert entries["net_reactive_energy"].data_type.name == "INT"
    assert entries["demand_watts_forward"].register == 14113
    text: str = (PROTOCOLS / "eaton_pxm4000.holding_registry_map.csv").read_text(encoding="utf-8")
    assert "qbs-attribution" not in text
    assert "PARTIAL MAP" not in text
