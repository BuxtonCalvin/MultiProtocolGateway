# Description: The PowMr HVM map decodes real captured inverter frames, byte-swapped registers and flags.
# File: test_powmr_hvm_maps.py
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
The PowMr POW-HVM inverters use the WIFI-VM dongle register family: Modbus RTU on the WiFi dongle (RS-232) port at 2400 baud, slave
address 5, and every register sent low byte first.  The protocol JSON sets byteorder big_endian_byte_swap-BADC for
that, so no row carries an adjustment.  The fixtures below are real responses captured from a PowMr inverter in the
leodesigner/powmr_comm project (register 4501 for 45 registers, register 4546 for 16; the Next Power Victor NM-ECO
protocol uses the same rows and the same frames), stored exactly as they came off
the wire, and the expected values are what the inverter was doing at the time (battery mode at 22.6 V and 564 VA,
bypass with the grid at 222 V charging at 60 A, and so on).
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

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "powmr"
NAME: str = "powmr_hvm"

# 45 registers from 4501, captured in battery mode with the grid absent.
FRAME_BATTERY: str = (
    "03001e00000014000000e2001b0000001700fa08f4013402f4011900190028610000c1a2"
    "0000020060096009e6000a00f000e600f4010a0000000000f923d200d60f0208e5010200"
    "00000100020000005000e6000200f000f500"
)
# 45 registers from 4501, captured in bypass with the grid present and the battery charging at 60 A.
FRAME_BYPASS: str = (
    "0400ae08f401c3000100e3001d003c000000ae08f401c4013a011200120028610000c1a2"
    "0000020060096009e6000a00f000e600f4010a0000000000f923d200d60f0208e5010200"
    "00000100020000005000e6003c00f000f500"
)
# 16 registers from 4546, captured with the grid present and the charger active.
BLOCK_GRID: str = "fa00fa00c800fa003c0078001e0062d9e90e020000004b000000000000000000"
# 16 registers from 4546, captured on battery with the charger off.
BLOCK_BATTERY: str = "fa00fa00c800fa003c0078001e0041d9680f0000000044000000000000000000"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(NAME)
    finally:
        logging.disable(logging.NOTSET)


def _registers(start: int, wire_hex: str) -> dict[int, int]:
    raw: bytes = bytes.fromhex(wire_hex)
    return {
        start + index // 2: int.from_bytes(raw[index : index + 2], "big")
        for index in range(0, len(raw), 2)
    }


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
    assert all(names), "every row has a variable name"
    assert len(names) == len(set(names))
    assert not (PROTOCOL_DIR / f"{NAME}.input_registry_map.csv").exists()


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{NAME}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_rtu"
    assert data["baud"] == 2400
    assert data["batch_size"] == 32
    assert data["address"] == 5
    assert data["byteorder"] == "big_endian_byte_swap-BADC"
    assert data["write_function"] == 6, "the dongle writes with function 6"
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is False
    assert data["send_coil_register"] is False
    assert data["send_discrete_register"] is False
    assert data["unreadable_registers"] == {"holding": ["5003", "5011-5016"]}


def test_battery_frame_decodes_to_what_the_inverter_was_doing() -> None:
    info: dict[str, int | float | str] = _decode(_registers(4501, FRAME_BATTERY))
    assert info["working_mode"] == 3
    assert info["working_mode_desc"] == "Off-Grid"
    assert info["effective_mains_voltage"] == approx(3.0), "grid absent: noise only"
    assert info["mains_frequency"] == 0
    assert info["pv_voltage"] == approx(2.0)
    assert info["pv_power"] == 0
    assert info["battery_voltage"] == approx(22.6)
    assert info["battery_soc"] == 27
    assert info["battery_charge_current"] == 0
    assert info["battery_discharge_current"] == 23
    assert info["output_effective_voltage"] == approx(229.8)
    assert info["load_frequency"] == approx(50.0)
    assert info["load_power"] == 564
    assert info["load_va"] == 500
    assert info["inverter_load_percentage"] == 25
    assert info["second_load_percentage"] == 25
    assert info["error_code"] == 0


