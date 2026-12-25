# Description: The Legrand EMDX3 map decodes the vendor example, 32-bit values and the startup rows.
# File: test_legrand_maps.py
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
The registers follow the Legrand EMDX3 Cat. No. 046 76 Modbus table v1.01.  The table gives one worked example: a
phase voltage of 2300 reads as 23.00 V at the 0.01 V scale (the table's own text says 230 V, which the scale does not
support).
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

from classes.discovery.startup import plain_ranges, startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)
from pytests.conftest import approx

PROTOCOL: str = "legrand_emdx3"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "legrand"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(PROTOCOL)
    finally:
        logging.disable(logging.NOTSET)


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{PROTOCOL}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _decode(registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )


def test_map_loads_and_names_are_unique() -> None:
    assert _load().get_registry_map(Registry_Type.HOLDING)
    names: list[str] = [row["variable_name"] for row in _rows()]
    assert all(names), "every row has a variable name"
    assert len(names) == len(set(names))
    assert len(names) == 96


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_rtu"
    assert data["baud"] == 9600
    assert data["batch_size"] == 32
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is False
    assert data["send_coil_register"] is False
    assert data["send_discrete_register"] is False


def test_32_bit_measurements_are_high_word_first_and_scaled() -> None:
    info: dict[str, int | float | str] = _decode(
        {50520: 0, 50521: 23000, 50528: 0x0001, 50529: 0x0000}
    )
    assert info["voltage_l1"] == approx(230.0)
    assert info["current_l1"] == approx(65.536)


def test_power_is_signed() -> None:
    info: dict[str, int | float | str] = _decode(
        {50536: 0xFFFF, 50537: 0xFF9C, 50542: 0xFFFF, 50543: 0xFC4A}
    )
    assert info["active_power_total"] == approx(-1.0)
    assert info["power_factor_total"] == approx(-0.95)


def test_thd_uses_tenths_of_a_percent() -> None:
    assert _decode({51536: 25})["thd_u12"] == approx(2.5)


def test_configuration_is_read_at_startup_within_the_batch_size() -> None:
    settings: protocol_settings = _load()
    entries: list[registry_map_entry] = startup_entries(settings, Registry_Type.HOLDING)
    names: set[str] = {entry.variable_name for entry in entries}
    assert {"ct_primary", "ct_secondary", "network_type"} <= names
    assert "relay_state" not in names
    assert "system_action" not in names
    ranges: list[tuple[int, int]] = plain_ranges(
        settings, Registry_Type.HOLDING, entries
    )
    assert all(count <= 32 for _, count in ranges)


def test_command_registers_are_write_only() -> None:
    writable: dict[str, str] = {
        row["variable_name"]: row["writable"] for row in _rows()
    }
    assert writable["reset_command"] == "WO"
    assert writable["system_action"] == "WO"
