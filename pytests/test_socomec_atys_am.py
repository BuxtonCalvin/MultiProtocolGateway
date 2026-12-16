# Description: Tests for the socomec_atys_am protocol, the Socomec ATyS aM0 automatic transfer switch.
# File: test_socomec_atys_am.py
#
# Copyright 2026 Kevin Burke
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://apache.org
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
The ATyS aM0 (table v1.2.0) is a Modbus RTU automatic transfer switch.  Its status block is at 0x5000, the timers at
0x5300, the two sources' voltages at 0x9000 and 0x9100, the counters at 0x5B00 and 0x5C00, and its settings at 0x3000,
0x5600, 0x5700 and 0xE000.  32-bit values have the high word first, U8 values sit in the low byte and the unit column
carries the scale.  The command registers are deliberately not mapped, because they move a transfer switch.
"""

from __future__ import annotations

import csv
import json
import logging
import struct
from pathlib import Path
from typing import cast

import pytest

from classes.discovery.startup import startup_entries
from classes.protocol_settings import Registry_Type, protocol_settings
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "socomec"
NAME: str = "socomec_atys_am"
COMMAND_REGISTERS: set[int] = {528, 544, 879, 21760, 21761, 21762, 21763, 23376, 23377, 23378, 57856, 57864, 57872, 58112, 58113}


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(NAME)
    finally:
        logging.disable(logging.NOTSET)


def _decode(registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(registers, settings.get_registry_map(Registry_Type.HOLDING))


def _u32(address: int, value: int) -> dict[int, int]:
    high, low = struct.unpack(">HH", struct.pack(">I", value))
    return {address: high, address + 1: low}


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{NAME}.holding_registry_map.csv").open(newline="", encoding="utf-8") as handle:
        return [row for row in csv.DictReader(handle) if not row["register"].startswith("#")]


def _addresses(register: str) -> list[int]:
    if "~" in register:
        low, high = (int(part) for part in register.split("~"))
        return list(range(low, high + 1))
    return [int(part) for part in register.split("_")]


def test_the_header_comment_rows_are_present() -> None:
    with (PROTOCOL_DIR / f"{NAME}.holding_registry_map.csv").open(newline="", encoding="utf-8") as handle:
        comments: list[str] = [row[0] for row in csv.reader(handle) if row and row[0].startswith("#")]
    for key in ("# SOURCES", "# PROTOCOL", "# SCOPE", "# STATIC"):
        assert any(comment.startswith(key) for comment in comments), key


def test_everything_is_read_only_with_unique_names() -> None:
    rows: list[dict[str, str]] = _rows()
    assert {row["writable"] for row in rows} == {"R"}
    names: list[str] = [row["variable_name"] for row in rows]
    assert len(names) == len(set(names))


def test_no_command_register_is_mapped() -> None:
    mapped: set[int] = {a for row in _rows() for a in _addresses(row["register"])}
    assert not mapped & COMMAND_REGISTERS


def test_the_ats_status_block_decodes_with_its_code_tables() -> None:
    info: dict[str, int | float | str] = _decode(
        {20482: 0x10, 20483: 2, 20484: 1, 20485: 1, 20486: 2, 20487: 0, 20488: 4, 20489: 3, 20490: 5, 20491: 7, 20492: 1,
         **_u32(20480, 86400)}
    )
    assert info["operating_mode_desc"] == "Auto Mode"
    assert info["switch_position_desc"] == "Position 1"
    assert info["source_2_start_generator_relay_desc"] == "Active"
    assert info["priority_desc"] == "Source 1"
    assert info["source_1_state_desc"] == "Available"
    assert info["source_2_state_desc"] == "Under Threshold BusBar"
    assert info["test_in_progress_desc"] == "TON"
    assert info["alarm_fault_summary_desc"] == "Alarm + Fault"
    assert info["active_fault_desc"] == "Genset Failed to Start"
    assert info["last_switch_over_cause_desc"] == "Under Frequence source 1"
    assert info["product_available_desc"] == "Available"
    assert info["status_datetime"] == 86400


def test_the_timers_carry_their_units() -> None:
    info: dict[str, int | float | str] = _decode({21250: 30, 21251: 60, 21256: 5, 21258: 120})
    assert info["timer_state_1ft_source_1_failure"] == approx(3.0)
    assert info["timer_state_1rt_source_1_return"] == 60
    assert info["timer_state_0dt_zero_dead"] == approx(0.5)
    assert info["timer_state_tot_test_on_load_duration"] == 120


@pytest.mark.parametrize(("source", "base"), [(1, 36864), (2, 36908)])
def test_each_sources_voltages_sit_at_their_block(source: int, base: int) -> None:
    registers: dict[int, int] = {
        base + 2: 5,
        **_u32(base + 3, 23050),
        **_u32(base + 5, 39920),
        **_u32(base + 7, 50010),
        **_u32(base + 9, 23010),
        **_u32(base + 21, 39800),
    }
    info: dict[str, int | float | str] = _decode(registers)
    prefix: str = f"source_{source}_"
    assert info[prefix + "integration_time"] == approx(1.0)
    assert info[prefix + "system_phase_voltage"] == approx(230.5)
    assert info[prefix + "system_line_voltage"] == approx(399.2)
    assert info[prefix + "frequency"] == approx(50.01)
    assert info[prefix + "phase_1_n_voltage"] == approx(230.1)
    assert info[prefix + "line_31_voltage"] == approx(398.0)


@pytest.mark.parametrize(("source", "base"), [(1, 37120), (2, 37296)])
def test_the_fundamental_voltages_and_signed_angles(source: int, base: int) -> None:
    registers: dict[int, int] = {**_u32(base + 3, 23000), base + 11: (-1200) & 0xFFFF, **_u32(base + 15, 39900), base + 23: 1200}
    info: dict[str, int | float | str] = _decode(registers)
    prefix: str = f"source_{source}_fundamental_"
    assert info[prefix + "phase_1_n_voltage"] == approx(230.0)
    assert info[prefix + "phase_1_n_voltage_angle"] == approx(-120.0)
    assert info[prefix + "line_12_voltage"] == approx(399.0)
    assert info[prefix + "line_31_voltage_angle"] == approx(120.0)


def test_counters_and_hour_meters() -> None:
    info: dict[str, int | float | str] = _decode(
        {**_u32(512, 7200), **_u32(23296, 100), 23314: 4, **_u32(23315, 55), 23554: 9, 23558: 3, **_u32(23552, 3600)}
    )
    assert info["operating_time_total"] == 7200
    assert info["time_position_1_total"] == 100
    assert info["genset_start_order_count"] == 4
    assert info["engine_run_time"] == 55
    assert info["counter_cycles_total"] == 9
    assert info["counter_switches_position_0"] == 3
    assert info["switch_operating_time"] == 3600


def test_the_internal_temperature_is_a_big_endian_float() -> None:
    high, low = struct.unpack(">HH", struct.pack(">f", 31.5))
    info: dict[str, int | float | str] = _decode({1329: high, 1330: low})
    assert info["product_temperature"] == approx(31.5)


def test_the_network_diagnostics() -> None:
    info: dict[str, int | float | str] = _decode(
        {12320: 5, **_u32(12321, 230), 12323: 0, 12324: 1, 12325: 2, 12326: 1, 12327: 0, 12328: 2, 12330: 4, 12333: 2}
    )
    assert info["source_1_computed_connection_type_desc"] == "3P + N"
    assert info["source_1_computed_nominal_voltage"] == 230
    assert info["source_1_computed_nominal_frequency_desc"] == "50 Hz"
    assert info["source_1_computed_phase_rotation_desc"] == "V1 - V3 - V2"
    assert info["source_1_diagnosis_connection_type_desc"] == "OK"
    assert info["source_1_diagnosis_nominal_voltage_desc"] == "NOK"
    assert info["source_2_computed_connection_type_desc"] == "3P"
    assert info["source_2_computed_nominal_frequency_desc"] == "NU - Error"


@pytest.mark.parametrize(("alarm", "base"), [(1, 5952), (2, 5975), (3, 5998), (4, 6021)])
def test_the_four_alarm_entries(alarm: int, base: int) -> None:
    info: dict[str, int | float | str] = _decode(
        {base: 7, base + 1: 1, base + 2: 3, base + 3: 20, base + 4: 2, **_u32(base + 5, 1000), **_u32(base + 7, 90)}
    )
    prefix: str = f"alarm_{alarm}_"
    assert info[prefix + "ack_id"] == 7
    assert info[prefix + "status_desc"] == "Active"
    assert info[prefix + "type_desc"] == "Operating Factor Fault"
    assert info[prefix + "cause_desc"] == "Fault Active"
    assert info[prefix + "criticality_desc"] == "Critical"
    assert info[prefix + "start_date"] == 1000
    assert info[prefix + "duration"] == 90


def test_the_settings_and_communication_registers() -> None:
    info: dict[str, int | float | str] = _decode(
        {12288: 5, **_u32(12289, 400), 12291: 1, 12292: 3, 12293: 1, 22272: 110, 22274: 85, 22280: 55, 22064: 1, 22065: 2,
         22016: 20, 22028: 90, 57344: 12, 57345: 5, 57346: 1, 57347: 2, 57600: 3, 57602: 2026}
    )
    assert info["setting_connection_type_desc"] == "3P + N"
    assert info["setting_nominal_voltage"] == 400
    assert info["setting_nominal_frequency_desc"] == "60 Hz"
    assert info["setting_phase_rotation_desc"] == "No rotation check"
    assert info["setting_phase_rotation_auto_desc"] == "Enabled"
    assert info["setting_source_1_overvoltage"] == 110
    assert info["setting_source_1_undervoltage"] == 85
    assert info["setting_source_1_overfrequency"] == approx(5.5)
    assert info["setting_application_type_desc"] == "M-G"
    assert info["setting_priority_power_supply_desc"] == "Source 2"
    assert info["setting_timer_1ft_source_1_failure"] == approx(2.0)
    assert info["setting_timer_drt_dynamic_return"] == 90
    assert info["slave_address"] == 12
    assert info["baud_rate_desc"] == "38400"
    assert info["stop_bits_desc"] == "2"
    assert info["parity_desc"] == "Even"
    assert info["clock_day"] == 3
    assert info["clock_year"] == 2026


def test_identity_and_settings_are_read_at_startup() -> None:
    settings: protocol_settings = _load()
    names: set[str] = {entry.variable_name for entry in startup_entries(settings, Registry_Type.HOLDING)}
    assert {"product_order_id", "product_id", "software_version", "vendor_name", "product_name", "setting_connection_type",
            "slave_address", "baud_rate"} <= names
    assert not names & {"switch_position", "operating_time_total", "source_1_frequency", "clock_day"}
    raw: list[int] = [50008, 50009]
    info: dict[str, int | float | str] = _decode({50004: 300, 50008: 0x1A2B, 50009: 0x0C3D, 50010: 77, 50017: 1})
    assert raw and info["product_order_id"] == 300
    assert info["serial_aa_ss"] == "1a2b"
    assert info["serial_order"] == 77
    assert info["customization_loaded_desc"] == "YES"


def test_the_identification_strings_are_ascii_ranges() -> None:
    rows: dict[str, dict[str, str]] = {row["variable_name"]: row for row in _rows()}
    expected: dict[str, str] = {
        "product_vlo": "50030~50033", "customization_vlo": "50034~50037", "software_base_vlo": "50038~50041",
        "vendor_name": "50042~50049", "product_name": "50050~50057", "extended_name": "50058~50065",
    }
    for name, register in expected.items():
        assert rows[name]["register"] == register
        assert rows[name]["data_type"] == "ASCII"


def test_requests_never_span_the_declared_gaps() -> None:
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 60000, init=True
    )
    unreadable: list[tuple[int, int]] = settings.unreadable_registers[Registry_Type.HOLDING]
    assert unreadable
    for start, count in ranges:
        for low, high in unreadable:
            assert not (start <= high and start + count - 1 >= low)
    for start, count in ranges:
        assert not any(start <= address < start + count for address in COMMAND_REGISTERS)


def test_the_json_declares_modbus_rtu_and_every_code_table_used() -> None:
    settings: dict[str, object] = json.loads((PROTOCOL_DIR / f"{NAME}.json").read_text(encoding="utf-8"))
    assert settings["transport"] == "modbus_rtu"
    assert settings["send_holding_register"] is True
    assert settings["send_input_register"] is False
    assert cast("dict[str, list[str]]", settings["unreadable_registers"])["holding"]
    used: set[str] = {row["values"][1:] for row in _rows() if row["values"].startswith("@")}
    assert used
    assert used <= set(settings)
    assert set(cast("dict[str, str]", settings["operating_mode_codes"]).values()) == {
        "Manual Mode", "Auto Mode", "Control Mode", "Inhibit Mode",
    }
