# Description: Load, layout and decode tests for the Itho Daalderop I2C Modbus Module map.
# File: test_itho_daalderop_maps.py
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
Registers and data types follow Itho Daalderop's I2C Modbus Module manual 01-05495-004.
"""

from __future__ import annotations

import logging

from conftest import approx

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    WriteMode,
    protocol_settings,
    registry_map_entry,
)

PROTOCOL: str = "itho_daalderop"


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


def test_variable_names_are_unique() -> None:
    names: list[str] = [entry.variable_name for entry in _entries(_load())]
    assert len(set(names)) == len(names)


def test_static_values_are_read_at_startup() -> None:
    names: set[str] = {entry.variable_name for entry in startup_entries(_load(), Registry_Type.HOLDING)}
    assert {"hardware_version", "installation_year", "modbus_address"} <= names
    assert not {"outside_temperature", "compressor_hours"} & names


def test_write_registers_are_write_only() -> None:
    entries: list[registry_map_entry] = _entries(_load())
    write_block: list[registry_map_entry] = [entry for entry in entries if 6000 <= entry.register < 7000 and not entry.description_source]
    assert write_block
    assert {entry.write_mode for entry in write_block} == {WriteMode.WRITEONLY}


def test_temperatures_are_signed_hundredths() -> None:
    info: dict[str, int | float | str] = _decode({4000: 0xFE0C, 4002: 4850})
    assert info["outside_temperature"] == approx(-5.0)
    assert info["dhw_tank_lower_temperature"] == approx(48.5)


def test_energy_uses_the_even_register_as_low_word() -> None:
    info: dict[str, int | float | str] = _decode({4196: 0xE23A, 4197: 0x0001})
    assert info["standby_energy"] == 123450
