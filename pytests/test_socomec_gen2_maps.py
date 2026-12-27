# Description: The Socomec generation-2 maps (DIRIS A-40/A-41, B-10 and Digiware S-135) place loads by their block base and scale Socomec's unit notation.
# File: test_socomec_gen2_maps.py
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
The DIRIS A-40 (firmware 1.7 and later), B-10 and Digiware S-135 share one layout: the product identification at 50000,
each load's 52 instantaneous registers at 0x4800 + 0x800 x (load - 1), its energy meters at 0x4D80 + 0x800 x (load - 1), and
the network voltages at 0x9000.  32-bit values are two registers (high word first is assumed), the unit column is
'unit / divisor' or 'unit 10^n', and the gaps between documented registers are declared unreadable.  The expected
addresses and scales below are those of the manufacturer's communication tables.
"""

from __future__ import annotations

import csv
import json
import logging
import struct
from pathlib import Path
from typing import cast

import pytest

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "socomec"
A40: str = "socomec_diris_a40"
B10: str = "socomec_diris_b10"
S135: str = "socomec_diris_digiware_s135"
LOAD_BASES: dict[int, int] = {1: 18432, 2: 20480, 3: 22528, 4: 24576}
ENERGY_BASES: dict[int, int] = {1: 19840, 2: 21888, 3: 23936, 4: 25984}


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


def _rows(name: str) -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{name}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


@pytest.mark.parametrize(
    ("name", "loads"),
    [(A40, [None]), (B10, [1, 2, 3, 4]), (S135, [1, 2, 3])],
)
def test_each_loads_registers_sit_at_its_block_base(
    name: str, loads: list[int | None]
) -> None:
    by_name: dict[str, str] = {
        row["variable_name"]: row["register"] for row in _rows(name)
    }
    for load in loads:
        index: int = load or 1
        prefix: str = f"load_{load}_" if load else ""
        base: int = LOAD_BASES[index]
        assert by_name[f"{prefix}phase_1_n_voltage"] == f"{base + 12}_{base + 13}"
        assert by_name[f"{prefix}frequency"] == f"{base + 10}_{base + 11}"
        assert by_name[f"{prefix}phase_1_current"] == f"{base + 26}_{base + 27}"
        assert by_name[f"{prefix}active_power"] == f"{base + 44}_{base + 45}"
        assert by_name[f"{prefix}power_factor"] == str(base + 54)
        energy: int = ENERGY_BASES[index]
        assert by_name[f"{prefix}energy_active_import"] == f"{energy + 3}_{energy + 4}"
        assert (
            by_name[f"{prefix}energy_reactive_import"] == f"{energy + 9}_{energy + 10}"
        )


@pytest.mark.parametrize(
    ("name", "prefix"), [(A40, ""), (B10, "load_2_"), (S135, "load_3_")]
)
def test_load_values_are_scaled_by_the_documented_units(name: str, prefix: str) -> None:
    index: int = int(prefix[5]) if prefix else 1
    base: int = LOAD_BASES[index]
    energy: int = ENERGY_BASES[index]
    registers: dict[int, int] = {}
    registers.update(_u32(base + 12, 23010))  # V 10^-2
    registers.update(_u32(base + 20, 39850))
    registers.update(_u32(base + 10, 50010))  # m Hz
    registers.update(_u32(base + 26, 12345))  # m A
    registers.update(_s32(base + 44, -2300))  # W
    registers.update(_s32(base + 46, 450))
    registers.update(_u32(base + 52, 2500))
    registers[base + 54] = (-950) & 0xFFFF  # - / 1000
    registers[base + 55] = 2
    registers[base] = 1
    registers.update(_u32(energy + 3, 123456))  # k Wh
    registers.update(_u32(energy + 9, 2500))  # k varh
    registers.update(_u32(energy + 1, 7200))  # s
    info: dict[str, int | float | str] = _decode(name, registers)
    assert info[f"{prefix}phase_1_n_voltage"] == approx(230.1)
    assert info[f"{prefix}line_12_voltage"] == approx(398.5)
    assert info[f"{prefix}frequency"] == approx(50.01)
    assert info[f"{prefix}phase_1_current"] == approx(12.345)
    assert info[f"{prefix}active_power"] == -2300
    assert info[f"{prefix}reactive_power"] == 450
    assert info[f"{prefix}apparent_power"] == 2500
    assert info[f"{prefix}power_factor"] == approx(-0.95)
    assert info[f"{prefix}power_factor_type_desc"] == "Lagging"
    assert info[f"{prefix}status_desc"] == "Enabled"
    assert info[f"{prefix}energy_active_import"] == 123456
    assert info[f"{prefix}energy_reactive_import"] == 2500
    assert info[f"{prefix}hour_meter"] == 7200


def test_the_network_voltages_of_the_a40_and_b10() -> None:
    registers: dict[int, int] = {}
    registers.update(_u32(36864 + 9, 23010))
    registers.update(_u32(36864 + 7, 49990))
    registers.update(_u32(36864 + 17, 39850))
    for name in (A40, B10):
        info: dict[str, int | float | str] = _decode(name, registers)
        assert info["network_phase_1_n_voltage"] == approx(230.1)
        assert info["network_frequency"] == approx(49.99)
        assert info["network_line_12_voltage"] == approx(398.5)
    assert "network_frequency" not in {row["variable_name"] for row in _rows(S135)}


def test_identity_loads_and_hour_counters_are_read_at_startup() -> None:
    for name in (A40, B10, S135):
        names: set[str] = {
            e.variable_name for e in startup_entries(_load(name), Registry_Type.HOLDING)
        }
        assert {
            "product_order_id",
            "product_id",
            "software_version",
            "vendor_name",
            "product_name",
            "loads_number",
            "loads_available",
        } <= names
        assert "operating_time_total" not in names
    info: dict[str, int | float | str] = _decode(
        A40,
        {
            50004: 400,
            13504: 2,
            13505: 0b11,
            50008: 0x1A2B,
            50009: 0x0C3D,
            50010: 77,
            512: 0,
            513: 3600,
        },
    )
    assert info["product_order_id"] == 400
    assert info["loads_number"] == 2
    assert info["loads_available_desc"] == "Load 1,Load 2"
    assert info["serial_aa_ss"] == "1a2b"
    assert info["serial_order"] == 77
    assert info["operating_time_total"] == 3600


def test_a40_tariff_in_progress_and_s135_clock() -> None:
    assert _decode(A40, {35214: 2})["tariff_in_progress_desc"] == "Tariff 3"
    clock: dict[str, int | float | str] = _decode(
        S135, {57600: 3, 57601: 12, 57602: 26, 57603: 9, 57604: 30, 57605: 15}
    )
    assert clock["clock_day"] == 3
    assert clock["clock_month"] == 12
    assert clock["clock_year"] == 26
    assert clock["clock_second"] == 15
    assert "tariff_in_progress" not in {row["variable_name"] for row in _rows(B10)}


def test_b10_temperature_probes_are_hundredths_of_a_degree() -> None:
    info: dict[str, int | float | str] = _decode(
        B10, {11696: (-1250) & 0xFFFF, 11699: 2150, 11712: 2, 11714: 4}
    )
    assert info["temperature_1"] == approx(-12.5)
    assert info["temperature_4"] == approx(21.5)
    assert info["internal_temperatures_number"] == 2
    assert info["external_temperatures_number"] == 4


@pytest.mark.parametrize("name", [A40, B10, S135])
def test_everything_is_read_only_with_unique_names(name: str) -> None:
    rows: list[dict[str, str]] = _rows(name)
    assert {row["writable"] for row in rows} == {"R"}
    names: list[str] = [row["variable_name"] for row in rows]
    assert len(names) == len(set(names))


@pytest.mark.parametrize("name", [A40, B10, S135])
def test_requests_never_span_the_declared_gaps(name: str) -> None:
    settings: protocol_settings = _load(name)
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 60000, init=True
    )
    unreadable: list[tuple[int, int]] = settings.unreadable_registers[
        Registry_Type.HOLDING
    ]
    assert unreadable
    for start, count in ranges:
        for low, high in unreadable:
            assert not (start <= high and start + count - 1 >= low)


@pytest.mark.parametrize("name", [A40, B10, S135])
def test_json_declares_modbus_rtu_and_both_code_tables(name: str) -> None:
    settings: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{name}.json").read_text(encoding="utf-8")
    )
    assert settings["transport"] == "modbus_rtu"
    assert settings["send_holding_register"] is True
    assert settings["send_input_register"] is False
    assert settings["power_factor_type_codes"] == {
        "0": "Undefined",
        "1": "Leading",
        "2": "Lagging",
    }
    unreadable: dict[str, list[str]] = cast(
        "dict[str, list[str]]", settings["unreadable_registers"]
    )
    assert unreadable["holding"]


def test_the_legacy_a10_a20_map_is_a_separate_protocol() -> None:
    legacy: set[str] = {row["register"] for row in _rows("socomec_diris")}
    assert "50512_50513" in legacy
    for name in (A40, B10, S135):
        assert "50512_50513" not in {row["register"] for row in _rows(name)}
