# Description: The Mennekes AMTRON HCC3 maps decode low-word-first counters, the byte-swapped name and the discrete flags.
# File: test_mennekes_hcc3_maps.py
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
The AMTRON Xtra and Premium (HCC3 controller) serve Modbus TCP on port 502 with unit identifier 255.  Readings sit in
input registers, settings in holding registers, hardware and configuration flags in discrete inputs and the reboot
command in a coil.  32-bit values are low word first (little_endian-CDAB) and the wallbox name keeps its first
character in the low byte of each register (big_endian_byte_swap-BADC), so those four rows carry an adjustment.

The expected values below come from the MENNEKES description "access to AMTRON with HCC3 via MODBUS-TCP" (v01,
2021-06-25), cross-checked against the evcc mennekes-hcc3 driver.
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

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "mennekes"
NAME: str = "mennekes_amtron_hcc3"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(NAME)
    finally:
        logging.disable(logging.NOTSET)


def _low_word_first(registers: dict[int, int], address: int, value: int) -> None:
    registers[address] = value & 0xFFFF
    registers[address + 1] = (value >> 16) & 0xFFFF


def _decode(
    registers: dict[int, int], registry_type: Registry_Type
) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(
        registers, settings.get_registry_map(registry_type)
    )


def _rows(kind: str) -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{NAME}.{kind}_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def test_all_four_maps_load_with_unique_names() -> None:
    settings: protocol_settings = _load()
    names: list[str] = []
    for registry_type, kind in (
        (Registry_Type.INPUT, "input"),
        (Registry_Type.HOLDING, "holding"),
        (Registry_Type.DISCRETE, "discrete"),
        (Registry_Type.COIL, "coil"),
    ):
        assert settings.get_registry_map(registry_type), kind
        names.extend(row["variable_name"] for row in _rows(kind))
    assert len(names) == len(set(names))


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{NAME}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_tcp"
    assert data["address"] == 255
    assert data["batch_size"] == 64
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is True
    assert data["send_coil_register"] is True
    assert data["send_discrete_register"] is True
    assert "baud" not in data, "a TCP protocol has no baud rate"


def test_32_bit_values_are_low_word_first() -> None:
    registers: dict[int, int] = {}
    _low_word_first(registers, 0x030B, 1234567890)
    _low_word_first(registers, 0x030D, 12345678)
    _low_word_first(registers, 0x030F, 11040)
    info: dict[str, int | float | str] = _decode(registers, Registry_Type.INPUT)
    assert info["serial_number"] == 1234567890
    assert info["charging_session_energy"] == 12345678
    assert info["actual_power"] == 11040
    adjusted: dict[str, str] = {
        row["variable_name"]: row["adjustments"]
        for row in _rows("input")
        if row["adjustments"]
    }
    assert set(adjusted) == {
        "serial_number",
        "charging_session_energy",
        "actual_power",
        "wallbox_name",
    }
    for name in ("serial_number", "charging_session_energy", "actual_power"):
        assert json.loads(adjusted[name]) == {"Register_Endian": "little_endian-CDAB"}
    assert json.loads(adjusted["wallbox_name"]) == {
        "Register_Endian": "big_endian_byte_swap-BADC"
    }


def test_wallbox_name_reads_first_character_from_the_low_byte() -> None:
    raw: bytes = b"Garage Wallbox" + bytes(10)
    registers: dict[int, int] = {
        0x0311 + index: raw[2 * index] | (raw[2 * index + 1] << 8)
        for index in range(12)
    }
    info: dict[str, int | float | str] = _decode(registers, Registry_Type.INPUT)
    assert info["wallbox_name"] == "Garage Wallbox"


def test_signed_temperatures_and_plain_values() -> None:
    registers: dict[int, int] = {
        0x0300: (-5) & 0xFFFF,
        0x0301: 21,
        0x0309: 16,
        0x030A: 32,
        0x0320: 1500,
        0x0328: 22080,
    }
    info: dict[str, int | float | str] = _decode(registers, Registry_Type.INPUT)
    assert info["hmi_temperature_internal"] == -5
    assert info["hmi_temperature_external"] == 21
    assert info["rated_current"] == 16
    assert info["installation_current"] == 32
    assert info["price_t1"] == 150, "1500 tenths of a eurocent is 150 ct per kWh"
    assert info["planned_max_power"] == 22080


def test_enum_descriptions() -> None:
    registers: dict[int, int] = {
        0x0302: 6,
        0x0303: 4,
        0x0304: 13,
        0x0305: 3,
        0x0306: 2,
        0x0307: 3,
    }
    info: dict[str, int | float | str] = _decode(registers, Registry_Type.INPUT)
    assert info["cp_state_desc"] == "C2 Charging"
    assert info["pp_state_desc"] == "32A"
    assert info["hcc3_error_code_desc"] == "Overtemperature"
    assert info["amtron_state_desc"] == "Charging"
    assert info["operation_mode_desc"] == "Time-managed"
    assert info["connector_type_desc"] == "Socket with shutter"


def test_discrete_flags() -> None:
    registers: dict[int, int] = {0x0200 + index: 0 for index in range(20)}
    registers[0x0204] = 1
    registers[0x020F] = 1
    info: dict[str, int | float | str] = _decode(registers, Registry_Type.DISCRETE)
    assert info["contactor_output"] == 1
    assert info["contactor_output_desc"] == "Closed"
    assert info["color_schema_desc"] == "Idle green, charge blue"
    assert info["autostart_charging_desc"] == "Disabled"


def test_static_rows_are_startup_rows() -> None:
    settings: protocol_settings = _load()
    assert {
        e.variable_name for e in startup_entries(settings, Registry_Type.INPUT)
    } == {"serial_number", "connector_type", "number_of_phases"}
    assert {
        e.variable_name for e in startup_entries(settings, Registry_Type.DISCRETE)
    } == {
        "temperature_sensor_installed",
        "local_fuses_installed",
        "energy_manager_installed",
        "external_tariff_switch_connected",
        "monitoring_relay_wired_to_1_phase",
    }
    assert not startup_entries(settings, Registry_Type.HOLDING)


def test_writable_flags_match_the_register_roles() -> None:
    holding: dict[str, str] = {
        row["variable_name"]: row["writable"] for row in _rows("holding")
    }
    assert holding == {
        "customer_current_limitation": "RW",
        "change_charge_state": "WO",
    }
    assert [row["writable"] for row in _rows("coil")] == ["WO"]
    for kind in ("input", "discrete"):
        assert {row["writable"] for row in _rows(kind)} == {"R"}, kind


def test_each_map_is_read_in_a_single_request() -> None:
    settings: protocol_settings = _load()
    assert settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.INPUT), 50000, init=True
    ) == [(0x0300, 41)]
    assert settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.DISCRETE), 50000, init=True
    ) == [(0x0200, 20)]
    assert settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 50000, init=True
    ) == [(0x0400, 1)], "the charge command register is write-only and never polled"
    assert not settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.COIL), 50000, init=True
    ), "the reboot coil is write-only and never polled"
