# Description: The Solplanet ASW LT map addresses input and holding registers as the document address minus the 3x/4x prefix and one.
# File: test_solplanet_maps.py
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
Solplanet (AISWEI) inverters publish telemetry in input registers and settings in holding registers.  The document's
ADR (DEC) column is the 3x or 4x prefix plus the 1-based address, the gain column scales the value, and 32-bit values
use two registers.  The map is the ASW GEN-Modbus V2.1.3 profile for the non-storage ASW LT string inverter.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import cast

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL: str = "solplanet_asw_lt_125kw"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "solplanet"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(PROTOCOL)
    finally:
        logging.disable(logging.NOTSET)


def _decode(
    registers: dict[int, int], registry: Registry_Type = Registry_Type.INPUT
) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(registers, settings.get_registry_map(registry))


def _rows(kind: str) -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{PROTOCOL}.{kind}_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def test_registers_are_the_document_address_minus_prefix_and_one() -> None:
    by_name: dict[str, str] = {
        row["variable_name"]: row["register"] for row in _rows("input")
    }
    assert by_name["device_type"] == "1000"  # 31001
    assert by_name["serial_number"] == "1002~1017"  # 31003~31018
    assert by_name["energy_today"] == "1302_1303"  # 31303~31304
    assert by_name["active_power"] == "1370_1371"  # 31371~31372
    assert by_name["error_code"] == "1377"  # 31378
    holding: dict[str, str] = {
        row["variable_name"]: row["register"] for row in _rows("holding")
    }
    assert holding["remote_switch"] == "200"  # 40201
    assert holding["clock_year"] == "1000"  # 41001
    assert holding["active_power_control"] == "4000"  # 44001


def test_scaled_values_and_signs() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            1302: 0x0001,
            1303: 0xE240,
            1310: (-35) & 0xFFFF,
            1358: 2301,
            1359: 105,
            1367: 4998,
            1370: 0xFFFF,
            1371: 0xF830,
            1374: (-95) & 0xFFFF,
            1318: 6001,
            1319: 1234,
            1338: 25,
        }
    )
    assert info["energy_today"] == approx(12345.6)
    assert info["air_temperature"] == approx(-3.5)
    assert info["phase_1_voltage"] == approx(230.1)
    assert info["phase_1_current"] == approx(10.5)
    assert info["grid_frequency"] == approx(49.98)
    assert info["active_power"] == -2000
    assert info["power_factor"] == approx(-0.95)
    assert info["pv1_voltage"] == approx(600.1)
    assert info["pv1_current"] == approx(12.34)
    assert info["string_1_current"] == approx(2.5)


def test_identity_and_status_tables() -> None:
    registers: dict[int, int] = {
        1000: 3,
        1002: 0x4153,
        1003: 0x5731,
        1004: 0x3233,
        1026: 64,
        1027: 0x0001,
        1028: 0xE240,
        1308: 1,
        1377: 0,
        1378: 34,
    }
    info: dict[str, int | float | str] = _decode(registers)
    assert info["device_type_desc"] == "Three phase"
    assert info["grid_code_desc"] == "EN 50549-1"
    assert info["rated_power"] == 123456
    assert info["device_state_desc"] == "Normal"
    assert info["error_code_desc"] == "No error"
    assert _decode({1377: 0, 1378: 156})["warning_code_desc"] == "Internal fan warning"
    assert _decode({1377: 38})["error_code_desc"] == "Isolation fault"


def test_static_registers_are_startup_rows() -> None:
    names: set[str] = {
        e.variable_name for e in startup_entries(_load(), Registry_Type.INPUT)
    }
    assert {
        "device_type",
        "serial_number",
        "machine_type",
        "grid_code",
        "rated_power",
        "master_software_version",
        "safety_version",
        "grid_rated_voltage",
        "grid_rated_frequency",
    } <= names
    assert {"active_power", "pv1_voltage", "energy_today"}.isdisjoint(names)


def test_input_map_is_read_only_and_storage_registers_are_absent() -> None:
    rows: list[dict[str, str]] = _rows("input")
    assert {row["writable"] for row in rows} == {"R"}
    assert not [
        row for row in rows if int(row["register"].split("_")[0].split("~")[0]) >= 1600
    ]


def test_holding_writes_are_whole_registers_in_the_config_category() -> None:
    rows: list[dict[str, str]] = _rows("holding")
    writable: list[dict[str, str]] = [row for row in rows if row["writable"] == "RW"]
    assert len(writable) > 25
    for row in writable:
        assert row["register"].isdigit()
        assert row["ha_entity_category"] == "config"
    info: dict[str, int | float | str] = _decode(
        {200: 1, 4000: 1, 4006: 0, 5402: 8500}, Registry_Type.HOLDING
    )
    assert info["remote_switch_desc"] == "Power on"
    assert info["active_power_control_desc"] == "Enable"
    assert info["lvrt_desc"] == "Disable"
    assert info["active_power_set"] == approx(85.0)


def test_grid_protection_parameters_are_not_mapped() -> None:
    registers: set[int] = {int(row["register"]) for row in _rows("holding")}
    assert not any(
        5200 <= register <= 5700 and register != 5402 for register in registers
    )


def test_json_reads_both_register_types_and_declares_gaps() -> None:
    settings: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert settings["send_input_register"] is True
    assert settings["send_holding_register"] is True
    unreadable: dict[str, list[str]] = cast(
        "dict[str, list[str]]", settings["unreadable_registers"]
    )
    assert set(unreadable) == {"input", "holding"}
    assert "1018-1028" not in unreadable["input"]


def test_requests_never_span_the_gaps() -> None:
    settings: protocol_settings = _load()
    for registry, limit in (
        (Registry_Type.INPUT, 5000),
        (Registry_Type.HOLDING, 60000),
    ):
        ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
            settings.get_registry_map(registry), limit, init=True
        )
        for start, count in ranges:
            for low, high in settings.unreadable_registers.get(registry, []):
                assert not (start <= high and start + count - 1 >= low)
