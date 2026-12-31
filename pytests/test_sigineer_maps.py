"""Checks for the Sigineer grid inverter register map(s)."""

from pathlib import Path

from classes.protocol_settings import (
    Data_Type,
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

ROOT = Path(__file__).resolve().parents[1]


def entries(name: str, registry: Registry_Type) -> dict[str, registry_map_entry]:
    rows = protocol_settings(name).get_registry_map(registry)
    return {row.variable_name: row for row in rows}


def assert_no_attribution(folder: str, name: str) -> None:
    for path in (ROOT / "protocols" / folder).glob(f"{name}.*"):
        text = path.read_text(encoding="utf-8")
        assert "qbs" not in text
        assert "CC BY" not in text
        assert "PARTIAL MAP" not in text


def test_anchor_addresses_and_scaling() -> None:
    rows = entries("sigineer_grid_inverter", Registry_Type.INPUT)
    assert rows["ambient_temperature"].register == 0
    assert rows["ambient_temperature"].unit_mod == 0.1
    assert rows["input_frequency"].register == 8
    assert rows["input_frequency"].unit_mod == 0.01
    assert rows["battery_soc"].register == 33
    assert rows["pv_power"].unit == "W"


def test_startup_rows() -> None:
    rows = entries("sigineer_grid_inverter", Registry_Type.INPUT)
    assert rows["master_version"].read_at_startup
    assert not rows["battery_voltage"].read_at_startup
    assert_no_attribution("sigineer", "sigineer_grid_inverter")


def test_bidirectional_values_are_signed() -> None:
    rows = entries("sigineer_grid_inverter", Registry_Type.INPUT)
    for name in ("battery_current", "input_active_power", "inverter_active_power"):
        assert rows[name].data_type == Data_Type.SHORT
    assert rows["pv_power"].data_type == Data_Type.USHORT
