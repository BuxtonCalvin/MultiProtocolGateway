"""Anchor, scaling and startup checks for the ENTES maps."""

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
        ("entes_emm", 0, "voltage_l1_n", "FLOAT32", 1),
        ("entes_emm", 14, "current_l1", "FLOAT32", 1),
        ("entes_emm", 128, "internal_temp", "FLOAT32", 1),
        ("entes_epm_07", 0, "l1_phase_voltage", "UINT", 0.1),
        ("entes_epm_07", 6, "l1_phase_current", "UINT", 0.001),
        ("entes_epm_07", 86, "import_active_energy_1", "UINT64", 1),
        ("entes_epm_07", 154, "total_min_import_active_power", "INT", 0.1),
    ],
)
def test_entes_anchors(name: str, register: int, variable: str, data_type: str, scale: float) -> None:
    entry = _rows(name, Registry_Type.HOLDING)[register]
    assert entry.variable_name == variable
    assert entry.data_type.name == data_type
    assert entry.unit_mod == pytest.approx(scale)


def test_entes_emm_startup_and_attribution() -> None:
    rows = _rows("entes_emm", Registry_Type.HOLDING)
    assert {r for r, e in rows.items() if e.ha_entity_category == "diagnostic"} == {16384, 16386, 16388, 16390, 16392, 16394, 60416, 60418, 60420, 60422, 60424}
    assert all(not e.adjustments for e in rows.values())
    _assert_no_attribution("entes", "entes_emm")


def test_entes_epm_07_startup_and_attribution() -> None:
    rows = _rows("entes_epm_07", Registry_Type.HOLDING)
    assert {r for r, e in rows.items() if e.ha_entity_category == "diagnostic"} == {32777, 32778, 32779}
    assert all(not e.adjustments for e in rows.values())
    _assert_no_attribution("entes", "entes_epm_07")
