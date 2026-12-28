# Description: Decode tests for the maps built from secondary-source register layouts.
# File: test_reference_layout_maps.py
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
Addresses and scaling follow the sources named in each map's SOURCES line.
"""

from __future__ import annotations

import logging
import struct

import pytest

from classes.protocol_settings import Registry_Type, protocol_settings
from pytests.conftest import approx


def _load(name: str) -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(name)
    finally:
        logging.disable(logging.NOTSET)


def _float_words(value: float) -> tuple[int, int]:
    raw: bytes = struct.pack(">f", value)
    return int.from_bytes(raw[:2], "big"), int.from_bytes(raw[2:], "big")


def _decode(
    name: str, registry_type: Registry_Type, registers: dict[int, int]
) -> dict[str, int | float | str]:
    settings: protocol_settings = _load(name)
    return settings.process_registery(
        registers, settings.get_registry_map(registry_type)
    )


@pytest.mark.parametrize(
    ("name", "registry_type", "address", "variable"),
    [
        ("ff_le_03mq", Registry_Type.INPUT, 0, "voltage_l1_n"),
        ("frako_ema1496", Registry_Type.INPUT, 72, "active_energy_import"),
        ("tyco_integra_1630", Registry_Type.INPUT, 70, "frequency"),
        ("ziegler_delta_energy", Registry_Type.INPUT, 6, "current_l1"),
        ("noname_ddm18sd", Registry_Type.INPUT, 256, "active_energy_total"),
        ("schneider_iem3000", Registry_Type.HOLDING, 3053, "active_power_l1"),
    ],
)
def test_float_anchor_decodes(
    name: str, registry_type: Registry_Type, address: int, variable: str
) -> None:
    high: int
    low: int
    high, low = _float_words(12.5)
    info: dict[str, int | float | str] = _decode(
        name, registry_type, {address: high, address + 1: low}
    )
    assert info[variable] == approx(12.5)


def test_dtsu666_applies_scale_and_transformer_ratios() -> None:
    registers: dict[int, int] = {6: 40, 7: 10}
    for address, value in {0x2006: 2300.0, 0x200C: 5000.0, 0x2012: 11500.0}.items():
        registers[address], registers[address + 1] = _float_words(value)
    info: dict[str, int | float | str] = _decode(
        "chint_dtsu666", Registry_Type.HOLDING, registers
    )
    assert info["voltage_l1_n"] == approx(230.0)
    assert info["current_l1"] == approx(200.0)
    assert info["active_power_total"] == approx(46000.0)


def test_saia_scales_and_uses_wire_addresses() -> None:
    info: dict[str, int | float | str] = _decode(
        "saia_ald1_ale3_awd3",
        Registry_Type.HOLDING,
        {27: 0, 28: 12345, 35: 230, 36: 65, 37: 150},
    )
    assert info["active_energy_total_tariff_1"] == approx(123.45)
    assert info["voltage_l1_n"] == approx(230)
    assert info["current_l1"] == approx(6.5)
    assert info["active_power_l1"] == approx(1.5)


@pytest.mark.parametrize("name", ["chint_dtsu666", "schneider_pm8000"])
def test_identity_rows_are_read_at_startup(name: str) -> None:
    assert _load(name).has_startup_registers
