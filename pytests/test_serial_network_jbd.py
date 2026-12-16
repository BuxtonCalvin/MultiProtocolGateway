# Description: Tests for the serial_network_jbd transport: the JBD frames over a TCP serial server, checked against the manufacturer's document and against the serial_jbd and serial_bluetooth_jbd transports
# File: test_serial_network_jbd.py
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
Unit tests for classes.transports.serial_network_jbd.

The vectors are the worked examples of the JBD protocol document, the same ones test_serial_jbd.py and
test_serial_bluetooth_jbd.py use, so the network transport is held to the numbers the UART and Bluetooth transports are,
and to byte-for-byte the same frames. There is no password: the UART protocol has none.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from conftest import approx
from network_support import FakeSerialServer, ServerFactory, make_transport

from classes.protocol_settings import protocol_settings
from classes.transports.serial_bluetooth_jbd import serial_bluetooth_jbd
from classes.transports.serial_jbd import serial_jbd
from classes.transports.serial_network_jbd import serial_network_jbd

REQUEST_03: bytes = bytes.fromhex("DDA50300FFFD77")
REQUEST_04: bytes = bytes.fromhex("DDA50400FFFC77")
REQUEST_05: bytes = bytes.fromhex("DDA50500FFFB77")
RESPONSE_03_EXAMPLE_1: bytes = bytes.fromhex("DD03001B1700000002D003E8000020780000000000001048030F020B760B82FBFF77")
RESPONSE_04_15_CELLS: bytes = bytes.fromhex("DD04001E0F660F630F630F640F3E0F630F370F5B0F650F3B0F630F630F3C0F660F3DF9F977")
RESPONSE_05_VERSION: bytes = bytes.fromhex("DD05000A30313233343536373839FDE977")
NARRATIVE_03: bytes = bytes.fromhex("DD03001F19DFF8240DA50FA00002249100000000000012570311040B980BA90B960B97F89A77")
NARRATIVE_04: bytes = bytes.fromhex("DD0400220EC80EC80ECB0ECF0ECA0EC70ECA0ECD0EC90ECA0ECB0ECB0EC80ECC0EC80EC90EC9F18777")
REPLIES: dict[bytes, bytes] = {REQUEST_03: NARRATIVE_03, REQUEST_04: NARRATIVE_04, REQUEST_05: RESPONSE_05_VERSION}

ENTER_FACTORY_FRAME: bytes = bytes.fromhex("DD5A00025678FF3077")
EXIT_FACTORY_FRAME: bytes = bytes.fromhex("DD5A01020000FFFD77")
EEPROM_COMMANDS: list[int] = [*range(0x10, 0x46), 0xA0, 0xA1, 0xA2]
ALL_COMMANDS: list[int] = [3, 4, 5, *EEPROM_COMMANDS]


def make(monkeypatch: pytest.MonkeyPatch, server: FakeSerialServer, **values: Any) -> Any:
    return make_transport(serial_network_jbd, monkeypatch, server, protocol_version="jbd_bms", **values)

def jbd_frame(command: int, data: bytes, status: int = 0) -> bytes:
    """A JBD response built independently of the transport."""
    body: bytes = bytes([status, len(data)]) + data
    return bytes([0xDD, command]) + body + ((0x10000 - sum(body)) & 0xFFFF).to_bytes(2, "big") + b"\x77"


def network_pack_responder() -> Any:
    """Responder that answers live commands (0x03-0x05) and EEPROM commands (0x10-0xA2) when unlocked."""
    state: dict[str, bool] = {"factory": False}

    def respond(request: bytes) -> bytes | None:
        if request == ENTER_FACTORY_FRAME:
            state["factory"] = True
            return jbd_frame(0x00, b"")
        if request == EXIT_FACTORY_FRAME:
            state["factory"] = False
            return jbd_frame(0x01, b"")
        if request in REPLIES:
            return REPLIES[request]
        cmd: int = request[2]
        if cmd in EEPROM_COMMANDS:
            if not state["factory"]:
                return jbd_frame(cmd, b"", status=0x80)
            if cmd == 0x10:
                return jbd_frame(cmd, (10000).to_bytes(2, "big"))
            if cmd in (0xA0, 0xA1, 0xA2):
                return jbd_frame(cmd, b"JBD48200000")
            return jbd_frame(cmd, (0).to_bytes(2, "big"))
        return None

    return respond

def payload_of(frame: bytes) -> bytes:
    return frame[4:4 + frame[3]]


