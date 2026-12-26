# Description: Tests for the sma_sunspec protocol: the default anchors match SMA's published model chain, and discovery and code tables work.
# File: test_sma_sunspec.py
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

from __future__ import annotations

import logging

from discovery_helpers import (
    FakeReader,
    chain_image,
    discover_and_apply,
    load,
    register_map,
)

from classes.protocol_settings import (
    Registry_Type,
    protocol_settings,
    registry_map_entry,
)

NAME: str = "sma_sunspec"
CHAIN: list[tuple[int, int]] = [(1, 66), (11, 13), (12, 98), (103, 50), (120, 26), (121, 30), (122, 44), (123, 24), (160, 48)]


def device() -> dict[int, int]:
    """An SMA-style chain with two MPPT inputs, an operating state and one event bit."""
    words: dict[int, int] = chain_image(CHAIN)
    words[40369 + 8] = 2           # model 160 module count
    words[40185 + 38] = 5          # operating state
    words[40185 + 40] = 0          # Evt1, high word
    words[40185 + 41] = 0x0010     # Evt1, low word: bit 4
    return words


def test_the_default_anchors_match_the_published_chain() -> None:
    proto: protocol_settings = load(NAME)
    before: dict[str, int] = register_map(proto)
    assert before["inverter_did"] == 40185
    assert before["mppt2_dcv"] == 40409
    discover_and_apply(proto, FakeReader(device()))
    assert register_map(proto) == before


def test_state_and_event_codes_are_decoded() -> None:
    proto: protocol_settings = load(NAME)
    logging.disable(logging.CRITICAL)
    try:
        values: dict[str, int | float | str] = proto.process_registery(device(), proto.get_registry_map(Registry_Type.HOLDING))
    finally:
        logging.disable(logging.NOTSET)
    assert values["operating_state_desc"] == "Regulated"
    assert values["alarm_1_desc"] == "Grid disconnected"


def test_flag_words_get_a_description_from_either_decoder() -> None:
    proto: protocol_settings = load(NAME)
    rows: list[registry_map_entry] = proto.get_registry_map(Registry_Type.HOLDING)
    alarm: registry_map_entry = next(row for row in rows if row.variable_name == "alarm_1")

    for low_word, expected in ((0x0010, "Grid disconnected"), (0x0000, "")):
        raw: bytes = low_word.to_bytes(4, byteorder="big")
        values: dict[str, int | float | str] = proto.process_registery({alarm.register: raw}, [row for row in rows if row.variable_name.startswith("alarm_1")])
        assert values == {"alarm_1": expected, "alarm_1_desc": expected}


def test_registry_entry_is_found_by_either_name() -> None:
    proto: protocol_settings = load(NAME)

    by_variable: registry_map_entry | None = proto.get_registry_entry("alarm_1")
    assert by_variable is not None
    assert proto.get_registry_entry("Alarm Bitmask 1") is by_variable
