# Description: Load, layout and decode tests for the Growatt Modbus register maps.
# File: test_growatt_modbus_maps.py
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
Register numbers and scales follow the Growatt documents named in each map's ``# SOURCES`` line:
Protocol II V1.24 / V1.39, PV Inverter V3.15, OffGrid V0.26 and 1xSxxP ESS Rev 2.3.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import cast

import pytest
from conftest import approx

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "growatt"

BOTH_REGISTRIES: tuple[str, ...] = (
    "growatt_2020_v1.24",
    "growatt_mid_series",
    "growatt_min_series",
    "growatt_mod_series",
    "growatt_spa_series",
    "growatt_sph_series",
    "growatt_ue_series",
    "growatt_v0.14",
    "growatt_wit_series",
)
BMS: str = "growatt_bms_rs485_1xsxxp_ess_v2.01"


def _load(protocol: str) -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(protocol)
    finally:
        logging.disable(logging.NOTSET)


def _decode(
    protocol: str, registers: dict[int, int], registry: Registry_Type
) -> dict[str, int | float | str]:
    settings: protocol_settings = _load(protocol)
    return settings.process_registery(registers, settings.get_registry_map(registry))


def _rows(protocol: str, kind: str) -> list[dict[str, str]]:
    path: Path = PROTOCOL_DIR / f"{protocol}.{kind}_registry_map.csv"
    with path.open(newline="", encoding="ascii") as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


@pytest.mark.parametrize("protocol", BOTH_REGISTRIES)
def test_both_maps_load(protocol: str) -> None:
    settings: protocol_settings = _load(protocol)
    assert settings.get_registry_map(Registry_Type.HOLDING)
    assert settings.get_registry_map(Registry_Type.INPUT)


@pytest.mark.parametrize("protocol", (*BOTH_REGISTRIES, BMS))
def test_names_and_registers_are_unique(protocol: str) -> None:
    kinds: tuple[str, ...] = ("holding",) if protocol == BMS else ("holding", "input")
    for kind in kinds:
        rows: list[dict[str, str]] = _rows(protocol, kind)
        names: list[str] = [row["variable_name"] for row in rows]
        registers: list[str] = [row["register"] for row in rows]
        assert len(names) == len(set(names))
        assert len(registers) == len(set(registers))


@pytest.mark.parametrize("protocol", (*BOTH_REGISTRIES, BMS))
def test_writable_rows_declare_their_accepted_values(protocol: str) -> None:
    kinds: tuple[str, ...] = ("holding",) if protocol == BMS else ("holding", "input")
    for kind in kinds:
        for row in _rows(protocol, kind):
            if row["writable"] != "RW":
                continue
            # Flag words and a few free-form settings carry no range in the source documents.
            if row["data_type"] == "16BIT_FLAGS" or row["variable_name"] in (
                "power_factor",
                "sys_year",
            ):
                continue
            assert row["values"], f"{protocol} {kind} {row['variable_name']}"


@pytest.mark.parametrize("protocol", BOTH_REGISTRIES)
def test_identity_rows_are_read_at_startup(protocol: str) -> None:
    settings: protocol_settings = _load(protocol)
    entries: list[registry_map_entry] = startup_entries(settings, Registry_Type.HOLDING)
    names: set[str] = {entry.variable_name for entry in entries}
    assert any("serial" in name for name in names)
    assert all(not entry.variable_name.startswith("sys_min") for entry in entries)


@pytest.mark.parametrize(
    ("protocol", "low", "high"),
    [
        ("growatt_mid_series", 0, 249),
        ("growatt_min_series", 0, 3374),
        ("growatt_sph_series", 0, 1124),
        ("growatt_ue_series", 0, 130),
    ],
)
def test_series_maps_stay_inside_their_ranges(
    protocol: str, low: int, high: int
) -> None:
    for kind in ("holding", "input"):
        for row in _rows(protocol, kind):
            start: int = int(row["register"].split(".")[0].split("~")[0])
            assert low <= start <= high


@pytest.mark.parametrize("protocol", BOTH_REGISTRIES)
def test_settings_file_enables_both_function_codes(protocol: str) -> None:
    data: dict[str, str] = cast(
        "dict[str, str]",
        json.loads((PROTOCOL_DIR / f"{protocol}.json").read_text("ascii")),
    )
    assert data["send_holding_register"] == "true"
    assert data["send_input_register"] == "true"


def test_protocol_ii_double_words_and_signs() -> None:
    info: dict[str, int | float | str] = _decode(
        "growatt_min_series",
        {3001: 0x0001, 3002: 0xE240, 3041: 0xFFFF, 3042: 0xF830, 3170: (-52) & 0xFFFF},
        Registry_Type.INPUT,
    )
    assert info["tlx_pv_watts"] == approx(12345.6)
    assert info["power_to_user"] == approx(-200.0)
    assert info["bdc_battery_current"] == approx(-5.2)


def test_off_grid_power_combines_both_words() -> None:
    info: dict[str, int | float | str] = _decode(
        "growatt_v0.14",
        {3: 0x0001, 4: 0x0000, 17: 5230, 25: (-15) & 0xFFFF},
        Registry_Type.INPUT,
    )
    assert info["pv1_watts"] == approx(6553.6)
    assert info["battery_voltage"] == approx(52.3)
    assert info["invtemp"] == approx(-1.5)


def test_off_grid_time_has_hour_in_the_low_byte() -> None:
    info: dict[str, int | float | str] = _decode(
        "growatt_v0.14", {3: (30 << 8) | 22}, Registry_Type.HOLDING
    )
    assert info["utioutstart_hour"] == 22
    assert info["utioutstart_minute"] == 30


def test_storage_time_has_hour_in_the_high_byte() -> None:
    info: dict[str, int | float | str] = _decode(
        "growatt_sph_series", {1080: (6 << 8) | 45}, Registry_Type.HOLDING
    )
    assert info["grid_first_1_start_hour"] == 6
    assert info["grid_first_1_start_minute"] == 45


def test_bms_cell_voltage_and_signed_current() -> None:
    info: dict[str, int | float | str] = _decode(
        BMS, {0x0017: (-250) & 0xFFFF, 0x0071: 3301}, Registry_Type.HOLDING
    )
    assert info["battery_current"] == approx(-2.5)
    assert info["cell1_voltage"] == approx(3301)
