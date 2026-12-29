# Description: The Chint DDSU666 map reads float32 values high word first and never reads across undocumented registers.
# File: test_chint_maps.py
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
The DDSU666 publishes IEEE float32 values, high word first, from the printed hex address (0x2000 is 8192 on the wire).
Power is in kW and kvar and energy in kWh.  The manual lists the energy registers only at 0x4000 and 0x400A, so the
protocol file reads every value as its own two-register request.

The expected values come from Chint's DDSU666 operation manual (ZTY0.464.1224, Table 9) and the helixzz/ha-modbus-powermeter
integration, which decodes the same registers.
"""

from __future__ import annotations

import csv
import json
import logging
import struct
from pathlib import Path

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "chint"
NAME: str = "chint_ddsu666"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(NAME)
    finally:
        logging.disable(logging.NOTSET)


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{NAME}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _put_float(registers: dict[int, int], address: int, value: float) -> None:
    raw: bytes = struct.pack(">f", value)
    registers[address] = int.from_bytes(raw[:2], "big")
    registers[address + 1] = int.from_bytes(raw[2:], "big")


def test_map_loads_and_names_are_unique() -> None:
    assert _load().get_registry_map(Registry_Type.HOLDING)
    names: list[str] = [row["variable_name"] for row in _rows()]
    assert len(names) == len(set(names))
    assert not any(row["adjustments"] for row in _rows()), "no row needs an adjustment"
    assert {row["register"] for row in _rows() if row["data_type"] == "FLOAT32"} == {
        "0x2000",
        "0x2002",
        "0x2004",
        "0x2006",
        "0x2008",
        "0x200A",
        "0x200E",
        "0x4000",
        "0x400A",
    }


def test_floats_decode_high_word_first_in_the_printed_units() -> None:
    settings: protocol_settings = _load()
    registers: dict[int, int] = {}
    for address, value in {
        0x2000: 230.4,
        0x2002: 5.0,
        0x2004: -1.1,
        0x2006: 0.2,
        0x200A: 0.98,
        0x200E: 50.0,
        0x4000: 1234.56,
        0x400A: 78.9,
    }.items():
        _put_float(registers, address, value)
    info: dict[str, int | float | str] = settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )
    assert info["voltage"] == approx(230.4)
    assert info["current"] == approx(5.0)
    assert info["active_power"] == approx(-1.1), "kW, signed; negative is export"
    assert info["reactive_power"] == approx(0.2)
    assert info["power_factor"] == approx(0.98)
    assert info["frequency"] == approx(50.0)
    assert info["active_energy_import"] == approx(1234.56)
    assert info["active_energy_export"] == approx(78.9)


def test_static_registers_are_startup_rows_with_code_tables() -> None:
    settings: protocol_settings = _load()
    assert {
        e.variable_name for e in startup_entries(settings, Registry_Type.HOLDING)
    } == {"revision", "protocol", "modbus_address", "meter_type", "baud_rate"}
    info: dict[str, int | float | str] = settings.process_registery(
        {0x0005: 2, 0x000C: 3, 0x0006: 11},
        settings.get_registry_map(Registry_Type.HOLDING),
    )
    assert info["protocol_desc"] == "Modbus-RTU"
    assert info["baud_rate_desc"] == "9600"
    assert info["modbus_address"] == 11
    assert {row["writable"] for row in _rows()} <= {"R", "RD"}


def test_every_value_is_its_own_two_register_read_and_the_unconfirmed_register_is_off() -> (
    None
):
    assert (
        json.loads((PROTOCOL_DIR / f"{NAME}.json").read_text(encoding="utf-8"))[
            "batch_size"
        ]
        == 2
    )
    settings: protocol_settings = _load()
    polled: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 20000, init=True
    )
    assert all(count == 2 for _, count in polled)
    assert (0x4000, 2) in polled and (0x400A, 2) in polled
    assert (0x2008, 2) not in polled, "apparent power is read disabled"
    assert {row["variable_name"] for row in _rows() if row["writable"] == "RD"} == {
        "apparent_power"
    }


def test_h_variant_uses_its_own_addresses() -> None:
    settings: protocol_settings = protocol_settings("chint_ddsu666_h")
    addresses: dict[str, int] = {
        entry.variable_name: entry.register
        for entry in settings.get_registry_map(Registry_Type.HOLDING)
    }
    assert addresses["meter_status"] == 0x07D1
    assert addresses["active_power"] == 0x2006
    assert addresses["power_factor"] == 0x2018
    assert addresses["frequency"] == 0x2020
    assert addresses["active_energy_export"] == 0x4014


def test_h_variant_reads_high_word_first_and_has_no_attribution() -> None:
    settings: protocol_settings = protocol_settings("chint_ddsu666_h")
    registers: dict[int, int] = {}
    _put_float(registers, 0x2006, -1.5)
    info: dict[str, int | float | str] = settings.process_registery(
        registers,
        [
            entry
            for entry in settings.get_registry_map(Registry_Type.HOLDING)
            if entry.variable_name == "active_power"
        ],
    )
    assert info["active_power"] == approx(-1.5)
    text: str = (PROTOCOL_DIR / "chint_ddsu666_h.holding_registry_map.csv").read_text(
        encoding="utf-8"
    )
    assert "qbs" not in text.lower()
