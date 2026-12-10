# Description: The remaining Socomec maps (DIRIS A14 and A-100, Countis E18, E43 and the P series) decode the manufacturer's unit notation and place channels and loads at their documented bases.
# File: test_socomec_more_maps.py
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
The DIRIS A14, Countis E18 and E43 and the Countis P series keep the 50512 measurement block of the older Socomec tables
(the P44 repeats it per channel 62 registers apart and keeps each channel's energies in its own 25984 block), the E18 and
E43 answer Modbus TCP, and the DIRIS A-100 is a four-load meter in the layout of the A-40 at other bases (loads at 13520,
energies at 18128, network at 22416, 124 registers per load).  The expected addresses come from the manufacturer's tables.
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
ALL: list[str] = [
    "socomec_diris_a14",
    "socomec_diris_a20",
    "socomec_countis_e50",
    "socomec_diris_a100",
    "socomec_countis_e18",
    "socomec_countis_e43",
    "socomec_countis_p04",
    "socomec_countis_p14",
    "socomec_countis_p34",
    "socomec_countis_p44_2qct",
    "socomec_countis_p44_4qct",
]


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


@pytest.mark.parametrize("name", ALL)
def test_every_protocol_is_read_only_with_unique_names_and_startup_identity(
    name: str,
) -> None:
    rows: list[dict[str, str]] = _rows(name)
    assert {row["writable"] for row in rows} == {"R"}
    names: list[str] = [row["variable_name"] for row in rows]
    assert len(names) == len(set(names))
    startup: set[str] = {
        e.variable_name for e in startup_entries(_load(name), Registry_Type.HOLDING)
    }
    assert {"product_order_id", "product_id", "software_version"} <= startup


@pytest.mark.parametrize("name", ALL)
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


@pytest.mark.parametrize("name", ALL)
def test_the_json_names_its_transport_and_reads_holding_registers(name: str) -> None:
    settings: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{name}.json").read_text(encoding="utf-8")
    )
    expected: str = (
        "modbus_tcp"
        if name in ("socomec_countis_e18", "socomec_countis_e43")
        else "modbus_rtu"
    )
    assert settings["transport"] == expected
    assert settings["send_holding_register"] is True
    assert settings["send_input_register"] is False
    assert cast("dict[str, list[str]]", settings["unreadable_registers"])["holding"]


def _measurements(base: int = 0) -> dict[int, int]:
    registers: dict[int, int] = {}
    registers.update(_u32(50520 + base, 23010))
    registers.update(_u32(50526 + base, 5001))
    registers.update(_u32(50528 + base, 12345))
    registers.update(_s32(50536 + base, -230))
    registers.update(_s32(50542 + base, -950))
    return registers


@pytest.mark.parametrize(
    "name", ["socomec_diris_a14", "socomec_countis_e18", "socomec_countis_e43"]
)
def test_the_50512_block_and_hundredths_of_a_kwh_energies(name: str) -> None:
    registers: dict[int, int] = _measurements()
    registers.update(_u32(50946, 123456))
    registers.update(_u32(50952, 5000))
    info: dict[str, int | float | str] = _decode(name, registers)
    assert info["phase_1_n_voltage"] == approx(230.1)
    assert info["phase_1_current"] == approx(12.345)
    assert info["active_power"] == -2300
    assert info["power_factor"] == approx(-0.95)
    assert info["energy_active_import"] == approx(1234.56)
    assert info["energy_active_export"] == approx(50.0)


def test_frequency_is_hz_over_100_except_on_the_e18_which_uses_hz_over_1000() -> None:
    for name in ("socomec_diris_a14", "socomec_countis_e43", "socomec_countis_p04"):
        assert _decode(name, _measurements())["frequency"] == approx(50.01)
    assert _decode("socomec_countis_e18", _measurements())["frequency"] == approx(5.001)
    assert _decode("socomec_countis_e18", _u32(50526, 50010))["frequency"] == approx(
        50.01
    )


def test_the_a14_clock_and_network_setup() -> None:
    info: dict[str, int | float | str] = _decode(
        "socomec_diris_a14",
        {
            57600: 3,
            57601: 12,
            57602: 2026,
            57603: 9,
            57604: 30,
            57605: 15,
            57344: 3,
            57345: 5,
            57346: 400,
        },
    )
    assert info["clock_day"] == 3
    assert info["clock_year"] == 2026
    assert info["network_type_desc"] == "3NBL"
    assert info["ct_primary"] == 400


def test_the_e43_has_per_line_energies_and_the_e18_has_a_unit_id() -> None:
    info: dict[str, int | float | str] = _decode(
        "socomec_countis_e43",
        {**_u32(19843, 1000), **_u32(21891, 2000), **_u32(23939, 3000), 58368: 7},
    )
    assert info["line_1_energy_active_import"] == 1000
    assert info["line_2_energy_active_import"] == 2000
    assert info["line_3_energy_active_import"] == 3000
    assert info["modbus_unit_id"] == 7
    assert _decode("socomec_countis_e18", {29440: 5})["modbus_unit_id"] == 5


@pytest.mark.parametrize(
    "name", ["socomec_countis_p04", "socomec_countis_p14", "socomec_countis_p34"]
)
def test_the_p_series_use_the_total_and_partial_energy_block_at_25984(
    name: str,
) -> None:
    registers: dict[int, int] = _measurements()
    registers.update(_u32(25987, 123456))
    registers.update(_u32(26016, 78))
    registers.update({57344: 4, 57345: 3, 57346: 1, 57347: 2})
    info: dict[str, int | float | str] = _decode(name, registers)
    assert info["frequency"] == approx(50.01)
    assert info["energy_active_import"] == 123456
    assert info["partial_energy_active_import"] == 78
    assert info["rs485_address"] == 4
    assert info["rs485_baud_rate_desc"] == "9600"
    assert info["rs485_parity_desc"] == "Even"


