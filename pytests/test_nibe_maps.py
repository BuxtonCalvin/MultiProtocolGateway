# Description: The NIBE F-series map decodes signed values, low-word-first counters and its writable settings.
# File: test_nibe_maps.py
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

"""Wire addresses are the manual number modulo 10000, less one, as the nibe library uses them."""

from __future__ import annotations

import logging

from classes.protocol_settings import (
    Registry_Type,
    WriteMode,
    protocol_settings,
    registry_map_entry,
)
from pytests.conftest import approx

PROTOCOL: str = "nibe_f_series_heatpump"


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


def test_signed_temperatures_and_offsets() -> None:
    values: dict[str, int | float | str] = _decode({3: 0xFF9C, 7010: 0xFFFF})

    assert values["outdoor_temperature"] == approx(-10.0)
    assert values["heat_offset"] == -1


def test_32_bit_values_are_low_word_first() -> None:
    values: dict[str, int | float | str] = _decode({3415: 5, 3416: 1})

    assert values["compressor_starts"] == 65541


def test_modes_carry_their_labels() -> None:
    values: dict[str, int | float | str] = _decode({7040: 1})

    assert values["hot_water_comfort_mode_desc"] == "Normal"


def test_word_swap_setting_is_not_writable() -> None:
    entries: dict[str, registry_map_entry] = {
        entry.variable_name: entry
        for entry in _load().get_registry_map(Registry_Type.HOLDING)
    }

    assert entries["word_swap"].write_mode == WriteMode.READ
    assert entries["heat_offset"].write_mode == WriteMode.WRITE
