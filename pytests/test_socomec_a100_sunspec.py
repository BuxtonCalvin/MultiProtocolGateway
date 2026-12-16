# Description: Tests for the socomec_diris_a100_sunspec protocol: the native A-100 map plus its SunSpec meter models.
# File: test_socomec_a100_sunspec.py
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
The DIRIS A-100 (RJ12 and 333 mV) answers SunSpec on Modbus: the common block at 40004, an integer meter model 203 at
40070, a float meter model 213 at 40177 and a Socomec vendor model at 40303.  The protocol file is the native map plus
those rows, with the meter models as template rows so a changed model chain is followed.

These tests check the file against the layouts in the manufacturer's table, run the repo's own discovery against a
register image of that table and decode the values the map then reads.
"""

from __future__ import annotations

import csv
import json
import logging
import struct
from pathlib import Path

import pytest
from conftest import approx
from discovery_helpers import FakeReader, discover_and_apply, holding, load, tiled_chain

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

PROTOCOLS: Path = Path(__file__).resolve().parent.parent / "protocols" / "socomec"
NAME: str = "socomec_diris_a100_sunspec"
NATIVE: str = "socomec_diris_a100"
METER: int = 40070
METER_FLOAT: int = 40177
VENDOR_MODEL: int = 40303
VENDOR_MODEL_ID: int = 64999
"""The table does not give the vendor model ID; any ID from the SunSpec vendor range does for the chain."""

COMMON: dict[str, tuple[int, int]] = {
    "sunspec_manufacturer": (40004, 16),
    "sunspec_model": (40020, 16),
    "sunspec_options": (40036, 8),
    "sunspec_version": (40044, 8),
    "sunspec_serial_number": (40052, 16),
}

VENDOR: dict[str, int] = {
    **{f"vendor_ct{k}_rated_current": 40304 + k for k in range(1, 5)},
    **{f"vendor_ct{k}_way": 40308 + k for k in range(1, 5)},
    "vendor_integration_time": 40313,
    "vendor_network_type": 40314,
    **{f"vendor_ct{k}_connected": 40314 + k for k in range(1, 5)},
    **{f"vendor_ct{k}_on_load": 40318 + k for k in range(1, 5)},
}

# model 203 offsets from the table (address - 40070)
VALUES_203: dict[str, int] = {
    "current": 2, "current_a": 3, "current_b": 4, "current_c": 5,
    "voltage_ln": 7, "voltage_an": 8, "voltage_bn": 9, "voltage_cn": 10,
    "voltage_ll": 11, "voltage_ab": 12, "voltage_bc": 13, "voltage_ca": 14,
    "frequency": 16,
    "power": 18, "power_a": 19, "power_b": 20, "power_c": 21,
    "apparent_power": 23, "apparent_power_a": 24, "apparent_power_b": 25, "apparent_power_c": 26,
    "reactive_power": 28, "reactive_power_a": 29, "reactive_power_b": 30, "reactive_power_c": 31,
    "power_factor": 33, "power_factor_a": 34, "power_factor_b": 35, "power_factor_c": 36,
}
SCALE_FACTORS: dict[str, int] = {
    "current": 6, "voltage": 15, "frequency": 17, "power": 22, "apparent_power": 27,
    "reactive_power": 32, "power_factor": 37, "energy": 54, "apparent_energy": 71, "reactive_energy": 104,
}
ENERGY_STARTS: dict[str, int] = {
    "energy_exported": 38, "energy_imported": 46,
    "apparent_energy_exported": 55, "apparent_energy_imported": 63,
    "reactive_energy_q1": 72, "reactive_energy_q2": 80, "reactive_energy_q3": 88, "reactive_energy_q4": 96,
}
ENERGIES_203: dict[str, int] = {
    f"{stem}{suffix}": start + 2 * index
    for stem, start in ENERGY_STARTS.items()
    for index, suffix in enumerate(("", "_a", "_b", "_c"))
}


def csv_rows(name: str = NAME) -> list[dict[str, str]]:
    with (PROTOCOLS / f"{name}.holding_registry_map.csv").open(newline="", encoding="utf-8") as handle:
        return [row for row in csv.DictReader(handle) if not row["register"].startswith("#")]


def settings(name: str = NAME) -> dict[str, object]:
    loaded: dict[str, object] = json.loads((PROTOCOLS / f"{name}.json").read_text(encoding="utf-8"))
    return loaded


def decode(proto: protocol_settings, words: dict[int, int]) -> dict[str, int | float | str]:
    logging.disable(logging.CRITICAL)
    try:
        return proto.process_registery(words, proto.get_registry_map(Registry_Type.HOLDING))
    finally:
        logging.disable(logging.NOTSET)


def text(value: str, registers: int) -> list[int]:
    raw: bytes = value.encode("ascii").ljust(registers * 2, b"\x00")
    return [(raw[2 * index] << 8) | raw[2 * index + 1] for index in range(registers)]


def signed(value: int) -> int:
    return value & 0xFFFF


def float_words(value: float) -> list[int]:
    packed: bytes = struct.pack(">f", value)
    return [(packed[0] << 8) | packed[1], (packed[2] << 8) | packed[3]]


def device() -> dict[int, int]:
    """A register image laid out like the manufacturer's table, with real values in the integer model."""
    words: dict[int, int] = tiled_chain(
        40000,
        [(1, 40002), (203, METER), (213, METER_FLOAT), (VENDOR_MODEL_ID, VENDOR_MODEL)],
        last_length=21,
    )
    # the table fixes the lengths: common 66, model 203 105, model 213 122, vendor 20
    words[40003], words[METER + 1], words[METER_FLOAT + 1], words[VENDOR_MODEL + 1] = 66, 105, 122, 20
    words[40069] = 0
    for start, content in (
        (40004, "SOCOMEC"), (40020, "A-100"), (40036, "opt"), (40044, "1.2.3"), (40052, "SN123456"),
    ):
        count: int = 16 if start in (40004, 40020, 40052) else 8
        for index, word in enumerate(text(content, count)):
            words[start + index] = word
    words[40068] = 5
    for offset in range(2, 105):
        words[METER + offset] = 0
    sf: dict[str, int] = {
        "current": -3, "voltage": -1, "frequency": -2, "power": 0, "apparent_power": 0,
        "reactive_power": 0, "power_factor": -1, "energy": 3, "apparent_energy": 3, "reactive_energy": 3,
    }
    for group, offset in SCALE_FACTORS.items():
        words[METER + offset] = signed(sf[group])
    words[METER + VALUES_203["current"]] = 12345
    words[METER + VALUES_203["voltage_an"]] = 2305
    words[METER + VALUES_203["frequency"]] = 5001
    words[METER + VALUES_203["power"]] = signed(-1500)
    words[METER + VALUES_203["power_factor"]] = signed(-987)
    for name, offset in ENERGIES_203.items():
        value: int = 123456 if name == "energy_imported" else 7
        words[METER + offset], words[METER + offset + 1] = value >> 16, value & 0xFFFF
    words[METER + 105], words[METER + 106] = 0, 0x0010
    for offset in range(2, 124, 2):
        high, low = float_words(0.0)
        words[METER_FLOAT + offset], words[METER_FLOAT + offset + 1] = high, low
    high, low = float_words(12.345)
    words[METER_FLOAT + 2], words[METER_FLOAT + 3] = high, low
    words[METER_FLOAT + 124], words[METER_FLOAT + 125] = 0, 0
    for index, address in enumerate(range(40305, 40323)):
        words[address] = 100 + index
    return words


