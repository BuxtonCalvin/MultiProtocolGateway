# Description: Tests for the Danfoss EtherLynx transport: the guide's packets, the frame finder, and a simulated inverter on a loopback UDP socket
# File: test_serial_network_etherlynx.py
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
Unit tests for serial_network_etherlynx.

The vectors come from the guide's appendix D.2 (a broadcast ping and its response) and chapter 5.4.2 (the layout of a
parameter message). A simulated inverter on a real loopback UDP socket answers pings and parameter requests, so the
real client, socket and frame finder run; the registry maps are the ones serial_comlynx reads.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import DummySettings, approx
from network_support import HOST, FakeSerialServer, ServerFactory, make_transport

from classes.transports.serial_comlynx import COMMAND_NODE_INFORMATION
from classes.transports.serial_network import serial_network
from classes.transports.serial_network_etherlynx import (
    ETHERLYNX_PORT,
    HEADER_SIZE,
    build_header,
    parameter_packet,
    ping_packet,
    response_matches,
    scan_ethernet,
    serial_network_etherlynx,
    source_serial,
)

REPO: Path = Path(__file__).resolve().parent.parent
SERIAL: str = "123400H2106"

# --- vectors from the guide, appendix D.2: master "ma" pings, and the inverter "follower" answers ---------------
GUIDE_PING: bytes = bytes.fromhex("6d61" + "00" * 34 + "0d284a01" + "00" * 12)
GUIDE_PING_RESPONSE: bytes = bytes.fromhex(
    "666f6c6c6f776572" + "00" * 4 + "6d61" + "00" * 22 + "0d424a01" + "00" * 12
)


def reply_header(
    destination: str, flags: int, transaction: int, message_id: int, length: int
) -> bytes:
    return build_header(SERIAL, destination, flags, transaction, message_id, length)


def ping_response(transaction: int, serial: str = SERIAL) -> bytes:
    return build_header(serial, "MPG", 0x42, transaction, 1, 0)


def inverter(
    parameters: dict[int, int],
    *,
    drop_first: bool = False,
    stale: bool = False,
    unsupported: tuple[int, ...] = (),
) -> Callable[[bytes], bytes | None]:
    """A simulated inverter: answers a ping and any parameter in `parameters` (values most significant byte first)."""
    seen: set[tuple[int, int]] = set()

    def respond(request: bytes) -> bytes | None:
        transaction: int = request[38]
        message_id: int = request[39]
        if message_id == 1:
            return ping_response(transaction)
        if message_id != 2:
            return None
        if drop_first and (message_id, transaction) not in seen:
            seen.add((message_id, transaction))
            return None
        module: int = request[57] & 0x0F
        index: int = request[58]
        sub_index: int = request[59]
        command: int = (module << 16) | (index << 8) | sub_index
        if command in parameters and command not in unsupported:
            attributes: int = 0x0E
            value: bytes = parameters[command].to_bytes(4, "big")
        else:
            attributes = 0x01
            value = (0x11).to_bytes(4, "big")
        data: bytes = (
            bytes([1, 0, 0, 0, attributes, request[57], index, sub_index]) + value
        )
        response: bytes = (
            build_header(SERIAL, "MPG", 0x42, transaction, 2, len(data)) + data
        )
        if stale:
            late: bytes = (
                build_header(
                    SERIAL, "MPG", 0x42, (transaction - 1) & 0xFF, 2, len(data)
                )
                + data[:8]
                + (99).to_bytes(4, "big")
            )
            return late + response
        return response

    return respond


SIMULATED: dict[int, int] = {
    0x080102: 0x07270E00,
    0x080104: 12345,
    0x080228: 3105,
    0x08022D: 4200,
    0x080246: 4321,
    0x08025B: 2301,
    0x080261: 50010,
    0x080A02: 62,
    0x080A28: 0,
    0x084701: 10000,
}


def make(
    monkeypatch: pytest.MonkeyPatch, server: FakeSerialServer, **values: Any
) -> Any:
    merged: dict[str, Any] = {
        "protocol_version": "danfoss_tlx",
        "timeout": "0.5",
        **values,
    }
    return make_transport(serial_network_etherlynx, monkeypatch, server, **merged)


