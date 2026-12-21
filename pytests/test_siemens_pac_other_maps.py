# Description: The Siemens PAC3220, PAC2200 and PAC4200 maps decode IEEE floats and doubles high word first and never split a value across a request.
# File: test_siemens_pac_other_maps.py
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
The SENTRON PAC3220, PAC2200 and PAC4200 share the register layout of the PAC3200: IEEE 754 single floats over two
registers and IEEE 754 doubles over four, both high word first, read with function code 03 at the manual's offsets.
A request must not start or end inside a value, so each map is checked against the read ranges MPG builds.

The maps come from the Proxus transcriptions of Siemens' equipment manuals (PAC3120/PAC3220 L1V30425208F-01, PAC2200
L1V30415167B-06, PAC4200 A5E02316180B-05), so the expected values below follow those tables.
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
)
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "siemens"
NAMES: list[str] = ["siemens_pac3220", "siemens_pac2200", "siemens_pac4200"]
WIDTHS: dict[str, int] = {
    "USHORT": 1,
    "UINT": 2,
    "FLOAT32": 2,
    "_32BIT_FLAGS": 2,
    "FLOAT64": 4,
    "INT": 2,
    "HEX": 2,
}


def _load(name: str) -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(name)
    finally:
        logging.disable(logging.NOTSET)