# --------------------------------------------------------------------------- #
# the protocol file                                                           #
# --------------------------------------------------------------------------- #


def test_the_json_is_the_native_json_plus_sunspec_discovery() -> None:
    native: dict[str, object] = settings(NATIVE)
    own: dict[str, object] = settings()
    added: set[str] = {"discovery", "sunspec_base_address", "discovery_defaults"}
    assert set(own) - set(native) == added
    assert {key: value for key, value in own.items() if key not in added | {"unreadable_registers"}} == {
        key: value for key, value in native.items() if key != "unreadable_registers"
    }
    assert own["discovery"] == "sunspec" and own["sunspec_base_address"] == 40000
    assert own["discovery_defaults"] == {
        "meter_count": 1, "meter_1_base": METER, "meter_float_count": 1, "meter_float_1_base": METER_FLOAT,
    }


def parse_ranges(entries: list[str]) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for entry in entries:
        low, _, high = entry.partition("-")
        spans.append((int(low), int(high or low)))
    return spans


def test_no_unreadable_range_covers_the_sunspec_registers() -> None:
    unreadable: dict[str, list[str]] = settings()["unreadable_registers"]  # type: ignore[assignment]
    native: dict[str, list[str]] = settings(NATIVE)["unreadable_registers"]  # type: ignore[assignment]
    spans: list[tuple[int, int]] = parse_ranges(unreadable["holding"])
    assert not any(low <= 40323 and high >= 40000 for low, high in spans)
    assert (22439, 39999) in spans and (40324, 50003) in spans
    assert parse_ranges(native["holding"]) != spans
    covered: set[int] = {a for low, high in spans for a in range(low, high + 1)}
    native_covered: set[int] = {a for low, high in parse_ranges(native["holding"]) for a in range(low, high + 1)}
    assert native_covered - covered == set(range(40000, 40324))


