# Description: The Fairland InverX maps decode the temperature formula, the startup identity text, the writable settings and the error bits.
# File: test_fairland_maps.py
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
Fairland does not publish its RS485 protocol.  The maps follow the address table that owners circulate for the MWH216 and
MWH298 control boards and the King007t ESPHome package, which runs on InverX and Inverter Plus heat pumps.  Temperatures
of type 1 are sent as (raw - 60) / 2, so a Context formula converts them on the read-only rows and the writable targets
stay raw.  The board version and model code are one ASCII character per register and are read once per connection.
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

PROTOCOL: str = "fairland_inverx_elite_xlit5"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "fairland"
KINDS: tuple[str, ...] = ("input", "holding", "coil", "discrete")


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(PROTOCOL)
    finally:
        logging.disable(logging.NOTSET)


def _rows(kind: str) -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{PROTOCOL}.{kind}_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _decode(
    registry: Registry_Type, registers: dict[int, int]
) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(registers, settings.get_registry_map(registry))


def test_maps_load_and_names_are_unique() -> None:
    settings: protocol_settings = _load()
    for registry in (
        Registry_Type.INPUT,
        Registry_Type.HOLDING,
        Registry_Type.COIL,
        Registry_Type.DISCRETE,
    ):
        assert settings.get_registry_map(registry), registry
    names: list[str] = [row["variable_name"] for kind in KINDS for row in _rows(kind)]
    assert all(names), "every row has a variable name"
    assert len(names) == len(set(names))
    assert [len(_rows(kind)) for kind in KINDS] == [25, 13, 1, 50]


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_rtu"
    assert data["baud"] == 9600
    assert data["batch_size"] == 3
    assert data["address"] == 1
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is True
    assert data["send_coil_register"] is True
    assert data["send_discrete_register"] is True


def test_type_one_temperatures_use_the_formula() -> None:
    registers: dict[int, int] = {3: 100, 4: 96, 5: 60, 9: 140, 15: 84, 20: 120}
    info: dict[str, int | float | str] = _decode(Registry_Type.INPUT, registers)
    assert info["water_inlet_temperature"] == approx(20.0)
    assert info["water_outlet_temperature"] == approx(18.0)
    assert info["ambient_temperature"] == approx(0.0)
    assert info["inner_coil_temperature"] == approx(40.0)
    assert info["auto_setpoint_minimum"] == approx(12.0)
    assert info["cooling_setpoint_maximum"] == approx(30.0)


def test_scaled_and_plain_input_values() -> None:
    registers: dict[int, int] = {
        0: 65,
        1: 50,
        2: 310,
        6: 100,
        10: 48,
        11: 25,
        12: 90,
        30: 231,
        31: 120,
    }
    info: dict[str, int | float | str] = _decode(Registry_Type.INPUT, registers)
    assert info["compressor_speed"] == 65
    assert info["compressor_target_frequency"] == 50
    assert info["pfc_voltage"] == 310
    assert info["gas_exhaust_temperature"] == approx(50.0)
    assert info["compressor_frequency"] == 48
    assert info["compressor_current"] == approx(2.5)
    assert info["cooling_plate_temperature"] == approx(45.0)
    assert info["supply_voltage"] == 231
    assert info["compressor_protection_time"] == 120


def test_board_version_and_model_code_are_startup_rows() -> None:
    settings: protocol_settings = _load()
    names: set[str] = {
        entry.variable_name for entry in startup_entries(settings, Registry_Type.INPUT)
    }
    assert names == {"board_version", "model_code"}
    assert not startup_entries(settings, Registry_Type.HOLDING)
    registers: dict[int, int] = {
        21 + index: ord(char) for index, char in enumerate("V2018")
    }
    registers.update({26 + index: ord(char) for index, char in enumerate("NCR1")})
    info: dict[str, int | float | str] = _decode(Registry_Type.INPUT, registers)
    assert info["board_version"] == "V2018"
    assert info["model_code"] == "NCR1"


def test_holding_enums_and_raw_targets() -> None:
    registers: dict[int, int] = {0: 2, 1: 3, 2: 100, 3: 110, 4: 90, 5: 1, 25: 1}
    info: dict[str, int | float | str] = _decode(Registry_Type.HOLDING, registers)
    assert info["mode_desc"] == "Cooling"
    assert info["working_mode_desc"] == "Turbo"
    assert info["water_pump_mode_desc"] == "Water temperature control"
    assert info["power_off_memory_desc"] == "Restore last state"
    assert info["target_temperature_auto"] == 100, "targets stay raw"
    assert info["target_temperature_heating"] == 110
    assert info["target_temperature_cooling"] == 90


def test_only_the_user_settings_are_writable() -> None:
    writable: set[str] = {
        row["variable_name"] for row in _rows("holding") if row["writable"] == "RW"
    }
    assert writable == {
        "mode",
        "working_mode",
        "target_temperature_auto",
        "target_temperature_heating",
        "target_temperature_cooling",
        "water_pump_mode",
        "water_pump_time",
        "power_off_memory",
    }
    assert all(row["writable"] == "R" for row in _rows("input"))
    assert all(row["writable"] == "R" for row in _rows("discrete"))
    assert [
        row["variable_name"] for row in _rows("coil") if row["writable"] == "RW"
    ] == ["power"]
    assert not any(row["adjustments"] for row in _rows("holding")), (
        "a formula cannot be reversed on a write"
    )


def test_power_coil_describes_on_and_off() -> None:
    assert _decode(Registry_Type.COIL, {0: 1})["power_desc"] == "On"
    assert _decode(Registry_Type.COIL, {0: 0})["power_desc"] == "Off"


def test_discrete_bits_and_error_codes() -> None:
    registers: dict[int, int] = {0: 1, 16: 1, 51: 1, 81: 0}
    info: dict[str, int | float | str] = _decode(Registry_Type.DISCRETE, registers)
    assert info["power_status_desc"] == "Active"
    assert info["malfunction_indicator_desc"] == "Active"
    assert info["error_e3_desc"] == "Active"
    assert info["error_f1_desc"] == "Inactive"
    errors: list[str] = [
        row["variable_name"]
        for row in _rows("discrete")
        if row["variable_name"].startswith("error_")
    ]
    assert len(errors) == 33
    first: int = min(
        int(row["register"])
        for row in _rows("discrete")
        if row["variable_name"] in errors
    )
    assert first == 49, "E0 at 48 is not documented, so the first mapped bit is E1"
