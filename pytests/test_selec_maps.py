# Description: Tests for the sourced Selec maps.
# File: test_selec_maps.py

"""
Tests for the sourced Selec maps.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "selec"


def _entries(name: str, registry_type: Registry_Type) -> dict[str, registry_map_entry]:
    protocol: protocol_settings = protocol_settings(name)
    return {
        entry.variable_name: entry for entry in protocol.get_registry_map(registry_type)
    }


def test_mfm383a_anchors_and_startup() -> None:
    inputs: dict[str, registry_map_entry] = _entries(
        "selec_mfm383a", Registry_Type.INPUT
    )
    holding: dict[str, registry_map_entry] = _entries(
        "selec_mfm383a", Registry_Type.HOLDING
    )
    assert inputs["voltage_v3n"].register == 4
    assert inputs["kwh"].register == 58
    assert inputs["kvarh"].register == 62
    assert inputs["serial_number"].read_at_startup
    assert holding["ct_primary_5a"].register == 3
    assert holding["pt_primary"].register == 6
    assert all(
        entry.read_at_startup
        for name, entry in holding.items()
        if not name.endswith("_desc")
    )


def test_em2m_anchors_and_word_order() -> None:
    protocol: protocol_settings = protocol_settings("selec_em2m_1p")
    inputs: dict[str, registry_map_entry] = _entries(
        "selec_em2m_1p", Registry_Type.INPUT
    )
    assert protocol.word_order.word_reversed
    assert not protocol.word_order.bytes_reversed
    assert inputs["import_active_energy"].register == 2
    assert inputs["frequency"].register == 26
    assert inputs["total_kwh_rollover_count"].register == 149
    assert inputs["kvah_rollover_count"].register == 155


@pytest.mark.parametrize("name", ["selec_em2m_1p", "selec_mfm383a"])
@pytest.mark.parametrize("registry", ["input", "holding"])
def test_full_maps_carry_no_attribution(name: str, registry: str) -> None:
    text: str = (PROTOCOLS / f"{name}.{registry}_registry_map.csv").read_text(
        encoding="utf-8"
    )
    assert "qbs-attribution" not in text
    assert "PARTIAL MAP" not in text
