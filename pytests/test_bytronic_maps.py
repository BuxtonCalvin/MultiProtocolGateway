# Description: Tests for the Bytronic maps.
# File: test_bytronic_maps.py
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
Anchor addresses, scaling and startup rows of the Bytronic maps.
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

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "bytronic"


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


HOLDING: Registry_Type = Registry_Type.HOLDING


@pytest.mark.parametrize("name", ["bytronic_by4100", "bytronic_by6150", "bytronic_by8700"])
def test_read_only_no_attribution_and_startup_identity(name: str) -> None:
    entries: dict[str, registry_map_entry] = _entries(name, HOLDING)
    assert all(e.write_mode == WriteMode.READ for e in entries.values())
    assert entries["instrument_family_type"].register == 512
    assert entries["version_revision"].register == 513
    for suffix in (".holding_registry_map.csv", ".json"):
        text: str = (PROTOCOLS / f"{name}{suffix}").read_text(encoding="utf-8")
        assert "qbs" not in text.lower()
        assert "PARTIAL MAP" not in text
    csv_text: str = (PROTOCOLS / f"{name}.holding_registry_map.csv").read_text(
        encoding="utf-8"
    )
    assert "\n512,instrument_family_type,Famiglia / tipo strumento,,USHORT,,startup," in csv_text


@pytest.mark.parametrize(
    ("name", "variable", "address"),
    [
        ("bytronic_by4100", "consumed_active_energy", 570),
        ("bytronic_by6150", "voltage_v1", 526),
        ("bytronic_by8700", "positive_amp_hours", 593),
    ],
)
def test_anchor_addresses(name: str, variable: str, address: int) -> None:
    assert _entries(name, HOLDING)[variable].register == address


@pytest.mark.parametrize(
    ("name", "variable", "expected"),
    [
        ("bytronic_by4100", "current_i1", 12.34),
        ("bytronic_by6150", "current_i1", 123.4),
        ("bytronic_by8700", "current_rms", 123.4),
    ],
)
def test_current_scale(name: str, variable: str, expected: float) -> None:
    values = _decode(name, HOLDING, {variable: struct.pack(">H", 1234)})
    assert values[variable] == pytest.approx(expected)


def test_energy_is_high_word_first() -> None:
    values = _decode(
        "bytronic_by4100",
        HOLDING,
        {"consumed_active_energy": struct.pack(">I", 70000)},
    )
    assert values["consumed_active_energy"] == 70000