def _put(registers: dict[int, int], address: int, raw: bytes) -> None:
    for index in range(0, len(raw), 2):
        registers[address + index // 2] = int.from_bytes(raw[index : index + 2], "big")


def _rows(name: str) -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{name}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _flags(name: str) -> dict[str, str]:
    return {row["variable_name"]: row["writable"] for row in _rows(name)}


def _decode(name: str, registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load(name)
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )


def _floats(*pairs: tuple[int, float]) -> dict[int, int]:
    registers: dict[int, int] = {}
    for address, value in pairs:
        _put(registers, address, struct.pack(">f", value))
    return registers


@pytest.mark.parametrize("name", NAMES)
def test_maps_load_and_names_are_unique(name: str) -> None:
    settings: protocol_settings = _load(name)
    assert settings.get_registry_map(Registry_Type.HOLDING)
    names: list[str] = [row["variable_name"] for row in _rows(name)]
    assert len(names) == len(set(names))
    for kind in ("input", "coil", "discrete"):
        assert not (PROTOCOL_DIR / f"{name}.{kind}_registry_map.csv").exists()
    assert not any(row["adjustments"] for row in _rows(name))


@pytest.mark.parametrize("name", NAMES)
def test_protocol_json_is_strictly_typed(name: str) -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{name}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_tcp"
    assert data["byteorder"] == "big"
    assert data["batch_size"] == 40
    assert data["address"] == 1
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is False
    assert data["send_coil_register"] is False
    assert data["send_discrete_register"] is False


@pytest.mark.parametrize("name", NAMES)
def test_read_requests_never_split_a_value_or_cross_a_gap(name: str) -> None:
    settings: protocol_settings = _load(name)
    starts: set[int] = set()
    ends: set[int] = set()
    for row in _rows(name):
        if row["writable"] in {"WO", "RD"}:
            continue
        first: int = int(row["register"].split("~")[0])
        starts.add(first)
        ends.add(first + WIDTHS.get(row["data_type"], 1))
    registry_map = settings.get_registry_map(Registry_Type.HOLDING)
    highest: int = max(entry.register for entry in registry_map)
    for start, count in settings.calculate_registry_ranges(
        registry_map, highest, init=True
    ):
        assert start in starts, (name, start)
        assert start + count in ends, (name, start, count)
        assert not settings.is_unreadable(
            Registry_Type.HOLDING, start, start + count - 1
        )


def test_pac3220_values_decode_high_word_first() -> None:
    registers: dict[int, int] = _floats(
        (1, 230.5), (13, 12.25), (65, -1500.0), (71, 1.5), (223, 3.5)
    )
    _put(registers, 801, struct.pack(">d", 123456789.0))
    _put(registers, 921, struct.pack(">d", 42.5))
    _put(registers, 50011, (400).to_bytes(4, "big"))
    info: dict[str, int | float | str] = _decode("siemens_pac3220", registers)
    assert info["voltage_l1_n"] == approx(230.5)
    assert info["current_l1"] == approx(12.25)
    assert info["active_power_total"] == approx(-1500.0)
    assert info["voltage_unbalance"] == approx(1.5)
    assert info["current_neutral"] == approx(3.5)
    assert info["active_energy_import_tariff_1"] == approx(123456.789)
    assert info["l3_active_energy_import_tariff_1"] == approx(0.0425)
    assert info["primary_current"] == 400


def test_pac3220_static_registers_are_startup_rows() -> None:
    settings: protocol_settings = _load("siemens_pac3220")
    entries = startup_entries(settings, Registry_Type.HOLDING)
    names: set[str] = {
        entry.variable_name
        for entry in entries
        if not entry.variable_name.endswith("_desc")
    }
    for expected in (
        "manufacturer_id",
        "order_number",
        "serial_number",
        "firmware_version",
        "connection_type",
        "primary_current",
        "secondary_current",
        "current_direction_l1",
        "ip_address",
        "ip_port",
    ):
        assert expected in names, expected
    for polled in ("voltage_l1_n", "active_energy_import_tariff_1", "limit_0_value"):
        assert polled not in names, polled
    for disabled in (
        "serial_address",
        "serial_baud_rate",
        "module_1_digital_input_status",
    ):
        assert disabled not in names, disabled
    ranges: list[tuple[int, int]] = plain_ranges(
        settings, Registry_Type.HOLDING, entries
    )
    assert (64001, 27) in ranges, "the I&M block is refused unless read whole"


def test_pac3220_primary_manual_details() -> None:
    flags: dict[str, str] = _flags("siemens_pac3220")
    assert flags["reactive_power_l2"] == "R"
    assert flags["reactive_power_l3"] == "R"
    assert flags["operating_hours_counter"] == "RW"
    assert flags["factory_reset"] == "WO"
    assert flags["float_active_energy_import_tariff_1"] == "RD"
    registers: dict[int, int] = _floats((33, 12.0), (241, 0.95), (227, 0.5))
    registers.update({211 + 0: 0, 212: 1})
    info: dict[str, int | float | str] = _decode("siemens_pac3220", registers)
    assert info["reactive_power_l2"] == approx(12.0)
    assert info["displacement_factor_l1"] == approx(0.95, rel=1e-6)
    assert info["min_current_neutral"] == approx(0.5)
    assert info["active_tariff_desc"] == "Tariff 2"


def test_pac2200_values_and_missing_blocks() -> None:
    registers: dict[int, int] = _floats((1, 231.0), (32, 0.0), (71, 2.25), (55, 50.0))
    _put(registers, 961, struct.pack(">d", 1000.0))
    info: dict[str, int | float | str] = _decode("siemens_pac2200", registers)
    assert info["voltage_l1_n"] == approx(231.0)
    assert info["current_neutral"] == approx(2.25)
    assert info["frequency"] == approx(50.0)
    assert info["mid_secondary_active_energy_import"] == approx(1.0)
    names: set[str] = {row["variable_name"] for row in _rows("siemens_pac2200")}
    assert "max_voltage_l1_n" not in names, "the PAC2200 table lists no maximum values"
    assert "thd_voltage_l1" not in names, "the PAC2200 table lists no THD"
    assert "voltage_unbalance" not in names
    assert "reactive_power_l2" in names
    assert not startup_entries(_load("siemens_pac2200"), Registry_Type.HOLDING)


def test_pac4200_blocks_follow_the_manual_offsets() -> None:
    registers: dict[int, int] = _floats(
        (55, 50.02),
        (129, 50.2),
        (187, 49.8),
        (301, 229.0),
        (243, 0.98),
        (295, 4.5),
        (373, 0.0),
    )
    _put(registers, 841, struct.pack(">d", 77.5))
    _put(registers, 373, (12).to_bytes(4, "big"))
    info: dict[str, int | float | str] = _decode("siemens_pac4200", registers)
    assert info["frequency"] == approx(50.02, rel=1e-6)
    assert info["max_frequency"] == approx(50.2, rel=1e-6)
    assert info["min_frequency"] == approx(49.8, rel=1e-6)
    assert info["demand_voltage_l1_n"] == approx(229.0)
    assert info["cos_phi_l1"] == approx(0.98, rel=1e-6)
    assert info["neutral_current"] == approx(4.5)
    assert info["pulse_counter_1"] == 12
    assert info["process_active_energy"] == approx(0.0775)
    names: set[str] = {row["variable_name"] for row in _rows("siemens_pac4200")}
    assert "max_thd_voltage_l1_l2" in names
    assert "max_thd_current_l1" not in names, "the source lists no maximum THD current"
    assert not startup_entries(_load("siemens_pac4200"), Registry_Type.HOLDING)


def test_pac4200_expansion_module_rows_are_read_disabled() -> None:
    flags: dict[str, str] = _flags("siemens_pac4200")
    for name in (
        "module_1_digital_output_status",
        "module_1_digital_input_status",
        "module_2_digital_output_status",
        "module_2_digital_input_status",
    ):
        assert flags[name] == "RD", name
    assert flags["limit_violations"] == "R"
    assert set(flags.values()) <= {"R", "RW", "RD"}
    for name in (
        "operating_hours_counter",
        "pulse_counter_10",
        "process_active_energy",
    ):
        assert flags[name] == "RW", name
    assert flags["process_active_energy_previous"] == "R"
