"""Anchor, scaling and startup checks for the Enerdis maps."""

from pathlib import Path

import pytest

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)


def _rows(name: str, registry: Registry_Type) -> dict[int, registry_map_entry]:
    return {e.register: e for e in protocol_settings(name).get_registry_map(registry)}


def _assert_no_attribution(folder: str, name: str) -> None:
    for path in Path("protocols", folder).glob(f"{name}.*"):
        text = path.read_text()
        assert "qbs-attribution" not in text
        assert "PARTIAL MAP" not in text


@pytest.mark.parametrize(
    ("name", "register", "variable", "data_type", "scale"),
    [
        ("enerdis_enerium_100_200", 1280, "v1", "UINT", 0.01),
        ("enerdis_enerium_100_200", 1294, "i1", "UINT", 0.0001),
        ("enerdis_enerium_100_200", 1308, "p", "INT", 1),
        ("enerdis_enerium_100_200", 2566, "active_energy_receiver_mode_wh", "UINT", 1),
        ("enerdis_enerium_30", 1348, "frequency", "USHORT", 0.01),
        ("enerdis_enerium_50_150", 1326, "pf1", "SHORT", 0.0001),
        ("enerdis_enerium_50_150", 2454, "active_energy_receiver_32_bit", "UINT", 1),
        ("enerdis_enerium_power_monitor_100_200_300", 1326, "pf1", "SHORT", 0.01),
    ],
)
def test_enerium_anchors(name: str, register: int, variable: str, data_type: str, scale: float) -> None:
    entry = _rows(name, Registry_Type.HOLDING)[register]
    assert entry.variable_name == variable
    assert entry.data_type.name == data_type
    assert entry.unit_mod == pytest.approx(scale)


def test_enerdis_enerium_100_200_startup_and_attribution() -> None:
    rows = _rows("enerdis_enerium_100_200", Registry_Type.HOLDING)
    assert {r for r, e in rows.items() if e.ha_entity_category == "diagnostic"} == {2, 10, 21, 22, 23, 24, 25, 26624, 26626, 26628, 26630, 26632}
    assert all(not e.adjustments for e in rows.values())
    _assert_no_attribution("enerdis", "enerdis_enerium_100_200")


def test_enerdis_enerium_30_startup_and_attribution() -> None:
    rows = _rows("enerdis_enerium_30", Registry_Type.HOLDING)
    assert {r for r, e in rows.items() if e.ha_entity_category == "diagnostic"} == set()
    assert all(not e.adjustments for e in rows.values())
    _assert_no_attribution("enerdis", "enerdis_enerium_30")


def test_enerdis_enerium_50_150_startup_and_attribution() -> None:
    rows = _rows("enerdis_enerium_50_150", Registry_Type.HOLDING)
    assert {r for r, e in rows.items() if e.ha_entity_category == "diagnostic"} == set()
    assert all(not e.adjustments for e in rows.values())
    _assert_no_attribution("enerdis", "enerdis_enerium_50_150")


def test_enerdis_enerium_power_monitor_100_200_300_startup_and_attribution() -> None:
    rows = _rows("enerdis_enerium_power_monitor_100_200_300", Registry_Type.HOLDING)
    assert {r for r, e in rows.items() if e.ha_entity_category == "diagnostic"} == {27798, 27800, 27802, 27803}
    assert all(not e.adjustments for e in rows.values())
    _assert_no_attribution("enerdis", "enerdis_enerium_power_monitor_100_200_300")
