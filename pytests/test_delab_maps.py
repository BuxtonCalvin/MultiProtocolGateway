# Description: Tests for the Delab PQM-1000s map.
# File: test_delab_maps.py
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
Tests for the Delab PQM-1000s map.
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


def test_anchor_addresses_and_scaling() -> None:
    protocol: protocol_settings = protocol_settings("delab_pqm")
    entries = _entries(protocol, Registry_Type.HOLDING)
    assert len(entries) == 312
    assert entries["ampere_l1"].register == 0
    assert entries["frequency"].register == 21
    assert entries["energy_import"].register == 48
    assert _decode(
        protocol, Registry_Type.HOLDING, "energy_import", struct.pack(">Q", 12345)
    ) == pytest.approx(1234.5)


@pytest.mark.parametrize(
    ("name", "expected"),
    [("voltage_l1_harmonic_1", 2000), ("current_l3_harmonic_31", 200)],
)
def test_ratios_apply_to_harmonics(name: str, expected: int) -> None:
    protocol: protocol_settings = protocol_settings("delab_pqm")
    protocol.static_values = {"vt_ratio": 10.0, "ct_ratio": 100}
    assert _decode(
        protocol, Registry_Type.HOLDING, name, struct.pack(">H", 2000)
    ) == pytest.approx(expected)


def test_read_only_startup_rows_and_no_attribution() -> None:
    protocol: protocol_settings = protocol_settings("delab_pqm")
    entries = _entries(protocol, Registry_Type.HOLDING)
    assert all(e.write_mode == WriteMode.READ for e in entries.values())
    text: str = _text("delab/delab_pqm.holding_registry_map.csv")
    assert text.count(",startup,R,") == 5
    assert "qbs" not in text.lower()
