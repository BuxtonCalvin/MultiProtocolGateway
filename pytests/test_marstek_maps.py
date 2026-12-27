# Description: The Marstek Venus C map decodes high-word-first values, the EMS version adjustment and the startup identity rows.
# File: test_marstek_maps.py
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
The Marstek Venus C (generation 2 layout, shared with the Venus E v1/v2) exposes everything as holding registers with
decimal addresses.  32-bit and 64-bit values are high word first, so no endian adjustment is needed.  Two rows need an
adjustment: the EMS version, which carries one decimal from 1000 up, and the WiFi signal strength, which the register
holds as a magnitude (a -1 unit multiplier makes it negative dBm).

The expected values below come from the register layout implemented in the ViperRNMC/marstek_venus_modbus Home
Assistant integration (its e_v12 register set), cross-checked against the community Home Assistant Modbus packages.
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

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "marstek"
NAME: str = "marstek_venus_c"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(NAME)
    finally:
        logging.disable(logging.NOTSET)


def _put(
    registers: dict[int, int], address: int, value: int, *, words: int = 1
) -> None:
    value &= (1 << (16 * words)) - 1
    for index in range(words):
        registers[address + index] = (value >> (16 * (words - 1 - index))) & 0xFFFF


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


def _first_address(row: dict[str, str]) -> int:
    return int(row["register"].split("~")[0])


def test_map_loads_and_names_are_unique() -> None:
    assert _load().get_registry_map(Registry_Type.HOLDING)
    names: list[str] = [row["variable_name"] for row in _rows()]
    assert len(names) == len(set(names))
    assert not (PROTOCOL_DIR / f"{NAME}.input_registry_map.csv").exists()


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{NAME}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_rtu"
    assert data["baud"] == 115200
    assert data["batch_size"] == 40
    assert data["address"] == 1
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is False
    assert data["send_coil_register"] is False
    assert data["send_discrete_register"] is False


def test_32_bit_and_64_bit_values_are_high_word_first() -> None:
    registers: dict[int, int] = {}
    _put(registers, 32102, -1500, words=2)
    _put(registers, 32202, 800, words=2)
    _put(registers, 32302, -300, words=2)
    _put(registers, 33000, 123456, words=2)
    _put(registers, 33002, 654321, words=2)
    _put(registers, 36000, 0x00010002, words=2)
    _put(registers, 36100, (1 << 40) | 5, words=4)
    info: dict[str, int | float | str] = _decode(registers)
    assert info["battery_power"] == -1500
    assert info["ac_power"] == 800
    assert info["ac_offgrid_power"] == -300
    assert info["total_charging_energy"] == approx(1234.56)
    assert info["total_discharging_energy"] == approx(6543.21)
    assert info["alarm_status"] == 0x00010002
    assert info["fault_status"] == (1 << 40) | 5


def test_scaling_and_signs() -> None:
    registers: dict[int, int] = {}
    for address, value in {
        32100: 5127,
        32101: -250,
        32104: 87,
        32105: 5120,
        32200: 2301,
        32201: -45,
        32204: 5002,
        32300: 2298,
        32301: 120,
        35000: 312,
        35001: -15,
        35010: 28,
        35011: -3,
        37007: 3351,
        37008: 3342,
    }.items():
        _put(registers, address, value)
    info: dict[str, int | float | str] = _decode(registers)
    assert info["battery_voltage"] == approx(51.27)
    assert info["battery_current"] == approx(-2.5)
    assert info["battery_soc"] == 87
    assert info["battery_total_energy"] == approx(5.12)
    assert info["ac_voltage"] == approx(230.1)
    assert info["ac_current"] == approx(-0.45)
    assert info["ac_frequency"] == approx(50.02)
    assert info["ac_offgrid_voltage"] == approx(229.8)
    assert info["ac_offgrid_current"] == approx(1.2)
    assert info["internal_temperature"] == approx(31.2)
    assert info["internal_mos1_temperature"] == approx(-1.5)
    assert info["max_cell_temperature"] == 28
    assert info["min_cell_temperature"] == -3
    assert info["max_cell_voltage"] == approx(3.351)
    assert info["min_cell_voltage"] == approx(3.342)


def test_ems_version_carries_one_decimal_from_1000_up() -> None:
    expected: dict[int, int | float] = {0: 0, 999: 999, 1000: 100, 1476: 147.6}
    for raw, published in expected.items():
        registers: dict[int, int] = {}
        _put(registers, 31101, raw)
        info: dict[str, int | float | str] = _decode(registers)
        assert info["ems_version"] == approx(published), raw


def test_wifi_signal_strength_is_published_as_negative_dbm() -> None:
    registers: dict[int, int] = {}
    _put(registers, 30303, 62)
    assert _decode(registers)["wifi_signal_strength"] == -62


