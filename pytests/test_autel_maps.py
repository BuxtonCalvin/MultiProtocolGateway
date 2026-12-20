# Description: The Autel MaxiCharger AC and DC maps decode 32-bit values high word first and keep model-specific rows Read Disabled.
# File: test_autel_maps.py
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
Autel MaxiCharger chargers answer Modbus TCP when the charger is set up as the EMS Modbus server.
Read-only values are input registers and the limits are holding registers; 32-bit values are high word first.
Rows the manual lists for only some AC models are Read Disabled, and write-only controls are never polled.

The expected values below come from the Autel Energy Management System manual (V4.1, section 5) and from register
reads a community user posted for a MaxiCharger (a 22000 W power limit read as registers 0 and 22000, and a 32 A
current limit as registers 0 and 3200).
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

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "autel"
AC: str = "autel_maxicharger"
DC: str = "autel_maxicharger_dc"


def _load(name: str) -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(name)
    finally:
        logging.disable(logging.NOTSET)


def _put(
    registers: dict[int, int], address: int, value: int, *, words: int = 1
) -> None:
    value &= (1 << (16 * words)) - 1
    for index in range(words):
        registers[address + index] = (value >> (16 * (words - 1 - index))) & 0xFFFF


def _text(registers: dict[int, int], address: int, text: str, length: int) -> None:
    padded: bytes = text.encode("ascii").ljust(length * 2, b"\x00")
    for index in range(length):
        registers[address + index] = int.from_bytes(
            padded[index * 2 : index * 2 + 2], "big"
        )


def _decode(
    name: str, registry_type: Registry_Type, registers: dict[int, int]
) -> dict[str, int | float | str]:
    settings: protocol_settings = _load(name)
    return settings.process_registery(
        registers, settings.get_registry_map(registry_type)
    )


def _rows(name: str, kind: str) -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{name}.{kind}_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _flags(name: str, kind: str) -> dict[str, str]:
    return {row["variable_name"]: row["writable"] for row in _rows(name, kind)}


def test_maps_load_and_names_are_unique() -> None:
    for name in (AC, DC):
        settings: protocol_settings = _load(name)
        assert settings.get_registry_map(Registry_Type.INPUT)
        assert settings.get_registry_map(Registry_Type.HOLDING)
        names: list[str] = [
            row["variable_name"]
            for kind in ("input", "holding")
            for row in _rows(name, kind)
        ]
        assert len(names) == len(set(names)), name
        assert not (PROTOCOL_DIR / f"{name}.coil_registry_map.csv").exists()
        assert not (PROTOCOL_DIR / f"{name}.discrete_registry_map.csv").exists()


def test_protocol_json_is_strictly_typed() -> None:
    for name in (AC, DC):
        data: dict[str, object] = json.loads(
            (PROTOCOL_DIR / f"{name}.json").read_text(encoding="utf-8")
        )
        assert data["transport"] == "modbus_tcp"
        assert data["batch_size"] == 64
        assert data["address"] == 1
        assert data["send_holding_register"] is True
        assert data["send_input_register"] is True
        assert data["send_coil_register"] is False
        assert data["send_discrete_register"] is False


def test_32_bit_values_decode_high_word_first_without_adjustments() -> None:
    for name in (AC, DC):
        for kind in ("input", "holding"):
            assert not any(row["adjustments"] for row in _rows(name, kind)), (
                f"{name} {kind}: no row needs an adjustment"
            )
    registers: dict[int, int] = {}
    _put(registers, 10005, 7360, words=2)
    _put(registers, 10009, 23050, words=2)
    _put(registers, 10011, 23110, words=2)
    _put(registers, 10013, 22990, words=2)
    _put(registers, 11027, 2450, words=2)
    info: dict[str, int | float | str] = _decode(AC, Registry_Type.INPUT, registers)
    assert info["charging_power"] == 7360
    assert info["voltage_l1"] == approx(230.5)
    assert info["voltage_l2"] == approx(231.1)
    assert info["voltage_l3"] == approx(229.9)
    assert info["connector_1_power_l1"] == 2450
    limits: dict[int, int] = {}
    _put(limits, 20000, 22000, words=2)
    _put(limits, 21000, 22000, words=2)
    _put(limits, 21002, 3200, words=2)
    _put(limits, 21004, 3200, words=2)
    held: dict[str, int | float | str] = _decode(AC, Registry_Type.HOLDING, limits)
    assert held["charging_power_limit"] == 22000
    assert held["connector_1_charging_power_limit"] == 22000
    assert held["connector_1_charging_current_limit"] == approx(32.0)
    assert held["connector_1_offline_power_limit"] == 3200


