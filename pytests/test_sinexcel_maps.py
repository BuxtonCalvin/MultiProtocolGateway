# Description: The Sinexcel Isuna map decodes the community-derived float registers and reads the identity rows once per connection.
# File: test_sinexcel_maps.py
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
Sinexcel does not publish the Isuna register document.  The map holds the thirteen rows that a community guide for the
FEB PowerX (a probable rebadged Isuna) reports as working: IEEE 754 floats, high word first, so no endian adjustment is
needed.  The protocol version and phase type are read once per connection.  The values below come from that guide's
example, where the battery state of charge reads 0x4290 0x0000, which is 72.0.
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

PROTOCOL: str = "sinexcel_isuna"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "sinexcel"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(PROTOCOL)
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
    with (PROTOCOL_DIR / f"{PROTOCOL}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def test_map_loads_and_names_are_unique() -> None:
    assert _load().get_registry_map(Registry_Type.HOLDING)
    rows: list[dict[str, str]] = _rows()
    names: list[str] = [row["variable_name"] for row in rows]
    assert len(rows) == 13
    assert len(names) == len(set(names))
    assert not (PROTOCOL_DIR / f"{PROTOCOL}.input_registry_map.csv").exists()


def test_protocol_defaults_match_the_documented_rs485_settings() -> None:
    descriptor: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert descriptor["transport"] == "modbus_rtu"
    assert descriptor["baud"] == 115200
    assert descriptor["address"] == 1


def test_floats_decode_high_word_first_without_adjustments() -> None:
    settings: protocol_settings = _load()
    registers: dict[int, int] = _floats(
        {
            4626: 72.0,
            45318: 45.5,
            4720: 3.25,
            4722: -1.5,
            4724: 0.8,
            4726: 0.2,
            4708: 12.5,
            4700: 1234.5,
        }
    )
    assert registers[4626] == 0x4290
    assert registers[4627] == 0
    info: dict[str, int | float | str] = settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )
    assert info["battery_soc"] == approx(72.0)
    assert info["battery_1_soc"] == approx(45.5)
    assert info["pv_power"] == approx(3.25)
    assert info["battery_power"] == approx(-1.5), "floats carry their own sign"
    assert info["load_power"] == approx(0.8)
    assert info["grid_power"] == approx(0.2)
    assert info["pv_energy_today"] == approx(12.5)
    assert info["pv_energy_total"] == approx(1234.5)
    assert not any(row["adjustments"] for row in _rows()), "no row needs an adjustment"


def test_identity_rows_are_startup_rows_and_decode() -> None:
    settings: protocol_settings = _load()
    names: set[str] = {
        e.variable_name for e in startup_entries(settings, Registry_Type.HOLDING)
    }
    assert names == {"protocol_version", "inverter_phase_type"}
    info: dict[str, int | float | str] = settings.process_registery(
        {8192: 0x0681, 8198: 1}, settings.get_registry_map(Registry_Type.HOLDING)
    )
    assert info["protocol_version"] == 0x0681
    assert info["inverter_phase_type"] == 1
    assert info["inverter_phase_type_desc"] == "Single phase"


def test_live_rows_are_polled_and_startup_rows_are_not() -> None:
    settings: protocol_settings = _load()
    polled: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 50000, init=True
    )
    starts: set[int] = {start for start, _ in polled}
    assert {4626, 45318} <= starts
    assert all(not (8192 <= start <= 8198) for start, _ in polled)
    assert all(row["writable"] == "R" for row in _rows()), "no controls are known"
