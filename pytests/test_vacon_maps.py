# Description: The Vacon 8000 Solar map addresses parameter IDs as ID minus one and declares the gaps between them unreadable.
# File: test_vacon_maps.py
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
The Vacon 8000 Solar inverter exposes its keypad monitoring values over the Vacon NX Modbus option boards.  A parameter
ID is read at wire address ID - 1, several IDs share a request only when they are consecutive, and the manual does not
state every scale; the assumed scales are documented in the CSV header.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import cast

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL: str = "vacon_solar_8000_solar_inverter"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "vacon"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(PROTOCOL)
    finally:
        logging.disable(logging.NOTSET)


def _decode(registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{PROTOCOL}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def test_registers_are_the_parameter_id_minus_one() -> None:
    by_name: dict[str, int] = {
        row["variable_name"]: int(row["register"]) for row in _rows()
    }
    assert by_name["output_power"] == 1706  # ID 1707
    assert by_name["energy_today"] == 1707  # ID 1708
    assert by_name["energy_yesterday"] == 1732  # ID 1733
    assert by_name["ac_voltage"] == 1708  # ID 1709
    assert by_name["ac_frequency"] == 1834  # ID 1835
    assert by_name["output_current"] == 1833  # ID 1834
    assert by_name["fault_code"] == 98  # ID 99
    assert by_name["dc_link_voltage"] == 1107  # ID 1108


def test_scaled_values_and_signs() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            1706: 194,
            1707: 1255,
            1732: 800,
            1708: 690,
            1834: (-5001) & 0xFFFF,
            1833: 1234,
            1107: 700,
            1108: (-12) & 0xFFFF,
            1199: 10000,
        }
    )
    assert info["output_power"] == approx(19.4)
    assert info["energy_today"] == approx(125.5)
    assert info["energy_yesterday"] == approx(80.0)
    assert info["ac_voltage"] == 690
    assert info["ac_frequency"] == approx(-50.01)
    assert info["output_current"] == approx(123.4)
    assert info["dc_link_voltage"] == 700
    assert info["unit_temperature"] == -12
    assert info["dc_voltage_reference"] == approx(100.0)


def test_fault_code_is_described() -> None:
    info: dict[str, int | float | str] = _decode({98: 14})
    assert info["fault_code_desc"] == "Inverter overtemperature"
    assert _decode({98: 0})["fault_code_desc"] == "No fault"
    assert _decode({98: 77})["fault_code_desc"] == "DC ground fault"


def test_requests_never_span_the_gaps_between_ids() -> None:
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 3000, init=True
    )
    unreadable: list[tuple[int, int]] = settings.unreadable_registers[
        Registry_Type.HOLDING
    ]
    for start, count in ranges:
        for low, high in unreadable:
            assert not (start <= high and start + count - 1 >= low)
    assert (1706, 3) in ranges, "IDs 1707 to 1709 are consecutive and share a read"
    assert (1730, 3) in ranges
    assert (1833, 2) in ranges


def test_json_declares_the_serial_defaults_and_gaps() -> None:
    settings: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert settings["baud"] == 9600
    assert settings["send_holding_register"] is True
    assert settings["send_input_register"] is False
    unreadable: dict[str, list[str]] = cast(
        "dict[str, list[str]]", settings["unreadable_registers"]
    )
    assert unreadable["holding"][0] == "99-1106"


def test_all_rows_are_read_only_polled_rows() -> None:
    rows: list[dict[str, str]] = _rows()
    assert {row["writable"] for row in rows} == {"R"}
    assert {row["read_interval"] for row in rows} == {""}
