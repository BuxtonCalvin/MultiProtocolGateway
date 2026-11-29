# Description: Tests for the serial_network_jk transport: the JK 4E 57 frames over a TCP serial server, held to the same vectors and numbers as the serial_jk transport
# File: test_serial_network_jk.py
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


# pyright: reportPrivateUsage=false
"""
Unit tests for classes.transports.serial_network_jk.

The vectors are the ones test_serial_jk.py uses: the read-all request that esphome-jk-bms sends to JK hardware (a real
capture) and replies built from the frame layout in the JK protocol document by an independent builder, so the network
transport is held to the numbers and to byte-for-byte the same frames the UART transport is. The replies are not
captures from a battery.
"""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from conftest import DummySettings
from network_support import FakeSerialServer, Responder, ServerFactory, make_transport
from serial_support import install_serial_layer

from classes.transports.serial_jk import serial_jk
from classes.transports.serial_network_jk import serial_network_jk

READ_ALL_REQUEST: bytes = bytes.fromhex("4E5700130000000006020000000000006800000128")
''' the request esphome-jk-bms sends: terminal 0, command 06 (read all), source 02, identifier 00, record 0 '''


def checksum(data: bytes) -> bytes:
    return (sum(data) & 0xFFFF).to_bytes(2, "big")


def jk_response(items: bytes, terminal: int = 0, command: int = 0x06, source: int = 0, kind: int = 1, record: int = 1) -> bytes:
    """A JK frame built from the document's layout, independently of the transport."""
    length: int = 2 + 4 + 1 + 1 + 1 + len(items) + 4 + 1 + 4
    body: bytes = (b"\x4e\x57" + length.to_bytes(2, "big") + terminal.to_bytes(4, "big") + bytes([command, source, kind])
                   + items + record.to_bytes(4, "big") + b"\x68")
    return body + b"\x00\x00" + checksum(body)


def item(identifier: int, value: int, size: int = 2) -> bytes:
    return bytes([identifier]) + value.to_bytes(size, "big")


def cells(millivolts: list[int]) -> bytes:
    """Identifier 0x79: a length byte, then groups of (cell number, millivolts)."""
    groups: bytes = b"".join(bytes([number + 1]) + mv.to_bytes(2, "big") for number, mv in enumerate(millivolts))
    return bytes([0x79, len(groups)]) + groups


def sample_items(protocol_version: int = 1, current_raw: int = 0x87D0) -> bytes:
    """A four-cell pack reporting everything the map reads, with some parameter items in between."""
    return (cells([3300, 3301, 3302, 3299])
            + item(0x80, 25) + item(0x81, 26) + item(0x82, 101)           # 101 means -1 degree
            + item(0x83, 5280) + item(0x84, current_raw)                  # 52.80 V
            + item(0x85, 85, 1) + item(0x86, 3, 1) + item(0x87, 10)
            + item(0x89, 100, 4) + item(0x8A, 4)
            + item(0x8B, 0b0101) + item(0x8C, 0b0111)
            + item(0x8E, 5800) + item(0x9D, 1, 1) + item(0xB2, 0, 10)    # parameters the map does not read
            + item(0xB7, int.from_bytes(b"NW_1_0_0_200428", "big"), 15)
            + item(0xC0, protocol_version, 1))


def assert_values(out: dict[str, Any], expected: dict[str, float]) -> None:
    """Every named variable is present and equal to its expected number, to nine significant figures."""
    for name, value in expected.items():
        assert name in out, f"{name} was not decoded"
        assert math.isclose(float(out[name]), value, rel_tol=1e-9), f"{name}: got {out[name]!r}, expected {value}"


def make(monkeypatch: pytest.MonkeyPatch, server: FakeSerialServer, **values: Any) -> Any:
    return make_transport(serial_network_jk, monkeypatch, server, protocol_version="jk_bms_4g_gps_serial", **values)


def wired(monkeypatch: pytest.MonkeyPatch, **values: Any) -> Any:
    """The UART transport, for parity."""
    install_serial_layer(monkeypatch)
    merged: dict[str, Any] = {"port": "/dev/ttyUSB0", "protocol_version": "jk_bms_4g_gps_serial", "timeout": "0.05", **values}
    transport: Any = serial_jk(DummySettings(**merged))  # type: ignore[arg-type]
    transport._log = MagicMock()
    return transport


def replying(frame: bytes | None) -> Responder:
    """A BMS that answers the read-all request with `frame`, and nothing else."""
    return lambda request: frame if request == READ_ALL_REQUEST else None


def finder(*chunks: bytes) -> list[bytes | None]:
    """Feeds stream segments to the frame finder one at a time and returns what each call produced."""
    buffer: bytearray = bytearray()
    found: list[bytes | None] = []
    for chunk in chunks:
        buffer += chunk
        found.append(serial_network_jk.extract_frame(buffer))
    return found


