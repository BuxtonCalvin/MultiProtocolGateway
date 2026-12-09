# Description: Unit tests for DataAdjustments.output_is_integral and the TimescaleDB transport's decoded data type.
# File: test_decoded_data_type.py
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

"""Unit tests for the data type TimescaleDB sees at the END of the decode process.

A register's declared type says how its bytes are read, but ``post_decode`` then applies ``unit_mod`` and ``Offset`` (or a
``High_Low`` formula in their place) and ``Context`` can rescale again.  A UINT register with ``High_Low: x/1000`` emits
fractions, so it must not be stored in the BIGINT column its declared type maps to.  No database is needed.
"""

# pyright: strict
# pyright: reportPrivateUsage=false
# White-box testing of ``_decoded_data_type`` is the point of these tests, not a bug.

from __future__ import annotations

import logging

import pytest

from classes.protocol_settings import (
    WORD_ORDER_ABCD,
    Data_Type,
    DataAdjustments,
    Registry_Type,
    WriteMode,
    protocol_settings,
    registry_map_entry,
)
from classes.transports.timescaledb import timescaledb

HIGH_LOW_PF: str = "x?(0,1000]->x/1000 x?(1000,2000)->(1000-x)/1000"      # the power factor rows of the EG4 and LuxPower maps
HIGH_LOW_SIGN: str = "x?(0,32768]->x x?(32768,65535]->x-65536"            # two's complement from an unsigned register


def make_entry(
    adjustments: dict[str, object] | None = None,
    unit_mod: float = 1.0,
    data_type: Data_Type = Data_Type.USHORT,
    variable_name: str = "value",
) -> registry_map_entry:
    """Build a registry_map_entry carrying only what these tests care about."""
    return registry_map_entry(
        registry_type=Registry_Type.INPUT,
        register=0,
        register_bit=-1,
        register_bit_end=-1,
        register_byte=0,
        variable_name=variable_name,
        documented_name=variable_name,
        note="",
        unit="",
        unit_mod=unit_mod,
        adjustments=adjustments if adjustments is not None else {},
        concatenate=False,
        concatenate_registers=[],
        values=[],
        value_regex="",
        value_min=0,
        value_max=65535,
        data_type=data_type,
        data_type_size=-1,
        read_command=None,
        read_interval=1000,
        next_read_timestamp=0.0,
        write_mode=WriteMode.READ,
        has_enum_mapping=False,
        description_source="",
    )


def make_bridge() -> timescaledb:
    """A TimescaleDB transport without ``__init__``: the type helpers need only class attributes and a logger."""
    bridge: timescaledb = object.__new__(timescaledb)
    bridge._log = logging.getLogger("test.decoded_data_type")
    return bridge


# ---------------------------------------------------------------------------
# formula_is_integral
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "formula",
    ["x", "x-65536", "-x", "+x", "x*10", "x//10", "x%7", "x**2", "x*10.0", "(x+5)*2", "1000-x", " x - 65536 "],
)
def test_formula_is_integral_accepts_whole_number_arithmetic(formula: str) -> None:
    assert DataAdjustments.formula_is_integral(formula) is True


@pytest.mark.parametrize(
    "formula",
    [
        "x/1000", "(x-2731)/10", "x*0.1", "x**-1", "x**2.5", "x//2.5", "x*{a}", "x*{a}/{b}", "x*y", "abs(x)", "x*True",
        "x*", "", "x if x else 0", "'x'",
    ],
)
def test_formula_is_integral_is_conservative(formula: str) -> None:
    """Anything that can produce a fraction, or that cannot be proven whole, counts as not whole."""
    assert DataAdjustments.formula_is_integral(formula) is False


