# Description: Anchor addresses, scaling and startup rows for the Veris E50, E51 and H8035/H8036 maps.
# File: test_veris_maps.py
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
Addresses are the manuals' register numbers minus their base (1 for the E5x series, 40001 for the H803x).
Expected values are built from the manuals' formats; none were read from hardware.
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

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "veris"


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


@pytest.mark.parametrize("name", ["veris_e50", "veris_e51", "veris_h8035_h8036"])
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
    ("name", "registry", "address", "variable"),
    [
        ("veris_e50", Registry_Type.INPUT, 256, "energy_real"),
        ("veris_e50", Registry_Type.INPUT, 306, "frequency"),
        ("veris_e50", Registry_Type.INPUT, 344, "energy_real_c"),
        ("veris_e51", Registry_Type.INPUT, 260, "energy_real_export"),
        ("veris_e51", Registry_Type.INPUT, 290, "frequency"),
        ("veris_e51", Registry_Type.INPUT, 404, "current_c"),
        ("veris_h8035_h8036", Registry_Type.HOLDING, 258, "energy_real"),
        ("veris_h8035_h8036", Registry_Type.HOLDING, 308, "active_power_maximum"),
    ],
)
def test_float_anchor_decodes_high_word_first(
    name: str, registry: Registry_Type, address: int, variable: str
) -> None:
    values: dict[str, int | float | str] = _decode(
        name, registry, _float(address, 1234.5)
    )
    assert values[variable] == 1234.5


@pytest.mark.parametrize("name", ["veris_e50", "veris_e51"])
def test_configuration_scaling_adjustment_and_codes(name: str) -> None:
    registers: dict[int, int] = {129: 40, 130: 400, 132: 200, 134: 1039, 139: 0xFFFF}
    values: dict[str, int | float | str] = _decode(
        name, Registry_Type.INPUT, registers
    )
    assert values["system_type_desc"] == "3 phase wye"
    assert values["ct_ratio_primary"] == 400
    assert values["pt_ratio"] == 2
    assert values["max_system_power"] == pytest.approx(103.9)


def test_startup_rows() -> None:
    for name in ("veris_e50", "veris_e51"):
        startup: set[str] = _startup(name, Registry_Type.INPUT)
        assert {"system_type", "ct_ratio_primary", "pt_ratio"} <= startup
        assert not {"frequency", "energy_reset_count"} & startup
    assert {"model", "serial_number", "firmware_version"} <= _startup(
        "veris_e51", Registry_Type.INPUT
    )
    assert not _startup("veris_h8035_h8036", Registry_Type.HOLDING)


@pytest.mark.parametrize(
    ("name", "registry", "address", "variable"),
    [
        ("veris_e23", Registry_Type.HOLDING, 1536, "energy_real"),
        ("veris_e23", Registry_Type.HOLDING, 1648, "current_neutral"),
        ("veris_e34", Registry_Type.INPUT, 10100, "total_energy_real"),
        ("veris_e34", Registry_Type.INPUT, 10544, "block3_voltage_ll"),
    ],
)
def test_supplied_list_anchor(
    name: str, registry: Registry_Type, address: int, variable: str
) -> None:
    values: dict[str, int | float | str] = _decode(
        name, registry, _float(address, 230.5)
    )
    assert values[variable] == 230.5


@pytest.mark.parametrize("name", ["veris_e23", "veris_e34"])
def test_unconfirmed_map_keeps_attribution_and_warning(name: str) -> None:
    text: str = next(PROTOCOLS.glob(f"{name}.*_registry_map.csv")).read_text(
        encoding="utf-8"
    )
    assert f"qbs-attribution:{name}" in text
    assert "UNCONFIRMED" in text