def test_the_native_rows_are_copied_unchanged() -> None:
    native: list[dict[str, str]] = csv_rows(NATIVE)
    own: list[dict[str, str]] = csv_rows()
    assert own[: len(native)] == native
    assert not any(row["register"].startswith("[") for row in native)


def test_the_header_comments_describe_the_sunspec_rows() -> None:
    with (PROTOCOLS / f"{NAME}.holding_registry_map.csv").open(newline="", encoding="utf-8") as handle:
        comments: list[str] = [row[0] for row in csv.reader(handle) if row and row[0].startswith("#")]
    for key in ("# SOURCES", "# PROTOCOL", "# SCOPE", "# STATIC", "# DYNAMIC MAP"):
        assert any(comment.startswith(key) for comment in comments), key
    assert not any("SunSpec models at 40000 and above" in comment for comment in comments)


def test_names_are_unique_and_the_added_rows_are_read_only() -> None:
    rows: list[dict[str, str]] = csv_rows()
    assert len({row["variable_name"] for row in rows}) == len(rows)
    added: list[dict[str, str]] = rows[len(csv_rows(NATIVE)) :]
    assert {row["writable"] for row in added} == {"R", "RD"}
    assert {row["writable"] for row in added if row["register"].startswith("[meter_float_")} == {"RD"}
    assert {row["writable"] for row in added if not row["register"].startswith("[meter_float_")} == {"R"}


def test_the_common_block_uses_ascii_ranges_and_the_vendor_rows_are_fixed() -> None:
    rows: dict[str, dict[str, str]] = {row["variable_name"]: row for row in csv_rows()}
    for name, (start, count) in COMMON.items():
        assert rows[name]["register"] == f"{start}~{start + count - 1}"
        assert rows[name]["data_type"] == "ASCII" and rows[name]["read_interval"] == "startup"
    assert rows["sunspec_device_address"]["register"] == "40068"
    for name, address in VENDOR.items():
        assert rows[name]["register"] == str(address), name
        assert rows[name]["data_type"] == "USHORT" and rows[name]["unit"] == ""
    assert len(VENDOR) == 18


def test_the_template_rows_sit_at_the_standard_offsets() -> None:
    rows: dict[str, dict[str, str]] = {row["variable_name"]: row for row in csv_rows()}
    expected: dict[str, int] = {**VALUES_203, **ENERGIES_203, **{f"{g}_sf": o for g, o in SCALE_FACTORS.items()}, "events": 105}
    for name, offset in expected.items():
        row: dict[str, str] = rows[f"meter_{{i}}_{name}"]
        assert row["register"] == f"[meter_{{i}}_base+{offset}]", name
    for name in VALUES_203:
        assert rows[f"meter_{{i}}_{name}"]["data_type"] == "int16"
    for name in ENERGIES_203:
        assert rows[f"meter_{{i}}_{name}"]["data_type"] == "acc32"
    assert rows["meter_{i}_events"]["data_type"] == "uint32"


def test_every_scaled_row_reads_its_own_scale_factor() -> None:
    rows: list[dict[str, str]] = csv_rows()
    scaled: dict[str, int] = {}
    for row in rows:
        if not row["register"].startswith("[meter_{i}_base"):
            continue
        if not row["adjustments"]:
            continue
        context: dict[str, dict[str, object]] = json.loads(row["adjustments"])
        key: str = str(context["Context"]["key"])
        assert context["Context"]["range"] == [-10, 10]
        assert key.startswith("meter_{i}_") and key.endswith("_sf")
        scaled[key] = scaled.get(key, 0) + 1
    assert set(scaled) == {f"meter_{{i}}_{group}_sf" for group in SCALE_FACTORS}
    names: set[str] = {row["variable_name"] for row in rows}
    assert set(scaled) <= names
    assert scaled["meter_{i}_energy_sf"] == 8 and scaled["meter_{i}_reactive_energy_sf"] == 16


def test_the_float_rows_repeat_the_integer_values_at_twice_the_spacing() -> None:
    rows: dict[str, dict[str, str]] = {row["variable_name"]: row for row in csv_rows()}
    floats: dict[str, int] = {
        **{name: 2 + 2 * index for index, name in enumerate([*VALUES_203, *ENERGIES_203])},
        "events": 124,
    }
    for name, offset in floats.items():
        row: dict[str, str] = rows[f"meter_float_{{i}}_{name}"]
        assert row["register"] == f"[meter_float_{{i}}_base+{offset}]", name
        assert row["data_type"] == ("uint32" if name == "events" else "float32")
        assert row["writable"] == "RD" and row["adjustments"] == ""
    assert len(floats) == 62