# ---------------------------------------------------------------------------
# output_is_integral
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("adjustments", "unit_mod", "expected"),
    [
        # unit_mod and Offset (post_decode without High_Low)
        ({}, 1.0, True),
        ({}, 10.0, True),
        ({}, 0.1, False),
        ({"Offset": -40}, 1.0, True),
        ({"offset": "-40"}, 1.0, True),                               # keys are matched case-insensitively
        ({"Offset": -273.15}, 1.0, False),
        ({"Offset": 0.5}, 10.0, False),
        ({"Offset": "not a number"}, 1.0, True),                      # post_decode ignores a non-numeric Offset
        ({"Register_Endian": "little"}, 1.0, True),                   # byte order never changes whole-ness
        # High_Low replaces unit_mod and Offset
        ({"High_Low": HIGH_LOW_SIGN}, 1.0, True),
        ({"High_Low": HIGH_LOW_PF}, 1.0, False),
        ({"High_Low": "x?(0,65535]->(x-2731)/10"}, 1.0, False),
        ({"High_Low": "x?(0,65535]->x"}, 0.1, True),                  # unit_mod is not applied when High_Low is present
        ({"High_Low": "x?(0,65535]->x", "Offset": 0.5}, 1.0, True),   # neither is Offset
        ({"High_Low": "x?(-1,999]->x x?(999,65535]->x/10"}, 1.0, False),
        # Context
        ({"Context": {"key": "k", "cases": {"0": "x", "1": "-x"}, "default": "x"}}, 1.0, True),
        ({"Context": {"key": "k", "cases": {"0": "x/10"}}}, 1.0, False),
        ({"Context": {"formula": "x*{a}/{b}"}}, 1.0, False),
        ({"Context": {"formula": "x*2"}}, 1.0, True),
        ({"Context": {"key": "k", "range": [-10, 10]}}, 1.0, False),
        ({"Context": {"key": "k", "range": [0, 5]}}, 1.0, True),
        ({"Context": {"key": "k", "range": "bad"}}, 1.0, True),       # an invalid range is ignored by the decoder
        ({"Context": {"formula": "x*2"}}, 0.1, False),                # a fractional post_decode value cannot be made whole later
    ],
)
def test_output_is_integral(adjustments: dict[str, object], unit_mod: float, expected: bool) -> None:
    assert DataAdjustments.output_is_integral(adjustments, unit_mod) is expected


def decode(adjusters: DataAdjustments, raw: int, entry: registry_map_entry, context: dict[str, int | float | str]) -> int | float | str:
    """Run the same two stages the real decode path runs after the bytes are read."""
    value: int | float | str = adjusters.apply_adjustments(raw, entry, "post_decode")
    return adjusters.apply_adjustments(value, entry, "context", context)


@pytest.mark.parametrize(
    ("adjustments", "unit_mod"),
    [
        ({}, 1.0),
        ({}, 10.0),
        ({"Offset": -40}, 1.0),
        ({"High_Low": HIGH_LOW_SIGN}, 1.0),
        ({"High_Low": "x?(0,65535]->x*2"}, 1.0),
        ({"Context": {"key": "k", "cases": {"0": "x", "1": "-x", "2": "x*100"}, "default": "x"}}, 1.0),
        ({"Context": {"key": "k", "range": [0, 4]}}, 1.0),
        ({"Offset": 7, "Context": {"formula": "x//3"}}, 1.0),
    ],
)
def test_a_row_judged_whole_really_decodes_to_whole_numbers(adjustments: dict[str, object], unit_mod: float) -> None:
    """Guard against a false True, the only wrong answer that truncates data: run the real decoder over many raw values."""
    adjusters: DataAdjustments = DataAdjustments(log=logging.getLogger("test.decoded_data_type"), default_word_order=WORD_ORDER_ABCD)
    entry: registry_map_entry = make_entry(adjustments, unit_mod)
    assert DataAdjustments.output_is_integral(adjustments, unit_mod) is True
    for raw in (0, 1, 7, 999, 1000, 1500, 2731, 32767, 32768, 40000, 65535):
        for key_value in (0, 1, 2, 3):
            result: int | float | str = decode(adjusters, raw, entry, {"k": key_value})
            assert isinstance(result, (int, float))
            assert float(result).is_integer(), f"{adjustments} unit_mod={unit_mod} raw={raw} k={key_value} gave {result}"


@pytest.mark.parametrize(
    ("adjustments", "unit_mod", "raw"),
    [
        ({"High_Low": HIGH_LOW_PF}, 1.0, 950),
        ({"High_Low": "x?(0,65535]->(x-2731)/10"}, 1.0, 2985),
        ({}, 0.1, 12345),
        ({"Offset": -273.15}, 1.0, 3000),
    ],
)
def test_a_row_judged_fractional_really_decodes_to_a_fraction(adjustments: dict[str, object], unit_mod: float, raw: int) -> None:
    adjusters: DataAdjustments = DataAdjustments(log=logging.getLogger("test.decoded_data_type"), default_word_order=WORD_ORDER_ABCD)
    result: int | float | str = decode(adjusters, raw, make_entry(adjustments, unit_mod), {})
    assert DataAdjustments.output_is_integral(adjustments, unit_mod) is False
    assert isinstance(result, (int, float)) and not float(result).is_integer()


# ---------------------------------------------------------------------------
# The data type TimescaleDB sees
# ---------------------------------------------------------------------------

def test_a_whole_number_register_keeps_its_declared_type() -> None:
    bridge: timescaledb = make_bridge()
    assert bridge._decoded_data_type(Data_Type.UINT, 1.0, {}) is Data_Type.UINT
    assert bridge._decoded_data_type(Data_Type.SHORT, 1.0, {"Offset": -40}) is Data_Type.SHORT
    assert bridge._decoded_data_type(Data_Type.USHORT, 1.0, {"High_Low": HIGH_LOW_SIGN}) is Data_Type.USHORT


