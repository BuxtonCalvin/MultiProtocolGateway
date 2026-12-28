# Description: Anchor addresses, scaling and startup rows for the YTL 5300 and DDS353H maps.
# File: test_ytl_maps.py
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
Addresses are the hex addresses of YTL's register spreadsheets.  Raw values are built from the documented
types and scales; none were read from hardware.
"""

from __future__ import annotations

import csv
import logging
import struct
from pathlib import Path

import pytest

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "ytl"


def _load(name: str) -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(name)
    finally:
        logging.disable(logging.NOTSET)


def _decode(
    name: str, registry: Registry_Type, registers: dict[int, int]
) -> dict[str, int | float | str]:
    settings: protocol_settings = _load(name)
    entries: list[registry_map_entry] = [
        entry
        for entry in settings.get_registry_map(registry)
        if entry.register in registers
    ]
    return settings.process_registery(registers, entries)


def _float(address: int, value: float) -> dict[int, int]:
    raw: bytes = struct.pack(">f", value)
    return {
        address: int.from_bytes(raw[:2], "big"),
        address + 1: int.from_bytes(raw[2:], "big"),
    }


def _startup(name: str, registry: Registry_Type) -> set[str]:
    return {
        entry.variable_name
        for entry in _load(name).get_registry_map(registry)
        if entry.read_at_startup
    }


@pytest.mark.parametrize("name", ["ytl_5300", "ytl_dds353h_5281_5282_5283"])
def test_map_is_read_only_sourced_and_complete(name: str) -> None:
    paths: list[Path] = sorted(PROTOCOLS.glob(f"{name}.*_registry_map.csv"))
    assert len(paths) == 1
    text: str = paths[0].read_text(encoding="utf-8")
    assert "PARTIAL MAP" not in text
    assert "attribution" not in text
    with paths[0].open(newline="", encoding="utf-8") as handle:
        lines: list[dict[str, str]] = list(csv.DictReader(handle))
    assert lines[0]["register"].startswith("# SOURCES:")
    rows: list[dict[str, str]] = [
        row for row in lines if not row["register"].startswith("#")
    ]
    variables: list[str] = [row["variable_name"] for row in rows]
    assert len(variables) == len(set(variables))
    assert {row["writable"] for row in rows} == {"R"}


@pytest.mark.parametrize(
    ("address", "variable"),
    [
        (0x000E, "voltage_l1_n"),
        (0x001C, "active_power_total"),
        (0x0100, "energy_total_active"),
        (0x0118, "energy_total_reactive"),
        (0x015E, "energy_t4_reverse_reactive"),
    ],
)
def test_5300_float_anchor(address: int, variable: str) -> None:
    values: dict[str, int | float | str] = _decode(
        "ytl_5300", Registry_Type.HOLDING, _float(address, 230.5)
    )
    assert values[variable] == 230.5


def test_dds353h_integer_scaling() -> None:
    registers: dict[int, int] = {
        0x130: 5000,
        0x131: 23050,
        0x139: 1,
        0x13A: 34464,
        0x140: 0xFFFF,
        0x141: 0xFB2E,
        0x158: 995,
        0xA000: 0,
        0xA001: 12345,
    }
    values: dict[str, int | float | str] = _decode(
        "ytl_dds353h_5281_5282_5283", Registry_Type.HOLDING, registers
    )
    assert values["frequency"] == 50
    assert values["voltage"] == pytest.approx(230.5)
    assert values["current"] == pytest.approx(100.0)
    assert values["active_power"] == pytest.approx(-1.234)
    assert values["power_factor"] == pytest.approx(0.995)
    assert values["energy_total_active"] == pytest.approx(123.45)


def test_startup_rows() -> None:
    assert {"serial_number", "meter_id", "software_version"} <= _startup(
        "ytl_5300", Registry_Type.HOLDING
    )
    assert _startup("ytl_dds353h_5281_5282_5283", Registry_Type.HOLDING) >= {
        "communication_address",
        "baud_rate",
        "pulse_constant",
    }


def test_no_read_spans_the_dds353h_gaps() -> None:
    settings: protocol_settings = _load("ytl_dds353h_5281_5282_5283")
    for start, count in settings.registry_map_ranges[Registry_Type.HOLDING]:
        assert not set(range(start, start + count)) & {0x132, 0x134, 0x13B}