def test_enum_descriptions() -> None:
    registers: dict[int, int] = {10000: 10, 11145: 5}
    info: dict[str, int | float | str] = _decode(AC, Registry_Type.INPUT, registers)
    assert info["charger_status_desc"] == "Faulted"
    assert info["connector_1_type_desc"] == "AC Type 2"
    held: dict[str, int | float | str] = _decode(AC, Registry_Type.HOLDING, {0: 1})
    assert held["charging_control_mode_desc"] == "Current mode"
    dc: dict[str, int | float | str] = _decode(
        DC, Registry_Type.INPUT, {1000: 8, 1004: 3}
    )
    assert dc["charger_status_desc"] == "Unavailable"
    assert dc["connector_1_status_desc"] == "Charging"


def test_text_registers_decode_as_ascii() -> None:
    registers: dict[int, int] = {}
    _text(registers, 10100, "AE0007A1GRAC003591", 16)
    _text(registers, 100, "MAXICHARGER-AC-ELITE", 30)
    _text(registers, 130, "V1.51.00", 20)
    info: dict[str, int | float | str] = _decode(AC, Registry_Type.INPUT, registers)
    assert str(info["serial_number"]).strip("\x00 ") == "AE0007A1GRAC003591"
    assert str(info["product_type"]).strip("\x00 ") == "MAXICHARGER-AC-ELITE"
    assert str(info["software_version"]).strip("\x00 ") == "V1.51.00"


def test_static_registers_are_startup_rows() -> None:
    settings: protocol_settings = _load(AC)
    names: set[str] = {
        entry.variable_name for entry in startup_entries(settings, Registry_Type.INPUT)
    }
    assert names == {
        "product_type",
        "software_version",
        "serial_number",
        "number_of_connectors",
        "connector_1_type",
    }
    assert plain_ranges(
        settings,
        Registry_Type.INPUT,
        startup_entries(settings, Registry_Type.INPUT),
    ) == [(100, 50), (10100, 17), (11145, 1)], "strings are read at their own length"
    held: set[str] = {
        entry.variable_name
        for entry in startup_entries(_load(AC), Registry_Type.HOLDING)
    }
    assert held == set(), "link type and slave ID are Read Disabled startup rows"


def test_writable_flags_match_the_register_roles() -> None:
    holding: dict[str, str] = _flags(AC, "holding")
    controls: set[str] = {name for name, flag in holding.items() if flag == "WO"}
    assert controls == {
        "start_stop_charging",
        "lock_unlock_connector",
        "connector_1_start_stop_charging",
        "connector_1_lock_unlock",
        "connector_2_start_stop_charging",
        "connector_2_lock_unlock",
    }
    for name in (
        "charging_control_mode",
        "charging_power_limit",
        "offline_power_limit",
        "connector_1_charging_power_limit",
        "connector_1_charging_current_limit",
        "connector_1_offline_power_limit",
        "connector_1_offline_current_limit",
    ):
        assert holding[name] == "RW", name
    assert set(_flags(AC, "input").values()) <= {"R", "RD"}
    dc_hold: dict[str, str] = _flags(DC, "holding")
    assert set(dc_hold.values()) == {"RW", "RD"}
    assert dc_hold["charger_power_limit"] == "RW"
    assert dc_hold["connector_1_current_limit"] == "RW"
    assert dc_hold["connector_2_current_limit"] == "RD"


