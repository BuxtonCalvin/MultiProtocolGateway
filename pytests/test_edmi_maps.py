# Description: Tests for the EDMI and EDME register maps.
# File: test_edmi_maps.py

"""
Tests for the EDMI and EDME register maps.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols"


def _entries(name: str) -> dict[str, registry_map_entry]:
    protocol: protocol_settings = protocol_settings(name)
    return {entry.variable_name: entry for entry in protocol.get_registry_map(Registry_Type.HOLDING)}


@pytest.mark.parametrize(("name", "count"), [("edmi_atlas_mk10", 31), ("edmi_atlas_mk7", 15)])
def test_atlas_maps(name: str, count: int) -> None:
    entries: dict[str, registry_map_entry] = _entries(name)
    assert len(entries) == count
    assert entries["serial_number"].register == 0
    assert entries["serial_number"].read_at_startup
    assert entries["va"].register == 10
    assert entries["va"].unit == "V"
    assert entries["power_factor"].register == 60
    text: str = (PROTOCOLS / "edmi" / f"{name}.holding_registry_map.csv").read_text(encoding="utf-8")
    assert "qbs-attribution" not in text
    assert "PARTIAL MAP" not in text


def test_genius_mk6() -> None:
    entries: dict[str, registry_map_entry] = _entries("edme_genius_mk6")
    assert len(entries) == 22
    assert entries["phase_a_voltage"].register == 9001
    assert entries["power_factor"].register == 9043
    text: str = (PROTOCOLS / "edme" / "edme_genius_mk6.holding_registry_map.csv").read_text(encoding="utf-8")
    assert "qbs-attribution" not in text
