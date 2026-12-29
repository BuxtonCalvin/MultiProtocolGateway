# Description: Tests for the WattNode map.
# File: test_continental_control_systems_maps.py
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
Tests for the WattNode map.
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

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "continental_control_systems"


def _entries(name: str, kind: Registry_Type) -> dict[str, registry_map_entry]:
    protocol: protocol_settings = protocol_settings(name)
    return {entry.variable_name: entry for entry in protocol.get_registry_map(kind)}


def _decode(
    name: str, kind: Registry_Type, raw: dict[str, bytes]
) -> dict[str, float | int | str]:
    protocol: protocol_settings = protocol_settings(name)
    entries: dict[str, registry_map_entry] = {
        entry.variable_name: entry for entry in protocol.get_registry_map(kind)
    }
    return protocol.process_registery(
        {entries[key].register: value for key, value in raw.items()},
        [entries[key] for key in raw],
    )


NAME: str = "continental_control_systems_wattnode"
HOLDING: Registry_Type = Registry_Type.HOLDING


@pytest.mark.parametrize(("variable", "address"), [("energy_sum", 1000), ("volt_avg_ln", 1016), ("current_a", 1162), ("serial_number", 1700)])
def test_anchor_addresses(variable: str, address: int) -> None:
    assert _entries(NAME, HOLDING)[variable].register == address


def test_float_is_low_word_first() -> None:
    packed: bytes = struct.pack(">f", 230.5)
    values = _decode(NAME, HOLDING, {"volt_avg_ln": packed[2:] + packed[:2]})
    assert values["volt_avg_ln"] == pytest.approx(230.5)


def test_read_only_startup_rows_and_no_attribution() -> None:
    entries: dict[str, registry_map_entry] = _entries(NAME, HOLDING)
    assert len(entries) == 67
    assert all(e.write_mode == WriteMode.READ for e in entries.values())
    text: str = (PROTOCOLS / f"{NAME}.holding_registry_map.csv").read_text(encoding="utf-8")
    assert text.count(",startup,R,") == 8
    assert "qbs" not in text.lower()
    assert "PARTIAL MAP" not in text
