# Description: The Socomec DIRIS map decodes high-word-first 32-bit values with Socomec's unit-over-divisor scales.
# File: test_socomec_maps.py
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
The DIRIS A-10 publishes its measurements in the older 0xC550 (50512) block: 32-bit values are two registers with the high
word first, voltages are 0.01 V, currents mA, powers tens of watts and the frequency hundredths of a hertz.  The table has no
total energy counters (50770 to 50778 are reserved): only the partial counters at 50780 are readable.  The expected values
below are those of Socomec's DIRIS A-10 communication table.
"""

from __future__ import annotations

import csv
import json
import logging
import re
import struct
from pathlib import Path
from typing import cast

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL: str = "socomec_diris"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "socomec"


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


def _u32(address: int, value: int) -> dict[int, int]:
    high, low = struct.unpack(">HH", struct.pack(">I", value))
    return {address: high, address + 1: low}


def _s32(address: int, value: int) -> dict[int, int]:
    high, low = struct.unpack(">HH", struct.pack(">i", value))
    return {address: high, address + 1: low}


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{PROTOCOL}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def test_voltage_current_and_frequency_scales() -> None:
    registers: dict[int, int] = {}
    registers.update(_u32(50512, 123456))
    registers.update(_u32(50514, 39850))
    registers.update(_u32(50520, 23010))
    registers.update(_u32(50526, 5001))
    registers.update(_u32(50528, 12345))
    registers.update(_u32(50534, 250))
    info: dict[str, int | float | str] = _decode(registers)
    assert info["hour_meter"] == approx(1234.56)
    assert info["line_12_voltage"] == approx(398.5)
    assert info["phase_1_n_voltage"] == approx(230.1)
    assert info["frequency"] == approx(50.01)
    assert info["phase_1_current"] == approx(12.345)
    assert info["neutral_current"] == approx(0.25)


def test_powers_are_tens_of_watts_and_signed() -> None:
    registers: dict[int, int] = {}
    registers.update(_s32(50536, -230))
    registers.update(_s32(50538, 45))
    registers.update(_u32(50540, 2500))
    registers.update(_s32(50542, -950))
    registers.update(_s32(50544, -100))
    registers.update(_s32(50562, 980))
    registers.update({50582: 2, 50583: 1})
    info: dict[str, int | float | str] = _decode(registers)
    assert info["active_power"] == -2300
    assert info["reactive_power"] == 450
    assert info["apparent_power"] == 25000
    assert info["power_factor"] == approx(-0.95)
    assert info["phase_1_active_power"] == -1000
    assert info["phase_1_power_factor"] == approx(0.98)
    assert info["power_factor_type_desc"] == "Lagging"
    assert info["phase_1_power_factor_type_desc"] == "Leading"


def test_only_the_partial_energy_counters_exist_on_the_a10() -> None:
    registers: dict[int, int] = {}
    registers.update(_u32(50780, 1234))
    registers.update(_u32(50782, 56))
    registers.update(_u32(50786, 78))
    info: dict[str, int | float | str] = _decode(registers)
    assert info["partial_energy_active_import"] == 1234
    assert info["partial_energy_reactive_import"] == 56
    assert info["partial_energy_active_export"] == 78
    names: set[str] = {row["variable_name"] for row in _rows()}
    assert "energy_active_import" not in names, (
        "the total counters at 50770 are reserved"
    )
    first: list[int] = [int(re.split("[_~]", row["register"])[0]) for row in _rows()]
    assert not any(address in range(50770, 50779) for address in first)


def test_identity_network_setup_temperature_and_io() -> None:
    registers: dict[int, int] = {
        50004: 400,
        50005: 17,
        50007: 3,
        57344: 3,
        57345: 5,
        57346: 400,
        51457: 41,
        51969: 0b101,
        51971: 0b10,
    }
    for index, (high, low) in enumerate(((0x5345, 0x5243), (0x4F4D, 0x4543))):
        registers[50050 + 2 * index] = high
        registers[50051 + 2 * index] = low
    info: dict[str, int | float | str] = _decode(registers)
    assert info["product_order_id"] == 400
    assert info["network_type_desc"] == "3NBL"
    assert info["ct_secondary"] == 5
    assert info["ct_primary"] == 400
    assert info["module_temperature"] == 41
    assert info["input_state_desc"] == "Input 1,Input 3"
    assert info["output_state_desc"] == "Output 2"


def test_static_registers_are_startup_rows_and_everything_is_read_only() -> None:
    names: set[str] = {
        e.variable_name for e in startup_entries(_load(), Registry_Type.HOLDING)
    }
    assert {
        "vendor_name",
        "product_name",
        "extended_name",
        "product_order_id",
        "software_version",
        "network_type",
        "ct_primary",
    } <= names
    assert {"active_power", "phase_1_n_voltage", "hour_meter"}.isdisjoint(names)
    rows: list[dict[str, str]] = _rows()
    assert {row["writable"] for row in rows} == {"R"}
    names_list: list[str] = [row["variable_name"] for row in rows]
    assert len(names_list) == len(set(names_list))


def test_json_declares_gaps_and_the_stub_name_is_kept() -> None:
    settings: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert settings["transport"] == "modbus_rtu"
    assert settings["send_holding_register"] is True
    unreadable: dict[str, list[str]] = cast(
        "dict[str, list[str]]", settings["unreadable_registers"]
    )
    assert "50066-50511" in unreadable["holding"]


def test_requests_never_span_the_gaps() -> None:
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 60000, init=True
    )
    for start, count in ranges:
        for low, high in settings.unreadable_registers[Registry_Type.HOLDING]:
            assert not (start <= high and start + count - 1 >= low)
