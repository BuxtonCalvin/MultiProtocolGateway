# Description: The Mennekes AMTRON map decodes big-endian floats and counters and keeps the heartbeat and restart write-only.
# File: test_mennekes_maps.py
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
The AMTRON 4You 300, Compact 2.0s and Start 2.0s answer Modbus RTU with everything readable as holding registers.
Measurements are IEEE floats and counters are 32-bit integers, both high word first, so no row needs an adjustment.
Identity registers are read once per connection, the settings block is read slowly, and the heartbeat and restart
registers are write-only and never polled.

The expected values below come from the MENNEKES Modbus RTU Specification (revision 2.5, layout v01.03) as restated in
the memphi2/ha-mennekes-amtron integration and cross-checked against the evcc mennekes-compact driver.
"""

from __future__ import annotations

import csv
import json
import logging
import struct
from pathlib import Path

from classes.discovery.startup import plain_ranges, startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "mennekes"
NAME: str = "mennekes_amtron"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(NAME)
    finally:
        logging.disable(logging.NOTSET)


def _floats(values: dict[int, float]) -> dict[int, int]:
    registers: dict[int, int] = {}
    for address, value in values.items():
        raw: bytes = struct.pack(">f", value)
        registers[address] = int.from_bytes(raw[:2], "big")
        registers[address + 1] = int.from_bytes(raw[2:], "big")
    return registers


def _put(
    registers: dict[int, int], address: int, value: int, *, words: int = 1
) -> None:
    value &= (1 << (16 * words)) - 1
    for index in range(words):
        registers[address + index] = (value >> (16 * (words - 1 - index))) & 0xFFFF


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
    assert not (PROTOCOL_DIR / f"{NAME}.input_registry_map.csv").exists()


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{NAME}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_rtu"
    assert data["baud"] == 57600
    assert data["batch_size"] == 40
    assert data["address"] == 50
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is False
    assert data["send_coil_register"] is False
    assert data["send_discrete_register"] is False


def test_floats_decode_high_word_first_without_adjustments() -> None:
    registers: dict[int, int] = _floats(
        {
            0x0500: 15.5,
            0x0502: 15.25,
            0x0506: 231.5,
            0x050C: 3560.0,
            0x0512: 10680.0,
            0x0302: 16.0,
            0x0900: 41.5,
            0x0B02: 7.25,
            0x1000: 1234.5,
        }
    )
    info: dict[str, int | float | str] = _decode(registers)
    assert info["current_l1"] == approx(15.5)
    assert info["current_l2"] == approx(15.25)
    assert info["voltage_l1"] == approx(231.5)
    assert info["power_l1"] == approx(3560.0)
    assert info["power_total"] == approx(10680.0)
    assert info["charging_current_ems"] == approx(16.0)
    assert info["temperature"] == approx(41.5)
    assert info["session_energy"] == approx(7.25)
    assert info["energy_total"] == approx(1234.5)
    assert not any(row["adjustments"] for row in _rows()), "no row needs an adjustment"


def test_32_bit_counters_are_high_word_first() -> None:
    registers: dict[int, int] = {}
    _put(registers, 0x0B04, 3 * 3600 + 25, words=2)
    _put(registers, 0x1002, 70000, words=2)
    info: dict[str, int | float | str] = _decode(registers)
    assert info["session_duration"] == 3 * 3600 + 25
    assert info["sessions_total"] == 70000


def test_enum_descriptions() -> None:
    registers: dict[int, int] = {}
    for address, value in {
        0x0000: 0x0103,
        0x0100: 5,
        0x0108: 28,
        0x0D02: 2,
        0x0D03: 3,
        0x0D05: 1,
        0x0D06: 0,
        0x0E00: 2011,
        0x0311: 2,
        0x030C: 2,
    }.items():
        _put(registers, address, value)
    info: dict[str, int | float | str] = _decode(registers)
    assert info["modbus_layout_version_desc"] == "v01.03"
    assert info["evse_state_desc"] == "Charging"
    assert info["cp_state_desc"] == "C2 Charging"
    assert info["cable_lock_status_desc"] == "Locked"
    assert info["solar_charging_mode_desc"] == "Sunshine+"
    assert info["charging_release_desc"] == "Allowed"
    assert info["lock_evse_desc"] == "Unlocked"
    assert info["error_code_desc"] == "Vehicle drew more current than signaled"
    assert info["grid_phases_connected_desc"] == "L1, L2 and L3"
    assert info["phase_options_hw_desc"] == "One or three phases"


def test_static_registers_are_startup_rows() -> None:
    settings: protocol_settings = _load()
    names: set[str] = {
        e.variable_name for e in startup_entries(settings, Registry_Type.HOLDING)
    }
    assert names == {
        "modbus_layout_version",
        "firmware_version",
        "serial_number",
        "article_number",
    }
    startup_rows: set[str] = {
        row["variable_name"] for row in _rows() if row["read_interval"] == "startup"
    }
    assert plain_ranges(
        settings,
        Registry_Type.HOLDING,
        startup_entries(settings, Registry_Type.HOLDING),
    ) == [(0x0000, 9), (0x0013, 16)], "the strings are read at their own length"
    assert startup_rows == names


def test_writable_flags_match_the_register_roles() -> None:
    writable: dict[str, str] = {
        row["variable_name"]: row["writable"] for row in _rows()
    }
    assert writable["heartbeat"] == "WO"
    assert writable["system_restart"] == "WO"
    for name in (
        "charging_current_ems",
        "solar_charging_mode",
        "requested_phases",
        "charging_release",
        "lock_evse",
    ):
        assert writable[name] == "RW", name
    read_only: set[str] = {
        name
        for name, mode in writable.items() # type: ignore
        if name
        not in {
            "heartbeat",
            "system_restart",
            "charging_current_ems",
            "solar_charging_mode",
            "requested_phases",
            "charging_release",
            "lock_evse",
        }
    }
    assert {writable[name] for name in read_only} == {"R"}


def test_settings_block_is_read_slowly() -> None:
    slow: dict[str, str] = {
        row["variable_name"]: row["read_interval"]
        for row in _rows()
        if 0x0300 <= int(row["register"].split("~")[0], 16) <= 0x0314
        and row["writable"] == "R"
    }
    assert slow
    assert set(slow.values()) == {"60x"}


def test_polling_never_reads_across_undocumented_registers() -> None:
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 50000, init=True
    )
    assert (0x0500, 20) in ranges
    assert (0x0300, 8) in ranges
    assert (0x0D02, 5) in ranges
    for start, count in ranges:
        for first, last in (
            (0x0009, 0x0012),
            (0x0104, 0x0107),
            (0x0109, 0x0113),
            (0x0308, 0x0309),
            (0x030B, 0x030B),
            (0x0D01, 0x0D01),
            (0x0D07, 0x0D18),
        ):
            assert not (start <= last and first <= start + count - 1), (
                f"{start:#06x}+{count} spans the undocumented block {first:#06x}"
            )
    assert not any(start in (0x0D00, 0x0D19) for start, _ in ranges), (
        "the heartbeat and restart registers are write-only and never polled"
    )