# --------------------------------------------------------------------------- #
# the packets                                                                 #
# --------------------------------------------------------------------------- #


def test_the_ping_matches_the_guides_broadcast_ping() -> None:
    assert ping_packet("ma", 0x4A) == GUIDE_PING
    assert len(GUIDE_PING) == HEADER_SIZE


def test_the_guides_ping_response_is_recognized() -> None:
    assert response_matches(GUIDE_PING_RESPONSE, 1, 0x4A)
    assert source_serial(GUIDE_PING_RESPONSE) == "follower"


def test_a_datagram_is_only_the_response_to_its_own_request() -> None:
    assert not response_matches(GUIDE_PING_RESPONSE, 1, 0x4B), "another transaction"
    assert not response_matches(GUIDE_PING_RESPONSE, 2, 0x4A), "another message"
    assert not response_matches(GUIDE_PING, 1, 0x4A), "a request, not a response"
    assert not response_matches(GUIDE_PING_RESPONSE[:40], 1, 0x4A), "too short"


def test_the_parameter_request_has_the_layout_of_the_guide() -> None:
    packet: bytes = parameter_packet("MPG", SERIAL, 8, 0x01, 0x02, 7)
    assert packet[:12] == b"MPG" + bytes(9)
    assert packet[12:36] == SERIAL.encode() + bytes(24 - len(SERIAL))
    assert packet[36:40] == bytes([0x0D, 0x22, 7, 0x02]), (
        "offset 13, single broadcast and a response wanted, transaction, parameters"
    )
    assert packet[40:44] == (12).to_bytes(4, "big"), "total data length"
    assert packet[44:52] == bytes(8), "sequence and acknowledge number"
    assert packet[52:] == bytes([1, 0, 0, 0, 0x00, 0x88, 0x01, 0x02, 0, 0, 0, 0]), (
        "one parameter; the guide's example has 0x88 for module 8 to 8"
    )


def test_a_serial_number_is_zero_terminated_and_padded() -> None:
    header: bytes = build_header("A" * 20, "B", 0, 0, 1, 0)
    assert header[:12] == b"A" * 11 + b"\x00", "the terminating zero always fits"
    assert header[12:36] == b"B" + bytes(23)


def test_the_transaction_number_is_one_byte() -> None:
    assert build_header("a", "", 0, 0x1FF, 1, 0)[38] == 0xFF


# --------------------------------------------------------------------------- #
# finding a datagram                                                          #
# --------------------------------------------------------------------------- #


def test_the_frame_finder_returns_one_datagram_and_keeps_the_next() -> None:
    buffer: bytearray = bytearray(GUIDE_PING_RESPONSE + GUIDE_PING)
    assert serial_network_etherlynx.extract_frame(buffer) == GUIDE_PING_RESPONSE
    assert bytes(buffer) == GUIDE_PING


def test_the_frame_finder_waits_for_the_rest_of_a_datagram() -> None:
    data: bytes = build_header(SERIAL, "MPG", 0x42, 1, 2, 12) + bytes(12)
    buffer: bytearray = bytearray(data[:60])
    assert serial_network_etherlynx.extract_frame(buffer) is None
    assert len(buffer) == 60
    buffer += data[60:]
    assert serial_network_etherlynx.extract_frame(buffer) == data


def test_the_frame_finder_discards_bytes_that_are_not_a_datagram() -> None:
    noise: bytearray = bytearray(b"\x01" * 80)
    assert serial_network_etherlynx.extract_frame(noise) is None
    assert not noise
    huge: bytearray = bytearray(build_header(SERIAL, "", 0x42, 1, 2, 5000))
    assert serial_network_etherlynx.extract_frame(huge) is None
    assert not huge


# --------------------------------------------------------------------------- #
# the transport                                                               #
# --------------------------------------------------------------------------- #


def test_it_is_a_scraper_on_the_serial_network_family() -> None:
    assert issubclass(serial_network_etherlynx, serial_network)
    assert serial_network_etherlynx.transport_type == "scraper"
    assert (
        serial_network_etherlynx.DEFAULT_PORT,
        serial_network_etherlynx.DEFAULT_NETWORK_PROTOCOL,
    ) == (ETHERLYNX_PORT, "udp")


