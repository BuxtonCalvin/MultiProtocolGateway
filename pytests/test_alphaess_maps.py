# Description: The AlphaESS SMILE map decodes big-endian 32-bit values, signed battery values and the dispatch offset.
# File: test_alphaess_maps.py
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
AlphaESS SMILE household inverters expose everything as holding registers.  32-bit values are two registers with the
high word first, so no endian adjustment is needed.  The only adjustment is the dispatch power, which the vendor stores
with a 32000 offset.

The expected values below come from the AlphaESS household register list as transcribed for ioBroker and as implemented
and field-tested in the mike1703/alpha-ess-modbus library.
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "alphaess"
NAME: str = "alphaess_smile_series"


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


def test_map_loads_and_names_are_unique() -> None:
    assert _load().get_registry_map(Registry_Type.HOLDING)
    names: list[str] = [row["variable_name"] for row in _rows()]
    assert len(names) == len(set(names))
    assert not (PROTOCOL_DIR / f"{NAME}.input_registry_map.csv").exists()


def test_32_bit_values_are_high_word_first_and_signed_where_needed() -> None:
    registers: dict[int, int] = {}
    _put(registers, 0x21, -1500, words=2)
    _put(registers, 0x10, 123456, words=2)
    _put(registers, 0x120, 4321, words=2)
    _put(registers, 0x40C, 2500, words=2)
    _put(registers, 0x41F, 3100, words=2)
    info: dict[str, int | float | str] = _decode(registers)
    assert info["grid_power"] == -1500
    assert info["grid_energy_feed_in"] == approx(1234.56)
    assert info["battery_energy_charge"] == approx(432.1)
    assert info["inverter_power"] == 2500
    assert info["pv1_power"] == 3100


def test_scaling_and_signs() -> None:
    registers: dict[int, int] = {}
    for address, value in {
        0x14: 2301,
        0x17: -5,
        0x1A: 5002,
        0x100: 512,
        0x101: -20,
        0x102: 875,
        0x126: -1000,
        0x435: -10,
    }.items():
        _put(registers, address, value)
    info: dict[str, int | float | str] = _decode(registers)
    assert info["grid_voltage_a"] == approx(230.1)
    assert info["grid_current_a"] == approx(-0.5)
    assert info["grid_frequency"] == approx(50.02)
    assert info["battery_voltage"] == approx(51.2)
    assert info["battery_current"] == approx(-2.0)
    assert info["battery_soc"] == approx(87.5)
    assert info["battery_power"] == -1000
    assert info["inverter_temperature"] == approx(-1.0)


def test_dispatch_power_offset_and_soc_scale() -> None:
    registers: dict[int, int] = {}
    _put(registers, 0x881, 32000 + 2500, words=2)
    _put(registers, 0x885, 2)
    _put(registers, 0x886, 250)
    _put(registers, 0x887, 3600, words=2)
    _put(registers, 0x880, 1)
    info: dict[str, int | float | str] = _decode(registers)
    assert info["dispatch_active_power"] == 2500, "above the 32000 offset is discharge"
    assert info["dispatch_mode_desc"] == "SOC control"
    assert info["dispatch_soc"] == approx(100.0)
    assert info["dispatch_time"] == 3600
    assert info["dispatch_start_desc"] == "Start"
    adjustments: list[str] = [
        row["adjustments"] for row in _rows() if row["adjustments"]
    ]
    assert adjustments == ['{"Offset": -32000}'], (
        "the dispatch power is the only adjusted register"
    )


def test_enum_descriptions() -> None:
    registers: dict[int, int] = {}
    _put(registers, 0x440, 1)
    _put(registers, 0x104, 2)
    info: dict[str, int | float | str] = _decode(registers)
    assert info["inverter_work_mode_desc"] == "Online"
    assert info["battery_relay_status_desc"] == "Charge relay closed"


def test_static_registers_are_startup_rows_and_optional_blocks_are_disabled() -> None:
    settings: protocol_settings = _load()
    names: set[str] = {
        e.variable_name for e in startup_entries(settings, Registry_Type.HOLDING)
    }
    assert {
        "inverter_serial_number",
        "inverter_master_software_version",
        "ems_serial_number",
        "battery_capacity",
        "battery_type",
        "battery_module_count",
        "pv_capacity_storage",
        "grid_meter_ct_rate",
    } <= names
    assert {"grid_power", "battery_soc", "pv1_power"}.isdisjoint(names)
    pv_meter: list[dict[str, str]] = [
        row for row in _rows() if row["variable_name"].startswith("pv_meter_")
    ]
    assert pv_meter
    assert {row["writable"] for row in pv_meter} == {"RD"}
    assert {row["writable"] for row in _rows()} <= {"R", "RD"}, (
        "dispatch and limits are written elsewhere"
    )


def test_polling_stays_inside_documented_blocks() -> None:
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 3000, init=True
    )
    assert ranges[0] == (0x10, 19)
    assert (0x100, 19) in ranges
    assert not any(0x90 <= start < 0xA2 for start, _ in ranges), (
        "the optional PV meter block is not read"
    )
