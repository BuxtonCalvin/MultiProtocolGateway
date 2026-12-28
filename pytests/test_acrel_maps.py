# Description: Tests for the Acrel ACR10R, ADL100, PZ300 and PZ72-E3/P80-E3/PZ96-E3 register maps.
# File: test_acrel_maps.py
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

"""Anchor addresses, scaling, adjustments and startup rows. None of these maps is hardware tested."""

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

PROTOCOLS: Path = Path(__file__).resolve().parents[1] / "protocols" / "acrel"
ACR: str = "acrel_acr10r"
ADL: str = "acrel_adl100"
PZ3: str = "acrel_pz300"
PZE: str = "acrel_pz72_e3_p80_e3_pz96_e3"
ALL: tuple[str, ...] = (ACR, ADL, PZ3, PZE)


def _load(name: str) -> protocol_settings:
    return protocol_settings(name)


def _entries(protocol: protocol_settings) -> dict[str, registry_map_entry]:
    return {entry.variable_name: entry for entry in protocol.registry_map[Registry_Type.HOLDING]}


def _decode(name: str, raw: dict[str, bytes], static: dict[str, int | float | str] | None = None) -> dict[str, float | int | str]:
    protocol: protocol_settings = _load(name)
    entries: dict[str, registry_map_entry] = _entries(protocol)
    protocol.static_values = dict(static or {})
    return protocol.process_registery({entries[n].register: v for n, v in raw.items()}, [entries[n] for n in raw])


def _u16(value: int) -> bytes:
    return struct.pack(">H", value)


def _u32(value: int) -> bytes:
    return struct.pack(">I", value)


def _number(value: float | int | str) -> float:
    assert isinstance(value, (int, float)), value
    return float(value)


@pytest.mark.parametrize("name", ALL)
def test_read_only_unique_and_no_attribution(name: str) -> None:
    rows: list[registry_map_entry] = _load(name).registry_map[Registry_Type.HOLDING]
    names: list[str] = [row.variable_name for row in rows]
    assert len(names) == len(set(names))
    assert all(row.write_mode in (WriteMode.READ, WriteMode.READDISABLED) for row in rows)
    for suffix in (".holding_registry_map.csv", ".json"):
        text: str = (PROTOCOLS / f"{name}{suffix}").read_text(encoding="utf-8")
        assert "qbs" not in text.lower()
        assert "CC BY" not in text
        assert "PARTIAL MAP" not in text


@pytest.mark.parametrize(
    ("name", "variable", "address"),
    [
        (ACR, "meter_address", 0), (ACR, "power_coefficient", 18), (ACR, "voltage_a_n", 243), (ACR, "frequency", 252),
        (ACR, "active_power_a", 253), (ACR, "apparent_power_total", 275), (ACR, "this_month_active_energy_peak", 333),
        (ACR, "forward_active_energy", 365), (ACR, "dido_state", 1000),
        (ADL, "current_total_energy", 0x00), (ADL, "voltage", 0x0B), (ADL, "frequency", 0x11),
        (ADL, "reverse_active_energy_valley", 0x7A), (ADL, "multi_total_active_energy", 0xE200),
        (PZE, "relay_state", 0x22), (PZE, "voltage_a_n", 0x25), (PZE, "frequency", 0x3E),
        (PZE, "secondary_import_active_energy", 0x3F), (PZE, "import_active_energy", 0x47),
        (PZ3, "voltage_1", 0), (PZ3, "pt_ratio", 50), (PZ3, "active_energy_1", 52), (PZ3, "reactive_energy_total", 66),
    ],
)
def test_anchor_addresses(name: str, variable: str, address: int) -> None:
    assert _entries(_load(name))[variable].register == address


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        (ACR, {"meter_address", "baud_rate_code", "parity_code", "wiring_mode", "secondary_rated_voltage_code",
               "secondary_rated_current_code", "primary_rated_voltage", "primary_rated_current", "voltage_coefficient",
               "current_coefficient", "power_coefficient"}),
        (ADL, {"meter_address", "baud_rate_code", "parity_code"}),
        (PZ3, {"pt_ratio", "ct_ratio"}),
        (PZE, {"meter_address", "baud_rate_code", "control_character", "pt_ratio", "ct_ratio"}),
    ],
)
def test_startup_rows(name: str, expected: set[str]) -> None:
    assert {row.variable_name for row in _load(name).registry_map[Registry_Type.HOLDING] if row.read_at_startup} == expected


