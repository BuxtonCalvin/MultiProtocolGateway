# Description: Load and decode tests for the Chisage JUP and Carlo Gavazzi maps.
# File: test_stub_fill_maps.py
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
Registers follow the vendor documents named in each map's SOURCES line.
"""

from __future__ import annotations

import logging

import pytest
from conftest import approx

from classes.protocol_settings import (
    Registry_Type,
    WriteMode,
    protocol_settings,
    registry_map_entry,
)


def _load(protocol: str) -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(protocol)
    finally:
        logging.disable(logging.NOTSET)


def _decode(protocol: str, registry_type: Registry_Type, registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load(protocol)
    entries: list[registry_map_entry] = settings.get_registry_map(registry_type)
    return settings.process_registery(registers, entries)


@pytest.mark.parametrize(
    ("protocol", "registry_type"),
    [
        ("chisage_jup", Registry_Type.HOLDING),
        ("carlo_em111_et112", Registry_Type.INPUT),
        ("carlo_em530_em540", Registry_Type.INPUT),
        ("carlo_em24_e1", Registry_Type.INPUT),
    ],
)
def test_maps_load_read_only_with_unique_names(protocol: str, registry_type: Registry_Type) -> None:
    entries: list[registry_map_entry] = _load(protocol).get_registry_map(registry_type)
    assert entries
    assert {entry.write_mode for entry in entries if not entry.description_source} == {WriteMode.READ}
    names: list[str] = [entry.variable_name for entry in entries if not entry.description_source]
    assert len(set(names)) == len(names)


@pytest.mark.parametrize(
    ("protocol", "address"),
    [("carlo_em111_et112", 4), ("carlo_em530_em540", 40), ("carlo_em24_e1", 40)],
)
def test_carlo_power_is_signed_and_low_word_first(protocol: str, address: int) -> None:
    info: dict[str, int | float | str] = _decode(protocol, Registry_Type.INPUT, {address: 0xFF9C, address + 1: 0xFFFF})
    name: str = "active_power" if protocol == "carlo_em111_et112" else "active_power_total"
    assert info[name] == approx(-10.0)


def test_chisage_totals_are_high_word_first() -> None:
    info: dict[str, int | float | str] = _decode("chisage_jup", Registry_Type.HOLDING, {2066: 1, 2067: 0, 43: 0xFF9C})
    assert info["total_pv_energy"] == approx(6553.6)
    assert info["battery_current"] == approx(-10.0)


@pytest.mark.parametrize(
    ("protocol", "registry_type"),
    [("sofar_g3", Registry_Type.HOLDING), ("sofar_hyd3000", Registry_Type.HOLDING)],
)
def test_sofar_maps_load_with_unique_names(protocol: str, registry_type: Registry_Type) -> None:
    entries: list[registry_map_entry] = _load(protocol).get_registry_map(registry_type)
    names: list[str] = [entry.variable_name for entry in entries if not entry.description_source]
    assert names
    assert len(set(names)) == len(names)


def test_sofar_g3_energy_is_high_word_first() -> None:
    info: dict[str, int | float | str] = _decode("sofar_g3", Registry_Type.HOLDING, {1668: 1, 1669: 0})
    assert info["daily_pv_generation"] == approx(655.36)


def test_hypontech_powers_are_signed_and_high_word_first() -> None:
    info: dict[str, int | float | str] = _decode(
        "hypontech_pv_ongrid_inverter_1_phase",
        Registry_Type.HOLDING,
        {30100: 0xFFFF, 30101: 0xFF9C, 30111: 1, 30112: 0},
    )
    assert info["output_active_power"] == -100
    assert info["total_energy"] == 65536
