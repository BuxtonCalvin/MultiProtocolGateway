# Description: Load, layout and decode tests for the Hager EC series energy meter map.
# File: test_hager_maps.py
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
Addresses and scales follow Hager's "Modbus Tables Summary" rev. 1.14.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import cast

import pytest
from conftest import approx

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    WriteMode,
    protocol_settings,
    registry_map_entry,
)

PROTOCOL: str = "hager_ec_series"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "hager"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(PROTOCOL)
    finally:
        logging.disable(logging.NOTSET)


def _entries(settings: protocol_settings) -> list[registry_map_entry]:
    return settings.get_registry_map(Registry_Type.HOLDING)


def _decode(registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(registers, _entries(settings))


def _rows() -> list[dict[str, str]]:
    path: Path = PROTOCOL_DIR / f"{PROTOCOL}.holding_registry_map.csv"
    with path.open(newline="", encoding="ascii") as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _polled_addresses() -> set[int]:
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        _entries(settings),
        settings.registry_map_size[Registry_Type.HOLDING],
        init=True,
    )
    return {address for start, count in ranges for address in range(start, start + count)}


def test_names_and_registers_are_unique() -> None:
    rows: list[dict[str, str]] = _rows()
    assert len({row["variable_name"] for row in rows}) == len(rows)
    assert len({row["register"] for row in rows}) == len(rows)


def test_settings_match_the_meter() -> None:
    data: dict[str, object] = cast(
        "dict[str, object]",
        json.loads((PROTOCOL_DIR / f"{PROTOCOL}.json").read_text("ascii")),
    )
    assert data["send_holding_register"] == "true"
    assert data["send_input_register"] == "false"
    assert data["byteorder"] == "big"
    assert data["write_function"] == 6


def test_identity_is_read_at_startup_and_measurements_are_not() -> None:
    settings: protocol_settings = _load()
    names: set[str] = {
        entry.variable_name
        for entry in startup_entries(settings, Registry_Type.HOLDING)
    }
    assert {"product_code", "serial_number", "ct_primary", "baud_rate"} <= names
    assert not {"voltage_l1_n", "import_active_energy", "active_tariff"} & names


@pytest.mark.parametrize(
    "address",
    [0xB031, 0xB06C, 0xB078, 0xB270, 0xC016, 0xC020],
)
def test_polling_skips_reserved_optional_and_command_registers(address: int) -> None:
    assert address not in _polled_addresses()


def test_only_command_registers_are_writable() -> None:
    writable: dict[str, WriteMode] = {
        entry.variable_name: entry.write_mode
        for entry in _entries(_load())
        if entry.write_mode not in (WriteMode.READ, WriteMode.READDISABLED)
    }
    assert set(writable) == {
        "set_tariff",
        "reset_partial_energy",
        "reset_partial_energy_m1",
        "reset_partial_energy_m2",
        "reset_partial_energy_m3",
    }
    assert set(writable.values()) == {WriteMode.WRITEONLY}


def test_double_words_are_high_word_first_and_signed() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            0xB009: 0x0001,
            0xB00A: 0x0002,
            0xB011: 0xFFFF,
            0xB012: 0xFF9C,
            0xB060: 0x0001,
            0xB061: 0x0000,
        }
    )
    assert info["current_l1"] == approx(65.538)
    assert info["active_power_total"] == approx(-1.0)
    assert info["import_active_energy"] == approx(65536)


def test_instantaneous_scales() -> None:
    info: dict[str, int | float | str] = _decode(
        {0xB000: 23012, 0xB006: 5001, 0xB017: (-985) & 0xFFFF}
    )
    assert info["voltage_l1_n"] == approx(230.12)
    assert info["frequency"] == approx(50.01)
    assert info["power_factor_total_iec"] == approx(-0.985)


def test_packed_bytes() -> None:
    info: dict[str, int | float | str] = _decode(
        {0x1020: 0x0203, 0x1021: 0x0100, 0xC041: 0x0304}
    )
    assert info["software_version_major"] == 2
    assert info["software_version_minor"] == 3
    assert info["software_version_patch"] == 1
    assert info["baud_rate_desc"] == "9600"
    assert info["parity_stop_bits_desc"] == "Even, 1 stop bit"
