# Description: The Pilot SPM33 map scales secondary values by the CT ratio and reads 32-bit values low word first.
# File: test_pilot_maps.py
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

"""Addresses are the SPM33 manual's 4xxxx numbers less 40001."""

from __future__ import annotations

import logging

from classes.protocol_settings import (
    Registry_Type,
    WriteMode,
    protocol_settings,
    registry_map_entry,
)
from pytests.conftest import approx

PROTOCOL: str = "pilot_spm33"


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


def test_current_and_power_follow_the_ct_ratio() -> None:
    values: dict[str, int | float | str] = _decode({0: 23000, 6: 5000, 201: 40})

    assert values["voltage_a"] == approx(230.0)
    assert values["current_a"] == approx(200.0)


def test_32_bit_values_are_low_word_first() -> None:
    values: dict[str, int | float | str] = _decode(
        {10: 0x86A0, 11: 0x0001, 25: 2, 26: 1, 201: 1}
    )

    assert values["active_power"] == approx(10000.0)
    assert values["total_active_energy"] == approx(6553.8)


def test_configuration_is_startup_and_read_only() -> None:
    entries: dict[str, registry_map_entry] = {
        entry.variable_name: entry
        for entry in _load().get_registry_map(Registry_Type.HOLDING)
    }

    for name in ("ct_ratio", "connection_mode", "baud_rate", "meter_address"):
        assert entries[name].read_at_startup
        assert entries[name].write_mode == WriteMode.READ
