# Description: The Chisage Jup map decodes the vendor's signed values, totals and status bits.
# File: test_chisage_maps.py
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
Registers follow the Chisage Jup Modbus Protocol V1.0.5.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

from classes.discovery.startup import startup_entries
from classes.protocol_settings import Registry_Type, protocol_settings
from pytests.conftest import approx

PROTOCOL: str = "chisage_jup"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "chisage"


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


def _startup_names() -> set[str]:
    return {
        entry.variable_name for entry in startup_entries(_load(), Registry_Type.HOLDING)
    }


def test_map_loads_and_names_are_unique() -> None:
    names: list[str] = [row["variable_name"] for row in _rows()]
    assert all(names)
    assert len(names) == len(set(names))
    assert len(names) == 157


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_rtu"
    assert data["baud"] == 9600
    assert data["batch_size"] == 40
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is False


def test_signed_values_and_totals() -> None:
    info: dict[str, int | float | str] = _decode(
        {43: 0xFF9C, 2066: 1, 2067: 0, 2645: 0xFC18}
    )
    assert info["battery_current"] == approx(-10.0)
    assert info["pv_energy_total"] == approx(6553.6)
    assert info["battery_discharge_current_max"] == approx(-100.0)


def test_status_bits_are_named() -> None:
    assert "Over Temperature" in str(_decode({0: 1 << 4})["inverter_status_desc"])


def test_settings_are_read_at_startup() -> None:
    names: set[str] = _startup_names()
    assert {"battery_voltage_max", "bms_protocol"} <= names
    assert "battery_soc" not in names


def test_map_is_read_only() -> None:
    assert {row["writable"] for row in _rows()} == {"R"}
