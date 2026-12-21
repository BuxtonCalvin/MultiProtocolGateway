# Description: The Fortona 48TL200 (FZSoNick) map decodes the offset current and temperature, the LED fields and the warning and alarm bits.
# File: test_fortona_maps.py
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
The vendor Modbus document for the FZSoNick 48TL200 is not public.  The map follows the Victron Venus OS driver
dbus-fzsonick-48tl, which reads input registers 999 to 1054 at 115200 baud.  The battery stores signed integers with an
offset: the current is (signed raw - 10000) / 100 amperes and the temperature is (signed raw - 400) / 10 degrees C.
The warning and alarm flags are 64-bit fields spread over four registers each (1005 to 1008 and 1009 to 1012).  The
firmware version in register 1054 is the only startup row.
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

PROTOCOL: str = "fortona_48tl200_fzsonick"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "fortona"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(PROTOCOL)
    finally:
        logging.disable(logging.NOTSET)


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{PROTOCOL}.input_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _decode(registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.INPUT)
    )


def test_map_loads_and_names_are_unique() -> None:
    settings: protocol_settings = _load()
    assert settings.get_registry_map(Registry_Type.INPUT)
    names: list[str] = [row["variable_name"] for row in _rows()]
    assert all(names), "every row has a variable name"
    assert len(names) == len(set(names))
    assert len(names) == 38
    assert all(row["writable"] == "R" for row in _rows()), "no writable registers"


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_rtu"
    assert data["baud"] == 115200
    assert data["batch_size"] == 56
    assert data["address"] == 2
    assert data["send_holding_register"] is False
    assert data["send_input_register"] is True
    assert data["send_coil_register"] is False
    assert data["send_discrete_register"] is False


def test_voltage_and_state_of_charge_scaling() -> None:
    info: dict[str, int | float | str] = _decode({999: 5123, 1001: 5200, 1053: 855})
    assert info["battery_voltage"] == approx(51.23)
    assert info["bus_voltage"] == approx(52.0)
    assert info["battery_soc"] == approx(85.5)


def test_current_is_offset_and_signed() -> None:
    expected: dict[int, float] = {
        10000: 0.0,
        10250: 2.5,
        9750: -2.5,
        0: -100.0,
        0xFFFF: -100.01,
    }
    for raw, amperes in expected.items():
        info: dict[str, int | float | str] = _decode({1000: raw})
        assert info["battery_current"] == approx(amperes), raw


def test_temperature_is_offset_and_scaled() -> None:
    expected: dict[int, float] = {3400: 300.0, 410: 1.0, 400: 0.0, 300: -10.0}
    for raw, celsius in expected.items():
        info: dict[str, int | float | str] = _decode({1003: raw})
        assert info["battery_temperature"] == approx(celsius), raw


def test_led_fields_decode_two_bits_each() -> None:
    raw: int = 1 | (2 << 2) | (3 << 4)
    info: dict[str, int | float | str] = _decode({1004: raw})
    assert info["led_green_desc"] == "On"
    assert info["led_amber_desc"] == "Blinking Slow"
    assert info["led_blue_desc"] == "Blinking Fast"
    assert info["led_red_desc"] == "Off"


def test_io_status_bits() -> None:
    info: dict[str, int | float | str] = _decode({1013: 0b1000101})
    assert info["main_switch_closed"] == 1
    assert info["internal_fan_active"] == 1
    assert info["heater_on"] == 1
    assert info["alarm_output_active"] == 0
    assert info["remote_state"] == 0


def test_warning_and_alarm_bits_span_the_flag_words() -> None:
    registers: dict[int, int] = {
        1005: 1 << 6,
        1006: 1 << 10,
        1007: 1,
        1008: 0,
        1009: 1 << 7,
        1010: 1 << 11,
        1011: 0,
        1012: 0,
    }
    info: dict[str, int | float | str] = _decode(registers)
    assert info["warning_low_voltage"] == 1, "bit 6 of the first warning word"
    assert info["warning_high_charge_current"] == 1, "bit 26 of the warning flags"
    assert info["warning_low_soc"] == 1, "bit 32 of the warning flags"
    assert info["alarm_low_voltage"] == 1, "bit 7 of the first alarm word"
    assert info["alarm_high_charge_current"] == 1, "bit 27 of the alarm flags"
    assert info["warning_high_voltage_desc"] == "Inactive"
    assert info["alarm_cell_imbalance_desc"] == "Inactive"


def test_firmware_version_is_the_only_startup_row() -> None:
    settings: protocol_settings = _load()
    names: set[str] = {
        entry.variable_name for entry in startup_entries(settings, Registry_Type.INPUT)
    }
    assert names == {"firmware_version"}
    info: dict[str, int | float | str] = _decode({1054: 0x0A1B})
    assert str(info["firmware_version"]).upper() == "0A1B"
