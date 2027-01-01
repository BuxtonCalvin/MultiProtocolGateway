# Description: Tests for the sourced Schneider PM200 series map.
# File: test_schneider_maps.py

"""
Tests for the sourced Schneider PM200 series map.
"""

from __future__ import annotations

from pathlib import Path

from classes.protocol_settings import (
    Data_Type,
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "schneider"


def _entries() -> dict[str, registry_map_entry]:
    protocol: protocol_settings = protocol_settings("schneider_pm200")
    return {
        entry.variable_name: entry
        for entry in protocol.get_registry_map(Registry_Type.HOLDING)
    }


def test_anchors_are_register_number_minus_one() -> None:
    entries: dict[str, registry_map_entry] = _entries()
    assert entries["real_energy"].register == 999
    assert entries["frequency"].register == 1019
    assert entries["current_a"].register == 1033
    assert entries["voltage_a_n"].register == 1059
    assert entries["error_bitmap"].register == 4111
    assert entries["serial_number"].register == 7001


def test_readings_are_float_without_adjustments() -> None:
    entries: dict[str, registry_map_entry] = _entries()
    for name in ("real_energy", "total_real_power", "frequency", "voltage_c_n"):
        assert entries[name].data_type == Data_Type.FLOAT32
        assert entries[name].unit_mod == 1
        assert not entries[name].read_at_startup
    assert "scale_factor_current" not in entries


def test_setup_and_identity_are_startup_rows() -> None:
    entries: dict[str, registry_map_entry] = _entries()
    for name in ("ct_ratio_primary", "pt_ratio_primary", "serial_number", "device_id"):
        assert entries[name].read_at_startup
    assert sum(entry.read_at_startup for entry in entries.values()) == 17


def test_pm210_is_consolidated_and_unattributed() -> None:
    assert not list(PROTOCOLS.glob("schneider_pm210.*"))
    for path in PROTOCOLS.glob("schneider_pm200.*"):
        text: str = path.read_text(encoding="utf-8")
        assert "qbs-attribution" not in text
        assert "PARTIAL MAP" not in text
