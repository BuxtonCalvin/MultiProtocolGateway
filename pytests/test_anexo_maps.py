# Description: The Anexo (EMH Interface Module XC Modbus) map decodes signed 32-bit values with two-decimal scaling.
# File: test_anexo_maps.py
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
Anexo is a Dutch metering company that installs EMH LZQJ-XC and DMTZ-XC meters read out through the Interface Module XC
Modbus.  The module publishes the values in the meter's service table as signed 32-bit holding registers, high word
first, so no endian adjustment is needed.  Energy and line-voltage registers are read disabled because their resolution
or presence depends on the installation.

The expected values below come from the Interface Module XC Modbus manual (voltage 246.07 V is stored as 24607) and the
Teleport EMH asset-library register list.
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "anexo"
NAME: str = "anexo_energy_meter"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(NAME)
    finally:
        logging.disable(logging.NOTSET)


def _put(registers: dict[int, int], address: int, value: int) -> None:
    value &= 0xFFFFFFFF
    registers[address] = value >> 16
    registers[address + 1] = value & 0xFFFF


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{NAME}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def test_map_loads_and_names_are_unique() -> None:
    assert _load().get_registry_map(Registry_Type.HOLDING)
    names: list[str] = [row["variable_name"] for row in _rows()]
    assert len(names) == len(set(names))
    assert not any(row["adjustments"] for row in _rows()), "no row needs an adjustment"


def test_signed_32_bit_values_and_two_decimal_scaling() -> None:
    registers: dict[int, int] = {}
    for address, value in {
        0: 1,
        2: -123,
        4: 456,
        6: 500,
        8: 213,
        12: -150,
        14: 24607,
        20: 98,
        22: 5001,
    }.items():
        _put(registers, address, value)
    settings: protocol_settings = _load()
    info: dict[str, int | float | str] = settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )
    assert info["modbus_address"] == 1
    assert info["active_power"] == approx(-1.23), "signed; export is negative"
    assert info["reactive_power"] == approx(4.56)
    assert info["apparent_power"] == approx(5.0)
    assert info["current_l1"] == approx(2.13)
    assert info["current_l3"] == approx(-1.5)
    assert info["voltage_l1"] == approx(246.07), "the manual's example"
    assert info["power_factor"] == approx(0.98)
    assert info["frequency"] == approx(50.01)


def test_modbus_address_is_the_only_startup_row_and_optional_registers_are_not_polled() -> (
    None
):
    settings: protocol_settings = _load()
    assert {
        e.variable_name for e in startup_entries(settings, Registry_Type.HOLDING)
    } == {"modbus_address"}
    disabled: set[str] = {
        row["variable_name"] for row in _rows() if row["writable"] == "RD"
    }
    assert disabled == {
        "total_active_energy_positive",
        "total_active_energy_negative",
        "line_voltage_l1_l2",
        "line_voltage_l2_l3",
        "line_voltage_l3_l1",
    }
    polled: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 100, init=True
    )
    assert polled == [(2, 22)], "one read of registers 2-23"
