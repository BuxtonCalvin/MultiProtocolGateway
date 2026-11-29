# Description: Tests for the serial_network_modbus family and the serial_network_daly and serial_network_renogy transports: Modbus RTU over a TCP serial server, checked against the serial_bluetooth transports
# File: test_serial_network_daly_renogy.py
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
Unit tests for classes.transports.serial_network_modbus, serial_network_daly and serial_network_renogy.

The frames are those of the aiobmsble test suite that test_serial_bluetooth_daly_renogy.py uses: a Daly board in each of
its two variants and a Renogy RBT100LFP12-BT. Several of the Daly values are synthetic (round numbers), so they prove
the register arithmetic rather than a real pack. The network transports must publish exactly what the Bluetooth ones do.
"""

from __future__ import annotations

from typing import Any

import pytest
from bluetooth_support import make_transport as make_bluetooth
from conftest import approx
from network_support import FakeSerialServer, ServerFactory, make_transport

from classes.transports.serial_bluetooth_daly import serial_bluetooth_daly
from classes.transports.serial_bluetooth_modbus import serial_bluetooth_modbus
from classes.transports.serial_bluetooth_renogy import serial_bluetooth_renogy
from classes.transports.serial_network_daly import serial_network_daly
from classes.transports.serial_network_modbus import serial_network_modbus
from classes.transports.serial_network_renogy import serial_network_renogy

DALY_D2: dict[str, str] = {
    "d2030000003ed7b9": (
        "d2037c101f10291033103d0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000003c003d003e003f0000000000000000008c754e0384103d101f0000000000000d80000400040039000100000001102e0141002a0000000000000000a0df"
    ),
    "d203003e0009f7a3": (
        "d203120000000075300000004effffffffffffffff0b4e"
    ),
    "d20300a900208791": (
        "d203405430304b5f3332313034325f3131000048322e305f313033525f33303946394632303234303232390000000000000000000000000000000000000000000000005541"
    ),
}
DALY_X81: dict[str, str] = {
    "8103000000405bfa": (
        "5103800cd10c900ca30cd40000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000ff00ff00ff00ff00ff00ff00ff00ff0082752800700048000400020cd400047201"
    ),
    "81030041003e8bce": (
        "51037c0002004400ff000000ff0000000000000000000000c9000000007530000000000000000100010000000000000cba00090000004500ff000000000000000075301a06050922104aec00000000000000000000753000300070000000000000000200008000000075300b7dfffefffe00007ff6ffffffffffffffff0002307a"
    ),
    "81030178004a5a18": (
        "51039431325f3236303132305f4b30305448322e315f313033455f33305846444c5f484b4d535f332e322e45003232314c443031313131313131310000000000000000000000000000323032363035333000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000b1cb"
    ),
}
RENOGY: dict[str, str] = {
    "300313880022455c": (
        "30034400040023002100210021000000000000000000000000000000000000000000000000000200aa00aa000000000000000000000000000000000000000000000000000000002574"
    ),
    "300313f0001c4495": (
        "3003380000000000060000000000c83230323130353236000000000000000020202020202020205242543130304c465031322d4254202030313030552f"
    ),
    "300313b20007a48a": (
        "30030effaa008800017bb0000186a0000fe01e"
    ),
    "300313ec0008855c": (
        "3003100000000000000000000000000000000096a1"
    ),
    "300314020008e41d": (
        "3003105242543130304c465031322d4254202058bb"
    ),
}


def frames(table: dict[str, str]) -> dict[bytes, bytes]:
    return {bytes.fromhex(request): bytes.fromhex(reply) for request, reply in table.items()}


def daly_server(serial_server: ServerFactory, table: dict[str, str], size: int = 0) -> FakeSerialServer:
    known: dict[bytes, bytes] = frames(table)
    return serial_server(responder=known.get, slice_size=size)


def daly(monkeypatch: pytest.MonkeyPatch, server: FakeSerialServer, variant: str, **values: Any) -> Any:
    return make_transport(serial_network_daly, monkeypatch, server, protocol_version=variant, **values)


def renogy(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, size: int = 0) -> Any:
    return make_transport(serial_network_renogy, monkeypatch, daly_server(serial_server, RENOGY, size), protocol_version="renogy_bms")


def read(transport: Any) -> dict[str, Any]:
    try:
        assert transport.connect()
        return transport.read_data()
    finally:
        transport.cleanup()


def with_crc(body: bytes) -> bytes:
    return body + serial_network_modbus.calculate_crc(body).to_bytes(2, "little")


# --------------------------------------------------------------------------- #
# the family                                                                  #
# --------------------------------------------------------------------------- #

def test_the_family_is_abstract_and_its_members_are_scrapers() -> None:
    assert serial_network_modbus.transport_type == "base class"
    assert serial_network_daly.transport_type == "scraper"
    assert serial_network_renogy.transport_type == "scraper"


@pytest.mark.parametrize("unit", [1, 0x30, 0x51, 0xD2])
def test_the_frame_finder_accepts_any_unit_and_skips_noise(unit: int) -> None:
    frame: bytes = with_crc(bytes([unit, 3, 4, 0, 1, 0, 2]))
    buffer: bytearray = bytearray(b"\x00\xff" + frame[:5])
    assert serial_network_modbus.extract_frame(buffer) is None
    buffer += frame[5:]
    assert serial_network_modbus.extract_frame(buffer) == frame


def test_the_frame_finder_returns_a_refusal_whole() -> None:
    refusal: bytes = with_crc(bytes([0x30, 0x83, 2]))
    assert serial_network_modbus.extract_frame(bytearray(refusal)) == refusal


def test_the_frame_finder_recovers_from_a_corrupt_frame() -> None:
    good: bytes = with_crc(bytes([0x30, 3, 2, 0, 7]))
    assert serial_network_modbus.extract_frame(bytearray(good[:3] + b"\x55" + good[4:] + good)) == good


@pytest.mark.parametrize("stream", [b"", b"\x01", b"\x00\xff\x01\x03", with_crc(bytes([0x30, 3, 2, 0, 7])), with_crc(bytes([0x30, 0x83, 2])), b"\x55" + with_crc(bytes([1, 4, 2, 0, 7]))[:-1]])
def test_the_finder_agrees_with_the_bluetooth_family(stream: bytes) -> None:
    network: bytearray = bytearray(stream)
    bluetooth: bytearray = bytearray(stream)
    assert serial_network_modbus.extract_frame(network) == serial_bluetooth_modbus.extract_frame(bluetooth)
    assert network == bluetooth


def test_the_crc_is_the_same_as_the_bluetooth_family() -> None:
    for data in (b"", b"\x01\x03\x00\x00\x00\x27", bytes(range(40))):
        assert serial_network_modbus.calculate_crc(data) == serial_bluetooth_modbus.calculate_crc(data)


def test_a_modbus_tcp_frame_is_not_mistaken_for_rtu() -> None:
    """A serial server set to convert to Modbus TCP sends an MBAP header and no CRC; nothing is made of it."""
    mbap: bytes = bytes.fromhex("000100000006" "010300000027")
    assert serial_network_modbus.extract_frame(bytearray(mbap)) is None


# --------------------------------------------------------------------------- #
# Daly                                                                        #
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(("variant", "table", "request_frame", "unit"), [
    ("daly_bms_d2", DALY_D2, "d2030000003ed7b9", 0xD2),
    ("daly_bms_x81", DALY_X81, "810300000040" "5bfa", 0x51),
])
def test_daly_requests_and_units(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, variant: str, table: dict[str, str], request_frame: str, unit: int) -> None:
    transport: Any = daly(monkeypatch, daly_server(serial_server, table), variant)
    assert transport.build_frame(0).hex() == request_frame
    assert transport._response_unit() == unit
    assert request_frame in table


def test_daly_d2_reads_the_captured_board(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    out: dict[str, Any] = read(daly(monkeypatch, daly_server(serial_server, DALY_D2), "daly_bms_d2"))

    assert out["voltage"] == approx(14.0)
    assert out["current"] == approx(3.0)
    assert out["state_of_charge"] == approx(90.0)
    assert out["cycle_count"] == 57
    assert out["remaining_capacity"] == approx(345.6)
    assert out["cell_count"] == 4
    assert [out[f"cell_{i}_voltage"] for i in (1, 2, 3, 4)] == [approx(4.127), approx(4.137), approx(4.147), approx(4.157)]
    assert [out[f"temperature_{i}"] for i in (1, 2, 3, 4)] == [20, 21, 22, 23]
    assert out["mosfet_temperature"] == 38
    assert out["balancer"] == 1
    assert out["discharge_mosfet"] == 1
    assert out["software_version"] == "T00K_321042_11"
    assert out["hardware_version"] == "H2.0_103R_309F9F"
    assert "cell_5_voltage" not in out
    assert "temperature_5" not in out


def test_daly_x81_reads_the_captured_board(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    out: dict[str, Any] = read(daly(monkeypatch, daly_server(serial_server, DALY_X81), "daly_bms_x81"))

    assert out["voltage"] == approx(13.0)
    assert out["current"] == approx(-0.8)
    assert out["state_of_charge"] == approx(11.2)
    assert out["cell_count"] == 4
    assert [out[f"cell_{i}_voltage"] for i in (1, 2, 3, 4)] == [approx(3.281), approx(3.216), approx(3.235), approx(3.284)]
    assert out["temperature_count"] == 2
    assert "temperature_3" not in out
    assert out["serial_number"] == "221LD011111111"


@pytest.mark.parametrize(("variant", "table", "bluetooth_class"), [
    ("daly_bms_d2", DALY_D2, serial_bluetooth_daly),
    ("daly_bms_x81", DALY_X81, serial_bluetooth_daly),
])
def test_daly_publishes_exactly_what_the_bluetooth_transport_does(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, variant: str, table: dict[str, str], bluetooth_class: type[Any]) -> None:
    network: Any = daly(monkeypatch, daly_server(serial_server, table), variant)
    bluetooth: Any = make_bluetooth(bluetooth_class, monkeypatch, None, protocol_version=variant)
    assert network._blocks() == bluetooth._blocks()
    assert network._startup_blocks() == bluetooth._startup_blocks()
    assert (network._request_unit(), network._response_unit()) == (bluetooth._request_unit(), bluetooth._response_unit())

    known: dict[bytes, bytes] = frames(table)
    raw: dict[int, bytes] = {command: bytes(bluetooth.decode_frame(known[bluetooth.build_frame(command)]).payload) for command in bluetooth._blocks()}
    assert read(network) == bluetooth._process_raw(raw)


@pytest.mark.parametrize("size", [1, 20, 244])
def test_daly_whatever_the_slice_size(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, size: int) -> None:
    assert read(daly(monkeypatch, daly_server(serial_server, DALY_D2, size), "daly_bms_d2"))["voltage"] == approx(14.0)


def test_daly_d2_board_is_not_mistaken_for_x81(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    """A board of the other variant does not answer, and the transport says so instead of decoding garbage."""
    transport: Any = daly(monkeypatch, daly_server(serial_server, DALY_D2), "daly_bms_x81", timeout="0.3")
    try:
        transport.connect()
        assert transport.read_data() == {}
    finally:
        transport.cleanup()


# --------------------------------------------------------------------------- #
# Renogy                                                                      #
# --------------------------------------------------------------------------- #

def test_renogy_requests_are_the_ones_the_module_is_sent(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    transport: Any = renogy(monkeypatch, serial_server)
    for command in transport._poll_commands():
        assert transport.build_frame(command).hex() in RENOGY


def test_renogy_reads_the_captured_battery(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    out: dict[str, Any] = read(renogy(monkeypatch, serial_server))

    assert out["current"] == approx(-0.86)
    assert out["voltage"] == approx(13.6)
    assert out["remaining_capacity"] == approx(97.2)
    assert out["design_capacity"] == approx(100.0)
    assert out["cycle_count"] == 15
    assert out["cell_count"] == 4
    assert [out[f"cell_{i}_voltage"] for i in (1, 2, 3, 4)] == [approx(3.5), approx(3.3), approx(3.3), approx(3.3)]
    assert out["serial_number"] == "20210526"
    assert out["device_name"] == "RBT100LFP12-BT"
    assert out["software_version"] == "0100"
    assert "cell_5_voltage" not in out
    assert "temperature_3" not in out


def test_renogy_publishes_exactly_what_the_bluetooth_transport_does(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    network: Any = renogy(monkeypatch, serial_server)
    bluetooth: Any = make_bluetooth(serial_bluetooth_renogy, monkeypatch, None, protocol_version="renogy_bms")
    assert network._blocks() == bluetooth._blocks()
    assert network._startup_blocks() == bluetooth._startup_blocks()
    assert network._request_unit() == bluetooth._request_unit() == 0x30

    known: dict[bytes, bytes] = frames(RENOGY)
    raw: dict[int, bytes] = {command: bytes(bluetooth.decode_frame(known[bluetooth.build_frame(command)]).payload) for command in bluetooth._blocks()}
    assert read(network) == bluetooth._process_raw(raw)


@pytest.mark.parametrize("size", [1, 20, 244])
def test_renogy_whatever_the_slice_size(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, size: int) -> None:
    assert read(renogy(monkeypatch, serial_server, size))["voltage"] == approx(13.6)
