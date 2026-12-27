# Description: The Zetara maps decode the SLPO battery warning bit pairs, packed dates and the AlphaESS Smile inverter layout.
# File: test_zetara_maps.py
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
Zetara has two protocols.  ``zetara_bms_slpo`` is the 48V SLPO series BMS RS-485 register table: 16-bit big-endian
registers, warning levels packed as two-bit fields, dates packed as one byte per field, and a 100-entry warning record.
``zetara_inspiration`` is the Inspiration-T hybrid inverter, a whitelabeled AlphaESS Smile that uses the AlphaESS Smile
protocol V1.45, so its rows match ``alphaess_smile_series``.

The expected values below come from the SLPO RS-485 protocol document and from the AlphaESS Smile register list.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "zetara"
BMS: str = "zetara_bms_slpo"
INVERTER: str = "zetara_inspiration"
ALPHAESS_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "alphaess"


def _load(name: str) -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(name)
    finally:
        logging.disable(logging.NOTSET)


def _decode(name: str, registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load(name)
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )


def _rows(directory: Path, name: str) -> list[dict[str, str]]:
    with (directory / f"{name}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def test_both_maps_load_with_unique_names_and_no_input_map() -> None:
    for name in (BMS, INVERTER):
        assert _load(name).get_registry_map(Registry_Type.HOLDING)
        assert not (PROTOCOL_DIR / f"{name}.input_registry_map.csv").exists()
    for name in (BMS, INVERTER):
        names: list[str] = [row["variable_name"] for row in _rows(PROTOCOL_DIR, name)]
        assert len(names) == len(set(names))


def test_bms_scaling_and_signs() -> None:
    registers: dict[int, int] = {
        3: 5320,
        4: -125 & 0xFFFF,
        5: 87,
        6: 100,
        7: 12,
        25: 312,
        26: -50 & 0xFFFF,
        36: 3300,
    }
    for cell in range(1, 17):
        registers[8 + cell] = 3300 + cell
    info: dict[str, int | float | str] = _decode(BMS, registers)
    assert info["voltage"] == approx(53.2)
    assert info["current"] == approx(-12.5)
    assert info["state_of_charge"] == 87
    assert info["state_of_health"] == 100
    assert info["cycle_count"] == 12
    assert info["cell_1_voltage"] == approx(3.301)
    assert info["cell_16_voltage"] == approx(3.316)
    assert info["heatsink_temperature"] == approx(31.2)
    assert info["temperature_1"] == approx(-5.0)
    assert info["vp_voltage"] == approx(3.3)


def test_warning_word_is_split_into_two_bit_levels() -> None:
    word: int = (
        (3 << 0)  # restrictor fault
        | (1 << 2)  # short circuit warning
        | (2 << 4)  # over temperature fault
        | (0 << 6)
        | (1 << 8)  # charge over current warning
        | (0 << 10)
        | (2 << 12)  # cell over voltage fault
        | (1 << 14)  # cell under voltage warning
    )
    info: dict[str, int | float | str] = _decode(BMS, {1: word})
    assert info["restrictor_status_desc"] == "Fault"
    assert info["short_circuit_protection_desc"] == "Warning"
    assert info["over_temperature_warning_desc"] == "Fault"
    assert info["low_temperature_warning_desc"] == "No warning"
    assert info["charge_over_current_warning_desc"] == "Warning"
    assert info["discharge_over_current_warning_desc"] == "No warning"
    assert info["cell_over_voltage_warning_desc"] == "Fault"
    assert info["cell_under_voltage_warning_desc"] == "Warning"


def test_running_status_and_temperature_status_bits() -> None:
    info: dict[str, int | float | str] = _decode(
        BMS, {2: 0b1011, 33: (1 << 0) | (2 << 4), 34: (2 << 8)}
    )
    assert info["system_status_desc"] == "Charging"
    assert info["charge_switch_status_desc"] == "Open"
    assert info["discharge_switch_status_desc"] == "Closed"
    assert info["over_temperature_status_heatsink_desc"] == "Warning"
    assert info["over_temperature_status_battery_2_desc"] == "Fault"
    assert info["low_temperature_status_battery_4_desc"] == "Fault"
    assert info["low_temperature_status_heatsink_desc"] == "No warning"


def test_device_information_registers() -> None:
    registers: dict[int, int] = {
        5000: 0x1234,
        5001: 0x5678,
        5002: 0x9012,
        5003: 0x3456,
        5004: 5120,
        5005: 1000,
        5006: 1000,
        5007: (1 << 8) | (1 << 10),
        5008: 3200,
        5017: (26 << 8) | 11,
        5018: (30 << 8) | 9,
        5019: (5 << 8) | 7,
    }
    info: dict[str, int | float | str] = _decode(BMS, registers)
    assert info["device_id"] == "1234567890123456"
    assert info["rated_voltage"] == approx(51.2)
    assert info["rated_current"] == approx(100.0)
    assert info["rated_capacity"] == approx(100.0)
    assert info["rated_cell_voltage"] == approx(3.2)
    assert info["function_support_desc"] == "Wi-Fi AP,Bluetooth LE"
    assert info["build_year"] == 2026
    assert info["build_month"] == 11
    assert info["build_day"] == 30
    assert info["build_hour"] == 9
    assert info["build_minute"] == 5
    assert info["build_second"] == 7


def test_bms_static_registers_are_startup_rows() -> None:
    settings: protocol_settings = _load(BMS)
    names: set[str] = {
        e.variable_name for e in startup_entries(settings, Registry_Type.HOLDING)
    }
    assert {
        "cell_count",
        "device_id",
        "rated_voltage",
        "rated_capacity",
        "function_support",
        "rs485_address",
        "master_version",
        "build_year",
    } <= names
    assert {"voltage", "current", "state_of_charge", "cell_1_voltage"}.isdisjoint(names)
    rows: list[dict[str, str]] = _rows(PROTOCOL_DIR, BMS)
    assert {row["writable"] for row in rows} <= {"R", "RW", "RD"}
    assert [row["variable_name"] for row in rows if row["writable"] == "RW"] == [
        "rs485_address"
    ], "the packed clock bytes cannot be written one at a time"


def test_warning_record_block_is_declared_and_read_disabled() -> None:
    block: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{BMS}.json").read_text(encoding="utf-8")
    )["record_blocks"]["warning_record"]
    assert block == {
        "registry": "holding",
        "address": 1001,
        "records": 100,
        "words": 5,
        "address_step": 5,
    }
    record_rows: list[dict[str, str]] = [
        row for row in _rows(PROTOCOL_DIR, BMS) if "{i}" in row["register"]
    ]
    assert len(record_rows) == 8
    assert {row["writable"] for row in record_rows} == {"RD"}
    assert {row["read_interval"] for row in record_rows} == {"startup"}


