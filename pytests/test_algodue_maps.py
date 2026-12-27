# Description: The Algodue UPM209 map reads IEEE floats high word first and keeps ENH-only registers off by default.
# File: test_algodue_maps.py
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
The UPM209 publishes every reading twice: as a scaled integer from 0x0000 and as an IEEE float from 0x1000 in V, A, W,
var, VA and Wh.  The map uses the floats, which are big-endian with the high word first, so no endian adjustment is
needed.  Demand, maximum, minimum and harmonic values exist only on ENH instruments, so they are read disabled (RD).

The expected values below come from the UPM209 user manual (Ed2111) as transcribed in the nobrega8/mbmap-library map and
cross-checked against the jibrilsharafi/modbus-database table.
"""

from __future__ import annotations

import csv
import logging
import struct
from pathlib import Path

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "algodue"
NAME: str = "algodue_upm209"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(NAME)
    finally:
        logging.disable(logging.NOTSET)


def _floats(values: dict[int, float]) -> dict[int, int]:
    registers: dict[int, int] = {}
    for address, value in values.items():
        raw: bytes = struct.pack(">f", value)
        registers[address] = int.from_bytes(raw[:2], "big")
        registers[address + 1] = int.from_bytes(raw[2:], "big")
    return registers


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{NAME}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _first_address(row: dict[str, str]) -> int:
    return int(row["register"].split("~")[0], 16)


def _is_optional(address: int) -> bool:
    return 0x1100 <= address < 0x1400 or 0x1500 <= address < 0x1700


def test_map_loads_and_names_are_unique() -> None:
    assert _load().get_registry_map(Registry_Type.HOLDING)
    names: list[str] = [row["variable_name"] for row in _rows()]
    assert len(names) == len(set(names))
    assert not (PROTOCOL_DIR / f"{NAME}.input_registry_map.csv").exists()


def test_floats_decode_high_word_first_without_adjustments() -> None:
    settings: protocol_settings = _load()
    registers: dict[int, int] = _floats(
        {0x1000: 230.5, 0x100E: 1.25, 0x101E: -1234.0, 0x105A: 50.0, 0x1030: 0.97}
    )
    info: dict[str, int | float | str] = settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )
    assert info["phase_1_n_voltage"] == approx(230.5)
    assert info["phase_1_current"] == approx(1.25)
    assert info["system_active_power"] == approx(-1234.0), "floats carry their own sign"
    assert info["frequency"] == approx(50.0)
    assert info["phase_1_power_factor"] == approx(0.97)
    assert not any(row["adjustments"] for row in _rows()), "no row needs an adjustment"


def test_energy_counters_are_published_in_kilo_units() -> None:
    settings: protocol_settings = _load()
    registers: dict[int, int] = _floats(
        {0x1400: 12345.0, 0x1412: 2000.0, 0x1448: 500.0}
    )
    info: dict[str, int | float | str] = settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )
    assert info["phase_1_imported_active_energy"] == approx(12.345)
    assert info["phase_1_imported_capacitive_apparent_energy"] == approx(2.0)
    assert info["phase_1_imported_capacitive_reactive_energy"] == approx(0.5)


def test_enh_only_blocks_are_read_disabled_and_not_polled() -> None:
    rows: list[dict[str, str]] = _rows()
    optional: list[dict[str, str]] = [
        r for r in rows if _is_optional(_first_address(r))
    ]
    assert len(optional) == 40 + 90 + 3 + 160
    assert {r["writable"] for r in optional} == {"RD"}
    settings: protocol_settings = _load()
    polled: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 0x2100, init=True
    )
    assert all(
        not (0x1100 <= start < 0x1400 or 0x1500 <= start < 0x1700)
        for start, _ in polled
    )
    assert polled[0][0] == 0x1000


def test_identity_and_setup_are_startup_rows() -> None:
    settings: protocol_settings = _load()
    names: set[str] = {
        e.variable_name for e in startup_entries(settings, Registry_Type.HOLDING)
    }
    assert {
        "serial_number",
        "firmware_release",
        "model",
        "communication_port",
        "modbus_address",
        "baud_rate",
        "wiring",
        "pt_primary",
    } <= names
    assert {"error_code", "clock", "phase_1_n_voltage"}.isdisjoint(names)
    assert all(r["writable"] in {"R", "RD"} for r in _rows()), (
        "setup writes would reset the energy counters"
    )


def test_instrument_decoding() -> None:
    settings: protocol_settings = _load()
    registers: dict[int, int] = {
        0x2000: 0x4141,
        0x2001: 0x3030,
        0x2002: 0x3132,
        0x2003: 0x3334,
        0x2004: 0x3536,
        0x2005: 0x3738,
        0x2006: 0,
        0x2007: 112,
        0x200A: 0,
        0x200B: 11,
        0x200C: 0,
        0x200D: 2,
        0x201D: 0x0005,
        0x2026: 0,
        0x2027: 1,
        0x2028: 0,
        0x2029: 6,
        0x203C: 0,
        0x203D: 3,
    }
    info: dict[str, int | float | str] = settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )
    assert info["serial_number"] == "AA0012345678"
    assert info["firmware_release"] == approx(1.12)
    assert info["model_desc"] == "80 A direct, ENH"
    assert info["communication_port_desc"] == "RS485 (Modbus RTU)"
    assert info["error_code_desc"] == "Wrong phase sequence,Date and time lost"
    assert info["baud_rate_desc"] == "9600"
    assert info["wiring_desc"] == "1 phase"