def test_model_specific_rows_are_read_disabled() -> None:
    inputs: dict[str, str] = _flags(AC, "input")
    holding: dict[str, str] = _flags(AC, "holding")
    for name in (
        "charging_time",
        "charged_energy",
        "current_l1",
        "power_l3",
        "max_charging_current",
        "max_charging_power",
        "connector_1_status",
        "connector_1_voltage_l1",
        "connector_2_status",
        "connector_2_type",
        "fault_code_eu",
    ):
        assert inputs[name] == "RD", name
    for name in (
        "voltage_l1",
        "voltage_l3",
        "charging_power",
        "charger_status",
        "connector_1_power_l1",
        "connector_1_power_l3",
        "connector_1_type",
    ):
        assert inputs[name] == "R", name
    for name in (
        "communication_timeout",
        "charging_current_limit",
        "offline_current_limit",
        "phase_switching_control",
        "connector_2_charging_power_limit",
    ):
        assert holding[name] == "RD", name


def test_polling_reads_only_documented_blocks_and_never_write_only_registers() -> None:
    settings: protocol_settings = _load(AC)
    assert settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.INPUT), 50000, init=True
    ) == [(10000, 1), (10005, 10), (11027, 6)]
    held: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 50000, init=True
    )
    assert held == [(0, 1), (20000, 6), (21000, 8)]
    for start, count in held:
        assert not (start <= 31001 and 30000 <= start + count - 1)
    for kind, registry_type in (
        ("input", Registry_Type.INPUT),
        ("holding", Registry_Type.HOLDING),
    ):
        for name in (AC, DC):
            loaded: protocol_settings = _load(name)
            ranges: list[tuple[int, int]] = loaded.calculate_registry_ranges(
                loaded.get_registry_map(registry_type), 50000, init=True
            )
            for start, count in ranges:
                assert not loaded.is_unreadable(
                    registry_type, start, start + count - 1
                ), f"{name} {kind}: {start}+{count} spans an undocumented register"


def test_dc_rows_follow_the_plus_four_offset_rule() -> None:
    rows: dict[str, str] = {
        row["variable_name"]: row["register"] for row in _rows(DC, "input")
    }
    for base, key in (
        (1000, "status"),
        (1100, "voltage"),
        (1200, "current"),
        (1300, "power"),
        (1400, "charging_time"),
        (1500, "session_energy"),
        (2200, "vehicle_soc"),
    ):
        assert rows[f"charger_{key}"] == str(base)
        assert rows[f"connector_1_{key}"] == str(base + 4)
        assert rows[f"connector_2_{key}"] == str(base + 8)
    holding: dict[str, str] = {
        row["variable_name"]: row["register"] for row in _rows(DC, "holding")
    }
    for base, key in (
        (1600, "power_limit"),
        (1700, "current_limit"),
        (1800, "offline_power_limit"),
        (1900, "offline_current_limit"),
    ):
        assert holding[f"charger_{key}"] == str(base)
        assert holding[f"connector_1_{key}"] == str(base + 4)
        assert holding[f"connector_2_{key}"] == str(base + 8)
    values: dict[int, int] = {}
    _put(values, 1104, 40000, words=2)
    _put(values, 1204, 12500, words=2)
    _put(values, 1304, 50000, words=2)
    _put(values, 1504, 1234)
    _put(values, 2204, 80)
    info: dict[str, int | float | str] = _decode(DC, Registry_Type.INPUT, values)
    assert info["connector_1_voltage"] == approx(400.0)
    assert info["connector_1_current"] == approx(125.0)
    assert info["connector_1_power"] == 50000
    assert info["connector_1_session_energy"] == approx(12.34)
    assert info["connector_1_vehicle_soc"] == 80


def test_unmapped_sensitive_registers_stay_out() -> None:
    names: set[str] = {
        row["variable_name"]
        for name in (AC, DC)
        for kind in ("input", "holding")
        for row in _rows(name, kind)
    }
    assert not {name for name in names if "token" in name or "rfid" in name}