def finder(*chunks: bytes) -> list[bytes | None]:
    """Feeds stream segments to the frame finder one at a time and returns what each call produced."""
    buffer: bytearray = bytearray()
    found: list[bytes | None] = []
    for chunk in chunks:
        buffer += chunk
        found.append(serial_network_jbd.extract_frame(buffer))
    return found


@pytest.mark.parametrize(("command", "expected"), [(3, REQUEST_03), (4, REQUEST_04), (5, REQUEST_05)])
def test_requests_match_the_documents_frames(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, command: int, expected: bytes) -> None:
    assert make(monkeypatch, serial_server()).build_frame(command) == expected


@pytest.mark.parametrize("command", [3, 4, 5])
def test_requests_are_the_same_bytes_the_uart_and_bluetooth_transports_send(command: int) -> None:
    body: bytes = bytes([command, 0])
    assert serial_network_jbd.calculate_checksum(body) == serial_jbd.calculate_checksum(body) == serial_bluetooth_jbd.calculate_checksum(body)


@pytest.mark.parametrize("frame", [RESPONSE_03_EXAMPLE_1, RESPONSE_04_15_CELLS, RESPONSE_05_VERSION, NARRATIVE_03, NARRATIVE_04])
def test_the_documents_replies_decode(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, frame: bytes) -> None:
    decoded: SimpleNamespace | None = make(monkeypatch, serial_server()).decode_frame(frame)
    assert decoded is not None
    assert decoded.command == frame[1]
    assert decoded.payload == payload_of(frame)


@pytest.mark.parametrize("frame", [
    RESPONSE_03_EXAMPLE_1[:-3] + b"\x00\x00\x77",    # wrong checksum
    RESPONSE_03_EXAMPLE_1[:-1] + b"\x00",            # wrong end marker
    RESPONSE_03_EXAMPLE_1[:10] + RESPONSE_03_EXAMPLE_1[11:],  # a byte is missing
    bytes.fromhex("DD0380" "00" "FFFD77"),           # the pack refused the command
])
def test_an_invalid_reply_is_rejected(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, frame: bytes) -> None:
    assert make(monkeypatch, serial_server()).decode_frame(frame) is None


# --------------------------------------------------------------------------- #
# the frame finder                                                            #
# --------------------------------------------------------------------------- #

def test_a_frame_is_found_only_when_all_of_it_has_arrived() -> None:
    pieces: list[bytes] = [NARRATIVE_03[i:i + 20] for i in range(0, len(NARRATIVE_03), 20)]
    found: list[bytes | None] = finder(*pieces)
    assert found[:-1] == [None] * (len(pieces) - 1)
    assert found[-1] == NARRATIVE_03


def test_the_end_marker_inside_the_data_does_not_end_the_frame() -> None:
    """0x77 occurs in the data of this reply (a 0x0F77 cell); only the length byte says where the frame ends."""
    frame: bytes = bytes.fromhex("DD04000477770F77") + bytes.fromhex("0000")
    body: bytes = frame[2:8]
    complete: bytes = frame[:8] + ((0x10000 - sum(body)) & 0xFFFF).to_bytes(2, "big") + b"\x77"
    assert finder(complete[:6], complete[6:]) == [None, complete]


def test_noise_and_a_stray_start_byte_before_a_frame_are_skipped() -> None:
    assert finder(b"\x00\x41\x54\xdd\x01\xff" + RESPONSE_05_VERSION) == [RESPONSE_05_VERSION]


def test_two_frames_in_the_buffer_come_out_one_per_call() -> None:
    buffer: bytearray = bytearray(RESPONSE_05_VERSION + NARRATIVE_03)
    assert serial_network_jbd.extract_frame(buffer) == RESPONSE_05_VERSION
    assert serial_network_jbd.extract_frame(buffer) == NARRATIVE_03
    assert serial_network_jbd.extract_frame(buffer) is None


def test_a_start_byte_with_an_absurd_length_is_not_waited_for() -> None:
    buffer: bytearray = bytearray(b"\xdd\x03\x00\xff" + RESPONSE_05_VERSION)
    assert serial_network_jbd.extract_frame(buffer) == RESPONSE_05_VERSION


def test_a_frame_with_a_wrong_end_marker_is_skipped() -> None:
    corrupt: bytes = RESPONSE_05_VERSION[:-1] + b"\x00"
    assert finder(corrupt + RESPONSE_05_VERSION) == [RESPONSE_05_VERSION]


