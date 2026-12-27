# Description: The EASUN / ISolar SMG II map decodes signed values, 32-bit flag words, the serial block and the settings.
# File: test_easun_maps.py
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
The ISolar / EASUN SMG II serves Modbus RTU on its RS-232 port (9600 baud, slave 1) with decimal register addresses,
big-endian words and high-word-first 32-bit values, so no row needs an adjustment.  Reads use function 03 and writes
use function 16, both of which MPG sends.

The expected values come from the manufacturer's "Modbus_RTU RS232 communication protocol" (version 1.0, November
2021), whose worked example reads registers 202 to 204, and from the settings block of the community scan of an EASUN
SMG II 2 kW (12 V battery) in the syssi/esphome-smg-ii project.  The state values (201 to 234) are illustrative
frames built to the document's scales and signs.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

from classes.discovery.startup import plain_ranges, startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "easun"
NAME: str = "easun_smg_ii"

# Settings registers read from a real EASUN SMG II 2 kW with a 12 V battery.
SCAN_SETTINGS: dict[int, int] = {
    300: 0,
    301: 2,
    307: 0,
    308: 1,
    309: 1,
    310: 1,
    320: 2300,
    321: 5000,
    322: 2,
    323: 165,
    324: 141,
    325: 135,
    326: 115,
    327: 115,
    329: 105,
    331: 3,
    332: 600,
    333: 30,
    334: 146,
    335: 60,
    336: 120,
    337: 30,
    341: 50,
    342: 60,
    343: 20,
    420: 1,
}


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(NAME)
    finally:
        logging.disable(logging.NOTSET)


def _word(value: int) -> int:
    return value & 0xFFFF


def _decode(registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{NAME}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def test_map_loads_and_names_are_unique() -> None:
    assert _load().get_registry_map(Registry_Type.HOLDING)
    names: list[str] = [row["variable_name"] for row in _rows()]
    assert all(names)
    assert len(names) == len(set(names))
    assert not (PROTOCOL_DIR / f"{NAME}.input_registry_map.csv").exists()


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{NAME}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_rtu"
    assert data["baud"] == 9600
    assert data["batch_size"] == 40
    assert data["address"] == 1
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is False
    assert data["send_coil_register"] is False
    assert data["send_discrete_register"] is False
    assert "byteorder" not in data, "this family uses the standard byte order"


def test_the_document_example_frame_decodes() -> None:
    """Document example: read from 202 for 3 registers, answer 08 FC 13 88 04 B0."""
    info: dict[str, int | float | str] = _decode(
        {202: 0x08FC, 203: 0x1388, 204: 0x04B0}
    )
    assert info["effective_mains_voltage"] == approx(230.0)
    assert info["mains_frequency"] == approx(50.0)
    assert info["average_mains_power"] == 1200


def test_state_values_use_the_documented_scales_and_signs() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            201: 3,
            205: 2301,
            206: 7,
            207: 4999,
            208: _word(-45),
            209: 0,
            210: 2299,
            211: 2,
            212: 5008,
            213: 5,
            214: 45,
            215: 137,
            216: _word(-193),
            217: _word(-264),
            219: 901,
            220: 29,
            223: 263,
            224: 262,
            225: 2,
            226: 25,
            227: _word(-3),
            229: 90,
            232: _word(-188),
            233: 0,
            234: 29,
        }
    )
    assert info["working_mode_desc"] == "Off-Grid"
    assert info["effective_inverter_voltage"] == approx(230.1)
    assert info["effective_inverter_current"] == approx(0.7)
    assert info["inverter_frequency"] == approx(49.99)
    assert info["average_inverter_power"] == -45, "negative means inverter input"
    assert info["output_effective_voltage"] == approx(229.9)
    assert info["output_frequency"] == approx(50.08)
    assert info["output_apparent_power"] == 45
    assert info["battery_average_voltage"] == approx(13.7)
    assert info["battery_average_current"] == approx(-19.3)
    assert info["battery_average_power"] == -264, "negative means discharging"
    assert info["pv_average_voltage"] == approx(90.1)
    assert info["pv_average_current"] == approx(2.9)
    assert info["pv_average_power"] == 263
    assert info["pv_charging_average_power"] == 262
    assert info["load_percentage"] == 2
    assert info["dcdc_temperature"] == 25
    assert info["inverter_temperature"] == -3
    assert info["battery_percentage"] == 90
    assert info["battery_average_current_2"] == approx(-18.8)
    assert info["pv_charging_average_current"] == approx(2.9)


