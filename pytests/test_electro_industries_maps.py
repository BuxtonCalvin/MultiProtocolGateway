# Description: Tests for the Electro Industries Shark maps.
# File: test_electro_industries_maps.py

"""
Tests for the Electro Industries Shark maps.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "electro_industries"


def _protocol(name: str) -> tuple[protocol_settings, dict[int, registry_map_entry]]:
    protocol: protocol_settings = protocol_settings(name)
    return protocol, {entry.register: entry for entry in protocol.get_registry_map(Registry_Type.HOLDING)}


@pytest.mark.parametrize(("name", "energy_register"), [("electro_industries_shark_200", 1499), ("electro_industries_shark_50", 1099)])
def test_anchors_and_startup(name: str, energy_register: int) -> None:
    rows: dict[int, registry_map_entry] = _protocol(name)[1]
    assert rows[0].variable_name == "meter_name"
    assert rows[0].read_at_startup
    assert rows[999].variable_name == "voltage_l1_n"
    assert rows[1025].variable_name == "frequency"
    assert rows[energy_register].variable_name == "energy_received"
    assert rows[30000].variable_name == "ct_numerator"
    assert rows[30000].read_at_startup
    assert rows[30005].read_at_startup
    text: str = (PROTOCOLS / f"{name}.holding_registry_map.csv").read_text(encoding="utf-8")
    assert "qbs-attribution" not in text
    assert "PARTIAL MAP" not in text


@pytest.mark.parametrize(
    ("energy_format", "raw", "watt_hours"),
    [(0x8331, 12345, 1234500), (0x0200, 12345, 12345), (0x0362, 12345, 123450000), (0x8331, -10, -1000)],
)
def test_energy_format_scaling(energy_format: int, raw: int, watt_hours: int) -> None:
    protocol, rows = _protocol("electro_industries_shark_200")
    value: int | float | str = protocol._adjustments.apply_adjustments(  # pyright: ignore[reportPrivateUsage]
        raw, rows[1499], "context", {"power_energy_format": energy_format}
    )
    assert value == pytest.approx(watt_hours)


def test_200t_has_no_second_protocol() -> None:
    assert not list(PROTOCOLS.glob("*shark_200_200t*"))
