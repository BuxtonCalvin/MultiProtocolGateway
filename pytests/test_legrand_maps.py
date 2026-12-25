# Description: Load, layout and decode tests for the Legrand EMDX3 meter map.
# File: test_legrand_maps.py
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
Registers follow Legrand's EMDX3 ModbusTable v1.01 for Cat. No. 146 69.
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

PROTOCOL: str = "legrand_emdx3"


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
    assert {"ct_primary", "vt_primary"} <= names
    assert "voltage_l1" not in names


def test_vendor_example_voltage_and_signed_power() -> None:
    info: dict[str, int | float | str] = _decode({50520: 0x0000, 50521: 23000, 50536: 0xFFFF, 50537: 0xFF9C})
    assert info["voltage_l1"] == approx(230.0)
    assert info["active_power_total"] == approx(-1.0)
