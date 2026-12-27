# Description: The Socomec Countis maps (E03/E04, E13/E14, E24 and ECi2) use the common 50512 block, hundredths-of-a-kWh energies and per-model serial settings.
# File: test_socomec_countis_maps.py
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
Countis meters share the common block of Socomec's older tables: the product identification at 50000, the measurements at
0xC550 (50512) in the table's 'unit / divisor' notation (V / 100, A / 1000, W / 0.1 meaning tens of watts), and the total
energies at 50946 in hundredths of a kWh.  Frequency is Hz / 100 on the E04 and Hz / 1000 on the E03, E13, E14 and E24.  The ECi2
is a pulse concentrator with seven inputs and a 64-bit count per input.
"""

from __future__ import annotations

import csv
import json
import logging
import struct
from pathlib import Path

import pytest

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "socomec"
E03: str = "socomec_countis_e03"
E04: str = "socomec_countis_e04"
E13: str = "socomec_countis_e13"
E24: str = "socomec_countis_e24"
ECI2: str = "socomec_countis_eci2"


def _load(name: str) -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(name)
    finally:
        logging.disable(logging.NOTSET)


def _decode(name: str, registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load(name)
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )


def _u32(address: int, value: int) -> dict[int, int]:
    high, low = struct.unpack(">HH", struct.pack(">I", value))
    return {address: high, address + 1: low}


def _s32(address: int, value: int) -> dict[int, int]:
    high, low = struct.unpack(">HH", struct.pack(">i", value))
    return {address: high, address + 1: low}


def _s64(address: int, value: int) -> dict[int, int]:
    words = struct.unpack(">HHHH", struct.pack(">q", value))
    return {address + index: word for index, word in enumerate(words)}


def _rows(name: str) -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{name}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _measurements() -> dict[int, int]:
    registers: dict[int, int] = {}
    registers.update(_u32(50520, 23010))
    registers.update(_u32(50526, 50010))
    registers.update(_u32(50528, 12345))
    registers.update(_s32(50536, -230))
    registers.update(_u32(50540, 2500))
    registers.update(_s32(50542, -950))
    registers.update(_s32(50544, -100))
    registers.update(_u32(50946, 123456))
    registers.update(_u32(50948, 2500))
    registers.update(_u32(50952, 5000))
    return registers


@pytest.mark.parametrize("name", [E03, E04, E13, E24])
def test_the_common_block_is_scaled_by_the_tables_unit_notation(name: str) -> None:
    info: dict[str, int | float | str] = _decode(name, _measurements())
    assert info["phase_1_n_voltage"] == approx(230.1)
    assert info["phase_1_current"] == approx(12.345)
    assert info["active_power"] == -2300
    assert info["apparent_power"] == 25000
    assert info["power_factor"] == approx(-0.95)
    assert info["phase_1_active_power"] == -1000
    assert info["energy_active_import"] == approx(1234.56)
    assert info["energy_reactive_import"] == approx(25.0)
    assert info["energy_active_export"] == approx(50.0)


def test_frequency_is_hz_over_100_on_the_e04_and_hz_over_1000_elsewhere() -> None:
    assert _decode(E04, _measurements())["frequency"] == approx(500.1)
    assert _decode(E03, _measurements())["frequency"] == approx(50.01)
    assert _decode(E13, _measurements())["frequency"] == approx(50.01)
    assert _decode(E24, _measurements())["frequency"] == approx(50.01)


def test_only_the_e24_has_the_three_phase_values() -> None:
    names: dict[str, set[str]] = {
        name: {row["variable_name"] for row in _rows(name)} for name in (E03, E13, E24)
    }
    for variable in (
        "line_12_voltage",
        "phase_3_n_voltage",
        "neutral_current",
        "system_current",
        "energy_apparent",
    ):
        assert variable in names[E24]
        assert variable not in names[E03]
        assert variable not in names[E13]
    info: dict[str, int | float | str] = _decode(
        E24, {**_u32(50514, 39850), **_u32(50524, 23100), **_u32(50950, 10000)}
    )
    assert info["line_12_voltage"] == approx(398.5)
    assert info["phase_3_n_voltage"] == approx(231.0)
    assert info["energy_apparent"] == approx(100.0)


def test_serial_settings_sit_where_each_model_documents_them() -> None:
    old: dict[str, int | float | str] = _decode(E04, {36865: 7, 36866: 3, 36867: 2})
    assert old["rs485_address"] == 7
    assert old["rs485_baud_rate_desc"] == "9600"
    assert old["rs485_parity_desc"] == "Even"
    new: dict[str, int | float | str] = _decode(
        E24, {57344: 9, 57345: 5, 57346: 1, 57347: 1}
    )
    assert new["rs485_address"] == 9
    assert new["rs485_baud_rate_desc"] == "38400"
    assert new["rs485_stop_bits_desc"] == "2"
    assert new["rs485_parity_desc"] == "Odd"


@pytest.mark.parametrize("name", [E03, E04, E13, E24, ECI2])
def test_identity_and_settings_are_startup_rows_and_nothing_is_writable(
    name: str,
) -> None:
    names: set[str] = {
        e.variable_name for e in startup_entries(_load(name), Registry_Type.HOLDING)
    }
    assert {
        "product_order_id",
        "product_id",
        "software_version",
        "vendor_name",
        "product_name",
        "rs485_address",
    } <= names
    assert {row["writable"] for row in _rows(name)} == {"R"}
    variable_names: list[str] = [row["variable_name"] for row in _rows(name)]
    assert len(variable_names) == len(set(variable_names))


def test_the_eci2_counts_pulses_per_input_and_reports_states() -> None:
    registers: dict[int, int] = {}
    registers.update(_s64(36870, 123456))
    registers.update(_u32(36868, 100))
    registers.update(_s64(36870 + 14 * 6, 9))
    registers.update(
        {
            36866: 1,
            36867: 0,
            51969: 0b101,
            57600: 3,
            57601: 12,
            57602: 26,
            57605: 15,
        }
    )
    info: dict[str, int | float | str] = _decode(ECI2, registers)
    assert info["input_1_total"] == 123456
    assert info["input_7_total"] == 9
    assert info["input_1_mode_desc"] == "Pulse meter"
    assert info["input_1_unit_desc"] == "Wh"
    assert _decode(ECI2, {36867: 10})["input_1_unit_desc"] == "kWh"
    assert info["input_1_weight"] == approx(10.0)
    assert info["input_state_desc"] == "Input 1,Input 3"
    assert info["clock_day"] == 3
    assert info["clock_second"] == 15


@pytest.mark.parametrize("name", [E03, E04, E13, E24, ECI2])
def test_requests_never_span_the_declared_gaps(name: str) -> None:
    settings: protocol_settings = _load(name)
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 60000, init=True
    )
    for start, count in ranges:
        for low, high in settings.unreadable_registers[Registry_Type.HOLDING]:
            assert not (start <= high and start + count - 1 >= low)


@pytest.mark.parametrize("name", [E03, E04, E13, E24, ECI2])
def test_json_is_modbus_rtu_with_only_the_code_tables_it_uses(name: str) -> None:
    settings: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{name}.json").read_text(encoding="utf-8")
    )
    assert settings["transport"] == "modbus_rtu"
    assert settings["send_holding_register"] is True
    assert "baud_rate_codes" in settings
    assert "load_status_codes" not in settings, (
        "the load tables belong to the DIRIS generation-2 maps"
    )
