# Description: Tests for the Cewe maps.
# File: test_cewe_maps.py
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
Tests for the Cewe maps.
"""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from classes.protocol_settings import (
    Registry_Type,
    WriteMode,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols"


def _entries(
    protocol: protocol_settings, kind: Registry_Type
) -> dict[str, registry_map_entry]:
    return {entry.variable_name: entry for entry in protocol.get_registry_map(kind)}


def _decode(
    protocol: protocol_settings, kind: Registry_Type, name: str, raw: bytes
) -> float | int | str:
    entry: registry_map_entry = _entries(protocol, kind)[name]
    return protocol.process_registery({entry.register: raw}, [entry])[name]


def _text(path: str) -> str:
    return (PROTOCOLS / path).read_text(encoding="utf-8")


def test_prometer_100_anchors_and_word_order() -> None:
    protocol: protocol_settings = protocol_settings("cewe_prometer_100")
    entries = _entries(protocol, Registry_Type.INPUT)
    assert len(entries) == 267
    assert entries["meter_serial_number"].register == 1000
    assert entries["meter_primary_voltage"].register == 1012
    assert entries["phase_voltage_l1"].register == 1100
    packed: bytes = struct.pack(">f", 230.5)
    low_first: bytes = packed[2:] + packed[:2]
    assert _decode(
        protocol, Registry_Type.INPUT, "phase_voltage_l1", low_first
    ) == pytest.approx(230.5)
    assert _decode(
        protocol, Registry_Type.INPUT, "modbus_id", struct.pack(">I", 7)
    ) == 7


def test_prometer_100_is_read_only_without_attribution() -> None:
    protocol: protocol_settings = protocol_settings("cewe_prometer_100")
    entries = _entries(protocol, Registry_Type.INPUT)
    assert all(e.write_mode == WriteMode.READ for e in entries.values())
    text: str = _text("cewe/cewe_prometer_100.input_registry_map.csv")
    assert text.count(",startup,R,") == 10
    assert "qbs" not in text.lower()


def test_prometer_anchors_and_remaining_preview_row() -> None:
    protocol: protocol_settings = protocol_settings("cewe_prometer")
    entries = _entries(protocol, Registry_Type.HOLDING)
    assert len(entries) == 47
    assert entries["frequency"].register == 82
    assert entries["current_transformer_ratio"].register == 86
    assert entries["active_energy_imp_wh"].register == 464
    text: str = _text("cewe/cewe_prometer.holding_registry_map.csv")
    assert text.count(",startup,R,") == 4
    assert "qbs-attribution:cewe_prometer" in text
