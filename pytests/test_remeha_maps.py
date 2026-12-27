# Description: The Remeha GTW-08 map decodes signed hundredth-degree temperatures, high-word-first counters, enums and bit fields.
# File: test_remeha_maps.py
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

"""Addresses and scales are those of the Remeha GTW-08 Modbus configuration manual 7854678 v.01."""

from __future__ import annotations

import logging

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    WriteMode,
    protocol_settings,
    registry_map_entry,
)
from pytests.conftest import approx

PROTOCOL: str = "remeha_heatpump"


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


def test_temperatures_and_pressure() -> None:
    values: dict[str, int | float | str] = _decode({384: 0xFF06, 400: 3550, 409: 18})

    assert values["outdoor_temperature"] == approx(-2.5)
    assert values["flow_temperature"] == approx(35.5)
    assert values["water_pressure"] == approx(1.8)


def test_counters_are_high_word_first() -> None:
    values: dict[str, int | float | str] = _decode({433: 1, 434: 2, 460: 0, 461: 850})

    assert values["energy_consumed_heating"] == 65538
    assert values["actual_power"] == approx(8.5)


def test_status_and_output_bits() -> None:
    values: dict[str, int | float | str] = _decode({279: 0b10, 411: 3, 412: 30})

    assert values["status_desc"] == "Generator CH"
    assert values["sub_status_desc"] == "Normal internal setpoint"
    assert "Heat pump on" in str(values["output_status_1_desc"])


def test_zone_2_is_512_above_zone_1() -> None:
    values: dict[str, int | float | str] = _decode({1100: 4000, 1612: 5000})

    assert values["zone_1_temperature"] == approx(40.0)
    assert values["zone_2_temperature"] == approx(50.0)


def test_only_control_registers_are_writable() -> None:
    entries: list[registry_map_entry] = _load().get_registry_map(Registry_Type.HOLDING)
    writable: set[int] = {
        entry.register for entry in entries if entry.write_mode == WriteMode.WRITE
    }

    assert {256, 257, 258, 259, 648, 649, 664} <= writable
    assert all(register < 1100 or register >= 1160 for register in writable)
    assert 439 not in writable


def test_board_and_zone_information_are_startup_rows() -> None:
    entries: list[registry_map_entry] = startup_entries(
        _load(), Registry_Type.HOLDING
    )

    assert {entry.variable_name for entry in entries} >= {
        "devices_connected",
        "board_1_device_type",
        "zone_count",
    }