def test_warning_record_types_cover_appendix_three() -> None:
    types: dict[str, str] = json.loads(
        (PROTOCOL_DIR / f"{BMS}.json").read_text(encoding="utf-8")
    )["warning_record_types"]
    assert sorted(int(key) for key in types) == list(range(64))
    assert types["5"] == "Short circuit protection level 1"
    assert types["13"] == "Total undervoltage"
    assert types["63"] == "Other faults"


def test_polling_reads_only_the_documented_realtime_block() -> None:
    settings: protocol_settings = _load(BMS)
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 10000, init=True
    )
    assert ranges[0] == (1, 36), "registers 0 and 37-63 are reserved and not read"
    assert not any(5000 <= start < 5020 for start, _ in ranges)


def test_inverter_rows_match_the_alphaess_smile_map() -> None:
    zetara: list[dict[str, str]] = _rows(PROTOCOL_DIR, INVERTER)
    alphaess: list[dict[str, str]] = _rows(ALPHAESS_DIR, "alphaess_smile_series")
    assert zetara == alphaess
    for key in (
        "battery_relay_status_codes",
        "battery_type_codes",
        "inverter_work_mode_codes",
        "dispatch_start_codes",
        "dispatch_mode_codes",
    ):
        assert (
            json.loads((PROTOCOL_DIR / f"{INVERTER}.json").read_text(encoding="utf-8"))[
                key
            ]
            == json.loads(
                (ALPHAESS_DIR / "alphaess_smile_series.json").read_text(
                    encoding="utf-8"
                )
            )[key]
        )


def test_inverter_decodes_big_endian_32_bit_and_dispatch_offset() -> None:
    registers: dict[int, int] = {
        0x21: 0xFFFF,
        0x22: (-1500) & 0xFFFF,
        0x881: 0,
        0x882: 32000 + 2500,
        0x885: 2,
        0x440: 1,
    }
    info: dict[str, int | float | str] = _decode(INVERTER, registers)
    assert info["grid_power"] == -1500
    assert info["dispatch_active_power"] == 2500
    assert info["dispatch_mode_desc"] == "SOC control"
    assert info["inverter_work_mode_desc"] == "Online"
