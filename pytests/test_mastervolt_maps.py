# Description: The Mastervolt SunMaster converter map decodes the CEL-MAR manual's examples.
# File: test_mastervolt_maps.py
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
The registers are those of the CEL-MAR ADA-4040PC3 SunMaster to Modbus RTU converter.  The values below come from the
worked examples in section 8.3.1 of its manual.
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

PROTOCOL: str = "mastervolt_sunmaster_es4_6"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "mastervolt"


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
    assert len(names) == 13


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_rtu"
    assert data["baud"] == 19200
    assert data["batch_size"] == 15
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is False
    assert data["send_coil_register"] is False
    assert data["send_discrete_register"] is False


def test_manual_examples_decode_with_the_divider_table() -> None:
    info: dict[str, int | float | str] = _decode(
        {2: 0x00F0, 3: 0x00F0, 4: 0x1388, 5: 0x00DF, 6: 0x00DF, 7: 6, 10: 32}
    )
    assert info["pv_voltage"] == approx(24.0)
    assert info["pv_current"] == approx(2.4)
    assert info["grid_frequency"] == approx(50.0)
    assert info["grid_voltage"] == 223
    assert info["grid_current"] == approx(2.23)
    assert info["grid_power"] == 6
    assert info["inverter_temperature"] == 32


def test_energy_and_operating_time_are_high_word_first() -> None:
    info: dict[str, int | float | str] = _decode({8: 0, 9: 0x0B90, 11: 0, 12: 0xF0DF})
    assert info["energy_total"] == approx(29.6)
    assert info["operating_time"] == approx(61663 / 60, abs=0.01)


def test_status_bits_are_named() -> None:
    status: str = str(_decode({1: (1 << 15) | (1 << 2)})["inverter_status_desc"])
    assert "Inverter On" in status
    assert "No Grid or ENS Shutdown" in status
    assert "Insulation Fault" not in status


def test_inverter_type_is_the_only_startup_row() -> None:
    names: set[str] = {
        entry.variable_name for entry in startup_entries(_load(), Registry_Type.HOLDING)
    }
    assert names == {"inverter_type"}
