# Description: Anchor and startup tests for the ABB A41 / A42 and M4M maps.
# File: test_abb_a41_m4m_maps.py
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
Addresses follow transcriptions of ABB's A41/A42 manual and M4M mapping table.
"""

from __future__ import annotations

import logging

import pytest

from classes.protocol_settings import Registry_Type, protocol_settings


def _load(name: str) -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(name)
    finally:
        logging.disable(logging.NOTSET)


@pytest.mark.parametrize(
    ("name", "address", "variable"),
    [
        ("abb_a41_a42", 0x5000, "active_energy_import"),
        ("abb_a41_a42", 0x5B14, "active_power"),
        ("abb_a41_a42", 0x8900, "serial_number"),
        ("abb_m4m", 0x5B02, "voltage_l1"),
        ("abb_m4m", 0x5B1A, "active_power"),
        ("abb_m4m", 0x5B32, "frequency"),
        ("abb_m4m", 0x8960, "type_designation"),
    ],
)
def test_anchor_addresses(name: str, address: int, variable: str) -> None:
    by_address: dict[int, str] = {
        entry.register: entry.variable_name
        for entry in _load(name).get_registry_map(Registry_Type.HOLDING)
    }
    assert by_address[address] == variable


@pytest.mark.parametrize("name", ["abb_a41_a42", "abb_m4m"])
def test_identity_rows_are_read_at_startup(name: str) -> None:
    assert _load(name).has_startup_registers
