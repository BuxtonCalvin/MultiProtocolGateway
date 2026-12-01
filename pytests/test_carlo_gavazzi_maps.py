# Description: The Carlo Gavazzi EM300/ET300 and EM24-DIN maps decode low-word-first signed 32-bit values within read limits.
# File: test_carlo_gavazzi_maps.py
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
Carlo Gavazzi meters send signed 32-bit values least significant word first, with the most significant byte first inside
each word, so each uses the N_N+1 address form with the little_endian-CDAB adjustment.  Power factor and frequency are
single signed 16-bit registers.  The EM24-DIN answers at most 11 registers per request.

The expected values below come from Carlo Gavazzi's EM300/ET300 (v2 r17) and EM24-DIN PFA/PFB/X (v4 r0) communication
protocols as transcribed by EpiSensor: raw 2300 is 0x000008FC, sent as words 0x08FC, 0x0000, and reads 230.0 V.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "carlo"
EM300: str = "carlo_em300_et300"
EM24: str = "carlo_em24_din"
STUBS: tuple[str, ...] = ("carlo_em530_em540", "carlo_em111_et112", "carlo_em24_e1")


def _load(name: str) -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(name)
    finally:
        logging.disable(logging.NOTSET)


def _rows(name: str) -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{name}.input_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _put(registers: dict[int, int], address: int, value: int) -> None:
    value &= 0xFFFFFFFF
    registers[address] = value & 0xFFFF
    registers[address + 1] = value >> 16


def _decode(name: str, registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load(name)
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.INPUT)
    )


def test_maps_load_and_names_are_unique() -> None:
    for name, expected in ((EM300, 30), (EM24, 32)):
        assert len(_rows(name)) == expected
        names: list[str] = [row["variable_name"] for row in _rows(name)]
        assert len(names) == len(set(names))
        assert _load(name).get_registry_map(Registry_Type.INPUT)


def test_low_word_first_signed_32_bit_values() -> None:
    for name in (EM300, EM24):
        registers: dict[int, int] = {}
        _put(registers, 0, 2300)
        _put(registers, 12, 3500)
        _put(registers, 18, -1000)
        registers[55 if name == EM24 else 51] = 500
        info: dict[str, int | float | str] = _decode(name, registers)
        assert info["voltage_l1_n"] == approx(230.0), name
        assert info["current_l1"] == approx(3.5), name
        assert info["active_power_l1"] == approx(-100.0), "signed; export is negative"
        assert info["frequency"] == approx(50.0), name


def test_energy_and_power_factor_addresses_differ_between_the_families() -> None:
    em300: dict[str, int | float | str] = {}
    registers: dict[int, int] = {}
    _put(registers, 52, 12345)
    _put(registers, 78, 5000)
    registers[46] = 962
    registers[49] = 0xFFFF - 49
    em300 = _decode(EM300, registers)
    assert em300["import_active_energy"] == approx(1234.5)
    assert em300["export_active_energy"] == approx(500.0)
    assert em300["power_factor_l1"] == approx(0.962)
    assert em300["total_power_factor"] == approx(-0.05)
    registers = {}
    _put(registers, 62, 12345)
    _put(registers, 92, 5000)
    registers[50] = 962
    em24: dict[str, int | float | str] = _decode(EM24, registers)
    assert em24["import_active_energy"] == approx(1234.5)
    assert em24["export_active_energy"] == approx(500.0)
    assert em24["power_factor_l1"] == approx(0.962)


def test_32_bit_rows_use_the_low_word_first_adjustment_and_16_bit_rows_do_not() -> None:
    for name in (EM300, EM24):
        for row in _rows(name):
            if "_" in row["register"]:
                low, high = (int(part) for part in row["register"].split("_"))
                assert high == low + 1 and row["data_type"] == "INT"
                assert json.loads(row["adjustments"]) == {
                    "Register_Endian": "little_endian-CDAB"
                }
            else:
                assert row["data_type"] == "SHORT" and not row["adjustments"]


def test_reads_stay_inside_the_documented_limits() -> None:
    em300: protocol_settings = _load(EM300)
    ranges: list[tuple[int, int]] = em300.calculate_registry_ranges(
        em300.get_registry_map(Registry_Type.INPUT), 200, init=True
    )
    assert max(count for _, count in ranges) <= 50
    em24: protocol_settings = _load(EM24)
    ranges = em24.calculate_registry_ranges(
        em24.get_registry_map(Registry_Type.INPUT), 200, init=True
    )
    assert max(count for _, count in ranges) <= 11, (
        "the EM24-DIN answers at most 11 registers per request"
    )


def test_protocol_files_and_stubs() -> None:
    for name in (EM300, EM24):
        settings: dict[str, object] = json.loads(
            (PROTOCOL_DIR / f"{name}.json").read_text(encoding="utf-8")
        )
        assert (
            settings["send_input_register"] is True
            and settings["send_holding_register"] is False
        )
        assert not (PROTOCOL_DIR / f"{name}.holding_registry_map.csv").exists()
    assert (
        json.loads((PROTOCOL_DIR / f"{EM24}.json").read_text(encoding="utf-8"))[
            "batch_size"
        ]
        <= 11
    )
    assert not (PROTOCOL_DIR / "carlo_carlo_gavazzi.json").exists()
    for name in STUBS:
        assert (PROTOCOL_DIR / f"{name}.json").exists()
        assert not list(PROTOCOL_DIR.glob(f"{name}.*registry_map.csv")), (
            "stubs have no map"
        )
    assert (
        json.loads((PROTOCOL_DIR / "carlo_em24_e1.json").read_text(encoding="utf-8"))[
            "transport"
        ]
        == "modbus_tcp"
    )
