"""Checks for the Sinotimer DDS578 register map(s)."""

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


def test_anchor_addresses_and_types() -> None:
    rows = entries("sinotimer_dds578", Registry_Type.INPUT)
    for name, address in (("voltage_l1_n", 0), ("current_l1", 8), ("active_power_total", 16), ("power_factor_l2", 46),
                          ("power_factor_l3", 44), ("frequency", 54), ("active_energy_total", 256), ("reactive_energy_total", 1024)):
        assert rows[name].register == address
        assert rows[name].data_type == Data_Type.FLOAT32


def test_parameter_registers_are_holding() -> None:
    rows = entries("sinotimer_dds578", Registry_Type.HOLDING)
    for name, address in (("baud_rate", 0), ("parity", 2), ("slave_id", 8), ("relay_control", 16)):
        assert rows[name].register == address
        assert rows[name].data_type == Data_Type.FLOAT32
    assert rows["slave_id"].read_at_startup
    assert not rows["relay_control"].read_at_startup
    assert_no_attribution("sinotimer", "sinotimer_dds578")