def test_it_defaults_to_the_etherlynx_port_over_udp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from network_support import install_network_layer

    install_network_layer(monkeypatch)
    transport: serial_network_etherlynx = serial_network_etherlynx(
        DummySettings(host=HOST, protocol_version="danfoss_tlx")
    )  # type: ignore[arg-type]
    assert transport._network_port == 48004  # pyright: ignore[reportPrivateUsage]
    assert transport._network_protocol == "udp"  # pyright: ignore[reportPrivateUsage]
    assert transport._timeout == 3.0  # pyright: ignore[reportPrivateUsage]


def test_tcp_is_refused(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    with pytest.raises(ValueError, match="must be udp"):
        make(monkeypatch, serial_server(protocol="udp"), network_protocol="tcp")


def test_the_scan_timeout_must_be_positive(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    with pytest.raises(ValueError, match="scan_timeout"):
        make(monkeypatch, serial_server(protocol="udp"), scan_timeout="0")


def test_connecting_pings_the_inverter_and_keeps_its_serial_number(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(
        responder=inverter(SIMULATED), protocol="udp"
    )
    transport: Any = make(monkeypatch, server)
    try:
        assert transport.connect() is True
        assert transport.inverter_serial == SERIAL
        assert any(
            SERIAL in str(call.args[0]) for call in transport._log.info.call_args_list
        )
        assert server.requests[0][37] == 0x28 and server.requests[0][39] == 1, (
            "a full broadcast ping, as the guide's scan sends it"
        )
    finally:
        transport.cleanup()


def test_an_inverter_that_is_off_does_not_answer(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(
        responder=lambda request: None, protocol="udp"
    )
    transport: Any = make(monkeypatch, server, timeout="0.1")
    try:
        assert transport.connect() is False
        assert transport.read_data() == {}
        transport._log.warning.assert_not_called()
    finally:
        transport.cleanup()


def test_a_poll_reads_the_tlx_map_unchanged(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(
        responder=inverter(SIMULATED), protocol="udp"
    )
    transport: Any = make(monkeypatch, server)
    try:
        transport.connect()
        out: dict[str, Any] = transport.read_data()
    finally:
        transport.cleanup()
    assert out["total_energy"] == approx(120000.0), (
        "the guide's 120 000 kWh, most significant byte first on the wire"
    )
    assert out["energy_today"] == approx(12.345)
    assert out["pv1_voltage"] == approx(310.5)
    assert out["pv1_current"] == approx(4.2)
    assert out["grid_power"] == 4321
    assert (
        out["operation_mode"] == 62
        and out["operation_mode_desc"] == "On grid, producing"
    )
    assert out["nominal_power"] == 10000
    assert out["latest_event"] == 0


def test_the_serial_number_comes_from_the_ping_and_there_is_no_product_number(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(
        responder=inverter(SIMULATED), protocol="udp"
    )
    transport: Any = make(monkeypatch, server)
    try:
        transport.connect()
        out: dict[str, Any] = transport.read_data()
    finally:
        transport.cleanup()
    assert out["serial_number"] == SERIAL
    assert "product_number" not in out
    assert all(request[39] != 3 for request in server.requests), (
        "there is no Get Node Information datagram"
    )


def test_each_parameter_is_one_request_with_its_own_transaction_number(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(
        responder=inverter(SIMULATED), protocol="udp"
    )
    transport: Any = make(monkeypatch, server)
    try:
        transport.connect()
        transport.read_data()
    finally:
        transport.cleanup()
    parameters: list[bytes] = [
        request for request in server.requests if request[39] == 2
    ]
    commands: list[int] = [
        (request[57] & 0xF) << 16 | request[58] << 8 | request[59]
        for request in parameters
    ]
    assert len(commands) == len(set(commands)), "each parameter once"
    assert 0x080102 in commands and 0x13 not in commands
    transactions: list[int] = [request[38] for request in parameters]
    assert transactions == sorted(set(transactions)), "a new number for each request"
    assert all(
        request[12:36].rstrip(b"\x00") == SERIAL.encode() for request in parameters
    ), "addressed to the inverter by its serial number"


def test_read_disabled_rows_are_not_requested(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(
        responder=inverter(SIMULATED), protocol="udp"
    )
    transport: Any = make(monkeypatch, server)
    try:
        transport.connect()
        transport.read_data()
    finally:
        transport.cleanup()
    commands: set[int] = {
        (request[57] & 0xF) << 16 | request[58] << 8 | request[59]
        for request in server.requests
        if request[39] == 2
    }
    assert 0x08022A not in commands, "PV input 3 is read disabled"
    assert 0x080202 not in commands, "so is the irradiance sensor"


def test_startup_rows_are_read_once(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(
        responder=inverter(SIMULATED), protocol="udp"
    )
    transport: Any = make(monkeypatch, server)
    try:
        transport.connect()
        transport.read_data()
        first: int = len(server.requests)
        out: dict[str, Any] = transport.read_data()
    finally:
        transport.cleanup()
    asked_again: list[bytes] = server.requests[first:]
    assert all((request[58], request[59]) != (0x47, 0x01) for request in asked_again), (
        "the nominal power is a startup row"
    )
    assert out["nominal_power"] == 10000, "but it is still published"


def test_a_parameter_the_inverter_does_not_have_is_skipped_quietly(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(
        responder=inverter(SIMULATED, unsupported=(0x080228,)), protocol="udp"
    )
    transport: Any = make(monkeypatch, server)
    try:
        transport.connect()
        out: dict[str, Any] = transport.read_data()
    finally:
        transport.cleanup()
    assert "pv1_voltage" not in out and out["pv1_current"] == approx(4.2)
    transport._log.warning.assert_not_called()


def test_a_lost_datagram_is_sent_again_with_the_same_transaction_number(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(
        responder=inverter(SIMULATED, drop_first=True), protocol="udp"
    )
    transport: Any = make(monkeypatch, server, timeout="0.15")
    try:
        transport.connect()
        out: dict[str, Any] = transport.read_data()
    finally:
        transport.cleanup()
    assert out["total_energy"] == approx(120000.0), (
        "every parameter was read despite the first request being lost"
    )
    energy: list[bytes] = [
        request
        for request in server.requests
        if request[39] == 2 and request[58:60] == bytes([0x01, 0x02])
    ]
    assert len(energy) == 2 and energy[0][38] == energy[1][38]


def test_a_late_answer_to_an_earlier_request_is_not_taken_for_this_one(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(
        responder=inverter(SIMULATED, stale=True), protocol="udp"
    )
    transport: Any = make(monkeypatch, server)
    try:
        transport.connect()
        out: dict[str, Any] = transport.read_data()
    finally:
        transport.cleanup()
    assert out["grid_power"] == 4321, "the stale reply, with the value 99, was skipped"
    assert out["total_energy"] == approx(120000.0)


def test_a_command_that_is_not_a_parameter_is_refused(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    transport: Any = make(monkeypatch, serial_server(protocol="udp"))
    transport._inverter_serial = SERIAL  # pyright: ignore[reportPrivateUsage]
    with pytest.raises(ValueError, match="neither a ping"):
        transport.build_frame(0x000102)
    with pytest.raises(ValueError, match="neither a ping"):
        transport.build_frame(0x1000102)


def test_a_parameter_cannot_be_requested_before_the_serial_number_is_known(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    transport: Any = make(monkeypatch, serial_server(protocol="udp"))
    with pytest.raises(ValueError, match="serial number"):
        transport.build_frame(0x080102)


# --------------------------------------------------------------------------- #
# the registry maps                                                           #
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("protocol", ["danfoss_tlx", "danfoss_slx"])
def test_the_comlynx_maps_are_valid_for_etherlynx(protocol: str) -> None:
    path: Path = REPO / "protocols" / "danfoss" / f"{protocol}.registry_map.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        rows: list[dict[str, str]] = [
            row for row in csv.DictReader(handle) if not row["register"].startswith("#")
        ]
    for row in rows:
        command: int = int(row["register"].split(".")[0], 16)
        assert command == COMMAND_NODE_INFORMATION or (command >> 16) == 8, row[
            "variable_name"
        ]


def test_a_slx_is_read_like_a_tlx_without_pv_inputs_2_and_3(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(
        responder=inverter(SIMULATED), protocol="udp"
    )
    transport: Any = make(monkeypatch, server, protocol_version="danfoss_slx")
    try:
        transport.connect()
        out: dict[str, Any] = transport.read_data()
    finally:
        transport.cleanup()
    assert out["total_energy"] == approx(120000.0) and out["pv1_voltage"] == approx(
        310.5
    )
    assert not [name for name in out if name.startswith(("pv2_", "pv3_"))]


def test_the_web_ui_knows_the_transport() -> None:
    defaults: dict[str, Any] = json.loads(
        (REPO / "classes" / "WebServer" / "transport_defaults.json").read_text(
            encoding="utf-8"
        )
    )
    entry: dict[str, str] = defaults["serial_network_etherlynx"]
    assert entry["$extends"] == "_network_base"
    assert (entry["port"], entry["network_protocol"]) == ("48004", "udp")
    descriptions: dict[str, str] = json.loads(
        (REPO / "classes" / "WebServer" / "setting_descriptions.json").read_text(
            encoding="utf-8"
        )
    )
    for name in ("scan", "scan_address", "scan_timeout"):
        assert descriptions[name], name


# --------------------------------------------------------------------------- #
# the network scan                                                            #
# --------------------------------------------------------------------------- #


def test_a_broadcast_ping_finds_every_inverter_that_answers(
    serial_server: ServerFactory,
) -> None:
    second: str = "004400H0705"
    answers: bytes = ping_response(0) + ping_response(0, second)
    server: FakeSerialServer = serial_server(
        responder=lambda request: answers if request[39] == 1 else None,
        slice_size=HEADER_SIZE,
        protocol="udp",
    )
    assert scan_ethernet(HOST, server.port, 0.5) == [(HOST, SERIAL), (HOST, second)]


def test_the_scan_sends_the_guides_broadcast_ping(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server(
        responder=lambda request: None, protocol="udp"
    )
    assert scan_ethernet(HOST, server.port, 0.1) == []
    assert server.requests == [ping_packet("MPG", 0)]
    assert server.requests[0][37] == 0x28


def test_an_answer_to_something_else_is_not_an_inverter(
    serial_server: ServerFactory,
) -> None:
    server: FakeSerialServer = serial_server(
        responder=lambda request: ping_response(5) + b"junk", protocol="udp"
    )
    assert scan_ethernet(HOST, server.port, 0.2) == []


def test_connecting_with_scan_logs_the_inverters_found(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(
        responder=inverter(SIMULATED), protocol="udp"
    )
    transport: Any = make(
        monkeypatch, server, scan="true", scan_address=HOST, scan_timeout="0.3"
    )
    try:
        assert transport.connect() is True
        assert transport.inverters == [(HOST, SERIAL)]
        assert any(
            f"EtherLynx inverter found: {HOST}, serial {SERIAL}" in str(call.args[0])
            for call in transport._log.info.call_args_list
        )
    finally:
        transport.cleanup()


def test_the_scan_runs_once(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(
        responder=inverter(SIMULATED), protocol="udp"
    )
    transport: Any = make(
        monkeypatch, server, scan="true", scan_address=HOST, scan_timeout="0.2"
    )
    try:
        transport.connect()
        pings: int = sum(1 for request in server.requests if request[39] == 1)
        transport.connect()
        assert sum(1 for request in server.requests if request[39] == 1) == pings + 1, (
            "only the handshake's ping the second time"
        )
    finally:
        transport.cleanup()


def test_nothing_is_scanned_unless_scan_is_set(
    monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory
) -> None:
    server: FakeSerialServer = serial_server(
        responder=inverter(SIMULATED), protocol="udp"
    )
    transport: Any = make(monkeypatch, server)
    try:
        transport.connect()
        assert sum(1 for request in server.requests if request[39] == 1) == 1
        assert transport.inverters == []
    finally:
        transport.cleanup()
