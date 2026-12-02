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
The DIRIS A-10 and A-20 publish their transformer-affected metering block at 0xC550 (50512).  32-bit values put the high
word at the lower register, voltages are V / 100, currents A / 1000, and powers are written 'W / 0.1', so the register
holds tens of watts.
"""

from __future__ import annotations

import csv
import json
import logging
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
    info: dict[str, int | float | str] = _decode(registers)
    assert info["active_power"] == -2300
    assert info["reactive_power"] == 450
    assert info["apparent_power"] == 25000
    assert info["power_factor"] == approx(-0.95)
    assert info["phase_1_active_power"] == -1000
    assert info["phase_1_power_factor"] == approx(0.98)


def test_identity_and_network_type() -> None:
    registers: dict[int, int] = {
        50004: 400,
        50005: 17,
        50007: 3,
        50018: 1,
        50019: 2,
        36352: 3,
    }
    for index, (high, low) in enumerate(((0x5345, 0x5243), (0x4F4D, 0x4543))):
        registers[50050 + 2 * index] = high
        registers[50051 + 2 * index] = low
    info: dict[str, int | float | str] = _decode(registers)
    assert info["product_order_id"] == 400
    assert info["version_major"] == 1
    assert info["version_minor"] == 2
    assert info["network_type_desc"] == "3NBL"


def test_static_registers_are_startup_and_energies_are_read_disabled() -> None:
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
    } <= names
    assert {"active_power", "phase_1_n_voltage", "hour_meter"}.isdisjoint(names)
    rows: list[dict[str, str]] = _rows()
    disabled: list[str] = [
        row["variable_name"] for row in rows if row["writable"] == "RD"
    ]
    assert disabled == [
        "energy_active_import",
        "energy_reactive_import",
        "energy_active_export",
    ]
    assert {row["writable"] for row in rows} == {"R", "RD"}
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
    assert "50006" in unreadable["holding"]


def test_requests_never_span_the_gaps() -> None:
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 60000, init=True
    )
    for start, count in ranges:
        for low, high in settings.unreadable_registers[Registry_Type.HOLDING]:
            assert not (start <= high and start + count - 1 >= low)
