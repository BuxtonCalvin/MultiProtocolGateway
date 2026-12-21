# Description: The ESY Sunhome HM6 maps decode the community-derived input registers, the battery power sign and the daily counter.
# File: test_esy_maps.py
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
ESY does not publish a Modbus register document.  The maps hold the fourteen rows that two community projects
(wes314/ESY-Sunhome-MODBUS and branko-lazarevic/esy_sunhome_modbus) report from an HM6 over RS485.  Every value is a
16-bit register with the default byte order.  The battery power register holds a magnitude, and the battery mode
register (5 = Discharging) gives it the sign, so that row carries a Context adjustment.  No identity registers are
known, so the map has no startup rows.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL: str = "esy_sunhome_hybrid_inverter_inverter_single_phase"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "esy"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(PROTOCOL)
    finally:
        logging.disable(logging.NOTSET)


def _put(registers: dict[int, int], address: int, value: int) -> None:
    registers[address] = value & 0xFFFF


def _rows(kind: str) -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{PROTOCOL}.{kind}_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _decode_input(registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.INPUT)
    )


def test_maps_load_and_names_are_unique() -> None:
    settings: protocol_settings = _load()
    assert settings.get_registry_map(Registry_Type.INPUT)
    assert settings.get_registry_map(Registry_Type.HOLDING)
    names: list[str] = [row["variable_name"] for row in _rows("input")] + [
        row["variable_name"] for row in _rows("holding")
    ]
    assert all(names), "every row has a variable name"
    assert len(names) == len(set(names))
    assert len(names) == 14


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_rtu"
    assert data["baud"] == 9600
    assert data["batch_size"] == 40
    assert data["address"] == 1
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is True
    assert data["send_coil_register"] is False
    assert data["send_discrete_register"] is False
    assert isinstance(data["note"], str)


def test_scaling_of_voltage_and_frequency() -> None:
    registers: dict[int, int] = {}
    _put(registers, 39, 5002)
    _put(registers, 54, 4998)
    _put(registers, 42, 2301)
    _put(registers, 57, 2299)
    _put(registers, 75, 2305)
    info: dict[str, int | float | str] = _decode_input(registers)
    assert info["grid_frequency"] == approx(50.02)
    assert info["grid_frequency_alt"] == approx(49.98)
    assert info["grid_voltage"] == approx(230.1)
    assert info["external_pv_ac_voltage"] == approx(229.9)
    assert info["internal_pv_ac_voltage"] == approx(230.5)


def test_power_state_of_charge_and_grid_sign() -> None:
    registers: dict[int, int] = {}
    _put(registers, 22, 1800)
    _put(registers, 25, 1200)
    _put(registers, 32, 87)
    _put(registers, 49, -1500)
    _put(registers, 90, 450)
    info: dict[str, int | float | str] = _decode_input(registers)
    assert info["pv1_power"] == 1800
    assert info["pv2_power"] == 1200
    assert info["battery_soc"] == 87
    assert info["grid_power"] == -1500, "negative while exporting"
    assert info["load_power"] == 450


def test_battery_power_takes_its_sign_from_the_battery_mode() -> None:
    expected: dict[int, int] = {0: 800, 1: 800, 2: 800, 3: 800, 4: 800, 5: -800}
    for mode, published in expected.items():
        registers: dict[int, int] = {}
        _put(registers, 28, mode)
        _put(registers, 31, 800)
        info: dict[str, int | float | str] = _decode_input(registers)
        assert info["battery_power"] == published, mode


def test_mode_codes_publish_descriptions() -> None:
    registers: dict[int, int] = {}
    _put(registers, 5, 3)
    _put(registers, 28, 2)
    info: dict[str, int | float | str] = _decode_input(registers)
    assert info["operating_mode_desc"] == "Export Mode"
    assert info["battery_mode_desc"] == "Charge Topping"
    registers = {5: 5, 28: 5}
    info = _decode_input(registers)
    assert info["operating_mode_desc"] == "Import Mode"
    assert info["battery_mode_desc"] == "Discharging"


def test_daily_generation_is_a_holding_register_in_kwh() -> None:
    settings: protocol_settings = _load()
    info: dict[str, int | float | str] = settings.process_registery(
        {30: 12345}, settings.get_registry_map(Registry_Type.HOLDING)
    )
    assert info["daily_power_generation"] == approx(12.345)
    assert [row["variable_name"] for row in _rows("holding")] == [
        "daily_power_generation"
    ]


def test_only_the_battery_power_row_needs_an_adjustment() -> None:
    adjusted: list[str] = [
        row["variable_name"] for row in _rows("input") if row["adjustments"]
    ]
    assert adjusted == ["battery_power"]
    assert all(row["writable"] == "R" for row in _rows("input") + _rows("holding")), (
        "no controls are known"
    )


def test_no_startup_rows_are_defined() -> None:
    settings: protocol_settings = _load()
    assert not startup_entries(settings, Registry_Type.INPUT)
    assert not startup_entries(settings, Registry_Type.HOLDING)
