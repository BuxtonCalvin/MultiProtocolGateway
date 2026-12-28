# Description: Tests for the PowerMonitor 3000 partial map.
# File: test_allen_bradley_maps.py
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
Anchor addresses and float decoding of the PowerMonitor 3000 map.
"""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "allen_bradley"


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


NAME: str = "allen_bradley_powermonitor_3000"
INPUT: Registry_Type = Registry_Type.INPUT


@pytest.mark.parametrize(
    ("variable", "address"),
    [("l1_current", 100), ("l1_n_voltage", 108), ("frequency_last_cycle", 124)],
)
def test_anchor_addresses(variable: str, address: int) -> None:
    assert _entries(NAME, INPUT)[variable].register == address


def test_voltage_is_big_endian_float() -> None:
    values = _decode(NAME, INPUT, {"l1_n_voltage": struct.pack(">f", 277.25)})
    assert values["l1_n_voltage"] == pytest.approx(277.25)


def test_partial_map_keeps_its_attribution() -> None:
    text: str = (PROTOCOLS / f"{NAME}.input_registry_map.csv").read_text(
        encoding="utf-8"
    )
    assert "PARTIAL MAP" in text
    assert f"qbs-attribution:{NAME}" in text
