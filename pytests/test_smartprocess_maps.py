"""Checks for the SmartProcess SMARTRAIL X835 register map(s)."""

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

NAME = "smartprocess_smartrail_x835"


def test_anchor_addresses_and_types() -> None:
    rows = entries(NAME, Registry_Type.INPUT)
    for name, address in (("voltage_l1_n", 0), ("frequency", 70), ("active_energy_total", 342), ("active_energy_import_tariff_1", 1198),
                          ("reactive_energy_absolute", 1236)):
        assert rows[name].register == address
        assert rows[name].data_type == Data_Type.FLOAT32


def test_energy_prefix_adjustment() -> None:
    rows = entries(NAME, Registry_Type.INPUT)
    for name in ("active_energy_import", "reactive_energy_total", "active_energy_export_tariff_4"):
        assert rows[name].adjustments == {"Context": {"key": "energy_units_prefix", "cases": {"1": "x*1000"}, "default": "x"}}
    assert not rows["voltage_l1_n"].adjustments


def test_startup_rows() -> None:
    rows = entries(NAME, Registry_Type.HOLDING)
    for name in ("system_type", "energy_units_prefix", "serial_number_high", "relay_1_energy_type"):
        assert rows[name].read_at_startup
    assert not rows["demand_time"].read_at_startup
    assert_no_attribution("smartprocess", NAME)
