# Description: Load, layout and decode tests for the KSTAR BluE series maps.
# File: test_kstar_maps.py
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
Registers follow the community transcription of KSTAR's Modbus protocol V2.5.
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

PROTOCOL: str = "kstar_blue_series"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(PROTOCOL)
    finally:
        logging.disable(logging.NOTSET)


def _decode(registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    entries: list[registry_map_entry] = settings.get_registry_map(Registry_Type.INPUT)
    return settings.process_registery(registers, entries)


def test_identity_is_read_at_startup() -> None:
    names: set[str] = {entry.variable_name for entry in startup_entries(_load(), Registry_Type.INPUT)}
    assert {"serial_number", "model_code"} <= names
    assert "battery_soc" not in names


def test_double_words_are_high_word_first() -> None:
    info: dict[str, int | float | str] = _decode({3037: 0x0001, 3038: 0x0002})
    assert info["monthly_production"] == 65538


def test_scales_and_signs() -> None:
    info: dict[str, int | float | str] = _decode({3063: 5123, 3065: 0xFF9C, 3066: 875})
    assert info["battery_voltage"] == approx(51.23)
    assert info["battery_power"] == approx(-100)
    assert info["battery_soc"] == approx(87.5)