def test_acr10r_manual_examples() -> None:
    # PU = 1.00 kV, PI = 1000 A, Ue code 1 (400 V): the manual's 3800 -> 950 V and 91536 -> 2288400 W
    static: dict[str, int | float | str] = {"primary_rated_voltage": 1, "primary_rated_current": 1000, "secondary_rated_voltage_code": 1}
    values = _decode(ACR, {"voltage_a_n": _u16(3800), "current_a": _u16(1000), "active_power_a": _u32(91536),
                           "forward_active_energy": _u32(100)}, static)
    assert _number(values["voltage_a_n"]) == pytest.approx(950.0)
    assert _number(values["current_a"]) == pytest.approx(1000.0)
    assert _number(values["active_power_a"]) == pytest.approx(2288400.0)
    assert _number(values["forward_active_energy"]) == pytest.approx(2500.0)


def test_acr10r_without_ratios_keeps_raw() -> None:
    assert _decode(ACR, {"voltage_a_n": _u16(3800)})["voltage_a_n"] == 3800


def test_pz_e3_decimal_points_and_signs() -> None:
    values = _decode(PZE, {
        # each register holds two byte rows: (DPT, DCT) and (DPQ, Symbol PQ)
        "decimal_point_voltage": b"\x03\x01", "decimal_point_current": b"\x03\x01",
        "decimal_point_power": bytes([0x07, 0b00010001]), "power_sign_bits": bytes([0x07, 0b00010001]), "voltage_a_n": _u16(2203), "current_a": _u16(5000),
        "active_power_a": _u16(1500), "active_power_b": _u16(1500), "reactive_power_a": _u16(200),
        "import_active_energy": struct.pack(">f", 52140.0),
    })
    assert _number(values["voltage_a_n"]) == pytest.approx(220.3)
    assert _number(values["current_a"]) == pytest.approx(5.0)
    assert _number(values["active_power_a"]) == pytest.approx(-1500000.0)
    assert _number(values["active_power_b"]) == pytest.approx(1500000.0)
    assert _number(values["reactive_power_a"]) == pytest.approx(-200000.0)
    assert _number(values["import_active_energy"]) == pytest.approx(52140.0)


def test_adl100_unit_scaling() -> None:
    values = _decode(ADL, {"current_total_energy": _u32(123456), "frequency": _u16(5001)})
    assert _number(values["current_total_energy"]) == pytest.approx(1234.56)
    assert _number(values["frequency"]) == pytest.approx(50.01)


@pytest.mark.parametrize("name", ALL)
def test_reads_skip_gaps_and_keep_wide_values_whole(name: str) -> None:
    protocol: protocol_settings = _load(name)
    rows: list[registry_map_entry] = protocol.registry_map[Registry_Type.HOLDING]
    ranges: list[tuple[int, int]] = protocol.calculate_registry_ranges(rows, max(r.register for r in rows) + 2, init=True)
    for row in rows:
        if row.read_at_startup or row.write_mode == WriteMode.READDISABLED:
            continue
        last: int = row.register + protocol.entry_word_count(row) - 1
        assert any(start <= row.register and last < start + count for start, count in ranges), row.variable_name
    for start, count in ranges:
        for low, high in protocol.unreadable_registers.get(Registry_Type.HOLDING, []):
            assert start + count - 1 < low or start > high


PZ80: str = "acrel_pz80"


@pytest.mark.parametrize(
    ("variable", "address"),
    [("voltage", 0), ("active_power", 8), ("active_energy", 12), ("pt_ratio", 16), ("alarm_and_io", 18)],
)
def test_pz80_anchor_addresses(variable: str, address: int) -> None:
    assert _entries(_load(PZ80))[variable].register == address


@pytest.mark.parametrize(
    ("variable", "raw", "exponent", "expected"),
    [("current", 946, 0, 0.946), ("voltage", 2301, 2, 230.1), ("voltage", 1050, 4, 10500.0)],
)
def test_pz80_exponent_scaling(variable: str, raw: int, exponent: int, expected: float) -> None:
    values = _decode(PZ80, {variable: _u16(raw), f"{variable}_exponent": _u16(exponent)})
    assert _number(values[variable]) == pytest.approx(expected)


def test_pz80_signed_power_and_energy_in_kwh() -> None:
    values = _decode(
        PZ80,
        {
            "active_power": struct.pack(">h", -1500),
            "active_power_exponent": _u16(3),
            "active_energy": _u32(12326),
        },
    )
    assert _number(values["active_power"]) == pytest.approx(-1500)
    assert _number(values["active_energy"]) == pytest.approx(12.326)


def test_pz80_no_attribution_and_ratios_are_startup() -> None:
    text: str = (PROTOCOLS / f"{PZ80}.holding_registry_map.csv").read_text(encoding="utf-8")
    assert "qbs" not in text.lower()
    assert "PARTIAL MAP" not in text
    assert text.count(",startup,R,") == 2