@pytest.mark.parametrize("declared", [Data_Type.BYTE, Data_Type.USHORT, Data_Type.SHORT, Data_Type.UINT, Data_Type.INT, Data_Type.ACC32, Data_Type.INT64, Data_Type.UINT64])
def test_a_high_low_division_turns_every_integer_type_into_a_float(declared: Data_Type) -> None:
    bridge: timescaledb = make_bridge()
    assert bridge._decoded_data_type(declared, 1.0, {"High_Low": "x?(0,65535]->x/1000"}) is Data_Type.FLOAT64


def test_a_fractional_offset_or_context_turns_an_integer_type_into_a_float() -> None:
    bridge: timescaledb = make_bridge()
    assert bridge._decoded_data_type(Data_Type.USHORT, 1.0, {"Offset": -273.15}) is Data_Type.FLOAT64
    assert bridge._decoded_data_type(Data_Type.SHORT, 1.0, {"Context": {"key": "sf", "range": [-10, 10]}}) is Data_Type.FLOAT64


@pytest.mark.parametrize("declared", [Data_Type.FLOAT32, Data_Type.FLOAT64, Data_Type.ASCII, Data_Type.HEX, Data_Type.STRING])
def test_types_that_are_not_integer_columns_are_never_changed(declared: Data_Type) -> None:
    bridge: timescaledb = make_bridge()
    assert bridge._decoded_data_type(declared, 1.0, {"High_Low": "x?(0,65535]->x/1000"}) is declared


def test_a_declared_type_given_by_name_is_understood() -> None:
    bridge: timescaledb = make_bridge()
    assert bridge._decoded_data_type("UINT", 1.0, {"High_Low": "x?(0,65535]->x/1000"}) is Data_Type.FLOAT64
    assert bridge._decoded_data_type("UINT", 1.0, {}) == "UINT"


def test_the_column_type_follows_the_decoded_type() -> None:
    """The bug: unit 1 plus High_Low x/1000 used to get BIGINT.  With the decoded type it gets DOUBLE PRECISION."""
    bridge: timescaledb = make_bridge()
    fractional: object = bridge._decoded_data_type(Data_Type.UINT, 1.0, {"High_Low": "x?(0,1000]->x/1000"})
    assert bridge._timescale_type(fractional, 1.0) == "DOUBLE PRECISION"
    whole: object = bridge._decoded_data_type(Data_Type.UINT, 1.0, {})
    assert bridge._timescale_type(whole, 1.0) == "BIGINT"


def test_extract_metric_names_reports_the_decoded_type() -> None:
    bridge: timescaledb = make_bridge()
    registry_map: dict[Registry_Type, list[registry_map_entry]] = {
        Registry_Type.INPUT: [
            make_entry({"High_Low": HIGH_LOW_PF}, 1.0, Data_Type.USHORT, "pf"),
            make_entry({}, 1.0, Data_Type.UINT, "epv1_all"),
            make_entry({}, 0.1, Data_Type.USHORT, "vbat"),
            make_entry({"Offset": -40}, 1.0, Data_Type.USHORT, "temperature"),
        ],
    }
    by_name: dict[str, tuple[str, object, object, object]] = {row[0]: row for row in bridge._extract_metric_names(registry_map)}
    assert by_name["pf"][1] is Data_Type.FLOAT64
    assert by_name["epv1_all"][1] is Data_Type.UINT
    assert by_name["temperature"][1] is Data_Type.USHORT
    assert by_name["vbat"][2] == 0.1                                   # the unit scale still travels separately
    assert [bridge._timescale_type(by_name[n][1], by_name[n][2]) for n in ("pf", "epv1_all", "vbat", "temperature")] == [
        "DOUBLE PRECISION", "BIGINT", "DOUBLE PRECISION", "INTEGER",
    ]


def test_the_shipped_eg4_power_factor_is_stored_as_a_float() -> None:
    """eg4_18kpv ``pf`` is ``High_Low: x/1000`` on an unsigned register; as BIGINT every reading was truncated to 0 or 1."""
    bridge: timescaledb = make_bridge()
    settings: protocol_settings = protocol_settings("eg4_18kpv")
    registry_map: dict[Registry_Type, list[registry_map_entry]] = {Registry_Type.INPUT: settings.get_registry_map(Registry_Type.INPUT)}
    by_name: dict[str, tuple[str, object, object, object]] = {row[0]: row for row in bridge._extract_metric_names(registry_map)}
    assert bridge._timescale_type(by_name["pf"][1], by_name["pf"][2]) == "DOUBLE PRECISION"
