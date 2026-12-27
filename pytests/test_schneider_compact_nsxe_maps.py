# Description: The Schneider ComPacT NSX maps decode IEEE floats and 64-bit energy counters high word first, read the measurement parameters once per connection and never span an undocumented register.
# File: test_schneider_compact_nsxe_maps.py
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
The ComPacT NSX MicroLogic trip unit answers Modbus RTU through an IFM interface or a BSCM module (and Modbus
TCP through an IFE interface). The standard dataset (registers 32000 to 32341) holds IEEE 754 floats and
64-bit integer energy counters, both most significant register first, so no row needs an endian adjustment.
The register column holds the guide's Address column, which is the register number minus one. The system type,
sign conventions, accumulation mode and demand windows are read once per connection.

The expected values below follow Schneider Electric's ComPacT NSX Modbus guide (DOCA0213EN-02).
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

PROTOCOL_DIR: Path = Path(__file__).resolve().parents[1] / "protocols" / "schneider"
NAME: str = "schneider_compact_nsxe"
MAX_READ: int = 125


def _load() -> protocol_settings:
    logging.disable(logging.CRITICAL)
    try:
        return protocol_settings(NAME)
    finally:
        logging.disable(logging.NOTSET)


def _put(registers: dict[int, int], address: int, raw: bytes) -> None:
    for index in range(0, len(raw), 2):
        registers[address + index // 2] = int.from_bytes(raw[index : index + 2], "big")


def _rows() -> list[dict[str, str]]:
    with (PROTOCOL_DIR / f"{NAME}.holding_registry_map.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        return [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]


def _address(register_number: int) -> int:
    """Return the wire address the guide prints for a register number."""
    return register_number - 1


def _decode(registers: dict[int, int]) -> dict[str, int | float | str]:
    settings: protocol_settings = _load()
    return settings.process_registery(
        registers, settings.get_registry_map(Registry_Type.HOLDING)
    )


def test_maps_load_and_names_are_unique() -> None:
    settings: protocol_settings = _load()
    assert settings.get_registry_map(Registry_Type.HOLDING)
    names: list[str] = [row["variable_name"] for row in _rows()]
    assert len(names) == len(set(names))
    for kind in ("input", "coil", "discrete"):
        assert not (PROTOCOL_DIR / f"{NAME}.{kind}_registry_map.csv").exists()


def test_protocol_json_is_strictly_typed() -> None:
    data: dict[str, object] = json.loads(
        (PROTOCOL_DIR / f"{NAME}.json").read_text(encoding="utf-8")
    )
    assert data["transport"] == "modbus_rtu"
    assert data["baud"] == 19200
    assert data["batch_size"] == 100
    assert isinstance(data["batch_size"], int)
    assert data["batch_size"] <= MAX_READ
    assert data["address"] == 99
    assert data["send_holding_register"] is True
    assert data["send_input_register"] is False
    assert data["send_coil_register"] is False
    assert data["send_discrete_register"] is False


def test_register_column_is_the_guide_address() -> None:
    by_name: dict[str, int] = {
        row["variable_name"]: int(row["register"], 16) for row in _rows()
    }
    assert by_name["circuit_breaker_status"] == _address(32001) == 0x7D00
    assert by_name["current_l1"] == _address(32028) == 0x7D1B
    assert by_name["active_energy_total"] == _address(32096) == 0x7D5F
    assert by_name["inhibit_close"] == _address(32341) == 0x7E54
    assert by_name["system_type"] == _address(3314) == 0x0CF1
    assert by_name["nominal_voltage"] == _address(9616) == 0x258F


def test_no_row_needs_an_adjustment() -> None:
    assert not any(row["adjustments"] for row in _rows())


def test_floats_decode_high_word_first() -> None:
    registers: dict[int, int] = {}
    _put(registers, _address(32028), struct.pack(">f", 555.0))
    _put(registers, _address(32056), struct.pack(">f", 400.5))
    _put(registers, _address(32068), struct.pack(">f", 50.01))
    _put(registers, _address(32078), struct.pack(">f", -12000.0))
    _put(registers, _address(32212), struct.pack(">f", 0.97))
    info: dict[str, int | float | str] = _decode(registers)
    assert info["current_l1"] == approx(555.0)
    assert info["voltage_l1_l2"] == approx(400.5)
    assert info["frequency"] == approx(50.01, rel=1e-6)
    assert info["active_power_total"] == approx(-12000.0)
    assert info["power_factor_total"] == approx(0.97, rel=1e-6)


def test_energy_counters_decode_most_significant_register_first() -> None:
    registers: dict[int, int] = {}
    # The guide's worked example: registers 32096 to 32099 hold 0, 0, 23 and 38546.
    registers[_address(32096)] = 0
    registers[_address(32097)] = 0
    registers[_address(32098)] = 23
    registers[_address(32099)] = 38546
    _put(registers, _address(32104), (2_000_000).to_bytes(8, "big"))
    _put(registers, _address(32108), (7_500).to_bytes(8, "big"))
    _put(registers, _address(32096), (-1_500).to_bytes(8, "big", signed=True))
    info: dict[str, int | float | str] = _decode(registers)
    assert info["active_energy_delivered"] == approx(2000.0)
    assert info["active_energy_received"] == approx(7.5)
    assert info["active_energy_total"] == approx(-1.5)
    guide_example: dict[int, int] = {
        _address(32096): 0,
        _address(32097): 0,
        _address(32098): 23,
        _address(32099): 38546,
    }
    decoded: dict[str, int | float | str] = _decode(guide_example)
    assert decoded["active_energy_total"] == approx(1545.874)


def test_flag_registers_decode_to_labels() -> None:
    registers: dict[int, int] = {}
    registers[_address(32001)] = 0b1000_0000_0000_0101
    registers[_address(32007)] = 0b0000_0000_0000_0011
    registers[_address(32023)] = 0b0000_0000_0000_1000
    registers[_address(32341)] = 0b10
    info: dict[str, int | float | str] = _decode(registers)
    assert info["circuit_breaker_status_desc"] == (
        "OF contact closed,SDE electrical fault trip,Data not available"
    )
    assert info["trip_cause_desc"] == "Long-time protection Ir,Short-time protection Isd"
    assert info["user_alarms_desc"] == "User-defined alarm 204"
    assert info["inhibit_close_desc"] == "Close inhibited by communication"


def test_enum_descriptions() -> None:
    registers: dict[int, int] = {}
    registers[_address(3314)] = 30
    registers[_address(3316)] = 1
    registers[_address(3318)] = 2
    registers[_address(3324)] = 1
    registers[_address(3354)] = 5
    info: dict[str, int | float | str] = _decode(registers)
    assert str(info["system_type_desc"]).startswith("3-pole breaker, external neutral")
    assert str(info["power_flow_sign_desc"]).endswith("(bottom) to upstream (top)")
    assert info["power_factor_sign_desc"] == "IEEE convention"
    assert info["energy_accumulation_mode_desc"] == "Signed accumulation"
    assert info["power_demand_method_desc"] == "Synchronized to communication"


def test_static_registers_are_startup_rows() -> None:
    names: set[str] = {
        entry.variable_name
        for entry in startup_entries(_load(), Registry_Type.HOLDING)
        if not entry.variable_name.endswith("_desc")
    }
    assert names == {
        "system_type",
        "power_flow_sign",
        "power_factor_sign",
        "energy_accumulation_mode",
        "current_demand_window",
        "power_demand_method",
        "power_demand_window",
        "nominal_voltage",
    }


def test_startup_requests_skip_the_undocumented_registers() -> None:
    settings: protocol_settings = _load()
    entries = startup_entries(settings, Registry_Type.HOLDING)
    ranges: list[tuple[int, int]] = plain_ranges(
        settings, Registry_Type.HOLDING, entries
    )
    assert ranges, "startup rows produce read requests"
    for start, count in ranges:
        assert count <= MAX_READ
        assert not settings.is_unreadable(
            Registry_Type.HOLDING, start, start + count - 1
        ), (start, count)
    assert (_address(3314), 1) in ranges
    assert (_address(9616), 1) in ranges


def test_poll_requests_stay_within_one_read_and_the_dataset() -> None:
    settings: protocol_settings = _load()
    registry_map = settings.get_registry_map(Registry_Type.HOLDING)
    highest: int = max(entry.register for entry in registry_map)
    for start, count in settings.calculate_registry_ranges(
        registry_map, highest, init=True
    ):
        assert 1 <= count <= MAX_READ, (start, count)
        assert not settings.is_unreadable(
            Registry_Type.HOLDING, start, start + count - 1
        )


def test_only_the_documented_energy_and_maximum_rows_are_slowed() -> None:
    slowed: set[str] = {
        row["variable_name"] for row in _rows() if row["read_interval"] == "5x"
    }
    assert "active_energy_total" in slowed
    assert "max_voltage_l1_l2" in slowed
    assert "current_l1" not in slowed
