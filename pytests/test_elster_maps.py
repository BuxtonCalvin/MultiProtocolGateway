"""Anchor, scaling and startup checks for the Elster maps."""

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


def test_anchor_rows() -> None:
    rows = {
        e.register: e
        for e in protocol_settings("elster_a110c_a1100").get_registry_map(
            Registry_Type.INPUT
        )
    }
    assert sorted(rows) == list(range(0, 32, 2))
    assert rows[0].data_type.name == "INT"
    assert rows[16].variable_name == "meter1_import_rate1"
    assert rows[16].data_type.name == "FLOAT32"
    assert rows[22].variable_name == "meter1_export_rate2"


@pytest.mark.parametrize(
    ("name", "register", "variable", "data_type", "scale"),
    [
        ("elster_a1140_a1700", 0, "va", "FLOAT32", 1),
        ("elster_a1140_a1700", 52, "kwhtotalexport", "INT", 1),
        ("elster_a1140_a1700", 94, "lastenergyread", "USHORT", 1),
        ("elster_a1140_a1700_undercover", 100, "total_active_power", "FLOAT32", 1),
        ("elster_a1140_a1700_undercover", 200, "import_wh", "FLOAT64", 1),
    ],
)
def test_a1140_anchors(name: str, register: int, variable: str, data_type: str, scale: float) -> None:
    entry = _rows(name, Registry_Type.INPUT)[register]
    assert entry.variable_name == variable
    assert entry.data_type.name == data_type
    assert entry.unit_mod == pytest.approx(scale)


def test_elster_a1140_a1700_startup_and_attribution() -> None:
    rows = _rows("elster_a1140_a1700", Registry_Type.INPUT)
    assert {r for r, e in rows.items() if e.ha_entity_category == "diagnostic"} == set()
    assert all(not e.adjustments for e in rows.values())
    _assert_no_attribution("elster", "elster_a1140_a1700")


def test_elster_a1140_a1700_undercover_startup_and_attribution() -> None:
    rows = _rows("elster_a1140_a1700_undercover", Registry_Type.INPUT)
    assert {r for r, e in rows.items() if e.ha_entity_category == "diagnostic"} == {404, 420, 421, 422, 423}
    assert all(not e.adjustments for e in rows.values())
    _assert_no_attribution("elster", "elster_a1140_a1700_undercover")
