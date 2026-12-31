"""Checks for the Socomec Countis ECi3 and E63 register map(s)."""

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


def test_eci3_input_blocks() -> None:
    rows = entries("socomec_countis_eci3", Registry_Type.HOLDING)
    for number in range(1, 8):
        base = 37120 + 128 * (number - 1)
        assert rows[f"input_{number}_total"].register == base + 11
        assert rows[f"input_{number}_total"].data_type == Data_Type.INT64
        assert rows[f"input_{number}_current_day"].register == base + 25
        assert rows[f"input_{number}_weight"].unit_mod == 0.1
        assert rows[f"input_{number}_weight"].read_at_startup
    assert rows["analog_input_1_absolute"].register == 38020
    assert_no_attribution("socomec", "socomec_countis_eci3")


def test_e63_scaling_and_startup() -> None:
    rows = entries("socomec_countis_e63", Registry_Type.HOLDING)
    assert rows["voltage_l1_l2"].register == 50514
    assert rows["voltage_l1_l2"].unit_mod == 0.01
    assert rows["current_l1"].unit_mod == 0.001
    assert rows["active_power_total"].unit_mod == 10
    assert rows["active_power_total"].data_type == Data_Type.INT
    assert rows["active_energy_import_total"].register == 50770
    assert rows["current_transformer_primary"].read_at_startup
    assert_no_attribution("socomec", "socomec_countis_e63")
