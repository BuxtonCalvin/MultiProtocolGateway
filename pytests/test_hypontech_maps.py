# Description: The Hypontech map decodes addresses, 32-bit values, strings and writable rows.
# File: test_hypontech_maps.py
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
Values follow the community Home Assistant integration that reads a Hypontech HPT-10000.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

from classes.discovery.startup import startup_entries
from classes.protocol_settings import Registry_Type, protocol_settings
from pytests.conftest import approx

PROTOCOL: str = "hypontech_pv_ongrid_inverter_1_phase"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "hypontech"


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
    assert len(names) == 60


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_rtu"
    assert data["baud"] == 9600
    assert data["batch_size"] == 41
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is False


def test_32_bit_values_are_signed_and_high_word_first() -> None:
    info: dict[str, int | float | str] = _decode(
        {30100: 0xFFFF, 30101: 0xFC18, 30154: 0x46F3, 30155: 0x0000}
    )
    assert info["output_active_power"] == -1000
    assert info["energy_total_float"] == approx(31104.0)


def test_fault_codes_are_described() -> None:
    assert _decode({30117: 9})["fault_code_desc"] == "No utility fault"


def test_identification_is_read_at_startup() -> None:
    names: set[str] = _startup_names()
    assert {"serial_number", "model_name", "rated_power"} <= names
    assert "output_active_power" not in names


def test_only_control_rows_are_writable() -> None:
    writable: set[str] = {
        row["variable_name"] for row in _rows() if row["writable"] == "RW"
    }
    assert writable == {
        "power_control_mode",
        "meter_limit_power",
        "meter_type",
        "active_power_setpoint",
        "run_command",
    }
