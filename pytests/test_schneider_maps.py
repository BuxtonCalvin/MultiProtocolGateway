# Description: Tests for the sourced Schneider PM200 series map.
# File: test_schneider_maps.py

"""
Tests for the sourced Schneider PM200 series map.
"""

from __future__ import annotations

from pathlib import Path

from classes.protocol_settings import (
    Data_Type,
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "schneider"


def _entries() -> dict[str, registry_map_entry]:
    protocol: protocol_settings = protocol_settings("schneider_pm200")
    return {
        entry.variable_name: entry
        for entry in protocol.get_registry_map(Registry_Type.HOLDING)
    }


def test_anchors_are_register_number_minus_one() -> None:
    entries: dict[str, registry_map_entry] = _entries()
    assert entries["real_energy"].register == 999
    assert entries["frequency"].register == 1019
    assert entries["current_a"].register == 1033
    assert entries["voltage_a_n"].register == 1059
    assert entries["error_bitmap"].register == 4111
    assert entries["serial_number"].register == 7001


def test_readings_are_float_without_adjustments() -> None:
    entries: dict[str, registry_map_entry] = _entries()
    for name in ("real_energy", "total_real_power", "frequency", "voltage_c_n"):
        assert entries[name].data_type == Data_Type.FLOAT32
        assert entries[name].unit_mod == 1
        assert not entries[name].read_at_startup
    assert "scale_factor_current" not in entries


def test_setup_and_identity_are_startup_rows() -> None:
    entries: dict[str, registry_map_entry] = _entries()
    for name in ("ct_ratio_primary", "pt_ratio_primary", "serial_number", "device_id"):
        assert entries[name].read_at_startup
    assert sum(entry.read_at_startup for entry in entries.values()) == 17


def test_pm210_is_consolidated_and_unattributed() -> None:
    assert not list(PROTOCOLS.glob("schneider_pm210.*"))
    for path in PROTOCOLS.glob("schneider_pm200.*"):
        text: str = path.read_text(encoding="utf-8")
        assert "qbs-attribution" not in text
        assert "PARTIAL MAP" not in text


def _named(name: str) -> dict[str, registry_map_entry]:
    protocol: protocol_settings = protocol_settings(f"schneider_{name}")
    return {
        entry.variable_name: entry
        for entry in protocol.get_registry_map(Registry_Type.HOLDING)
    }


def test_symmetra_px_anchors_scaling_and_startup() -> None:
    entries: dict[str, registry_map_entry] = _named("symmetra_px")
    assert entries["ups_serial_number"].register == 4145
    assert entries["ups_serial_number"].read_at_startup
    assert entries["battery_pos_voltage"].register == 4359
    assert entries["battery_power"].unit_mod == 0.1
    assert entries["battery_pos_current"].data_type == Data_Type.SHORT
    assert entries["energy_meter"].register == 5167
    assert entries["energy_meter"].data_type == Data_Type.UINT


def test_pm8000_wire_addresses_are_register_number_minus_one() -> None:
    entries: dict[str, registry_map_entry] = _named("pm8000")
    assert entries["active_energy_delivered"].register == 2699
    assert entries["current_a"].register == 2999
    assert entries["frequency"].register == 3109
    assert entries["active_power_total"].unit == "W"
    assert entries["meter_name"].read_at_startup
    assert entries["serial_number"].read_at_startup


def test_ion7500_ion7550_rows() -> None:
    entries: dict[str, registry_map_entry] = _named("ion7500_ion7550")
    assert entries["vln_a"].register == 10
    assert entries["vln_a"].unit_mod == 0.1
    assert entries["i_a_amp_block"].register == 149
    assert entries["kw_a_32bit"].register == 197
    assert entries["kw_a_32bit"].unit_mod == 1
    assert entries["pt_primary"].register == 6000
    assert entries["pt_primary"].read_at_startup


def test_ion8800_rows() -> None:
    entries: dict[str, registry_map_entry] = _named("ion8800")
    assert entries["uln_1"].register == 10
    assert entries["uln_1_32bit"].register == 165
    assert entries["kw_1_32bit"].unit_mod == 0.001
    assert entries["pf_sign_1_hr"].unit_mod == 0.01
    assert entries["po_u1_flck_n"].register == 999
    assert entries["pt_secondary"].register == 6002
    assert entries["pt_secondary"].read_at_startup


def test_researched_maps_are_unattributed_and_ion7400_is_consolidated() -> None:
    assert not list(PROTOCOLS.glob("schneider_ion7400.*"))
    for name in ("symmetra_px", "pm8000", "ion7500_ion7550", "ion8800"):
        for path in PROTOCOLS.glob(f"schneider_{name}.*"):
            text: str = path.read_text(encoding="utf-8")
            assert "qbs-attribution" not in text
            assert "PARTIAL MAP" not in text


def test_ion_identity_and_ratio_rows() -> None:
    for name in ("ion7500_ion7550", "ion8800"):
        entries: dict[str, registry_map_entry] = _named(name)
        assert entries["firmware_revision"].register == 1900
        assert entries["ct_primary"].register == 6004
        assert entries["ct_secondary"].register == 6006
        assert entries["volts_mode"].register == 4000
        for key in ("firmware_revision", "ct_primary", "ct_secondary", "volts_mode"):
            assert entries[key].read_at_startup


def test_inrow_rc_anchors_scaling_and_startup() -> None:
    entries: dict[str, registry_map_entry] = _named("inrow_rc_acrc100")
    assert entries["serial_num"].register == 182
    assert entries["serial_num"].read_at_startup
    assert entries["supply_temp"].register == 213
    assert entries["supply_temp"].unit_mod == 0.1
    assert entries["filter_dp"].unit_mod == 0.01
    assert entries["flow_meter_comm_fault"].register == 424
