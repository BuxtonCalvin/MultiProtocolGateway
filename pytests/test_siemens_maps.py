"""Checks for the Siemens SICAM P register map(s)."""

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
    rows = entries("siemens_sicam_p", Registry_Type.HOLDING)
    for name, address in (("voltage_l1_n", 200), ("frequency", 274), ("power_factor_l1", 258), ("thd_current_l3", 290),
                          ("active_energy_import_l1", 800), ("limit_counter_4", 906)):
        assert rows[name].register == address
    assert rows["frequency"].data_type == Data_Type.FLOAT32
    assert rows["limit_counter_1"].data_type == Data_Type.UINT
    assert rows["active_energy_import_sum"].unit == "Wh"


def test_startup_rows() -> None:
    rows = entries("siemens_sicam_p", Registry_Type.HOLDING)
    for name in ("mlfb", "serial_number", "firmware_version_major", "calibration_date", "measured_value_format", "direction_setting"):
        assert rows[name].read_at_startup
    assert not rows["voltage_l1_n"].read_at_startup
    assert_no_attribution("siemens", "siemens_sicam_p")


def test_sem3_anchors_types_and_startup() -> None:
    protocol: protocol_settings = protocol_settings("siemens_sem3_series")
    entries: dict[str, registry_map_entry] = {
        entry.variable_name: entry for entry in protocol.get_registry_map(Registry_Type.HOLDING)
    }
    expected: dict[str, int] = {
        "single_phase_monitor_1_alarm_flags": 0,
        "three_phase_monitor_61_alarm_flags": 260,
        "single_phase_monitor_1_volts": 2200,
        "dual_phase_monitor_1_volts_phase_1": 5700,
        "three_phase_monitor_1_volts_phase_1": 11900,
        "three_phase_monitor_61_active_alarms": 18121,
        "serial_number": 20004,
        "monitor_status_1_to_16": 20300,
        "single_phase_monitor_1_energy_kilowatt_hours": 24000,
        "three_phase_monitor_61_energy_kilo_var_hours": 27716,
    }
    assert {name: entries[name].register for name in expected} == expected
    assert entries["single_phase_monitor_1_energy_kilowatt_hours"].data_type.name == "FLOAT64"
    assert entries["serial_number"].read_at_startup
    assert not entries["three_phase_monitor_1_volts_phase_1"].read_at_startup
