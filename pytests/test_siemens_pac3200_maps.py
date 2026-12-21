# Description: The Siemens PAC3200 maps decode IEEE floats and doubles high word first, read the identification block whole and never split a value across a request.
# File: test_siemens_pac3200_maps.py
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
The SENTRON PAC3200 answers Modbus TCP once its protocol is switched from SEAbus TCP. Every measured variable is
a 32-bit IEEE float, every energy counter a 64-bit IEEE double, and both are high word first, so no row needs an
adjustment. A value of several registers must be read from its first register and a request must not end inside
one, so the maps are checked against the read ranges MPG builds. The identification block (64001, 27 registers)
is refused unless read whole.

The expected values below follow Siemens' SENTRON PAC3200 manual (A5E01168664B-04, section 3.9).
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

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "siemens"
NAME: str = "siemens_pac3200"
WIDTHS: dict[str, int] = {
    "USHORT": 1,
    "UINT": 2,
    "FLOAT32": 2,
    "_32BIT_FLAGS": 2,
    "FLOAT64": 4,
    "HEX": 2,
}


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(NAME)
    finally:
        logging.disable(logging.NOTSET)


def _put(registers: dict[int, int], address: int, raw: bytes) -> None:
    for index in range(0, len(raw), 2):
        registers[address + index // 2] = int.from_bytes(raw[index : index + 2], "big")


def _rows(kind: str) -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{NAME}.{kind}_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _flags(kind: str) -> dict[str, str]:
    return {row["variable_name"]: row["writable"] for row in _rows(kind)}


def _span(row: dict[str, str]) -> tuple[int, int]:
    """Return the first register and the register count of a CSV row."""
    text: str = row["register"]
    if "~" in text:
        first, last = text.split("~")
        return int(first), int(last) - int(first) + 1
    return int(text), WIDTHS[row["data_type"]]


def _decode(
    registry_type: Registry_Type, registers: dict[int, int]
) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(
        registers, settings.get_registry_map(registry_type)
    )


def test_maps_load_and_names_are_unique() -> None:
    settings: protocol_settings = _load()
    assert settings.get_registry_map(Registry_Type.HOLDING)
    assert settings.get_registry_map(Registry_Type.DISCRETE)
    names: list[str] = [
        row["variable_name"] for kind in ("holding", "discrete") for row in _rows(kind)
    ]
    assert len(names) == len(set(names))
    assert not (PROTOCOL_DIR / f"{NAME}.input_registry_map.csv").exists()
    assert not (PROTOCOL_DIR / f"{NAME}.coil_registry_map.csv").exists()


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{NAME}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_tcp"
    assert data["byteorder"] == "big"
    assert data["batch_size"] == 40
    assert data["address"] == 1
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is False
    assert data["send_coil_register"] is False
    assert data["send_discrete_register"] is True


def test_no_row_needs_an_adjustment() -> None:
    for kind in ("holding", "discrete"):
        assert not any(row["adjustments"] for row in _rows(kind)), kind


def test_floats_and_doubles_decode_high_word_first() -> None:
    registers: dict[int, int] = {}
    _put(registers, 1, struct.pack(">f", 230.5))
    _put(registers, 13, struct.pack(">f", 12.25))
    _put(registers, 65, struct.pack(">f", -1500.0))
    _put(registers, 55, struct.pack(">f", 50.01))
    _put(registers, 801, struct.pack(">d", 123456789.0))
    _put(registers, 817, struct.pack(">d", 4321.5))
    info: dict[str, int | float | str] = _decode(Registry_Type.HOLDING, registers)
    assert info["voltage_l1_n"] == approx(230.5)
    assert info["current_l1"] == approx(12.25)
    assert info["active_power_total"] == approx(-1500.0)
    assert info["frequency"] == approx(50.01, rel=1e-6)
    assert info["active_energy_import_tariff_1"] == approx(123456.789)
    assert info["reactive_energy_import_tariff_1"] == approx(4.3215)


def test_maximum_and_minimum_blocks_follow_the_manual_offsets() -> None:
    registers: dict[int, int] = {}
    _put(registers, 75, struct.pack(">f", 241.0))
    _put(registers, 143, struct.pack(">f", 0.99))
    _put(registers, 145, struct.pack(">f", 219.0))
    _put(registers, 201, struct.pack(">f", -0.5))
    info: dict[str, int | float | str] = _decode(Registry_Type.HOLDING, registers)
    assert info["max_voltage_l1_n"] == approx(241.0)
    assert info["max_power_factor_total"] == approx(0.99, rel=1e-6)
    assert info["min_voltage_l1_n"] == approx(219.0)
    assert info["min_power_factor_total"] == approx(-0.5)
    names: set[str] = {row["variable_name"] for row in _rows("holding")}
    assert "max_thd_voltage_l1" in names
    assert "min_thd_voltage_l1" not in names, "the manual lists no minimum THD"


def test_enum_descriptions() -> None:
    registers: dict[int, int] = {}
    _put(registers, 211, (1).to_bytes(4, "big"))
    _put(registers, 50001, (4).to_bytes(4, "big"))
    _put(registers, 50047, (7).to_bytes(4, "big"))
    _put(registers, 50071, (32).to_bytes(4, "big"))
    _put(registers, 63015, (0).to_bytes(4, "big"))
    info: dict[str, int | float | str] = _decode(Registry_Type.HOLDING, registers)
    assert info["active_tariff_desc"] == "Tariff 2"
    assert info["connection_type_desc"] == "1P2W"
    assert info["language_desc"] == "French"
    assert info["limit_0_source_desc"] == "P_SUM"
    assert info["ethernet_protocol_desc"] == "MODBUS TCP"


def test_status_words_decode_as_bit_strings() -> None:
    registers: dict[int, int] = {}
    _put(registers, 203, (0x01000005).to_bytes(4, "big"))
    info: dict[str, int | float | str] = _decode(Registry_Type.HOLDING, registers)
    bits: str = str(info["limit_violations"])
    assert len(bits) == 32
    assert [index for index, bit in enumerate(bits) if bit == "1"] == [0, 2, 24]


def test_identification_block_is_one_whole_request() -> None:
    settings: protocol_settings = _load()
    entries = startup_entries(settings, Registry_Type.HOLDING)
    ranges: list[tuple[int, int]] = plain_ranges(
        settings, Registry_Type.HOLDING, entries
    )
    assert (64001, 27) in ranges, "the I&M block is refused unless read whole"
    assert all(not (64001 < start < 64028) for start, _ in ranges), (
        "no request may start inside the block"
    )
    registers: dict[int, int] = {64001: 42}
    _put(registers, 64002, "7KM2112-0BA00-3AA0".encode("ascii").ljust(20, b" "))
    _put(registers, 64012, "ABC1234567890123".encode("ascii"))
    info: dict[str, int | float | str] = _decode(Registry_Type.HOLDING, registers)
    assert info["manufacturer_id"] == 42
    assert str(info["order_number"]).strip() == "7KM2112-0BA00-3AA0"
    assert str(info["serial_number"]).strip() == "ABC1234567890123"


def test_static_registers_are_startup_rows() -> None:
    names: set[str] = {
        entry.variable_name
        for entry in startup_entries(_load(), Registry_Type.HOLDING)
        if not entry.variable_name.endswith("_desc")
    }
    for expected in (
        "manufacturer_id",
        "order_number",
        "serial_number",
        "hardware_version",
        "firmware_version",
        "connection_type",
        "primary_current",
        "secondary_current",
        "ip_address",
        "ethernet_protocol",
    ):
        assert expected in names, expected
    for polled in ("voltage_l1_n", "active_energy_import_tariff_1", "limit_violations"):
        assert polled not in names, polled
    for disabled in ("serial_protocol", "serial_baud_rate", "limit_violations_counter"):
        assert disabled not in names, disabled


def test_read_requests_never_split_a_value_or_cross_a_gap() -> None:
    settings: protocol_settings = _load()
    for kind, registry_type in (
        ("holding", Registry_Type.HOLDING),
        ("discrete", Registry_Type.DISCRETE),
    ):
        rows: list[dict[str, str]] = [
            row for row in _rows(kind) if row["writable"] not in {"WO", "RD"}
        ]
        starts: set[int] = set()
        ends: set[int] = set()
        for row in rows:
            first, count = (
                _span(row) if kind == "holding" else (int(row["register"]), 1)
            )
            starts.add(first)
            ends.add(first + count)
        registry_map = settings.get_registry_map(registry_type)
        highest: int = max(entry.register for entry in registry_map)
        for start, count in settings.calculate_registry_ranges(
            registry_map, highest, init=True
        ):
            assert start in starts, (kind, start)
            assert start + count in ends, (kind, start, count)
            assert not settings.is_unreadable(registry_type, start, start + count - 1)


def test_write_only_commands_are_never_polled() -> None:
    holding: dict[str, str] = _flags("holding")
    commands: set[str] = {name for name, flag in holding.items() if flag == "WO"}
    assert commands == {
        "reset_maximum_values",
        "reset_minimum_values",
        "reset_energy_counter",
        "synchronize_demand_period",
        "switch_tariff",
        "acknowledge_diagnostics",
        "switch_output",
        "switch_vector_group",
        "apply_ip_configuration",
    }
    settings: protocol_settings = _load()
    registry_map = settings.get_registry_map(Registry_Type.HOLDING)
    highest: int = max(entry.register for entry in registry_map)
    polled: list[tuple[int, int]] = settings.calculate_registry_ranges(
        registry_map, highest, init=True
    )
    for register in (60002, 60003, 60004, 60005, 60006, 60007, 60008, 60009, 65300):
        assert not any(start <= register < start + count for start, count in polled)


def test_writable_flags_match_the_register_roles() -> None:
    holding: dict[str, str] = _flags("holding")
    for name in (
        "working_hours_counter",
        "universal_counter",
        "active_energy_import_tariff_1",
        "apparent_energy_tariff_2",
        "connection_type",
        "primary_current",
        "limit_5_value",
        "ip_address",
        "ethernet_protocol",
    ):
        assert holding[name] == "RW", name
    for name in ("voltage_l1_n", "max_current_l1", "demand_active_power_import"):
        assert holding[name] == "R", name
    for name in (
        "serial_protocol",
        "serial_address",
        "serial_baud_rate",
        "serial_frame_format",
        "serial_response_time",
        "limit_violations_counter",
    ):
        assert holding[name] == "RD", name
    assert set(_flags("discrete").values()) == {"R"}
