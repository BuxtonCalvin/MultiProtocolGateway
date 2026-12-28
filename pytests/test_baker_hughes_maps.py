# Description: Tests for the Baker Hughes SureSens SDA map.
# File: test_baker_hughes_maps.py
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
Anchor addresses and float decoding of the SureSens SDA map.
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

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "baker_hughes"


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


NAME: str = "baker_hughes_suresens_sda"
INPUT: Registry_Type = Registry_Type.INPUT


def test_sixteen_gauges_and_no_attribution() -> None:
    entries: dict[str, registry_map_entry] = _entries(NAME, INPUT)
    assert len(entries) == 48
    assert entries["gauge_1_pressure"].register == 17
    assert entries["gauge_6_temperature"].register == 49
    assert entries["gauge_16_status"].register == 111
    assert all(e.write_mode == WriteMode.READ for e in entries.values())
    text: str = (PROTOCOLS / f"{NAME}.input_registry_map.csv").read_text(
        encoding="utf-8"
    )
    assert "qbs" not in text.lower()
    assert "PARTIAL MAP" not in text


def test_pressure_is_abcd_float() -> None:
    values = _decode(NAME, INPUT, {"gauge_1_pressure": struct.pack(">f", 2500.5)})
    assert values["gauge_1_pressure"] == pytest.approx(2500.5)
