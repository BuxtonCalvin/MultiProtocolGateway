# Description: Tests for the serial_network_eg4 transport: Modbus RTU over a transparent TCP serial server, decoded with the eg4_ll_s map and checked against the serial_bluetooth_eg4 transport
# File: test_serial_network_eg4.py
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
Unit tests for classes.transports.serial_network_eg4 and the serial_network_modbus family it is built on.

The status frame is the capture from an EG4 12V pack (4 cells, 13.24 V, 48 percent) that test_serial_bluetooth_eg4.py
uses, as published in the aiobmsble test suite. Its current is the one open question: that project reads it in units of
0.1 A, while the eg4_ll_s map (verified on a 48V LL-S) uses 0.01 A, so the current is not asserted here.
"""

from __future__ import annotations

from typing import Any

import pytest
from conftest import approx
from network_support import FakeSerialServer, Responder, ServerFactory, make_transport

from classes.transports.serial_bluetooth_eg4 import serial_bluetooth_eg4
from classes.transports.serial_network_eg4 import serial_network_eg4

STATUS: bytes = (
    b"\x01\x03\x4e\x05\x2c\xff\xc2\x0c\xee\x0c\xf1\x0c\xed\x0c\xf1\x00\x00\x00\x00\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x11\x00"
    b"\x11\x00\x11\x00\x00\x02\xee\x00\x64\x00\x30\x00\x02\x00\x00\x00\x00\x00\x00\x00\x00"
    b"\x00\x01\x00\x00\x00\x00\x11\xc8\x00\x00\x00\x00\x00\x04\x00\x00\x00\x00\x95\xa4"
)


def with_crc(body: bytes) -> bytes:
    return body + serial_network_eg4.calculate_crc(body).to_bytes(2, "little")


def info_frame(text: str = "EG4-LL", firmware: str = "1.2", serial: str = "SN123456") -> bytes:
    """A reply to the 46 register read from register 105: model (12 registers), firmware (3), serial (8), and the rest zero."""
    data: bytes = text.encode().ljust(24, b"\0") + firmware.encode().ljust(6, b"\0") + serial.encode().ljust(16, b"\0")
    return with_crc(bytes([1, 3, 92]) + data.ljust(92, b"\0"))


def make(monkeypatch: pytest.MonkeyPatch, server: FakeSerialServer, **values: Any) -> Any:
    return make_transport(serial_network_eg4, monkeypatch, server, **{"protocol_version": "eg4_ll_s", "address": "1", **values})


def pack() -> Responder:
    """A pack: the status window and the information window, each answered by the register it starts at."""
    replies: dict[int, bytes] = {0: STATUS, 105: info_frame()}
    return lambda request: replies.get(int.from_bytes(request[2:4], "big"))


def read(transport: Any) -> dict[str, Any]:
    try:
        assert transport.connect()
        return transport.read_data()
    finally:
        transport.cleanup()


def test_the_status_request_is_a_modbus_read_of_39_registers(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    transport: Any = make(monkeypatch, serial_server())
    assert transport.build_frame(0) == with_crc(bytes.fromhex("010300000027"))
    assert transport.build_frame(105) == with_crc(bytes.fromhex("01030069002E"))


def test_the_crc_is_the_modbus_one() -> None:
    assert serial_network_eg4.calculate_crc(STATUS[:-2]) == int.from_bytes(STATUS[-2:], "little")


@pytest.mark.parametrize("frame", [
    STATUS[:-2] + b"\x00\x00",                        # wrong crc
    with_crc(bytes([2, 3, 2, 0, 1])),                 # another unit
    with_crc(bytes([1, 0x83, 2])),                    # the pack refused the read
    with_crc(bytes([1, 3, 4, 0, 1])),                 # byte count does not match the data
])
def test_an_invalid_reply_is_rejected(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, frame: bytes) -> None:
    assert make(monkeypatch, serial_server()).decode_frame(frame) is None


def test_the_captured_status_frame_decodes(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    decoded = make(monkeypatch, serial_server()).decode_frame(STATUS)
    assert decoded is not None
    assert len(decoded.payload) == 78


@pytest.mark.parametrize("address", ["1", "17", "247"])
def test_the_address_is_the_unit_the_request_is_sent_to(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, address: str) -> None:
    assert make(monkeypatch, serial_server(), address=address).build_frame(0)[0] == int(address)


@pytest.mark.parametrize("address", ["0", "248"])
def test_an_address_outside_the_modbus_range_is_refused(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, address: str) -> None:
    with pytest.raises(ValueError, match="address"):
        make(monkeypatch, serial_server(), address=address)


@pytest.mark.parametrize("size", [0, 1, 20, 512])
def test_it_reads_a_pack_and_decodes_what_the_real_pack_reported(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, size: int) -> None:
    out: dict[str, Any] = read(make(monkeypatch, serial_server(responder=pack(), slice_size=size)))

    assert out["pack_voltage"] == approx(13.24)
    assert out["soc"] == 48
    assert out["soh"] == 100
    assert out["cell_01_voltage"] == approx(3.310)
    assert out["cell_04_voltage"] == approx(3.313)
    assert out["model"] == "EG4-LL"
    assert out["serial_no"] == "SN123456"


def test_the_network_transport_publishes_exactly_what_the_bluetooth_one_does(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    from bluetooth_support import make_transport as make_bluetooth

    out: dict[str, Any] = read(make(monkeypatch, serial_server(responder=pack())))
    bluetooth: Any = make_bluetooth(serial_bluetooth_eg4, monkeypatch, None, protocol_version="eg4_ll_s", address="1")
    raw: dict[int, bytes] = {0: bytes(bluetooth.decode_frame(STATUS).payload), 105: bytes(bluetooth.decode_frame(info_frame()).payload)}
    assert out == bluetooth._process_raw(raw)


def test_a_4_cell_pack_does_not_get_phantom_cells(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    out: dict[str, Any] = read(make(monkeypatch, serial_server(responder=pack())))
    assert "cell_04_voltage" in out
    assert "cell_05_voltage" not in out
    assert "cell_16_voltage" not in out


def test_the_model_and_serial_number_are_read_once_per_connection(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server(responder=pack())
    transport: Any = make(monkeypatch, server)
    try:
        transport.connect()
        transport.read_data()
        transport.read_data()
        transport.read_data()
    finally:
        transport.cleanup()
    registers: list[int] = [int.from_bytes(request[2:4], "big") for request in server.requests]
    assert registers.count(0) == 3
    assert registers.count(105) == 1


def test_a_reconnect_reads_the_startup_rows_again(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server(responder=pack())
    transport: Any = make(monkeypatch, server)
    try:
        transport.connect()
        transport.read_data()
        transport.cleanup()
        transport.connect()
        transport.read_data()
    finally:
        transport.cleanup()
    assert [int.from_bytes(request[2:4], "big") for request in server.requests].count(105) == 2


def test_a_reply_from_another_unit_is_ignored(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    other: bytes = with_crc(bytes([7]) + STATUS[1:-2])
    transport: Any = make(monkeypatch, serial_server(responder=lambda request: other), timeout="0.3")
    try:
        transport.connect()
        assert transport.read_data() == {}
    finally:
        transport.cleanup()


def test_a_refused_read_is_not_published(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    exception: bytes = with_crc(bytes([1, 0x83, 0x02]))
    transport: Any = make(monkeypatch, serial_server(responder=lambda request: exception))
    try:
        transport.connect()
        assert transport.read_data() == {}
    finally:
        transport.cleanup()


def test_a_short_read_is_not_published(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    short: bytes = with_crc(bytes([1, 3, 4, 0, 0, 0, 0]))
    transport: Any = make(monkeypatch, serial_server(responder=lambda request: short))
    try:
        transport.connect()
        assert transport.read_data() == {}
    finally:
        transport.cleanup()


def test_the_finder_skips_noise_and_a_corrupt_frame() -> None:
    corrupt: bytes = STATUS[:30] + b"\x00" + STATUS[31:]
    buffer: bytearray = bytearray(b"\x00\x00AT" + corrupt + STATUS)
    assert serial_network_eg4.extract_frame(buffer) == STATUS


@pytest.mark.parametrize("stream", [b"", b"\x01\x03", STATUS, b"\x00\xff" + STATUS, STATUS[:40], with_crc(bytes([1, 0x83, 2]))])
def test_the_finder_agrees_with_the_bluetooth_one(stream: bytes) -> None:
    network: bytearray = bytearray(stream)
    bluetooth: bytearray = bytearray(stream)
    assert serial_network_eg4.extract_frame(network) == serial_bluetooth_eg4.extract_frame(bluetooth)
    assert network == bluetooth


def test_the_transport_declares_itself_a_scraper() -> None:
    assert serial_network_eg4.transport_type == "scraper"
    assert serial_network_eg4.BLOCKS == serial_bluetooth_eg4.BLOCKS
    assert serial_network_eg4.STARTUP_BLOCKS == serial_bluetooth_eg4.STARTUP_BLOCKS
