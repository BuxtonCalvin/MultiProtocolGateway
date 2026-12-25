# Description: The RAEDIAN NEO map decodes high-word-first values, the packed charging state and its write-only controls.
# File: test_raedian_maps.py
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

"""Addresses and scales are those of the evcc RAEDIAN driver, which follows the maker's protocol v0.3."""

from __future__ import annotations

import logging

from classes.protocol_settings import (
    Registry_Type,
    WriteMode,
    protocol_settings,
    registry_map_entry,
)
from pytests.conftest import approx

PROTOCOL: str = "raedian_neo"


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


def test_measurements_are_high_word_first() -> None:
    values: dict[str, int | float | str] = _decode(
        {32784: 0, 32785: 16000, 32790: 0, 32791: 2301, 32796: 1, 32797: 0}
    )

    assert values["current_l1"] == approx(16.0)
    assert values["voltage_l1"] == approx(230.1)
    assert values["power"] == 65536


def test_charging_state_is_split_from_the_limit_flag() -> None:
    values: dict[str, int | float | str] = _decode({32781: 0x8400})

    assert values["charging_state"] == 4
    assert values["charging_state_desc"] == "C2: charging"
    assert values["current_limit_flag"] == 1


def test_controls_are_write_only_and_start_stop_is_absent() -> None:
    entries: list[registry_map_entry] = _load().get_registry_map(Registry_Type.HOLDING)
    modes: dict[str, WriteMode] = {
        entry.variable_name: entry.write_mode for entry in entries
    }

    assert modes["set_max_current"] == WriteMode.WRITEONLY
    assert modes["set_phases"] == WriteMode.WRITEONLY
    assert all(entry.register != 33029 for entry in entries)
