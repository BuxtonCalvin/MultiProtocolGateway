# Description: The BMR PLA33RX map matches the manufacturer's register document and decodes floats and 64-bit energies.
# File: test_bmr_maps.py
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
The PLA33RX publishes everything as holding registers: IEEE floats for the live, maximum, minimum and average blocks and
signed 64-bit counters (value / 10) for the energies.  The maximum, minimum, average and I/O blocks are read disabled.

The anchor addresses below come from BMR's "PLA33RX Modbus registers" document, FW 1.00.00 and newer, file version 1.4.
"""

from __future__ import annotations

import csv
import logging
import struct
from pathlib import Path

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "bmr"
NAME: str = "bmr_pla33"

ANCHORS: dict[int, str] = {
    30000: "cosfi_l1",
    30030: "active_power_total",
    30040: "voltage_ln_l1",
    30064: "current_l1",
    30070: "current_zero",
    30078: "frequency",
    30080: "under_deviation_voltage_ln_l1",
    30098: "over_deviation_voltage_ll_l12",
    30140: "temperature",
    30154: "frequency_200ms",
    30176: "power_factor_mod_total",
    30278: "max_frequency",
    30280: "max_over_deviation_voltage_ln_l1",
    30328: "max_temperature",
    30364: "max_power_factor_mod_total",
    30480: "min_under_deviation_voltage_ln_l1",
    30528: "min_temperature",
    30564: "min_power_factor_mod_total",
    30740: "avg_temperature",
    30776: "avg_power_factor_mod_total",
    37000: "tariff_1_consumed_active_energy",
    37024: "tariff_2_consumed_active_energy",
    37092: "tariff_4_distributed_inductive_reactive_energy",
    37096: "active_energy_tariff",
}


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(NAME)
    finally:
        logging.disable(logging.NOTSET)


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{NAME}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _put_float(registers: dict[int, int], address: int, value: float) -> None:
    raw: bytes = struct.pack(">f", value)
    registers[address] = int.from_bytes(raw[:2], "big")
    registers[address + 1] = int.from_bytes(raw[2:], "big")


def test_map_loads_and_names_are_unique() -> None:
    assert _load().get_registry_map(Registry_Type.HOLDING)
    names: list[str] = [row["variable_name"] for row in _rows()]
    assert len(names) == len(set(names))
    assert not any(row["adjustments"] for row in _rows()), "no row needs an adjustment"
    assert not (PROTOCOL_DIR / f"{NAME}.input_registry_map.csv").exists()


def test_anchor_addresses_match_the_manufacturers_document() -> None:
    by_address: dict[int, str] = {
        int(row["register"]): row["variable_name"] for row in _rows()
    }
    for address, name in ANCHORS.items():
        assert by_address[address] == name, f"register {address}"


def test_floats_decode_big_endian_and_are_not_adjusted() -> None:
    settings: protocol_settings = _load()
    registers: dict[int, int] = {}
    for address, value in {
        30000: 0.97,
        30024: 1500.0,
        30030: 4500.0,
        30040: 230.5,
        30064: 6.5,
        30078: 50.01,
        30140: 31.5,
        30280: 3.0,
    }.items():
        _put_float(registers, address, value)
    info: dict[str, int | float | str] = settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )
    assert info["cosfi_l1"] == approx(0.97)
    assert info["active_power_l1"] == approx(1500.0)
    assert info["active_power_total"] == approx(4500.0)
    assert info["voltage_ln_l1"] == approx(230.5)
    assert info["current_l1"] == approx(6.5)
    assert info["frequency"] == approx(50.01)
    assert info["temperature"] == approx(31.5)
    assert info["max_over_deviation_voltage_ln_l1"] == approx(3.0)


def test_energy_counters_are_signed_64_bit_divided_by_ten() -> None:
    settings: protocol_settings = _load()
    registers: dict[int, int] = {}
    raw: int = 10001
    for index in range(4):
        registers[37000 + index] = (raw >> (16 * (3 - index))) & 0xFFFF
    registers[37096] = 3
    info: dict[str, int | float | str] = settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )
    assert info["tariff_1_consumed_active_energy"] == approx(1000.1), (
        "the document's example: 10001 is 1000.1 kWh"
    )
    assert info["active_energy_tariff_desc"] == "Tariff 3"


def test_only_live_and_energy_registers_are_polled() -> None:
    disabled: set[int] = {
        int(row["register"]) for row in _rows() if row["writable"] == "RD"
    }
    assert all(address >= 36000 or 30200 <= address < 30800 for address in disabled)
    assert 30000 not in disabled and 37000 not in disabled
    settings: protocol_settings = _load()
    polled: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 40000, init=True
    )
    assert polled[0][0] == 30000
    assert not any(
        30200 <= start < 30800 or 36000 <= start < 36100 for start, _ in polled
    )
    assert max(start + count for start, count in polled) <= 37100