@pytest.mark.parametrize("stream", [
    b"", b"\x00", RESPONSE_05_VERSION, NARRATIVE_03, b"\x00\x41" + NARRATIVE_04, b"\xdd\x03\x00\xff" + RESPONSE_05_VERSION,
    RESPONSE_05_VERSION[:-1] + b"\x00" + NARRATIVE_03, NARRATIVE_03[:7],
])
def test_the_finder_agrees_with_the_bluetooth_one_on_every_stream_without_a_password_reply(stream: bytes) -> None:
    """The two share the JBD framing; they differ only in the password reply (FF AA), which a UART does not send."""
    network: bytearray = bytearray(stream)
    bluetooth: bytearray = bytearray(stream)
    assert serial_network_jbd.extract_frame(network) == serial_bluetooth_jbd.extract_frame(bluetooth)
    assert network == bluetooth


# --------------------------------------------------------------------------- #
# the whole path                                                              #
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("size", [0, 1, 20, 512])
def test_it_reads_a_pack_over_the_network_and_decodes_the_documents_numbers(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, size: int) -> None:
    server: FakeSerialServer = serial_server(responder=network_pack_responder(), slice_size=size)
    transport: Any = make(monkeypatch, server)
    try:
        transport.connect()
        out: dict[str, Any] = transport.read_data()
    finally:
        transport.cleanup()

    assert server.requests[0] == ENTER_FACTORY_FRAME
    assert server.requests[-1] == EXIT_FACTORY_FRAME
    assert sorted(req[2] for req in server.requests if req[:2] == b"\xdd\xa5") == ALL_COMMANDS
    assert out["total_voltage"] == approx(66.23)
    assert out["current"] == approx(-20.12)
    assert out["residual_capacity"] == approx(34.93)
    assert out["state_of_charge"] == 87
    assert out["cell_count"] == 17
    assert out["cell_17_voltage"] == approx(3.785)
    assert "cell_18_voltage" not in out
    assert out["hardware_version"] == "0123456789"
    assert out["design_capacity"] == approx(100.0)


def test_startup_eeprom_registers_are_cached_over_the_network(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server(responder=network_pack_responder())
    transport: Any = make(monkeypatch, server)
    try:
        transport.connect()
        first: dict[str, Any] = transport.read_data()
        server.requests.clear()
        second: dict[str, Any] = transport.read_data()
    finally:
        transport.cleanup()

    assert server.requests == [REQUEST_03, REQUEST_04]
    assert first["hardware_version"] == second["hardware_version"] == "0123456789"
    assert first["design_capacity"] == second["design_capacity"] == approx(100.0)



def test_the_network_transport_publishes_exactly_what_the_bluetooth_one_does(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    """Same frames, same map: the same variables with the same values, whichever link carried them."""
    transport: Any = make(monkeypatch, serial_server(responder=REPLIES.get), timeout="0.02")
    try:
        transport.connect()
        out: dict[str, Any] = transport.read_data()
    finally:
        transport.cleanup()

    reference: Any = make(monkeypatch, serial_server())
    expected: dict[str, Any] = reference._process_raw({3: payload_of(NARRATIVE_03), 4: payload_of(NARRATIVE_04), 5: payload_of(RESPONSE_05_VERSION)})
    assert out == expected


def test_a_pack_that_pushes_a_frame_unasked_is_not_confused(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    transport: Any = make(monkeypatch, serial_server(responder=network_pack_responder(), pushed=RESPONSE_05_VERSION))
    try:
        transport.connect()
        assert transport.read_data()["state_of_charge"] == 87
    finally:
        transport.cleanup()

def test_a_refused_command_is_a_missing_payload_not_a_crash(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    replies: dict[bytes, bytes] = {**REPLIES, REQUEST_04: bytes.fromhex("DD0480" "00" "FFFC77")}
    transport: Any = make(monkeypatch, serial_server(responder=replies.get), timeout="0.02")
    try:
        transport.connect()
        out: dict[str, Any] = transport.read_data()
    finally:
        transport.cleanup()
    assert out["state_of_charge"] == 87
    assert "cell_1_voltage" not in out

def test_the_jbd_protocol_is_reused_unchanged(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    settings = protocol_settings("jbd_bms")
    assert settings.settings["transport"] == "serial_jbd", "the UART protocol file is shared, so a config names this transport itself"
    assert make(monkeypatch, serial_server())._poll_commands() == ALL_COMMANDS


def test_the_transport_declares_itself_a_scraper() -> None:
    assert serial_network_jbd.transport_type == "scraper"
    assert serial_network_jbd.MAX_ADDRESS == 0, "the protocol has no address field"


def test_a_jbd_pack_has_no_unit_id(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    with pytest.raises(ValueError, match="address"):
        make(monkeypatch, serial_server(), address="1")
