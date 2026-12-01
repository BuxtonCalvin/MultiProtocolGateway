# Description: The Weidmüller Energy Meter 610 map decodes IEEE floats, scaled energies and the startup parameter block.
# File: test_weidmueller_maps.py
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
The Weidmüller Energy Meter 610/610-PB speaks Modbus RTU with 32-bit IEEE 754 floats, high word first, at 19000-19120.
The floats already include the transformer ratios.  Expected values come from the manufacturer's manual, Table 1
(parameter list) and Table 2 (Modbus address list).
"""

from __future__ import annotations

import csv
import json
import logging
import struct
from pathlib import Path

from classes.discovery.startup import startup_entries
from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
)
from pytests.conftest import approx

PROTOCOL: str = "weidmueller_energy_meter_610"
PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "weidmueller"


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(PROTOCOL)
    finally:
        logging.disable(logging.NOTSET)


def _float_words(value: float) -> tuple[int, int]:
    high, low = struct.unpack(">HH", struct.pack(">f", value))
    return high, low


def _decode(registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )


def _floats(values: dict[int, float]) -> dict[int, int]:
    registers: dict[int, int] = {}
    for address, value in values.items():
        registers[address], registers[address + 1] = _float_words(value)
    return registers


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{PROTOCOL}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def test_the_stub_was_renamed_and_the_map_loads() -> None:
    assert not (PROTOCOL_DIR / "weidmueller_weidm_ller.json").exists()
    assert _load().get_registry_map(Registry_Type.HOLDING)
    names: list[str] = [row["variable_name"] for row in _rows()]
    assert len(names) == len(set(names))


def test_measured_floats_decode_high_word_first() -> None:
    info: dict[str, int | float | str] = _decode(
        _floats(
            {
                19000: 230.0,
                19006: 398.5,
                19012: 12.5,
                19018: 0.4,
                19026: -1234.5,
                19034: 2500.0,
                19044: 0.98,
                19050: 50.0,
                19110: 2.5,
                19116: 4.0,
            }
        )
    )
    assert info["phase_1_n_voltage"] == approx(230.0)
    assert info["line_12_voltage"] == approx(398.5)
    assert info["phase_1_current"] == approx(12.5)
    assert info["neutral_current"] == approx(0.4)
    assert info["system_active_power"] == approx(-1234.5)
    assert info["system_apparent_power"] == approx(2500.0)
    assert info["phase_1_power_factor"] == approx(0.98)
    assert info["frequency"] == approx(50.0)
    assert info["phase_1_n_voltage_thd"] == approx(2.5)
    assert info["phase_1_current_thd"] == approx(4.0)


def test_energies_are_published_in_kilo_units() -> None:
    info: dict[str, int | float | str] = _decode(
        _floats(
            {
                19060: 1234567.0,
                19068: 2000000.0,
                19076: 765433.0,
                19084: 5000.0,
                19100: 800.0,
            }
        )
    )
    assert info["system_active_energy"] == approx(1234.567)
    assert info["system_imported_active_energy"] == approx(2000.0)
    assert info["system_exported_active_energy"] == approx(765.433)
    assert info["system_apparent_energy"] == approx(5.0)
    assert info["system_inductive_reactive_energy"] == approx(0.8)


def test_parameter_block_decodes_with_code_tables() -> None:
    registers: dict[int, int] = {0: 7, 1: 4, 3: 1, 509: 2, 510: 3, 754: 1, 755: 0xE240}
    registers.update(_floats({10: 150.0, 12: 5.0, 14: 400.0, 16: 400.0}))
    info: dict[str, int | float | str] = _decode(registers)
    assert info["modbus_address"] == 7
    assert info["baud_rate_desc"] == "115.2 kbps"
    assert info["stop_bits_parity_desc"] == "2 stop bits, no parity"
    assert info["voltage_connection_diagram_desc"] == "3p 4u"
    assert info["current_connection_diagram_desc"] == "3p 3w3"
    assert info["phase_1_ct_primary"] == approx(150.0)
    assert info["phase_1_vt_primary"] == approx(400.0)
    assert info["serial_number"] == 123456


def test_static_registers_are_startup_rows_and_commands_are_write_only() -> None:
    names: set[str] = {
        e.variable_name for e in startup_entries(_load(), Registry_Type.HOLDING)
    }
    assert {
        "modbus_address",
        "baud_rate",
        "phase_1_ct_primary",
        "phase_1_vt_primary",
        "voltage_connection_diagram",
        "software_release",
        "serial_number",
        "production_number",
    } <= names
    assert {"phase_1_n_voltage", "system_active_energy", "frequency"}.isdisjoint(names)
    write_only: list[str] = [
        row["variable_name"] for row in _rows() if row["writable"] == "WO"
    ]
    assert write_only == [
        "clear_min_max_values",
        "clear_energy_meters",
        "force_write_eeprom",
    ]
    assert {row["writable"] for row in _rows()} <= {"R", "WO"}


def test_json_uses_the_documented_serial_defaults() -> None:
    settings: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{PROTOCOL}.json").read_text(encoding="utf-8")
    )
    assert settings["transport"] == "modbus_rtu"
    assert settings["baud"] == 115200
    assert settings["send_holding_register"] is True
    assert settings["send_input_register"] is False


def test_polling_reads_the_measured_block_in_forty_register_batches() -> None:
    settings: protocol_settings = _load()
    ranges: list[tuple[int, int]] = settings.calculate_registry_ranges(
        settings.get_registry_map(Registry_Type.HOLDING), 30000, init=True
    )
    assert [r for r in ranges if r[0] >= 19000] == [
        (19000, 40),
        (19040, 40),
        (19080, 40),
        (19120, 2),
    ]
