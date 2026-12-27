# Description: The Mennekes AMTRON Charge Control map decodes the ECU error bitmap, milliampere currents and firmware string.
# File: test_mennekes_charge_control_maps.py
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
The AMTRON Charge Control, Professional and AMEDIO (ECU controller) serve Modbus TCP on port 502 with unit identifier 255
and answer only function code 03, so everything is a holding register.  32-bit values are high word first like the
MPG default.  The one exception is the error pair, which the vendor defines as word-swapped and byte-swapped and which
therefore carries a Register_Endian adjustment.

The expected values below come from the register list of the TenOfNine/Mennekes-HA-Integration Home Assistant
integration (MENNEKES ECU-BRx and ECU-BBx Modbus TCP Server Specification, revision 1.07), cross-checked against the
Bender-family table derived from the evcc charger driver.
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
)
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "mennekes"
NAME: str = "mennekes_amtron_charge_control"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(NAME)
    finally:
        logging.disable(logging.NOTSET)


def _swap16(value: int) -> int:
    return ((value & 0xFF) << 8) | ((value >> 8) & 0xFF)


def _put32(registers: dict[int, int], address: int, value: int) -> None:
    registers[address] = (value >> 16) & 0xFFFF
    registers[address + 1] = value & 0xFFFF


def _decode(registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{NAME}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def test_map_loads_and_names_are_unique() -> None:
    assert _load().get_registry_map(Registry_Type.HOLDING)
    names: list[str] = [row["variable_name"] for row in _rows()]
    assert len(names) == len(set(names))
    for suffix in ("input", "coil", "discrete"):
        assert not (PROTOCOL_DIR / f"{NAME}.{suffix}_registry_map.csv").exists(), (
            "the controller answers only function code 03"
        )


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{NAME}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_tcp"
    assert data["address"] == 255
    assert data["batch_size"] == 40
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is False
    assert data["send_coil_register"] is False
    assert data["send_discrete_register"] is False
    assert "baud" not in data, "a TCP protocol has no baud rate"


def test_32_bit_meter_values_are_high_word_first() -> None:
    registers: dict[int, int] = {}
    _put32(registers, 200, 12345)
    _put32(registers, 206, 11040)
    _put32(registers, 212, 16000)
    _put32(registers, 218, 987654)
    _put32(registers, 220, 7360)
    _put32(registers, 222, 231)
    info: dict[str, int | float | str] = _decode(registers)
    assert info["energy_l1"] == approx(12.345)
    assert info["power_l1"] == 11040
    assert info["current_l1"] == approx(16.0), "the register holds milliamperes"
    assert info["total_energy"] == approx(987.654)
    assert info["active_power"] == 7360
    assert info["voltage_l1"] == 231


def test_error_pair_is_word_and_byte_swapped() -> None:
    value: int = (1 << 21) | (1 << 5) | 1
    registers: dict[int, int] = {
        111: _swap16(value & 0xFFFF),
        112: _swap16((value >> 16) & 0xFFFF),
    }
    info: dict[str, int | float | str] = _decode(registers)
    assert info["error_codes_4_desc"] == "RCMB triggered,RCD triggered,No power"
    adjusted: dict[str, str] = {
        row["variable_name"]: row["adjustments"]
        for row in _rows()
        if row["adjustments"]
    }
    assert set(adjusted) == {"error_codes_4"}
    assert json.loads(adjusted["error_codes_4"]) == {
        "Register_Endian": "little_endian_byte_swap-DCBA"
    }


def test_firmware_is_four_ascii_characters() -> None:
    registers: dict[int, int] = {100: 0x302E, 101: 0x3931}
    assert _decode(registers)["firmware_version"] == "0.91"


def test_status_and_enum_descriptions() -> None:
    registers: dict[int, int] = {104: 6, 122: 4, 140: 5, 1000: 16, 706: 10, 705: 4200}
    info: dict[str, int | float | str] = _decode(registers)
    assert info["ocpp_charge_point_status_desc"] == "Charging"
    assert info["vehicle_cp_state_desc"] == "C Charging"
    assert info["relay_state_desc"] == "One phase active"
    assert info["hems_current_limit"] == 16
    assert info["signaled_current"] == 10
    assert info["charged_energy"] == 4200


def test_static_registers_are_startup_rows() -> None:
    settings: protocol_settings = _load()
    names: set[str] = {
        e.variable_name for e in startup_entries(settings, Registry_Type.HOLDING)
    }
    assert names == {
        "firmware_version",
        "modbus_protocol_version",
        "charge_point_model",
    }
    startup_rows: set[str] = {
        row["variable_name"] for row in _rows() if row["read_interval"] == "startup"
    }
    assert plain_ranges(
        settings,
        Registry_Type.HOLDING,
        startup_entries(settings, Registry_Type.HOLDING),
    ) == [(100, 2), (120, 2), (142, 10)], "the strings are read at their own length"
    assert startup_rows == names


def test_writable_and_optional_rows() -> None:
    rows: dict[str, dict[str, str]] = {row["variable_name"]: row for row in _rows()}
    assert {name for name, row in rows.items() if row["writable"] == "RW"} == {
        "hems_current_limit"
    }
    assert not any(row["writable"] == "WO" for row in rows.values())
    disabled: set[str] = {name for name, row in rows.items() if row["writable"] == "RD"}
    assert {
        "id_tag",
        "evccid",
        "ev_battery_state",
        "present_state_of_charge",
    } <= disabled
    assert {"energy_l1", "power_l1", "current_l1", "total_energy"}.isdisjoint(disabled)


def test_polling_never_reads_across_undocumented_registers() -> None:
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 50000, init=True
    )
    assert (104, 1) in ranges
    assert (111, 2) in ranges
    assert (1000, 1) in ranges
    for start, count in ranges:
        for first, last in (
            (102, 103),
            (105, 110),
            (113, 119),
            (123, 139),
            (141, 141),
            (202, 205),
            (707, 719),
            (731, 739),
        ):
            assert not (start <= last and first <= start + count - 1), (
                f"{start}+{count} spans the undocumented block {first}-{last}"
            )