# --------------------------------------------------------------------------- #
# discovery and decoding                                                      #
# --------------------------------------------------------------------------- #


def test_the_map_loads_without_a_device_at_the_table_addresses() -> None:
    rows: dict[str, registry_map_entry] = holding(load(NAME))
    assert rows["meter_1_current"].register == 40072
    assert rows["meter_1_energy_imported"].register == 40116
    assert rows["meter_1_events"].register == 40175
    assert rows["meter_float_1_current"].register == 40179
    assert rows["meter_float_1_events"].register == 40301
    assert rows["sunspec_manufacturer"].register == 40019, "an ASCII range is keyed by its last register"
    assert rows["operating_time_total"].register == 512


def test_the_native_rows_are_present_beside_the_sunspec_rows() -> None:
    names: set[str] = set(holding(load(NAME)))
    native: set[str] = set(holding(load(NATIVE)))
    assert native <= names and len(names) > len(native)


def test_discovery_on_the_table_chain_keeps_the_table_addresses() -> None:
    proto: protocol_settings = load(NAME)
    before: dict[str, int] = {name: entry.register for name, entry in holding(proto).items()}
    assert discover_and_apply(proto, FakeReader(device())) in (True, False)
    after: dict[str, int] = {name: entry.register for name, entry in holding(proto).items()}
    assert after == before


def test_discovery_moves_the_meter_rows_with_the_model_chain() -> None:
    words: dict[int, int] = tiled_chain(
        40000, [(1, 40002), (203, METER + 10), (213, METER + 10 + 107)], last_length=122
    )
    proto: protocol_settings = load(NAME)
    discover_and_apply(proto, FakeReader(words))
    rows: dict[str, registry_map_entry] = holding(proto)
    assert rows["meter_1_current"].register == METER + 10 + 2
    assert rows["meter_float_1_current"].register == METER + 10 + 107 + 2
    assert rows["sunspec_manufacturer"].register == 40019, "an ASCII range is keyed by its last register"


def test_a_chain_without_the_float_model_drops_its_rows() -> None:
    words: dict[int, int] = tiled_chain(40000, [(1, 40002), (203, METER)], last_length=105)
    proto: protocol_settings = load(NAME)
    discover_and_apply(proto, FakeReader(words))
    names: set[str] = set(holding(proto))
    assert "meter_1_current" in names
    assert not any(name.startswith("meter_float_") for name in names)


def test_the_common_block_and_vendor_rows_decode() -> None:
    values: dict[str, int | float | str] = decode(load(NAME), device())
    assert values["sunspec_manufacturer"] == "SOCOMEC"
    assert values["sunspec_model"] == "A-100"
    assert values["sunspec_options"] == "opt"
    assert values["sunspec_version"] == "1.2.3"
    assert values["sunspec_serial_number"] == "SN123456"
    assert values["sunspec_device_address"] == 5
    assert values["vendor_ct1_rated_current"] == 100
    assert values["vendor_ct4_on_load"] == 117


def test_the_integer_meter_decodes_with_its_scale_factors() -> None:
    values: dict[str, int | float | str] = decode(load(NAME), device())
    assert values["meter_1_current"] == approx(12.345)
    assert values["meter_1_voltage_an"] == approx(230.5)
    assert values["meter_1_frequency"] == approx(50.01)
    assert values["meter_1_power"] == approx(-1500)
    assert values["meter_1_power_factor"] == approx(-98.7)
    assert values["meter_1_energy_imported"] == approx(123456 * 1000)
    assert values["meter_1_energy_exported"] == approx(7000)
    assert values["meter_1_reactive_energy_q4_c"] == approx(7000)
    assert values["meter_1_events"] == 0x10
    assert values["meter_1_energy_sf"] == 3


def test_the_float_model_is_read_disabled_but_decodes_big_endian_when_enabled() -> None:
    proto: protocol_settings = load(NAME)
    rows: dict[str, registry_map_entry] = holding(proto)
    assert all(
        entry.write_mode.name == "READDISABLED" for name, entry in rows.items() if name.startswith("meter_float_")
    )
    values: dict[str, int | float | str] = decode(proto, device())
    assert values["meter_float_1_current"] == approx(12.345, rel=1e-6)
    assert values["meter_float_1_power"] == approx(0.0)


@pytest.mark.parametrize("name", ["meter_float_1_current", "meter_float_1_events"])
def test_the_float_rows_use_the_documented_types(name: str) -> None:
    entry: registry_map_entry = holding(load(NAME))[name]
    assert entry.data_type.name in ("FLOAT32", "UINT")