def test_adjusted_rows_are_exactly_the_ems_version() -> None:
    adjusted: list[str] = [
        row["variable_name"] for row in _rows() if row["adjustments"]
    ]
    assert adjusted == ["ems_version"], "only the EMS version needs an adjustment"
    multiplied: list[str] = [
        row["variable_name"] for row in _rows() if row["unit"].startswith("-")
    ]
    assert multiplied == ["wifi_signal_strength"]


def test_enum_and_flag_descriptions() -> None:
    registers: dict[int, int] = {}
    _put(registers, 35100, 2)
    _put(registers, 30301, 3)
    _put(registers, 41200, 0)
    _put(registers, 42000, 21930)
    _put(registers, 42010, 2)
    _put(registers, 43000, 2)
    _put(registers, 44100, 5)
    _put(registers, 43100, 0b1100001)
    _put(registers, 43109, 1)
    info: dict[str, int | float | str] = _decode(registers)
    assert info["inverter_state_desc"] == "Charge"
    assert info["bluetooth_status_desc"] == "Active"
    assert info["backup_function_desc"] == "Enabled", "0 means the backup is on"
    assert info["rs485_control_mode_desc"] == "Enabled"
    assert info["force_mode_desc"] == "Discharge"
    assert info["user_work_mode_desc"] == "AI optimization"
    assert info["grid_standard_desc"] == "United Kingdom"
    assert info["schedule_1_days_desc"] == "Monday,Saturday,Sunday"
    assert info["schedule_2_enabled_desc"] == "Enabled"


def test_schedules_follow_the_five_register_stride() -> None:
    by_name: dict[str, int] = {
        row["variable_name"]: _first_address(row) for row in _rows()
    }
    fields: list[str] = ["days", "start", "end", "mode", "enabled"]
    for number in range(1, 7):
        for offset, field in enumerate(fields):
            assert (
                by_name[f"schedule_{number}_{field}"]
                == 43100 + 5 * (number - 1) + offset
            )


def test_static_registers_are_startup_rows() -> None:
    settings: protocol_settings = _load()
    names: set[str] = {
        e.variable_name for e in startup_entries(settings, Registry_Type.HOLDING)
    }
    assert {
        "device_name",
        "serial_number",
        "software_version",
        "ems_version",
        "bms_version",
        "ble_mac_address",
        "comm_module_firmware",
        "modbus_address",
    } <= names
    assert {
        "battery_soc",
        "battery_power",
        "ac_power",
        "force_mode",
        "total_charging_energy",
        "battery_total_energy",
    }.isdisjoint(names)
    startup_rows: set[str] = {
        row["variable_name"] for row in _rows() if row["read_interval"] == "startup"
    }
    assert plain_ranges(
        settings,
        Registry_Type.HOLDING,
        startup_entries(settings, Registry_Type.HOLDING),
    ) == [
        (30402, 6),
        (30800, 6),
        (31000, 10),
        (31100, 3),
        (31200, 10),
        (41100, 1),
    ], "each string is requested at exactly its own length"
    assert startup_rows == {
        "ble_mac_address",
        "comm_module_firmware",
        "device_name",
        "software_version",
        "ems_version",
        "bms_version",
        "serial_number",
        "modbus_address",
    }


def test_writable_flags_match_the_register_roles() -> None:
    writable: dict[str, str] = {
        row["variable_name"]: row["writable"] for row in _rows()
    }
    assert writable["reset_device"] == "WO"
    assert writable["factory_reset"] == "WO"
    assert writable["modbus_address"] == "R", "changing the address ends the link"
    for name in (
        "rs485_control_mode",
        "force_mode",
        "charge_to_soc",
        "set_charge_power",
        "set_discharge_power",
        "user_work_mode",
        "backup_function",
        "grid_standard",
        "max_charge_power",
        "max_discharge_power",
        "charging_cutoff_capacity",
        "discharging_cutoff_capacity",
    ):
        assert writable[name] == "RW", name
    telemetry: set[str] = {
        "battery_voltage",
        "battery_power",
        "ac_power",
        "inverter_state",
        "alarm_status",
        "fault_status",
        "total_charging_energy",
    }
    assert {writable[name] for name in telemetry} == {"R"}


def test_polling_never_reads_across_undocumented_registers() -> None:
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 50000, init=True
    )
    assert (32100, 6) in ranges
    assert (33000, 12) in ranges
    assert (35000, 3) in ranges
    assert (35010, 2) in ranges
    assert (42010, 2) in ranges
    for start, count in ranges:
        for first, last in (
            (35003, 35009),
            (41002, 41009),
            (42001, 42009),
            (42012, 42019),
        ):
            assert not (start <= last and first <= start + count - 1), (
                f"{start}+{count} spans the undocumented block {first}-{last}"
            )
    assert not any(start in (41000, 41001) for start, _ in ranges), (
        "the reset and factory reset commands are write-only and never polled"
    )