# --------------------------------------------------------------------------- #
# frames                                                                      #
# --------------------------------------------------------------------------- #

def test_the_read_all_request_matches_the_captured_one(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    assert make(monkeypatch, serial_server()).build_frame(0x06) == READ_ALL_REQUEST


def test_requests_are_byte_for_byte_the_ones_the_uart_transport_sends(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    network: Any = make(monkeypatch, serial_server(), address="77")
    uart: Any = wired(monkeypatch, address="77")
    for command, info in ((0x06, b""), (0x03, b"\x83"), (0x06, b"\x00")):
        assert network.build_frame(command, info) == uart.build_frame(command, info)


def test_the_address_is_the_terminal_number(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    frame: bytes = make(monkeypatch, serial_server(), address=5).build_frame(0x06)
    assert frame[4:8] == b"\x00\x00\x00\x05"
    assert checksum(frame[:-4]) == frame[-2:]


def test_a_terminal_number_over_24_bits_is_refused(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    with pytest.raises(ValueError, match="address"):
        make(monkeypatch, serial_server(), address=0x1000000)


def test_a_reply_decodes_to_its_item_payload(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    items: bytes = sample_items()
    decoded: SimpleNamespace | None = make(monkeypatch, serial_server()).decode_frame(jk_response(items, command=0x06, source=0))
    assert decoded is not None
    assert decoded.payload == items
    assert (decoded.command_word, decoded.source, decoded.type) == (0x06, 0, 1)


def test_an_active_upload_is_accepted_like_a_response(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    decoded: SimpleNamespace | None = make(monkeypatch, serial_server()).decode_frame(jk_response(sample_items(), kind=2))
    assert decoded is not None
    assert decoded.type == 2


def mutated(frame: bytes, index: int, value: int) -> bytes:
    changed: bytearray = bytearray(frame)
    changed[index] = value
    return bytes(changed)


@pytest.mark.parametrize(
    "frame",
    [
        mutated(jk_response(sample_items()), 0, 0x4F),                 # wrong start
        jk_response(sample_items())[:10],                              # too short
        mutated(jk_response(sample_items()), 3, 0x20),                 # the length field disagrees with the size
        mutated(jk_response(sample_items()), -5, 0x69),                # the end marker is not 0x68
        mutated(jk_response(sample_items()), 20, 0xFF),               # a data byte changed: the checksum no longer holds
        jk_response(sample_items(), kind=0),                           # our own request echoed back carries no data
    ],
    ids=["start", "short", "length", "end", "checksum", "echo"],
)
def test_an_invalid_reply_is_rejected(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, frame: bytes) -> None:
    assert make(monkeypatch, serial_server()).decode_frame(frame) is None


# --------------------------------------------------------------------------- #
# the frame finder                                                            #
# --------------------------------------------------------------------------- #

def test_a_frame_is_found_only_when_all_of_it_has_arrived() -> None:
    frame: bytes = jk_response(sample_items())
    pieces: list[bytes] = [frame[i:i + 20] for i in range(0, len(frame), 20)]
    found: list[bytes | None] = finder(*pieces)
    assert found[:-1] == [None] * (len(pieces) - 1)
    assert found[-1] == frame


def test_a_start_marker_split_across_segments_is_kept() -> None:
    frame: bytes = jk_response(sample_items())
    assert finder(frame[:1], frame[1:]) == [None, frame]


def test_noise_before_a_frame_is_skipped() -> None:
    frame: bytes = jk_response(sample_items())
    assert finder(b"\x00\x41\x54\r\n" + frame) == [frame]


def test_a_lone_start_marker_with_an_absurd_length_is_not_waited_for() -> None:
    frame: bytes = jk_response(sample_items())
    assert finder(b"\x4e\x57\xff\xff\x00" + frame) == [frame]


def test_a_length_too_small_to_be_a_frame_is_noise() -> None:
    frame: bytes = jk_response(sample_items())
    assert finder(b"\x4e\x57\x00\x03" + frame) == [frame]


def test_two_frames_in_the_buffer_come_out_one_per_call() -> None:
    first: bytes = jk_response(item(0x83, 5280), record=1)
    second: bytes = jk_response(item(0x83, 5290), record=2)
    buffer: bytearray = bytearray(first + second)
    assert serial_network_jk.extract_frame(buffer) == first
    assert serial_network_jk.extract_frame(buffer) == second
    assert serial_network_jk.extract_frame(buffer) is None


def test_the_finder_agrees_with_the_length_client_on_the_frame_layout() -> None:
    assert (serial_network_jk.START, serial_network_jk.LENGTH_OFFSET, serial_network_jk.LENGTH_SIZE) == (serial_jk.START, serial_jk.LENGTH_OFFSET, serial_jk.LENGTH_SIZE)
    assert serial_network_jk.MAX_FRAME == serial_jk.MAX_FRAME
    assert serial_network_jk.FIXED_SIZE == serial_jk.FIXED_SIZE
    assert serial_network_jk.ITEM_SIZES == serial_jk.ITEM_SIZES


# --------------------------------------------------------------------------- #
# decoding                                                                    #
# --------------------------------------------------------------------------- #

def test_one_request_serves_the_whole_map(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    assert make(monkeypatch, serial_server())._poll_commands() == [0x06]


def test_the_sample_reply_decodes_to_the_same_values_as_the_uart_transport(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    network: dict[str, Any] = make(monkeypatch, serial_server())._process_raw({0x06: sample_items()})
    uart: dict[str, Any] = wired(monkeypatch)._process_raw({0x06: sample_items()})
    assert network == uart
    assert_values(network, {
        "cell_1_voltage": 3.300, "cell_4_voltage": 3.299, "mosfet_temperature": 25, "battery_temperature": -1,
        "total_voltage": 52.80, "current": 20.00, "state_of_charge": 85, "cell_count": 4, "protocol_version": 1,
    })
    assert network["software_version"] == "NW_1_0_0_200428"
    assert "cell_5_voltage" not in network


@pytest.mark.parametrize(("version", "raw", "amps"), [(1, 0x07D0, -20.0), (1, 0x87D0, 20.0), (0, 11000, -10.0), (0, 9500, 5.0)])
def test_the_current_is_made_positive_when_charging_under_either_encoding(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, version: int, raw: int, amps: float) -> None:
    out: dict[str, Any] = make(monkeypatch, serial_server())._process_raw({0x06: sample_items(protocol_version=version, current_raw=raw)})
    assert_values(out, {"current": amps})


@pytest.mark.parametrize(("raw", "degrees"), [(0, 0), (100, 100), (101, -1), (140, -40)])
def test_temperatures_above_100_are_negative(raw: int, degrees: int) -> None:
    assert serial_network_jk._temperature(raw) == degrees


def test_nothing_is_decoded_without_a_reply_or_a_protocol(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    transport: Any = make(monkeypatch, serial_server())
    assert transport._process_raw({}) == {}
    transport.protocolSettings = None
    assert transport._process_raw({0x06: sample_items()}) == {}


# --------------------------------------------------------------------------- #
# the whole path                                                              #
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("size", [0, 1, 20, 512])
def test_a_full_poll_over_the_network_whatever_the_slice_size(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, size: int) -> None:
    server: FakeSerialServer = serial_server(responder=replying(jk_response(sample_items())), slice_size=size)
    transport: Any = make(monkeypatch, server)
    try:
        assert transport.connect()
        out: dict[str, Any] = transport.read_data()
    finally:
        transport.cleanup()

    assert server.requests == [READ_ALL_REQUEST]
    assert_values(out, {"total_voltage": 52.80, "current": 20.0, "state_of_charge": 85})


def test_the_echoed_command_word_is_not_enforced(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    """The transport cannot tell from the document that every model echoes it, so it must not reject on it (as serial_jk)."""
    server: FakeSerialServer = serial_server(responder=replying(jk_response(sample_items(), command=0x03)))
    transport: Any = make(monkeypatch, server)
    try:
        assert transport.read_data()["state_of_charge"] == 85
    finally:
        transport.cleanup()


def test_an_active_upload_the_bms_sends_before_the_reply_is_harmless(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server(responder=replying(jk_response(sample_items())), pushed=jk_response(sample_items(current_raw=0x07D0), kind=2))
    transport: Any = make(monkeypatch, server)
    try:
        assert transport.read_data()["state_of_charge"] == 85
    finally:
        transport.cleanup()


def test_a_corrupt_reply_gives_no_data_and_the_next_cycle_recovers(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    good: bytes = jk_response(sample_items())
    state: dict[str, bytes] = {"reply": mutated(good, 20, 0xFF)}
    server: FakeSerialServer = serial_server(responder=lambda request: state["reply"])
    transport: Any = make(monkeypatch, server)
    try:
        assert transport.read_data() == {}
        state["reply"] = good
        assert transport.read_data()["state_of_charge"] == 85
    finally:
        transport.cleanup()


def test_the_protocol_names_the_uart_transport_and_the_config_picks_this_one(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    """As for the Bluetooth transports: the protocol file's own transport is the wired one; a config section names this one."""
    transport: Any = make(monkeypatch, serial_server())
    assert transport.protocolSettings.settings["transport"] == "serial_jk"
