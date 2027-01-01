# Description: Tests for the partial SEL maps.
# File: test_sel_maps.py

"""
Tests for the partial SEL maps.
"""

from __future__ import annotations

from pathlib import Path

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "sel"


def _entries(name: str, registry_type: Registry_Type) -> dict[str, registry_map_entry]:
    protocol: protocol_settings = protocol_settings(name)
    return {
        entry.variable_name: entry for entry in protocol.get_registry_map(registry_type)
    }


def test_sel_735_anchors_and_scale() -> None:
    entries: dict[str, registry_map_entry] = _entries("sel_735", Registry_Type.HOLDING)
    assert len(entries) == 53
    assert entries["sel_ia"].register == 350
    assert entries["sel_ia"].unit_mod == 0.01
    assert entries["sel_ia"].data_type.name == "INT"
    assert entries["sel_qda_rec"].register == 454
    text: str = (PROTOCOLS / "sel_735.holding_registry_map.csv").read_text(
        encoding="utf-8"
    )
    assert "qbs-attribution:sel_735" in text
    assert "PARTIAL MAP" in text


def test_sel_751a_settings_are_startup_rows() -> None:
    entries: dict[str, registry_map_entry] = _entries("sel_751a", Registry_Type.HOLDING)
    assert entries["phase_rotation"].register == 261
    assert entries["group_change_delay"].register == 265
    assert all(
        entry.read_at_startup
        for name, entry in entries.items()
        if not name.endswith("_desc")
    )