def test_settings_block_from_a_real_2kw_unit() -> None:
    info: dict[str, int | float | str] = _decode(SCAN_SETTINGS)
    assert info["output_mode_desc"] == "Single"
    assert info["output_priority_desc"] == "PV-Battery-Utility (SBU)"
    assert info["energy_saving_mode_desc"] == "Disabled"
    assert info["overload_automatic_restart_desc"] == "Enabled"
    assert info["over_temperature_automatic_restart_desc"] == "Enabled"
    assert info["overload_transfer_to_bypass_enabled_desc"] == "Enabled"
    assert info["output_voltage"] == approx(230.0)
    assert info["output_frequency_setting"] == approx(50.0)
    assert info["battery_type_desc"] == "USER"
    assert info["battery_overvoltage_protection_point"] == approx(16.5)
    assert info["max_charging_voltage"] == approx(14.1)
    assert info["floating_charging_voltage"] == approx(13.5)
    assert info["battery_discharge_recovery_point_in_mains_mode"] == approx(11.5)
    assert info["battery_low_voltage_protection_point_in_mains_mode"] == approx(11.5)
    assert info["battery_low_voltage_protection_point_in_off_grid_mode"] == approx(10.5)
    assert info["battery_charging_priority_desc"] == "Only PV charging is allowed"
    assert info["maximum_charging_current"] == approx(60.0)
    assert info["maximum_mains_charging_current"] == approx(3.0)
    assert info["eq_charging_voltage"] == approx(14.6)
    assert info["bat_eq_time"] == 60
    assert info["eq_timeout_exit"] == 120
    assert info["two_eq_charging_intervals"] == 30
    assert info["soc_point_back_to_utility"] == 50
    assert info["soc_point_back_to_battery"] == 60
    assert info["low_dc_cut_off_soc"] == 20
    assert info["remote_switch_desc"] == "Remote turn-on"


def test_fault_and_warning_words_are_high_word_first_flags() -> None:
    fault: int = (1 << 0) | (1 << 6) | (1 << 26)
    warning: int = (1 << 1) | (1 << 10) | (1 << 18)
    info: dict[str, int | float | str] = _decode(
        {
            100: (fault >> 16) & 0xFFFF,
            101: fault & 0xFFFF,
            108: (warning >> 16) & 0xFFFF,
            109: warning & 0xFFFF,
        }
    )
    assert info["fault_code_desc"] == (
        "Over temperature of inverter module,Output over load,"
        "Parallel versions are incompatible"
    )
    assert info["warning_code_desc"] == (
        "Mains waveform abnormal,Overload,"
        "Battery voltage difference of parallel system is too large"
    )
    reserved: dict[str, int | float | str] = _decode(
        {100: 0, 101: (1 << 14) | (1 << 16), 108: 0, 109: 1 | (1 << 2)}
    )
    assert reserved["fault_code_desc"] == "", "reserved bits are not published"
    assert reserved["warning_code_desc"] == ""


def test_serial_number_is_one_twelve_register_block() -> None:
    text: bytes = b"SMG2KW0123456789ABCDEFGH"
    registers: dict[int, int] = {
        186 + index: int.from_bytes(text[2 * index : 2 * index + 2], "big")
        for index in range(12)
    }
    assert _decode(registers)["serial_number"] == "SMG2KW0123456789ABCDEFGH"


def test_static_registers_are_startup_rows_requested_exactly() -> None:
    settings: protocol_settings = _load()
    entries = startup_entries(settings, Registry_Type.HOLDING)
    assert {entry.variable_name for entry in entries} == {
        "serial_number",
        "rated_power",
    }
    assert plain_ranges(settings, Registry_Type.HOLDING, entries) == [
        (186, 12),
        (643, 1),
    ], "the serial number is read as one whole block, as the document requires"
    assert {
        row["variable_name"] for row in _rows() if row["read_interval"] == "startup"
    } == {"serial_number", "rated_power"}


def test_no_row_needs_an_adjustment() -> None:
    assert not any(row["adjustments"] for row in _rows())


def test_writable_flags_and_intervals() -> None:
    rows: list[dict[str, str]] = _rows()
    by_name: dict[str, dict[str, str]] = {row["variable_name"]: row for row in rows}
    assert by_name["exit_fault_mode"]["writable"] == "WO"
    for row in rows:
        register: int = int(row["register"].split("~")[0])
        if 300 <= register <= 420:
            assert row["writable"] == "RW", row["variable_name"]
            assert row["read_interval"] == "6x", row["variable_name"]
        elif register < 300 or register == 643:
            assert row["writable"] == "R", row["variable_name"]
    assert {
        by_name[name]["read_interval"]
        for name in ("working_mode", "battery_percentage", "fault_code")
    } == {""}


def test_polling_never_reads_registers_the_document_reserves() -> None:
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 50000, init=True
    )
    assert (201, 17) in ranges
    assert (320, 8) in ranges
    reserved: list[tuple[int, int]] = [
        (102, 107),
        (198, 200),
        (218, 218),
        (221, 222),
        (228, 228),
        (230, 231),
        (304, 304),
        (311, 312),
        (314, 319),
        (328, 328),
        (330, 330),
        (338, 340),
        (407, 419),
        (421, 425),
    ]
    for start, count in ranges:
        for first, last in reserved:
            assert not (start <= last and first <= start + count - 1), (
                f"{start}+{count} spans the reserved block {first}-{last}"
            )
    assert not any(start == 426 for start, _ in ranges), (
        "the exit-fault command is write-only"
    )
