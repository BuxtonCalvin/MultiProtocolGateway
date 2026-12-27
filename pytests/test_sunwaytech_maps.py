# Description: The Sunways hybrid inverter map decodes high-word-first 32-bit values, scaled units, packed bytes and the fault flag tables.
# File: test_sunwaytech_maps.py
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
The Sunways hybrid inverter uses the "Hybrid Inverter EMS Protocol" register document: 32-bit values put the high word in
the first register, the accuracy column is a divisor, and the table is abbreviated, so the gaps between documented
registers are declared unreadable.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import cast

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL: str = "sunwaytech_inverters"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "sunwaytech"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(PROTOCOL)
    finally:
        logging.disable(logging.NOTSET)


def _decode(registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{PROTOCOL}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def test_signed_32_bit_values_are_high_word_first() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            10994: 0xFFFF,
            10995: 0xFF9C,
            40258: 0xFFFF,
            40259: 0xFC18,
            11002: 0x0001,
            11003: 0x0002,
        }
    )
    assert info["grid_power_a"] == -100
    assert info["battery_power"] == -1000
    assert info["grid_energy_feed_in"] == approx(655.38)


def test_scaled_values_follow_the_accuracy_divisor() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            11009: 2310,
            11010: 65,
            11015: 4998,
            11038: 6001,
            11032: (-50) & 0xFFFF,
            40255: (-35) & 0xFFFF,
            43000: 8765,
            43013: 3345,
            41000: 123,
        }
    )
    assert info["grid_voltage_a"] == approx(231.0)
    assert info["grid_current_a"] == approx(6.5)
    assert info["grid_frequency"] == approx(49.98)
    assert info["pv1_voltage"] == approx(600.1)
    assert info["temperature_1"] == approx(-5.0)
    assert info["battery_current"] == approx(-3.5)
    assert info["battery_soc"] == approx(87.65)
    assert info["battery_cell_voltage_max"] == approx(3.345)
    assert info["grid_energy_feed_in_today"] == approx(12.3)


def test_identity_clock_and_status_tables() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            10000: 0x5354,
            10001: 0x3132,
            10002: 0x3334,
            10003: 0x3536,
            10008: (30 << 8) | 3,
            10100: (26 << 8) | 11,
            10101: (30 << 8) | 9,
            10102: (5 << 8) | 7,
            10105: 2,
            40256: 1,
        }
    )
    assert info["inverter_serial_number"] == "ST123456"
    assert info["equipment_type_desc"] == "Three phase hybrid"
    assert info["equipment_model"] == 3
    assert info["clock_year"] == 2026
    assert info["clock_month"] == 11
    assert info["clock_day"] == 30
    assert info["clock_second"] == 7
    assert info["inverter_status_desc"] == "On-grid"
    assert info["battery_mode_desc"] == "Charging"


def test_fault_and_bms_flags() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            10112: 0,
            10113: (1 << 0) | (1 << 8),
            10114: 0,
            10115: 1 << 5,
            18000: 0,
            18001: 1 << 2,
            43016: 0,
            43017: 1 << 4,
            43018: 0,
            43019: (1 << 1) | (1 << 14),
        }
    )
    assert info["inverter_fault_1_desc"] == "Mains lost,Inverter over temperature"
    assert info["inverter_fault_2_desc"] == "Relay check fail"
    assert info["arm_fault_1_desc"] == "Meter communication fault"
    assert info["bms_error_code_desc"] == "Cells damage fault"
    assert (
        info["bms_warning_code_desc"]
        == "Cells high voltage warning,Ambient over temperature warning"
    )


def test_settings_decode_and_schedule_period_stride() -> None:
    info: dict[str, int | float | str] = _decode(
        {50000: 258, 53007: 1, 53012: 0x0A1E, 53014: 2, 53026: 0x1700}
    )
    assert info["working_mode_desc"] == "Economic"
    assert info["schedule_1_mode_desc"] == "Charge"
    assert info["schedule_1_start_time"] == 0x0A1E
    assert info["schedule_2_mode_desc"] == "Discharge"
    assert info["schedule_3_start_time"] == 0x1700


def test_static_registers_are_startup_rows() -> None:
    names: set[str] = {
        e.variable_name for e in startup_entries(_load(), Registry_Type.HOLDING)
    }
    assert {
        "inverter_serial_number",
        "equipment_type",
        "equipment_model",
        "firmware_version",
        "battery_type",
        "battery_strings",
        "bms_hardware_version",
    } <= names
    assert {"grid_power", "battery_soc", "pv1_voltage"}.isdisjoint(names)


def test_writable_rows_are_whole_registers_and_commands_are_write_only() -> None:
    rows: list[dict[str, str]] = _rows()
    assert {row["writable"] for row in rows} == {"R", "RW", "WO"}
    for row in rows:
        if row["writable"] in ("RW", "WO"):
            assert "." not in row["register"] and "_" not in row["register"], (
                "packed or multi-word values cannot be written one part at a time"
            )
            assert row["ha_entity_category"] == "config"
    write_only: list[str] = [
        row["variable_name"] for row in rows if row["writable"] == "WO"
    ]
    assert write_only == ["off_grid_function_switch", "clear_off_grid_overload"]


def test_requests_never_span_undocumented_gaps() -> None:
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 60000, init=True
    )
    unreadable: list[tuple[int, int]] = settings.unreadable_registers[
        Registry_Type.HOLDING
    ]
    for start, count in ranges:
        for low, high in unreadable:
            assert not (start <= high and start + count - 1 >= low)
    assert (11000, 24) in ranges


def test_json_declares_the_documented_serial_settings() -> None:
    settings: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert settings["baud"] == 9600
    assert settings["send_holding_register"] is True
    unreadable: dict[str, list[str]] = cast(
        "dict[str, list[str]]", settings["unreadable_registers"]
    )
    assert "10004-10007" in unreadable["holding"]