def test_the_p44_repeats_the_block_per_channel_62_registers_apart() -> None:
    registers: dict[int, int] = {}
    for channel in range(4):
        registers.update(_u32(50520 + 62 * channel, 23000 + channel * 10))
        registers.update(_u32(25987 + 92 * channel, 100 * (channel + 1)))
    info: dict[str, int | float | str] = _decode("socomec_countis_p44_4qct", registers)
    assert info["channel_1_phase_1_n_voltage"] == approx(230.0)
    assert info["channel_4_phase_1_n_voltage"] == approx(230.3)
    assert info["channel_1_energy_active_import"] == 100
    assert info["channel_4_energy_active_import"] == 400
    two: dict[str, int | float | str] = _decode("socomec_countis_p44_2qct", registers)
    assert "channel_3_phase_1_n_voltage" not in two
    assert two["channel_2_phase_1_n_voltage"] == approx(230.1)


def test_the_a100_has_four_loads_at_a_124_register_stride() -> None:
    by_name: dict[str, str] = {
        row["variable_name"]: row["register"] for row in _rows("socomec_diris_a100")
    }
    for load in (1, 2, 3, 4):
        base: int = 13520 + 124 * (load - 1)
        assert by_name[f"load_{load}_phase_1_n_voltage"] == f"{base + 12}_{base + 13}"
        assert by_name[f"load_{load}_active_power"] == f"{base + 44}_{base + 45}"
        energy: int = 18128 + 124 * (load - 1)
        assert (
            by_name[f"load_{load}_energy_active_import"] == f"{energy + 3}_{energy + 4}"
        )
    assert by_name["network_phase_1_n_voltage"] == "22425_22426"


def test_the_a100_decodes_loads_network_and_serial_settings() -> None:
    registers: dict[int, int] = {}
    registers.update(_u32(13520 + 12, 23010))
    registers.update(_u32(13520 + 124 * 3 + 12, 23100))
    registers.update(_u32(13520 + 10, 50010))
    registers.update(_s32(13520 + 44, -2300))
    registers.update(_u32(18128 + 124 + 3, 5000))
    registers.update(_u32(22425, 23020))
    registers.update({13520: 1, 57344: 9, 57345: 6, 57346: 1, 57347: 2})
    info: dict[str, int | float | str] = _decode("socomec_diris_a100", registers)
    assert info["load_1_phase_1_n_voltage"] == approx(230.1)
    assert info["load_4_phase_1_n_voltage"] == approx(231.0)
    assert info["load_1_frequency"] == approx(50.01)
    assert info["load_1_active_power"] == -2300
    assert info["load_2_energy_active_import"] == 5000
    assert info["network_phase_1_n_voltage"] == approx(230.2)
    assert info["load_1_status_desc"] == "Enabled"
    assert info["rs485_baud_rate_desc"] == "57600"
    assert info["rs485_stop_bits_desc"] == "2"


def test_the_a20_has_the_system_values_and_the_2nbl_network_type_but_no_temperature() -> (
    None
):
    info: dict[str, int | float | str] = _decode(
        "socomec_diris_a20",
        {
            **_u32(50568, 12000),
            **_u32(50570, 39850),
            **_u32(50572, 23010),
            57344: 6,
            57345: 5,
            57346: 100,
        },
    )
    assert info["system_current"] == approx(12.0)
    assert info["system_line_voltage"] == approx(398.5)
    assert info["system_phase_voltage"] == approx(230.1)
    assert info["network_type_desc"] == "2NBL"
    a20: set[str] = {row["variable_name"] for row in _rows("socomec_diris_a20")}
    a10: set[str] = {row["variable_name"] for row in _rows("socomec_diris")}
    assert "module_temperature" not in a20
    assert {"system_current", "system_line_voltage", "system_phase_voltage"}.isdisjoint(
        a10
    )
    assert not {"energy_active_import", "energy_active_export"} & a20, (
        "the totals at 50770 are reserved on the A-20 as on the A-10"
    )
    assert (
        _decode("socomec_diris_a20", {**_u32(50780, 1234)})[
            "partial_energy_active_import"
        ]
        == 1234
    )


def test_the_e50_publishes_whole_kwh_totals_and_partials_and_no_frequency() -> None:
    registers: dict[int, int] = {}
    registers.update(_u32(50770, 123456))
    registers.update(_u32(50772, 2500))
    registers.update(_u32(50774, 7000))
    registers.update(_u32(50776, 50))
    registers.update(_u32(50780, 78))
    registers.update(_u32(50520, 23010))
    registers.update({57344: 3, 57345: 5, 57346: 400})
    info: dict[str, int | float | str] = _decode("socomec_countis_e50", registers)
    assert info["energy_active_import"] == 123456
    assert info["energy_reactive_import"] == 2500
    assert info["energy_apparent"] == 7000
    assert info["energy_active_export"] == 50
    assert info["partial_energy_active_import"] == 78
    assert info["phase_1_n_voltage"] == approx(230.1)
    assert info["network_type_desc"] == "3NBL"
    assert info["ct_primary"] == 400
    assert "frequency" not in {
        row["variable_name"] for row in _rows("socomec_countis_e50")
    }
