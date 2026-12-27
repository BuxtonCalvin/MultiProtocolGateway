# Description: The Solarwatt Vision One map decodes the FoxESS H3-Smart register set: high-word-first 32-bit values, status bits and fault flags.
# File: test_solarwatt_maps.py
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
The Solarwatt Inverter vision one is a rebadged FoxESS H1-G2 WL hybrid that uses the FoxESS H3-Smart holding registers.
Addresses, scales, signs and fault bits come from the foxess_modbus project's H3-Smart definitions; 32-bit values
are two registers with the high word at the lower address.
"""

from __future__ import annotations

import csv
import json
import logging
import struct
from pathlib import Path

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL: str = "solarwatt_vision_one"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "solarwatt"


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


def _signed32(address: int, value: int) -> dict[int, int]:
    high, low = struct.unpack(">HH", struct.pack(">i", value))
    return {address: high, address + 1: low}


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{PROTOCOL}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def test_signed_32_bit_values_are_high_word_first() -> None:
    registers: dict[int, int] = {}
    registers.update(_signed32(39134, -1800))
    registers.update(_signed32(39126, -64036))
    registers.update(_signed32(38814, -12345))
    registers.update(_signed32(39237, -2500))
    registers.update(_signed32(39279, 2150))
    info: dict[str, int | float | str] = _decode(registers)
    assert info["inverter_power"] == -1800
    assert info["inverter_current"] == approx(-64.036)
    assert info["grid_power"] == approx(-1234.5)
    assert info["battery_power"] == -2500
    assert info["pv1_power"] == 2150


def test_scaled_single_register_values() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            39070: 3500,
            39071: 612,
            39123: 2310,
            39139: 5001,
            39141: (-55) & 0xFFFF,
            39227: 512,
            37609: 5120,
            37610: (-25) & 0xFFFF,
            37612: 87,
            37619: 3345,
            37632: 1234,
        }
    )
    assert info["pv1_voltage"] == approx(350.0)
    assert info["pv1_current"] == approx(6.12)
    assert info["grid_voltage"] == approx(231.0)
    assert info["grid_frequency"] == approx(50.01)
    assert info["inverter_temperature"] == approx(-5.5)
    assert info["battery_voltage"] == approx(51.2)
    assert info["bms_voltage"] == approx(512.0)
    assert info["bms_current"] == approx(-2.5)
    assert info["battery_soc"] == 87
    assert info["battery_cell_voltage_max"] == approx(3.345)
    assert info["battery_energy_remaining"] == approx(12.34)


def test_energy_counters_scale_to_kwh() -> None:
    registers: dict[int, int] = {39601: 0x0001, 39602: 0xE240, 39603: 0, 39604: 123}
    info: dict[str, int | float | str] = _decode(registers)
    assert info["solar_energy_total"] == approx(12345.6)
    assert info["solar_energy_today"] == approx(12.3)


def test_status_bits_and_faults() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            39063: (1 << 2),
            39066: 1,
            39067: (1 << 0) | (1 << 7),
            39068: (1 << 3),
            39069: (1 << 10),
        }
    )
    assert info["inverter_status_desc"] == "Operation"
    assert info["off_grid_desc"] == "Off grid"
    assert info["fault_1_desc"] == "PV over-voltage,Grid lost fault"
    assert info["fault_2_desc"] == "Inverter over-temperature fault"
    assert info["fault_3_desc"] == "BMS lost fault"


def test_versions_are_startup_rows_and_everything_is_read_only() -> None:
    names: set[str] = {
        e.variable_name for e in startup_entries(_load(), Registry_Type.HOLDING)
    }
    assert names == {"master_version", "slave_version", "manager_version"}
    assert {row["writable"] for row in _rows()} == {"R"}


def test_single_phase_scope_has_no_s_t_phase_or_pv3_rows() -> None:
    names: list[str] = [row["variable_name"] for row in _rows()]
    assert len(names) == len(set(names))
    assert not [name for name in names if "pv3" in name or "pv4" in name]
    assert not [name for name in names if name.endswith(("_s", "_t"))]


def test_json_reads_holding_registers_only() -> None:
    settings: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert settings["send_holding_register"] is True
    assert settings["send_input_register"] is False
    assert settings["baud"] == 9600
