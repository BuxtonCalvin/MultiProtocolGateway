# Description: Tests for the serial_bluetooth_jbd transport: the JBD frames over Bluetooth, checked against the manufacturer's document and against the serial_jbd transport
# File: test_serial_bluetooth_jbd.py
#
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

"""
Unit tests for classes.transports.serial_bluetooth_jbd.

The vectors are the worked examples of the JBD protocol document, the same ones test_serial_jbd.py uses, so the
Bluetooth transport is held to the numbers the UART transport is, and to byte-for-byte the same frames.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from bluetooth_support import FakeDevice, make_transport
from conftest import DummySettings, approx

from classes.protocol_settings import protocol_settings
from classes.transports.serial_bluetooth_jbd import serial_bluetooth_jbd
from classes.transports.serial_jbd import serial_jbd

REQUEST_03: bytes = bytes.fromhex("DDA50300FFFD77")
REQUEST_04: bytes = bytes.fromhex("DDA50400FFFC77")
REQUEST_05: bytes = bytes.fromhex("DDA50500FFFB77")
RESPONSE_03_EXAMPLE_1: bytes = bytes.fromhex("DD03001B1700000002D003E8000020780000000000001048030F020B760B82FBFF77")
RESPONSE_04_15_CELLS: bytes = bytes.fromhex("DD04001E0F660F630F630F640F3E0F630F370F5B0F650F3B0F630F630F3C0F660F3DF9F977")
RESPONSE_05_VERSION: bytes = bytes.fromhex("DD05000A30313233343536373839FDE977")
NARRATIVE_03: bytes = bytes.fromhex("DD03001F19DFF8240DA50FA00002249100000000000012570311040B980BA90B960B97F89A77")
NARRATIVE_04: bytes = bytes.fromhex("DD0400220EC80EC80ECB0ECF0ECA0EC70ECA0ECD0EC90ECA0ECB0ECB0EC80ECC0EC80EC90EC9F18777")

ENTER_FACTORY_FRAME: bytes = bytes.fromhex("DD5A00025678FF3077")
EXIT_FACTORY_FRAME: bytes = bytes.fromhex("DD5A01020000FFFD77")
EEPROM_COMMANDS: list[int] = [*range(0x10, 0x46), 0xA0, 0xA1, 0xA2]
ALL_COMMANDS: list[int] = [3, 4, 5, *EEPROM_COMMANDS]

def jbd_frame(command: int, data: bytes, status: int = 0) -> bytes:
    body: bytes = bytes([status, len(data)]) + data
    return bytes([0xDD, command]) + body + ((0x10000 - sum(body)) & 0xFFFF).to_bytes(2, "big") + b"\x77"

def _jbd_responder(factory_state: dict[str, bool] | None = None) -> Any:
    """Responder that answers live commands (0x03-0x05) and EEPROM commands (0x10-0xA2)."""
    state: dict[str, bool] = factory_state if factory_state is not None else {"factory": False}
    replies: dict[bytes, bytes] = {REQUEST_03: NARRATIVE_03, REQUEST_04: NARRATIVE_04, REQUEST_05: RESPONSE_05_VERSION}

    def respond(request: bytes) -> bytes | None:
        if request == ENTER_FACTORY_FRAME:
            state["factory"] = True
            return jbd_frame(0x00, b"")
        if request == EXIT_FACTORY_FRAME:
            state["factory"] = False
            return jbd_frame(0x01, b"")
        if request in replies:
            return replies[request]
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

def ble_jbd_pack(password: str | None = None, slice_size: int = 20) -> FakeDevice:
    """A BLE JBD pack supporting optional FF AA 15 auth and factory-mode EEPROM reads."""
    state: dict[str, bool] = {"unlocked": password is None, "factory": False}
    live_replies: dict[bytes, bytes] = {
        REQUEST_03: NARRATIVE_03,
        REQUEST_04: NARRATIVE_04,
        REQUEST_05: RESPONSE_05_VERSION,
    }

    def respond(request: bytes) -> bytes | None:
        if request[:3] == b"\xff\xaa\x15":
            state["unlocked"] = password is not None and request[4:4 + request[3]] == password.encode()
            return auth_reply(0 if state["unlocked"] else 1)
        if not state["unlocked"]:
            return None
        if request == ENTER_FACTORY_FRAME:
            state["factory"] = True
            return jbd_frame(0x00, b"")
        if request == EXIT_FACTORY_FRAME:
            state["factory"] = False
            return jbd_frame(0x01, b"")
        if request in live_replies:
            return live_replies[request]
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

    return FakeDevice(responder=respond, slice_size=slice_size)

def make(monkeypatch: pytest.MonkeyPatch, device: FakeDevice | None = None, **values: Any) -> Any:
    return make_transport(serial_bluetooth_jbd, monkeypatch, device, protocol_version="jbd_bms", **values)


def payload_of(frame: bytes) -> bytes:
    return frame[4:4 + frame[3]]


def finder(*chunks: bytes) -> list[bytes | None]:
    """Feeds notification slices to the frame finder one at a time and returns what each call produced."""
    buffer: bytearray = bytearray()
    found: list[bytes | None] = []
    for chunk in chunks:
        buffer += chunk
        found.append(serial_bluetooth_jbd.extract_frame(buffer))
    return found


@pytest.mark.parametrize(("command", "expected"), [(3, REQUEST_03), (4, REQUEST_04), (5, REQUEST_05)])
def test_requests_match_the_documents_frames(monkeypatch: pytest.MonkeyPatch, command: int, expected: bytes) -> None:
    assert make(monkeypatch).build_frame(command) == expected


@pytest.mark.parametrize("command", [3, 4, 5])
def test_requests_are_the_same_bytes_the_uart_transport_sends(command: int) -> None:
    body: bytes = bytes([command, 0])
    assert serial_bluetooth_jbd.calculate_checksum(body) == serial_jbd.calculate_checksum(body)


@pytest.mark.parametrize("frame", [RESPONSE_03_EXAMPLE_1, RESPONSE_04_15_CELLS, RESPONSE_05_VERSION, NARRATIVE_03, NARRATIVE_04])
def test_the_documents_replies_decode(monkeypatch: pytest.MonkeyPatch, frame: bytes) -> None:
    decoded: SimpleNamespace | None = make(monkeypatch).decode_frame(frame)
    assert decoded is not None
    assert decoded.command == frame[1]
    assert decoded.payload == payload_of(frame)


@pytest.mark.parametrize("frame", [
    RESPONSE_03_EXAMPLE_1[:-3] + b"\x00\x00\x77",    # wrong checksum
    RESPONSE_03_EXAMPLE_1[:-1] + b"\x00",            # wrong end marker
    RESPONSE_03_EXAMPLE_1[:10] + RESPONSE_03_EXAMPLE_1[11:],  # a byte is missing
    bytes.fromhex("DD0380" "00" "FFFD77"),           # the pack refused the command
])
def test_an_invalid_reply_is_rejected(monkeypatch: pytest.MonkeyPatch, frame: bytes) -> None:
    assert make(monkeypatch).decode_frame(frame) is None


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
    assert serial_bluetooth_jbd.extract_frame(buffer) == RESPONSE_05_VERSION
    assert serial_bluetooth_jbd.extract_frame(buffer) == NARRATIVE_03
    assert serial_bluetooth_jbd.extract_frame(buffer) is None


def test_a_start_byte_with_an_absurd_length_is_not_waited_for() -> None:
    buffer: bytearray = bytearray(b"\xdd\x03\x00\xff" + RESPONSE_05_VERSION)
    assert serial_bluetooth_jbd.extract_frame(buffer) == RESPONSE_05_VERSION


# --------------------------------------------------------------------------- #
# the whole path                                                              #
# --------------------------------------------------------------------------- #

def test_it_reads_a_pack_over_bluetooth_and_decodes_the_documents_numbers(monkeypatch: pytest.MonkeyPatch) -> None:
    device: FakeDevice = FakeDevice(responder=_jbd_responder(), slice_size=20)
    transport: Any = make(monkeypatch, device)
    try:
        transport.connect()
        out: dict[str, Any] = transport.read_data()
    finally:
        transport.cleanup()

    assert device.written[0] == ENTER_FACTORY_FRAME
    assert device.written[-1] == EXIT_FACTORY_FRAME
    assert sorted(req[2] for req in device.written if req[:2] == b"\xdd\xa5") == ALL_COMMANDS
    assert out["total_voltage"] == approx(66.23)
    assert out["current"] == approx(-20.12)
    assert out["residual_capacity"] == approx(34.93)
    assert out["state_of_charge"] == 87
    assert out["cell_count"] == 17
    assert out["cell_17_voltage"] == approx(3.785)
    assert "cell_18_voltage" not in out
    assert out["hardware_version"] == "0123456789"
    assert out["design_capacity"] == approx(100.0)



def test_the_jbd_protocol_is_reused_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = protocol_settings("jbd_bms")
    assert settings.settings["transport"] == "serial_jbd", "the UART protocol file is shared, so a config names this transport itself"
    assert make(monkeypatch)._poll_commands() == ALL_COMMANDS


def test_the_transport_declares_itself_a_scraper() -> None:
    assert serial_bluetooth_jbd.transport_type == "scraper"
    assert (serial_bluetooth_jbd.SERVICE_UUID, serial_bluetooth_jbd.NOTIFY_UUID, serial_bluetooth_jbd.WRITE_UUID) == ("ff00", "ff01", "ff02")


# --------------------------------------------------------------------------- #
# the connection password                                                     #
# --------------------------------------------------------------------------- #

def auth_reply(status: int) -> bytes:
    body: bytes = bytes([0x15, 0x01, status])
    return b"\xff\xaa" + body + bytes([sum(body) & 0xFF])


def locked_pack(password: str, slice_size: int = 20) -> FakeDevice:
    """A pack that answers nothing until it has been given its password."""
    state: dict[str, bool] = {"unlocked": False, "factory": False}
    replies: dict[bytes, bytes] = {REQUEST_03: NARRATIVE_03, REQUEST_04: NARRATIVE_04, REQUEST_05: RESPONSE_05_VERSION}

    def respond(request: bytes) -> bytes | None:
        if request[:3] == b"\xff\xaa\x15":
            state["unlocked"] = request[4:4 + request[3]] == password.encode()
            return auth_reply(0 if state["unlocked"] else 1)
        if not state["unlocked"]:
            return None
        if request == ENTER_FACTORY_FRAME:
            state["factory"] = True
            return jbd_frame(0x00, b"")
        if request == EXIT_FACTORY_FRAME:
            state["factory"] = False
            return jbd_frame(0x01, b"")
        if request in replies:
            return replies[request]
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

    return FakeDevice(responder=respond, slice_size=slice_size)


def test_the_password_frame_is_ff_aa_15_with_a_checksum(monkeypatch: pytest.MonkeyPatch) -> None:
    frame: bytes = make(monkeypatch).build_frame(0x15, b"123456")
    assert frame == bytes.fromhex("FFAA1506313233343536") + bytes([(0x15 + 6 + sum(b"123456")) & 0xFF])


def test_a_pack_that_asks_for_a_password_is_read_once_it_is_given(monkeypatch: pytest.MonkeyPatch) -> None:
    device: FakeDevice = locked_pack("123456")
    transport: Any = make(monkeypatch, device, password="123456")  # noqa: S106
    try:
        assert transport.connect()
        assert transport.read_data()["cell_count"] == 17
    finally:
        transport.cleanup()
    assert device.written[0][:3] == b"\xff\xaa\x15", "the password is the first thing sent"


def test_the_secret_setting_is_an_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    transport: Any = make(monkeypatch, locked_pack("abc"), secret="abc")  # noqa: S106
    try:
        assert transport.connect()
    finally:
        transport.cleanup()


def test_a_pack_that_does_not_ask_for_one_is_not_sent_one(monkeypatch: pytest.MonkeyPatch) -> None:
    device: FakeDevice = ble_jbd_pack()
    transport: Any = make(monkeypatch, device)
    try:
        transport.connect()
        transport.read_data()
    finally:
        transport.cleanup()
    assert not any(request[:2] == b"\xff\xaa" for request in device.written)
    assert all(request[0] == 0xDD for request in device.written)


def test_a_wrong_password_is_refused_and_the_link_is_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    device: FakeDevice = locked_pack("123456")
    transport: Any = make(monkeypatch, device, password="000000")  # noqa: S106
    try:
        assert not transport.connect()
        assert not transport.connected
        assert transport.read_data() == {}
        assert not transport._link_up()
    finally:
        transport.cleanup()
    assert any("refused the password" in str(call) for call in transport._log.error.call_args_list)


def test_a_pack_that_does_not_answer_the_password_does_not_connect(monkeypatch: pytest.MonkeyPatch) -> None:
    transport: Any = make(monkeypatch, FakeDevice(responder=lambda request: None), password="123456")  # noqa: S106
    try:
        assert not transport.connect()
    finally:
        transport.cleanup()


def test_the_password_is_never_logged(monkeypatch: pytest.MonkeyPatch) -> None:
    transport: Any = make(monkeypatch, locked_pack("s3cr3tpw"), password="wrongpass")  # noqa: S106
    try:
        transport.connect()
    finally:
        transport.cleanup()
    logged: str = " ".join(str(call) for call in transport._log.mock_calls)
    assert "s3cr3tpw" not in logged
    assert "wrongpass" not in logged


@pytest.mark.parametrize("password", ["pässword", "x" * 33])
def test_a_password_that_cannot_be_sent_is_refused_at_start(monkeypatch: pytest.MonkeyPatch, password: str) -> None:
    with pytest.raises(ValueError, match="password"):
        make(monkeypatch, password=password)


def test_the_password_reply_is_found_among_noise_and_split_across_slices() -> None:
    reply: bytes = auth_reply(0)
    buffer: bytearray = bytearray(b"\x00\x01\xff")
    assert serial_bluetooth_jbd.extract_frame(buffer) is None
    buffer += reply[1:]
    assert serial_bluetooth_jbd.extract_frame(buffer) == reply


def test_a_data_frame_containing_ff_aa_is_not_mistaken_for_a_password_reply() -> None:
    body: bytes = bytes([0x04, 0x00, 0x04]) + b"\xff\xaa\xff\xaa"
    frame: bytes = b"\xdd" + body + ((0x10000 - sum(body[1:])) & 0xFFFF).to_bytes(2, "big") + b"\x77"
    assert serial_bluetooth_jbd.extract_frame(bytearray(frame)) == frame

def test_shared_client_authenticates_only_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """A second section sharing an authenticated JBD client skips sending a duplicate password frame."""
    device: FakeDevice = locked_pack("123456")
    first: Any = make(monkeypatch, device, password="123456")  # noqa: S106
    second: Any = serial_bluetooth_jbd(DummySettings(bluetooth_address="AA:BB:CC:DD:EE:FF", protocol_version="jbd_bms", password="123456", timeout="0.3"))  # type: ignore[arg-type]  # noqa: S106
    try:
        assert first.connect()
        assert second.connect()
        auth_writes: list[bytes] = [req for req in device.written if req[:3] == b"\xff\xaa\x15"]
        assert len(auth_writes) == 1
    finally:
        first.cleanup()
        second.cleanup()

def test_reconnect_reauthenticates_after_link_drop(monkeypatch: pytest.MonkeyPatch) -> None:
    """When a password-protected JBD pack drops its BLE link, the password is sent again on reconnect."""
    device: FakeDevice = locked_pack("123456")
    transport: Any = make(monkeypatch, device, password="123456")  # noqa: S106
    try:
        assert transport.connect()
        assert transport.read_data()["cell_count"] == 17

        device.drop(transport.client)
        # First read after drop detects disconnect and marks transport disconnected; next read reconnects & re-auths
        _ = transport.read_data()
        assert transport.read_data()["cell_count"] == 17

        auth_writes: list[bytes] = [req for req in device.written if req[:3] == b"\xff\xaa\x15"]
        assert len(auth_writes) == 2
    finally:
        transport.cleanup()

def test_refused_factory_unlock_skips_eeprom_registers(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse_factory(request: bytes) -> bytes | None:
        if request == ENTER_FACTORY_FRAME:
            return jbd_frame(0x00, b"", status=0x80)
        return {REQUEST_03: NARRATIVE_03, REQUEST_04: NARRATIVE_04, REQUEST_05: RESPONSE_05_VERSION}.get(request)

    device: FakeDevice = FakeDevice(responder=refuse_factory)
    transport: Any = make(monkeypatch, device)
    try:
        transport.connect()
        out: dict[str, Any] = transport.read_data()
    finally:
        transport.cleanup()

    assert out["state_of_charge"] == 87
    assert EXIT_FACTORY_FRAME not in device.written
    assert not any(req[:2] == b"\xdd\xa5" and req[2] >= 0x10 for req in device.written)

def test_mid_cycle_disconnect_aborts_remaining_eeprom_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    base_respond = _jbd_responder()

    def drop_on_register_18(request: bytes) -> bytes | None:
        if request[:2] == b"\xdd\xa5" and request[2] == 0x12:
            device.drop(transport.client)
            return None
        return base_respond(request)

    device: FakeDevice = FakeDevice(responder=drop_on_register_18)
    transport: Any = make(monkeypatch, device)
    try:
        transport.connect()
        _ = transport.read_data()
    finally:
        transport.cleanup()

    sent_cmds: list[int] = [req[2] for req in device.written if req[:2] == b"\xdd\xa5"]
    assert 0x12 in sent_cmds
    assert 0x13 not in sent_cmds
    assert EXIT_FACTORY_FRAME not in device.written
