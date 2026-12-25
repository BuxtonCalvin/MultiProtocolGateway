# Description: Load, layout and decode tests for the Janitza RMU 301-CBM meter map.
# File: test_janitza_maps.py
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
Registers follow Janitza's UMG 103-CBM Modbus address list 2.057.005.1.e.
"""

from __future__ import annotations

import logging

from conftest import approx

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

PROTOCOL: str = "janitza_rmu_301_cbm"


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
    assert {"ct_primary", "vt_primary", "serial_number"} <= names
    assert not {"voltage_l1", "import_active_energy_total"} & names


def test_floats_are_high_word_first() -> None:
    info: dict[str, int | float | str] = _decode({19000: 0x4366, 19001: 0x0000})
    assert info["voltage_l1"] == approx(230.0)


def test_serial_number_is_a_32_bit_value() -> None:
    info: dict[str, int | float | str] = _decode({911: 0x0001, 912: 0x0002})
    assert info["serial_number"] == 65538
