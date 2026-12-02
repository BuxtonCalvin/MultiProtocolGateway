# Description: The SolarMax map decodes the community Modbus TCP registers: 0.1 W 32-bit powers, whole-kWh totals and the ASCII version.
# File: test_solarmax_maps.py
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
SolarMax SMT and SP string inverters answer Modbus TCP on port 502 (not RS485, which speaks MaxComm).  The registers come
from community reports of the official point list; 32-bit values put the high word at the lower register and the
power registers hold 0.1 W.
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

PROTOCOL: str = "solarmax"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "solarmax"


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


def test_32_bit_powers_are_high_word_first_in_tenths_of_a_watt() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            4151: 0x0001,
            4152: 0x86A0,
            4153: 0xFFFF,
            4154: 0xFF9C,
            4114: 0,
            4115: 21500,
            4155: 0,
            4156: 30000,
        }
    )
    assert info["active_power"] == approx(10000.0)
    assert info["reactive_power"] == approx(-10.0)
    assert info["pv1_power"] == approx(2150.0)
    assert info["power_max_today"] == approx(3000.0)


def test_scaled_single_registers() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            4097: 2310,
            4098: 65,
            4101: 5001,
            4112: 3500,
            4113: 62,
            4116: 3400,
            4117: 55,
            4107: 3300,
            4108: 40,
            4124: 41,
            4136: 8500,
            4157: 980,
        }
    )
    assert info["grid_voltage"] == approx(231.0)
    assert info["grid_current"] == approx(6.5)
    assert info["grid_frequency"] == approx(50.01)
    assert info["pv1_voltage"] == approx(350.0)
    assert info["pv1_current"] == approx(6.2)
    assert info["pv2_voltage"] == approx(340.0)
    assert info["pv3_voltage"] == approx(330.0)
    assert info["pv3_current"] == approx(4.0)
    assert info["inverter_temperature"] == 41
    assert info["energy_today"] == 8500
    assert info["power_factor"] == approx(0.98)


def test_lifetime_counters_and_version() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            4129: 0,
            4130: 12345,
            4131: 0,
            4132: 6789,
            6672: 0x5632,
            6673: 0x2E31,
            6674: 0,
            6675: 0,
            6676: 0,
            6677: 0,
            6678: 0,
            6679: 0,
        }
    )
    assert info["energy_total"] == 12345
    assert info["run_time_total"] == 6789
    assert info["software_version"] == "V2.1"


def test_only_the_version_is_a_startup_row_and_everything_is_read_only() -> None:
    names: set[str] = {
        e.variable_name for e in startup_entries(_load(), Registry_Type.HOLDING)
    }
    assert names == {"software_version"}
    assert {row["writable"] for row in _rows()} == {"R"}
    variable_names: list[str] = [row["variable_name"] for row in _rows()]
    assert len(variable_names) == len(set(variable_names))


def test_json_is_modbus_tcp_with_declared_gaps() -> None:
    settings: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert settings["transport"] == "modbus_tcp"
    assert settings["send_holding_register"] is True
    assert settings["send_input_register"] is False
    unreadable: dict[str, list[str]] = cast(
        "dict[str, list[str]]", settings["unreadable_registers"]
    )
    assert "4137-4149" in unreadable["holding"]


def test_requests_never_span_the_gaps() -> None:
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 60000, init=True
    )
    for start, count in ranges:
        for low, high in settings.unreadable_registers[Registry_Type.HOLDING]:
            assert not (start <= high and start + count - 1 >= low)
    assert (4150, 8) in ranges
