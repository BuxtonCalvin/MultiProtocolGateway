# Description: Tests for the sourced Schneider PM200 series map.
# File: test_schneider_maps.py

"""
Tests for the sourced Schneider PM200 series map.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from classes.protocol_settings import (
    DataAdjustments,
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
    assert entries["real_energy"].register == 3999
    assert entries["frequency"].register == 4012
    assert entries["voltage_a_n"].register == 4032
    assert entries["scale_factor_current"].register == 4104
    assert entries["thd_voltage_a_c_maximum"].register == 4103
    assert entries["serial_number"].register == 7001
    assert entries["frequency"].unit_mod == 0.01
    assert entries["total_power_factor"].unit_mod == 0.0001


def test_scale_factors_are_startup_rows() -> None:
    entries: dict[str, registry_map_entry] = _entries()
    for kind in ("current", "voltage", "power", "energy"):
        assert entries[f"scale_factor_{kind}"].read_at_startup
    assert entries["ct_ratio_primary"].read_at_startup
    assert not entries["current_a"].read_at_startup


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("current_a", "scale_factor_current"),
        ("voltage_a_n", "scale_factor_voltage"),
        ("total_real_power", "scale_factor_power"),
        ("real_energy", "scale_factor_energy"),
    ],
)
@pytest.mark.parametrize("exponent", [-2, 0, 1])
def test_power_of_ten_scaling(name: str, key: str, exponent: int) -> None:
    engine: DataAdjustments = DataAdjustments(logging.getLogger(__name__))
    value: float = float(
        engine.apply_adjustments(1234, _entries()[name], "context", {key: exponent})
    )
    assert value == pytest.approx(1234 * 10.0**exponent)


def test_pm210_is_consolidated_and_unattributed() -> None:
    assert not list(PROTOCOLS.glob("schneider_pm210.*"))
    for path in PROTOCOLS.glob("schneider_pm200.*"):
        text: str = path.read_text(encoding="utf-8")
        assert "qbs-attribution" not in text
        assert "PARTIAL MAP" not in text
