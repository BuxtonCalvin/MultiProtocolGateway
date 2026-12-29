# Description: Tests for the DENT PowerScout maps.
# File: test_dent_maps.py

"""
Tests for the DENT PowerScout maps.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from classes.protocol_settings import (
    Registry_Type,
    WriteMode,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "dent"
NAMES: tuple[str, ...] = ("dent_powerscout_3037", "dent_powerscout_3_8_viewpoint")


def _entries(name: str) -> dict[str, registry_map_entry]:
    protocol: protocol_settings = protocol_settings(name)
    return {entry.variable_name: entry for entry in protocol.get_registry_map(Registry_Type.HOLDING)}


@pytest.mark.parametrize("name", NAMES)
def test_anchors_startup_and_no_attribution(name: str) -> None:
    entries: dict[str, registry_map_entry] = _entries(name)
    assert entries["system_energy"].register == 4000
    assert entries["l3_voltage"].register == 4060
    assert entries["serial_number"].read_at_startup
    assert entries["data_scalar"].read_at_startup
    assert all(entry.write_mode == WriteMode.READ for entry in entries.values())
    for suffix in ("holding_registry_map.csv", "json"):
        text: str = (PROTOCOLS / f"{name}.{suffix}").read_text(encoding="utf-8").lower()
        assert "qbs" not in text
        assert "partial map" not in text


@pytest.mark.parametrize(("name", "address"), [(NAMES[0], 4601), (NAMES[1], 4301)])
def test_data_scalar_address(name: str, address: int) -> None:
    assert _entries(name)["data_scalar"].register == address


def test_low_word_first() -> None:
    protocol: protocol_settings = protocol_settings(NAMES[0])
    entry: registry_map_entry = _entries(NAMES[0])["system_energy"]
    assert protocol.process_registery({4000: 5013, 4001: 13}, [entry])["system_energy"] == 856981


@pytest.mark.parametrize(
    ("variable", "scalar", "raw", "expected"),
    [
        ("system_energy", 3, 856981, 85698.1),
        ("system_power", 2, 14400, 144.0),
        ("system_power", 6, 3, 300.0),
        ("system_current", 0, 100, 1.0),
        ("system_current", 2, 100, 10.0),
        ("voltage_ll_avg", 3, 4800, 480.0),
        ("voltage_ll_avg", 4, 480, 480.0),
    ],
)
def test_data_scalar_scaling(variable: str, scalar: int, raw: int, expected: float) -> None:
    protocol: protocol_settings = protocol_settings(NAMES[1])
    entry: registry_map_entry = _entries(NAMES[1])[variable]
    result: float | int | str = protocol._adjustments.apply_adjustments(raw, entry, "context", {"data_scalar": scalar})  # pyright: ignore[reportPrivateUsage]
    assert result == pytest.approx(expected)
