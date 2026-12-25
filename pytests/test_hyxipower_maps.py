# Description: Load, layout and decode tests for the HYXiPower all-in-one ESS maps.
# File: test_hyxipower_maps.py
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
Addresses follow the community transcription of HYXiPower's RS485 Modbus document V4.1.
"""

from __future__ import annotations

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

PROTOCOL: str = "hyxipower_all_in_one_ess"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "hyxipower"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(PROTOCOL)
    finally:
        logging.disable(logging.NOTSET)


def _decode(registry_type: Registry_Type, registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    entries: list[registry_map_entry] = settings.get_registry_map(registry_type)
    return settings.process_registery(registers, entries)


def _polled_addresses(registry_type: Registry_Type) -> set[int]:
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(registry_type),
        settings.registry_map_size[registry_type],
        init=True,
    )
    return {address for start, count in ranges for address in range(start, start + count)}


def test_settings_match_the_inverter() -> None:
    data: dict[str, object] = cast(
        "dict[str, object]",
        json.loads((PROTOCOL_DIR / f"{PROTOCOL}.json").read_text("utf-8")),
    )
    assert data["baud"] == "115200"
    assert data["send_input_register"] == "true"
    assert data["send_holding_register"] == "true"


@pytest.mark.parametrize("registry_type", [Registry_Type.INPUT, Registry_Type.HOLDING])
def test_variable_names_are_unique(registry_type: Registry_Type) -> None:
    entries: list[registry_map_entry] = _load().get_registry_map(registry_type)
    names: dict[str, int] = {entry.variable_name: entry.register for entry in entries}
    assert len(names) == len({(entry.variable_name, entry.register) for entry in entries})


def test_identity_is_read_at_startup_and_measurements_are_not() -> None:
    names: set[str] = {entry.variable_name for entry in startup_entries(_load(), Registry_Type.INPUT)}
    assert {"serial_number", "battery_serial_number", "main_program_version"} <= names
    assert not {"grid_voltage_a", "battery_soc", "load_power"} & names


@pytest.mark.parametrize("address", [3, 60, 700, 1070, 1210])
def test_polling_skips_undocumented_registers(address: int) -> None:
    assert address not in _polled_addresses(Registry_Type.INPUT)


def test_no_input_register_is_writable() -> None:
    entries: list[registry_map_entry] = _load().get_registry_map(Registry_Type.INPUT)
    assert {entry.write_mode for entry in entries} <= {WriteMode.READ, WriteMode.READDISABLED}


def test_link_settings_are_read_only_and_power_command_is_write_only() -> None:
    modes: dict[str, WriteMode] = {
        entry.variable_name: entry.write_mode
        for entry in _load().get_registry_map(Registry_Type.HOLDING)
    }
    assert modes["baud_rate"] == WriteMode.READ
    assert modes["modbus_address"] == WriteMode.READ
    assert modes["power_command"] == WriteMode.WRITEONLY


def test_multi_word_input_values_are_low_word_first() -> None:
    info: dict[str, int | float | str] = _decode(
        Registry_Type.INPUT,
        {1075: 0xFF9C, 1076: 0xFFFF, 1128: 0x0000, 1129: 0x0001},
    )
    assert info["meter_active_power"] == -100
    assert info["total_ac_output_energy_a"] == approx(6553.6)


def test_multi_word_holding_values_are_low_word_first() -> None:
    info: dict[str, int | float | str] = _decode(Registry_Type.HOLDING, {3006: 0xFF9C, 3007: 0xFFFF})
    assert info["ac_power_setpoint"] == -100


def test_scales_and_signs() -> None:
    info: dict[str, int | float | str] = _decode(
        Registry_Type.INPUT,
        {19: 0xFFF6, 300: 23012, 1052: 5123, 1053: 0xFF9C, 1061: 3301},
    )
    assert info["inverter_side_temperature"] == approx(-1.0)
    assert info["grid_voltage_a"] == approx(230.12)
    assert info["bms_voltage"] == approx(51.23)
    assert info["bms_current"] == approx(-10.0)
    assert info["max_cell_voltage"] == approx(3.301)
