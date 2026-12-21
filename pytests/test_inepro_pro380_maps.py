# Description: The Inepro PRO380-Mod map (also sold by KDK Dornscheidt) decodes high-word-first floats, reads its setup once and never spans two register blocks.
# File: test_inepro_pro380_maps.py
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
The PRO380-Mod publishes three register blocks: setup and status from 0x4000, instantaneous values from 0x5000 and energy
counters from 0x6000.  Every measurement is an IEEE float32 with the high word first (the manual's "Float ABCD"), so no row
needs an adjustment.  The meter is reported to answer a read that spans two blocks with a timeout, so the protocol file sets
batch_size 32 and the polled requests are checked here never to cross from one block into the next.

KDK Dornscheidt (KDK3D-100AM43 and KDK3D-06AM43) and Solar-Log sell the same meter, so ``dornscheidt_pro380`` carries the
same map as ``inepro_inepro_pro380``.

The expected register table below is transcribed separately from the Inepro PRO380 user manual v2.18-6, Appendix 3
(A3.2 Modbus register map): address, content, length in registers and unit.
"""

from __future__ import annotations

import csv
import json
import logging
import struct
from pathlib import Path

import pytest

from classes.discovery.startup import plain_ranges, startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)
from pytests.conftest import approx

PROTOCOLS_DIR: Path = Path(__file__).resolve().parents[1] / "protocols"
FOLDERS: dict[str, str] = {
    "inepro_inepro_pro380": "inepro",
    "dornscheidt_pro380": "dornscheidt",
}
NAMES: list[str] = list(FOLDERS)

MANUAL_TABLE: str = """
4000|Serial number|2|
4002|Meter code|1|
4003|Modbus ID|1|
4004|Baud rate|1|
4005|Protocol version|2|
4007|Software version|2|
4009|Hardware version|2|
400B|Meter amps|1|A
400C|CT ratio|1|A
400D|S0 output rate|2|imp/kWh
400F|Combination code|1|
4010|LCD cycle time|1|s
4011|Parity setting|1|
4012|Current direction|1|
4013|L2 Current direction|1|
4014|L3 Current direction|1|
4015|Error code|1|
4016|Power down counter|1|
4017|Present quadrant|1|
4018|L1 Quadrant|1|
4019|L2 Quadrant|1|
401A|L3 Quadrant|1|
401B|Checksum|2|
401D|Active status word|2|
401F|CT mode|1|A
5000|Voltage|2|V
5002|L1 Voltage|2|V
5004|L2 Voltage|2|V
5006|L3 Voltage|2|V
5008|Grid frequency|2|Hz
500A|Current|2|A
500C|L1 Current|2|A
500E|L2 Current|2|A
5010|L3 Current|2|A
5012|Total active power|2|kW
5014|L1 Active power|2|kW
5016|L2 Active power|2|kW
5018|L3 Active power|2|kW
501A|Total reactive power|2|kvar
501C|L1 Reactive power|2|kvar
501E|L2 Reactive power|2|kvar
5020|L3 Reactive power|2|kvar
5022|Total apparent power|2|kVA
5024|L1 Apparent power|2|kVA
5026|L2 Apparent Power|2|kVA
5028|L3 Apparent Power|2|kVA
502A|Power factor|2|
502C|L1 Power factor|2|
502E|L2 Power factor|2|
5030|L3 Power factor|2|
6000|Total active energy|2|kWh
6002|T1 Total active energy|2|kWh
6004|T2 Total active energy|2|kWh
6006|L1 Total active energy|2|kWh
6008|L2 Total active energy|2|kWh
600A|L3 Total active energy|2|kWh
600C|Forward active energy|2|kWh
600E|T1 Forward active energy|2|kWh
6010|T2 Forward active energy|2|kWh
6012|L1 Forward active energy|2|kWh
6014|L2 Forward active energy|2|kWh
6016|L3 Forward active energy|2|kWh
6018|Reverse active energy|2|kWh
601A|T1 Reverse active energy|2|kWh
601C|T2 Reverse Active Energy|2|kWh
601E|L1 Reverse active energy|2|kWh
6020|L2 Reverse active energy|2|kWh
6022|L3 Reverse active energy|2|kWh
6024|Total reactive energy|2|kvarh
6026|T1 Total reactive energy|2|kvarh
6028|T2 Total reactive energy|2|kvarh
602A|L1 Total reactive energy|2|kvarh
602C|L2 Total reactive energy|2|kvarh
602E|L3 Total reactive energy|2|kvarh
6030|Forward reactive energy|2|kvarh
6032|T1 Forward reactive energy|2|kvarh
6034|T2 Forward reactive energy|2|kvarh
6036|L1 Forward reactive energy|2|kvarh
6038|L2 Forward reactive energy|2|kvarh
603A|L3 Forward reactive energy|2|kvarh
603C|Reverse reactive energy|2|kvarh
603E|T1 Reverse reactive energy|2|kvarh
6040|T2 Reverse reactive energy|2|kvarh
6042|L1 Reverse reactive energy|2|kvarh
6044|L2 Reverse reactive energy|2|kvarh
6046|L3 Reverse reactive energy|2|kvarh
6048|Tariff|1|
6049|Resettable day counter|2|kWh
"""

STARTUP_NAMES: set[str] = {
    "serial_number",
    "meter_code",
    "modbus_address",
    "baud_rate",
    "protocol_version",
    "software_version",
    "hardware_version",
    "meter_amps",
    "ct_ratio",
    "s0_output_rate",
    "combination_code",
    "lcd_cycle_time",
    "parity",
    "checksum",
    "active_status_word",
    "ct_mode",
}
PRO1_ONLY_NAMES: set[str] = {"error_code", "voltage", "current"}


def _load(name: str) -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(name)
    finally:
        logging.disable(logging.NOTSET)


def _csv_path(name: str) -> Path:
    return PROTOCOLS_DIR / FOLDERS[name] / f"{name}.holding_registry_map.csv"


def _rows(name: str) -> list[dict[str, str]]:
    with _csv_path(name).open(newline="", encoding="utf-8") as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _manual_rows() -> list[tuple[int, str, int, str]]:
    rows: list[tuple[int, str, int, str]] = []
    for line in MANUAL_TABLE.strip().splitlines():
        address, content, words, unit = line.split("|")
        rows.append((int(address, 16), content, int(words), unit))
    return rows


def _words(row: dict[str, str]) -> int:
    register: str = row["register"]
    if "~" in register:
        first, last = (int(part, 16) for part in register.split("~"))
        return last - first + 1
    return 2 if row["data_type"] == "FLOAT32" else 1


def _floats(values: dict[int, float]) -> dict[int, int]:
    registers: dict[int, int] = {}
    for address, value in values.items():
        raw: bytes = struct.pack(">f", value)
        registers[address] = int.from_bytes(raw[:2], "big")
        registers[address + 1] = int.from_bytes(raw[2:], "big")
    return registers


def _decode(
    name: str, registers: dict[int, int]
) -> dict[str, int | float | str]:
    settings: protocol_settings = _load(name)
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )


@pytest.mark.parametrize("name", NAMES)
def test_map_loads_and_names_are_unique(name: str) -> None:
    assert _load(name).get_registry_map(Registry_Type.HOLDING)
    rows: list[dict[str, str]] = _rows(name)
    variables: list[str] = [row["variable_name"] for row in rows]
    documented: list[str] = [row["documented_name"] for row in rows]
    assert len(variables) == len(set(variables))
    assert len(documented) == len({text.casefold() for text in documented})
    folder: Path = PROTOCOLS_DIR / FOLDERS[name]
    assert not (folder / f"{name}.input_registry_map.csv").exists()


@pytest.mark.parametrize("name", NAMES)
def test_every_manual_register_is_mapped_with_its_name_length_and_unit(
    name: str,
) -> None:
    by_address: dict[int, dict[str, str]] = {
        int(row["register"].split("~")[0], 16): row for row in _rows(name)
    }
    expected: list[tuple[int, str, int, str]] = _manual_rows()
    assert set(by_address) == {address for address, _, _, _ in expected}
    for address, content, words, unit in expected:
        row: dict[str, str] = by_address[address]
        assert row["documented_name"].casefold() == content.casefold(), hex(address)
        assert _words(row) == words, hex(address)
        assert row["unit"] == unit, hex(address)
        assert row["writable"] in {"R", "RD"}, hex(address)


@pytest.mark.parametrize("name", NAMES)
def test_floats_decode_high_word_first_without_adjustments(name: str) -> None:
    registers: dict[int, int] = _floats(
        {
            0x5002: 231.5,
            0x5008: 50.01,
            0x500C: 12.5,
            0x5012: -1.234,
            0x501A: 0.25,
            0x5028: 0.7,
            0x502A: 0.98,
            0x6000: 1234.5,
            0x6018: 10.0,
            0x6049: 3.5,
        }
    )
    info: dict[str, int | float | str] = _decode(name, registers)
    assert info["l1_voltage"] == approx(231.5)
    assert info["grid_frequency"] == approx(50.01)
    assert info["l1_current"] == approx(12.5)
    assert info["total_active_power"] == approx(-1.234), "floats carry their own sign"
    assert info["total_reactive_power"] == approx(0.25)
    assert info["l3_apparent_power"] == approx(0.7)
    assert info["power_factor"] == approx(0.98)
    assert info["total_active_energy"] == approx(1234.5)
    assert info["reverse_active_energy"] == approx(10.0)
    assert info["resettable_day_counter"] == approx(3.5)
    assert not any(row["adjustments"] for row in _rows(name)), "no row needs one"


@pytest.mark.parametrize("name", NAMES)
def test_setup_and_status_decoding(name: str) -> None:
    registers: dict[int, int] = {
        0x4000: 0x1307,
        0x4001: 0x0001,
        0x4003: 7,
        0x4004: 9600,
        0x400F: 10,
        0x4010: 0x0025,
        0x4011: 2,
        0x4012: 0x2B20,
        0x4013: 0x2D20,
        0x6048: 2,
    }
    registers.update(_floats({0x4005: 1.5, 0x400D: 10.0}))
    info: dict[str, int | float | str] = _decode(name, registers)
    assert info["serial_number"] == "13070001"
    assert info["modbus_address"] == 7
    assert info["baud_rate"] == 9600
    assert info["protocol_version"] == approx(1.5)
    assert info["s0_output_rate"] == approx(10.0)
    assert info["combination_code_desc"] == "Forward - Reverse (locked once set)"
    assert info["lcd_cycle_time"] == "0025", "the hex digits read as the seconds"
    assert info["parity_desc"] == "None"
    assert info["l1_current_direction"] == "+"
    assert info["l2_current_direction"] == "-"
    assert info["tariff_desc"] == "T2"


@pytest.mark.parametrize("name", NAMES)
def test_setup_rows_are_startup_rows_and_live_values_are_polled(name: str) -> None:
    settings: protocol_settings = _load(name)
    entries: list[registry_map_entry] = startup_entries(settings, Registry_Type.HOLDING)
    names: set[str] = {entry.variable_name for entry in entries}
    assert names == STARTUP_NAMES
    assert {
        "l1_voltage",
        "total_active_energy",
        "tariff",
        "l1_current_direction",
        "power_down_counter",
    }.isdisjoint(names)
    spans: list[tuple[int, int]] = plain_ranges(settings, Registry_Type.HOLDING, entries)
    assert spans == [(0x4000, 32)], "the whole setup block is one request"
    assert all(row["writable"] in {"R", "RD"} for row in _rows(name)), (
        "a setup write drops the link and combination code 10 is permanent"
    )


@pytest.mark.parametrize("name", NAMES)
def test_pro1_only_rows_are_read_disabled(name: str) -> None:
    disabled: set[str] = {
        row["variable_name"] for row in _rows(name) if row["writable"] == "RD"
    }
    assert disabled == PRO1_ONLY_NAMES
    settings: protocol_settings = _load(name)
    polled: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 0x7000, init=True
    )
    assert (0x5000, 2) not in polled
    assert all(not (start <= 0x5000 < start + count) for start, count in polled)


@pytest.mark.parametrize("name", NAMES)
def test_polled_requests_never_cross_a_register_block(name: str) -> None:
    settings: protocol_settings = _load(name)
    polled: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 0x7000, init=True
    )
    assert polled == [
        (0x4012, 9),
        (0x5002, 30),
        (0x5020, 18),
        (0x6000, 32),
        (0x6020, 32),
        (0x6040, 11),
    ]
    for start, count in polled:
        assert start >> 12 == (start + count - 1) >> 12, "one block per request"
    assert settings.settings["batch_size"] == "32"


@pytest.mark.parametrize("name", NAMES)
def test_home_assistant_classes_follow_the_energy_direction(name: str) -> None:
    rows: dict[str, dict[str, str]] = {r["variable_name"]: r for r in _rows(name)}
    for variable in ("total_active_energy", "l2_total_active_energy"):
        assert rows[variable]["ha_state_class"] == "total", "net of reverse energy"
    for variable in ("forward_active_energy", "t2_reverse_active_energy"):
        assert rows[variable]["ha_state_class"] == "total_increasing"
        assert rows[variable]["ha_device_class"] == "energy"
    assert rows["resettable_day_counter"]["ha_state_class"] == "total_increasing"
    assert rows["total_active_power"]["ha_device_class"] == "power"
    assert rows["total_reactive_power"]["ha_device_class"] == ""
    assert rows["total_apparent_power"]["ha_device_class"] == ""
    assert rows["l1_power_factor"]["ha_device_class"] == "power_factor"


def test_serial_settings_in_the_protocol_files() -> None:
    for name in NAMES:
        path: Path = PROTOCOLS_DIR / FOLDERS[name] / f"{name}.json"
        data: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
        assert data["transport"] == "modbus_rtu"
        assert data["baud"] == 9600
        assert data["batch_size"] == 32
        assert data["send_holding_register"] is True
        assert data["send_input_register"] is False
        assert data["parity_codes"] == {"1": "Even", "2": "None", "3": "Odd"}


def test_dornscheidt_carries_the_inepro_map() -> None:
    inepro: list[dict[str, str]] = _rows("inepro_inepro_pro380")
    dornscheidt: list[dict[str, str]] = _rows("dornscheidt_pro380")
    assert inepro == dornscheidt
    inepro_json: str = (
        PROTOCOLS_DIR / "inepro" / "inepro_inepro_pro380.json"
    ).read_text(encoding="utf-8")
    dornscheidt_json: str = (
        PROTOCOLS_DIR / "dornscheidt" / "dornscheidt_pro380.json"
    ).read_text(encoding="utf-8")
    assert inepro_json == dornscheidt_json