def test_bypass_frame_decodes_with_grid_and_charging() -> None:
    info: dict[str, int | float | str] = _decode(_registers(4501, FRAME_BYPASS))
    assert info["working_mode_desc"] == "Bypass"
    assert info["effective_mains_voltage"] == approx(222.2)
    assert info["mains_frequency"] == approx(50.0)
    assert info["output_effective_voltage"] == approx(222.2), "bypass passes the grid"
    assert info["battery_voltage"] == approx(22.7)
    assert info["battery_charge_current"] == 60
    assert info["battery_discharge_current"] == 0
    assert info["pv_voltage"] == approx(19.5)
    assert info["pv_power"] == 1
    assert info["load_power"] == 452
    assert info["load_va"] == 314
    assert float(info["load_power"]) > float(info["load_va"]), (
        "see the note on 4512 and 4513"
    )


def test_settings_block_scales_and_names() -> None:
    registers: dict[int, int] = _registers(4501, FRAME_BATTERY)
    registers.update(_registers(4546, BLOCK_BATTERY))
    info: dict[str, int | float | str] = _decode(registers)
    assert info["charger_source_priority_desc"] == "Solar and Utility"
    assert info["output_priority_desc"] == "Utility-PV-Battery"
    assert info["input_voltage_range_desc"] == "Narrow range"
    assert info["battery_type"] == 2
    assert info["output_frequency_desc"] == "50 Hz"
    assert info["maximum_combined_charging_current"] == 80
    assert info["target_voltage"] == 230
    assert info["max_utility_charging_current"] == 2
    assert info["voltage_to_return_to_utility"] == approx(24.0)
    assert info["voltage_to_return_to_battery"] == approx(24.5)
    assert info["bulk_charge_voltage"] == approx(25.0)
    assert info["float_charge_voltage"] == approx(25.0)
    assert info["low_voltage_cut_off"] == approx(20.0)
    assert info["battery_eq_voltage"] == approx(25.0)
    assert info["battery_eq_time"] == 60
    assert info["battery_eq_timeout"] == 120
    assert info["battery_eq_interval"] == 30
    assert info["settings2_desc"] == (
        "Alarm,Backlight,Beep On Primary Source Fail,Return To Default Screen,"
        "Overload Bypass,Record Fault Code"
    )


def test_status_flags_follow_the_power_source() -> None:
    grid: dict[str, int | float | str] = _decode(_registers(4546, BLOCK_GRID))
    assert grid["operation_mode_desc"] == "AC Active,AC Active 2,Load Enabled"
    assert grid["power_source_flags_desc"] == "AC Active,Grid Active"
    assert grid["charger_state_desc"] == "Charging"
    assert grid["temperature"] == 75
    battery: dict[str, int | float | str] = _decode(_registers(4546, BLOCK_BATTERY))
    assert battery["operation_mode_desc"] == "On Battery,Load Enabled"
    assert battery["power_source_flags_desc"] == "On Battery"
    assert battery["charger_state_desc"] == "Off"
    assert battery["temperature"] == 68
    assert battery["bulk_charge_voltage"] == approx(25.0)
    assert battery["battery_eq_interval"] == 30


def test_byte_order_is_protocol_wide_and_rows_carry_no_adjustments() -> None:
    assert not any(row["adjustments"] for row in _rows())
    plain: dict[int, int] = {4506: 226}
    swapped: dict[int, int] = {4506: 0xE200}
    assert _decode(plain)["battery_voltage"] != approx(22.6)
    assert _decode(swapped)["battery_voltage"] == approx(22.6)


def test_units_are_plausible_for_a_24_volt_unit() -> None:
    allowed: set[str] = {
        "",
        "W",
        "VA",
        "V",
        "A",
        "%",
        "0.1V",
        "0.1Hz",
        "°C",
        "min",
        "d",
    }
    assert {row["unit"] for row in _rows()} <= allowed


