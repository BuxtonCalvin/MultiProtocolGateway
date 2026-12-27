# Description: The TeltoCharge map decodes low-word-first 32-bit and 64-bit values, scaled units and the status and flag tables.
# File: test_teltocharge_maps.py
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
The TeltoCharge EV charger is read through its RS485 or TCP secondary-device register table.  Multi-word values put the
lowest word at the lowest register, currents and temperature are x10, energy is x100, and the warning and error words are
bit flags.  Expected values come from the Teltonika Energy wiki pages "External control RS485" and "EMS configuration EVC2".
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL: str = "teltocharge"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "teltonika"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(PROTOCOL)
    finally:
        logging.disable(logging.NOTSET)


def _decode(registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{PROTOCOL}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def test_scaled_electrical_values() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            0: 231,
            1: 229,
            2: 233,
            3: 160,
            4: 158,
            5: 161,
            31: (-55) & 0xFFFF,
            38: 7360,
            39: 1234,
            40: 3600,
        }
    )
    assert info["phase_1_voltage"] == 231
    assert info["phase_3_voltage"] == 233
    assert info["phase_1_current"] == approx(16.0)
    assert info["phase_3_current"] == approx(16.1)
    assert info["internal_temperature"] == approx(-5.5)
    assert info["active_power"] == 7360
    assert info["session_energy"] == approx(12.34)
    assert info["session_duration"] == 3600


def test_multi_word_values_are_low_word_first() -> None:
    info: dict[str, int | float | str] = _decode(
        {
            7: 0x0102,
            8: 0x0001,
            24: 0x1234,
            25: 0x0001,
            41: 0xFFFF,
            42: 0x0001,
            43: 0,
            44: 0,
        }
    )
    assert info["evse_status_time"] == 0x00010102
    assert info["serial_number"] == 0x00011234
    assert info["total_energy"] == approx(0x1FFFF / 100)


def test_status_tables() -> None:
    info: dict[str, int | float | str] = _decode(
        {6: 0, 13: 3, 14: 6, 18: 1, 16: 2, 27: 3, 33: 4, 36: 6, 37: 2}
    )
    assert info["evse_status_desc"] == "C: charging"
    assert info["phase_connected_desc"] == "L1/L2"
    assert info["phase_to_use_desc"] == "3 phases"
    assert info["socket_lock_mode_desc"] == "Always lock"
    assert info["request_stop_charging_desc"] == "Start session"
    assert info["charge_point_state_desc"] == "Charging in progress"
    assert info["iec_state_desc"] == "C2: charging"
    assert info["current_limit_cause_desc"] == "Load balance"
    assert info["max_supported_power_desc"] == "22 kW (3 phases, 32 A)"


def test_warning_and_error_flags() -> None:
    info: dict[str, int | float | str] = _decode({34: (1 << 0) | (1 << 2), 35: 1 << 4})
    assert info["warning_code_desc"] == "Midplate open,Current draw higher than allowed"
    assert info["error_code_desc"] == "Overcurrent"


def test_static_registers_are_startup_and_settings_are_slow() -> None:
    names: set[str] = {
        e.variable_name for e in startup_entries(_load(), Registry_Type.HOLDING)
    }
    assert names == {
        "evse_id",
        "three_phase_config",
        "phase_change",
        "amp_limit",
        "product_code",
        "serial_number",
        "firmware_version",
        "max_supported_power",
    }
    slow: set[str] = {
        row["variable_name"] for row in _rows() if row["read_interval"] == "60x"
    }
    assert {"communication_timeout", "failsafe_current", "random_delay_limit"} <= slow


def test_writable_registers_are_the_documented_controls() -> None:
    writable: list[str] = [
        row["variable_name"] for row in _rows() if row["writable"] == "RW"
    ]
    assert writable == [
        "phase_to_use",
        "amps_to_use",
        "request_stop_charging",
        "request_authorize",
        "socket_lock_mode",
        "communication_timeout",
        "failsafe_current",
        "request_reboot",
        "random_delay_limit",
    ]
    assert {
        row["ha_entity_category"] for row in _rows() if row["writable"] == "RW"
    } == {"config"}


def test_multi_word_rows_declare_word_order_and_register_lists() -> None:
    multi: dict[str, tuple[str, str]] = {
        row["variable_name"]: (row["register"], row["data_type"])
        for row in _rows()
        if "_" in row["register"]
    }
    assert multi == {
        "evse_status_time": ("7_8", "UINT"),
        "serial_number": ("24_25", "UINT"),
        "total_energy": ("41_42_43_44", "UINT64"),
    }
    for row in _rows():
        if "_" in row["register"]:
            assert json.loads(row["adjustments"]) == {
                "Register_Endian": "little_endian-CDAB"
            }


def test_polling_reads_registers_zero_to_forty_five_in_two_batches() -> None:
    settings: protocol_settings = _load()
    assert settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 100, init=True
    ) == [(0, 40), (40, 6)]
