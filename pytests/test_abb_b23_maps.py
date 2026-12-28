# Description: The ABB B23 / B24 map matches the manufacturer's register table and decodes it.
# File: test_abb_b23_maps.py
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
Anchor addresses come from ABB's B23/B24 User Manual 2CMC485003M0201, section 9.3.
"""

from __future__ import annotations

import logging

import pytest

from classes.protocol_settings import Registry_Type, protocol_settings
from pytests.conftest import approx


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings("abb_b23")
    finally:
        logging.disable(logging.NOTSET)


@pytest.mark.parametrize(
    ("address", "variable"),
    [
        (0x5000, "active_energy_import"),
        (0x5460, "active_energy_import_l1"),
        (0x5B02, "voltage_l2"),
        (0x5B10, "current_l3"),
        (0x5B18, "active_power_l2"),
        (0x5B2C, "frequency"),
        (0x5B3D, "power_factor_l3"),
        (0x8960, "type_designation"),
    ],
)
def test_anchor_addresses(address: int, variable: str) -> None:
    by_address: dict[int, str] = {
        entry.register: entry.variable_name
        for entry in _load().get_registry_map(Registry_Type.HOLDING)
    }
    assert by_address[address] == variable


def test_three_phase_values_decode_with_scaling() -> None:
    settings: protocol_settings = _load()
    registers: dict[int, int] = {
        0x5B02: 0, 0x5B03: 2301,
        0x5B10: 0, 0x5B11: 1234,
        0x5B18: 0xFFFF, 0x5B19: 0xFF9C,
        0x5B3D: 0xFC18,
    }
    info: dict[str, int | float | str] = settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )
    assert info["voltage_l2"] == approx(230.1)
    assert info["current_l3"] == approx(12.34)
    assert info["active_power_l2"] == approx(-1.0)
    assert info["power_factor_l3"] == approx(-1.0)


def test_identity_rows_are_read_at_startup() -> None:
    assert _load().has_startup_registers