def test_write_registers_are_read_once_at_startup() -> None:
    settings: protocol_settings = _load()
    entries = startup_entries(settings, Registry_Type.HOLDING)
    names: set[str] = {entry.variable_name for entry in entries}
    assert names == {
        row["variable_name"] for row in _rows() if int(row["register"]) >= 5000
    }
    assert len(names) == 25
    assert not any(
        row["read_interval"] == "startup"
        for row in _rows()
        if int(row["register"]) < 5000
    ), "this family has no identity registers, so the state rows are polled"
    assert plain_ranges(settings, Registry_Type.HOLDING, entries) == [
        (5002, 1),
        (5004, 7),
        (5017, 17),
    ], "startup requests never span the undocumented registers 5003 and 5011-5016"


def test_write_registers_mirror_the_state_registers() -> None:
    by_name: dict[str, dict[str, str]] = {row["variable_name"]: row for row in _rows()}
    pairs: dict[str, str] = {
        "set_charger_source_priority": "charger_source_priority",
        "set_output_source_priority": "output_priority",
        "set_input_voltage_range": "input_voltage_range",
        "set_battery_type": "battery_type",
        "set_output_frequency": "output_frequency",
        "set_max_total_charge_current": "maximum_combined_charging_current",
        "set_output_voltage": "target_voltage",
        "set_utility_charge_current": "max_utility_charging_current",
        "set_comeback_utility_mode_voltage": "voltage_to_return_to_utility",
        "set_comeback_battery_mode_voltage": "voltage_to_return_to_battery",
        "set_bulk_charge_voltage": "bulk_charge_voltage",
        "set_float_charge_voltage": "float_charge_voltage",
        "set_low_dc_cut_off_voltage": "low_voltage_cut_off",
        "set_battery_eq_voltage": "battery_eq_voltage",
        "set_battery_eq_time": "battery_eq_time",
        "set_battery_eq_timeout": "battery_eq_timeout",
        "set_battery_eq_interval": "battery_eq_interval",
    }
    for write_name, state_name in pairs.items():
        assert int(by_name[write_name]["register"]) == (
            int(by_name[state_name]["register"]) + 481
        ), write_name
        assert by_name[write_name]["unit"] == by_name[state_name]["unit"], write_name
    flags: dict[str, int] = {
        "set_buzzer_alarm": 5002,
        "set_backlight": 5004,
        "set_auto_restart_on_overload": 5005,
        "set_auto_restart_on_over_temperature": 5006,
        "set_beep_on_primary_source_fail": 5007,
        "set_auto_return_to_default_screen": 5008,
        "set_overload_bypass": 5009,
        "set_record_fault_code": 5010,
    }
    for name, register in flags.items():
        assert int(by_name[name]["register"]) == register, name


def test_writable_flags_and_polling() -> None:
    rows: list[dict[str, str]] = _rows()
    assert {row["writable"] for row in rows} == {"R", "RW"}
    for row in rows:
        is_write_register: bool = int(row["register"]) >= 5000
        assert (row["writable"] == "RW") == is_write_register, row["variable_name"]
        assert (row["read_interval"] == "startup") == is_write_register, row[
            "variable_name"
        ]
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 50000, init=True
    )
    assert ranges == [(4501, 11), (4512, 32), (4544, 14)]
    assert not any(start >= 5000 for start, _ in ranges), "startup rows are not polled"


def test_next_power_victor_protocol_has_identical_rows() -> None:
    other: Path = (
        Path(__file__).resolve().parents[1]
        / "protocols"
        / "next_power"
        / "next_power_victor_nm_re.holding_registry_map.csv"
    )
    with other.open(newline="", encoding="utf-8") as handle:
        theirs: list[dict[str, str]] = [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]
    columns: list[str] = [
        "register",
        "variable_name",
        "unit",
        "data_type",
        "values",
        "writable",
    ]
    assert [[row[column] for column in columns] for row in theirs] == [
        [row[column] for column in columns] for row in _rows()
    ]
