# Description: Tests for the serial_network family: the socket client against a real loopback serial server, and the transport's settings, reconnection and sharing
# File: test_serial_network.py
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
Unit tests for classes.transports.serial_network.

A fake serial server (network_support.FakeSerialServer) on a loopback socket stands in for the Wi-Fi or Ethernet
module: the real client, its sockets and its frame reassembly all run, against a device that answers requests in
slices of a chosen size. The JBD transport is used as the concrete protocol because its frames come from the
manufacturer's document.
"""

from __future__ import annotations

import socket
import threading
import time
from typing import Any

import pytest
from conftest import DummySettings
from network_support import (
    HOST,
    FakeSerialServer,
    ServerFactory,
    install_network_layer,
    make_transport,
)

from classes.transports.serial_network import (
    NETWORK_PROTOCOLS,
    serial_network,
    serial_network_client,
)
from classes.transports.serial_network_jbd import serial_network_jbd
from classes.transports.serial_network_pace import serial_network_pace

REQUEST_03: bytes = bytes.fromhex("DDA50300FFFD77")
REQUEST_04: bytes = bytes.fromhex("DDA50400FFFC77")
REQUEST_05: bytes = bytes.fromhex("DDA50500FFFB77")
NARRATIVE_03: bytes = bytes.fromhex("DD03001F19DFF8240DA50FA00002249100000000000012570311040B980BA90B960B97F89A77")
NARRATIVE_04: bytes = bytes.fromhex("DD0400220EC80EC80ECB0ECF0ECA0EC70ECA0ECD0EC90ECA0ECB0ECB0EC80ECC0EC80EC90EC9F18777")
RESPONSE_05: bytes = bytes.fromhex("DD05000A30313233343536373839FDE977")
REPLIES: dict[bytes, bytes] = {REQUEST_03: NARRATIVE_03, REQUEST_04: NARRATIVE_04, REQUEST_05: RESPONSE_05}

ENTER_FACTORY_FRAME: bytes = bytes.fromhex("DD5A00025678FF3077")
EXIT_FACTORY_FRAME: bytes = bytes.fromhex("DD5A01020000FFFD77")
EEPROM_COMMANDS: list[int] = [*range(0x10, 0x46), 0xA0, 0xA1, 0xA2]

def _jbd_frame(command: int, data: bytes, status: int = 0) -> bytes:
    body: bytes = bytes([status, len(data)]) + data
    return bytes([0xDD, command]) + body + ((0x10000 - sum(body)) & 0xFFFF).to_bytes(2, "big") + b"\x77"

def _pack_reply(request: bytes) -> bytes | None:
    if request == ENTER_FACTORY_FRAME:
        return _jbd_frame(0x00, b"")
    if request == EXIT_FACTORY_FRAME:
        return _jbd_frame(0x01, b"")
    if request in REPLIES:
        return REPLIES[request]
    cmd: int = request[2]
    if cmd in EEPROM_COMMANDS:
        return _jbd_frame(cmd, b"JBD48200000" if cmd in (0xA0, 0xA1, 0xA2) else (0).to_bytes(2, "big"))
    return None



def jbd(monkeypatch: pytest.MonkeyPatch, server: FakeSerialServer, **values: Any) -> Any:
    return make_transport(serial_network_jbd, monkeypatch, server, protocol_version="jbd_bms", **values)


def line_finder(buffer: bytearray) -> bytes | None:
    """A frame finder for the client tests: frames end in a newline."""
    end: int = buffer.find(b"\n")
    if end < 0:
        return None
    frame: bytes = bytes(buffer[:end + 1])
    del buffer[:end + 1]
    return frame


def free_port() -> int:
    """A TCP port nothing is listening on."""
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return int(probe.getsockname()[1])


def connected_client(server: FakeSerialServer, timeout: float = 3.0) -> serial_network_client:
    """A client on the server. The timeout is generous because a test that expects a frame must not lose to a slow thread; a test that expects silence asks for a short one."""
    client: serial_network_client = serial_network_client(HOST, server.port, server.protocol, line_finder)
    client.timeout = timeout
    client.connect_timeout = 1.0
    client.connect()
    return client


# --------------------------------------------------------------------------- #
# the client                                                                  #
# --------------------------------------------------------------------------- #

def test_a_frame_split_across_segments_is_read_whole(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    client: serial_network_client = connected_client(server)
    try:
        for piece in (b"hel", b"lo wor", b"ld\n"):
            server.send(piece)
            time.sleep(0.01)
        assert client.read(reset_buffer=False) == b"hello world\n"
    finally:
        client.close()


def test_a_partial_frame_times_out_and_is_kept_for_the_rest(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    client: serial_network_client = connected_client(server, timeout=0.3)
    try:
        server.send(b"half")
        assert client.read(reset_buffer=False) is None
        server.send(b" done\n")
        assert client.read(reset_buffer=False) == b"half done\n"
    finally:
        client.close()


def test_two_frames_in_one_segment_are_two_reads(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    client: serial_network_client = connected_client(server)
    try:
        server.send(b"one\ntwo\n")
        assert client.read(reset_buffer=False) == b"one\n"
        assert client.read(reset_buffer=False) == b"two\n"
    finally:
        client.close()


def test_frames_can_be_asked_for_together(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    client: serial_network_client = connected_client(server)
    try:
        server.send(b"one\ntwo\n")
        assert client.read(reset_buffer=False, frames=2) == [b"one\n", b"two\n"]
    finally:
        client.close()


def test_a_listening_read_discards_what_arrived_before_it(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    client: serial_network_client = connected_client(server, timeout=0.3)
    try:
        server.send(b"stale\n")
        time.sleep(0.05)
        assert client.read(reset_buffer=True) is None
    finally:
        client.close()


def test_a_listening_read_hears_what_arrives_while_it_waits(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    client: serial_network_client = connected_client(server, timeout=2.0)
    try:
        threading.Timer(0.05, server.send, args=(b"fresh\n",)).start()
        assert client.read(reset_buffer=True) == b"fresh\n"
    finally:
        client.close()


def test_a_reply_that_arrives_before_read_is_not_discarded(serial_server: ServerFactory) -> None:
    """The device can answer while write() is still returning; read(reset_buffer=True) must keep the reply."""
    server: FakeSerialServer = serial_server(responder=lambda request: b"reply\n")
    client: serial_network_client = connected_client(server)
    try:
        client.write(b"request")
        time.sleep(0.05)
        assert client.read(reset_buffer=True) == b"reply\n"
    finally:
        client.close()


def test_a_write_discards_what_arrived_before_it(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    client: serial_network_client = connected_client(server, timeout=0.3)
    try:
        server.send(b"stale\n")
        time.sleep(0.05)
        client.write(b"request")
        assert client.read() is None
        assert server.requests == [b"request"]
    finally:
        client.close()


def test_a_reader_is_woken_by_data_from_the_device(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    client: serial_network_client = connected_client(server, timeout=2.0)
    try:
        threading.Timer(0.05, server.send, args=(b"late\n",)).start()
        started: float = time.monotonic()
        assert client.read(reset_buffer=False) == b"late\n"
        assert time.monotonic() - started < 1.5, "returned on arrival, not at the timeout"
    finally:
        client.close()


def test_a_device_that_closes_while_waited_on_raises_oserror(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    client: serial_network_client = connected_client(server, timeout=2.0)
    try:
        threading.Timer(0.05, server.drop).start()
        with pytest.raises(OSError, match="closed the connection"):
            client.read(reset_buffer=False)
        assert not client.is_connected
    finally:
        client.close()


def test_a_connection_closed_while_idle_is_made_again_by_the_next_write(serial_server: ServerFactory) -> None:
    """Serial servers close an idle connection; the request that follows must not be lost to it."""
    server: FakeSerialServer = serial_server(responder=lambda request: b"reply\n")
    client: serial_network_client = connected_client(server)
    try:
        server.drop()
        time.sleep(0.05)
        client.write(b"request")
        assert client.read() == b"reply\n"
        assert server.connections == 2
    finally:
        client.close()


def test_a_listening_read_on_a_closed_connection_raises_oserror(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    client: serial_network_client = connected_client(server)
    try:
        server.drop()
        time.sleep(0.05)
        with pytest.raises(OSError, match="closed the connection"):
            client.read(reset_buffer=True)
        assert not client.is_connected
    finally:
        client.close()


def test_writing_to_a_device_that_is_not_connected_raises_oserror() -> None:
    client: serial_network_client = serial_network_client(HOST, 1, "tcp", line_finder)
    with pytest.raises(OSError, match="not connected"):
        client.write(b"x")
    with pytest.raises(OSError, match="not connected"):
        client.read()


def test_a_device_that_streams_cannot_grow_the_buffer_without_end(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    client: serial_network_client = connected_client(server, timeout=0.5)
    try:
        for _ in range(100):
            server.send(b"x" * 200)  # no newline, so the finder never takes anything
        assert client.read(reset_buffer=False) is None
        assert len(client._buffer) == client.MAX_BUFFER
    finally:
        client.close()


def test_a_device_that_cannot_be_reached_raises_oserror() -> None:
    client: serial_network_client = serial_network_client(HOST, free_port(), "tcp", line_finder)
    client.connect_timeout = 1.0
    with pytest.raises(OSError, match="Cannot reach"):
        client.connect()
    assert not client.is_connected


def test_a_host_name_that_is_not_valid_raises_oserror() -> None:
    client: serial_network_client = serial_network_client("a" * 70, 8899, "tcp", line_finder)
    with pytest.raises(OSError, match="Cannot reach"):
        client.connect()


def test_close_can_be_called_twice_and_before_connecting(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    client: serial_network_client = serial_network_client(HOST, server.port, "tcp", line_finder)
    client.close()
    client.connect()
    assert client.is_connected
    client.close()
    client.close()
    assert not client.is_connected


def test_connecting_twice_keeps_one_connection(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    client: serial_network_client = connected_client(server)
    try:
        assert client.connect()
        assert server.settled_connections(1) == 1
    finally:
        client.close()


def test_a_tcp_link_sends_small_requests_at_once_and_probes_a_silent_device(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    client: serial_network_client = connected_client(server)
    try:
        sock: socket.socket | None = client._socket
        assert sock is not None
        assert sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY)
        assert sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE)
    finally:
        client.close()


def test_the_endpoint_of_an_ipv6_device_is_bracketed() -> None:
    assert serial_network_client("fe80::1", 8899, "tcp", line_finder).endpoint == "[fe80::1]:8899"
    assert serial_network_client("192.168.1.50", 8899, "tcp", line_finder).endpoint == "192.168.1.50:8899"


# --------------------------------------------------------------------------- #
# UDP                                                                         #
# --------------------------------------------------------------------------- #

def test_a_udp_exchange(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server(responder=lambda request: b"reply\n", protocol="udp")
    client: serial_network_client = connected_client(server)
    try:
        client.write(b"request")
        assert client.read() == b"reply\n"
        assert server.requests == [b"request"]
    finally:
        client.close()


def test_a_udp_reply_in_two_datagrams_is_one_frame(serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server(responder=lambda request: b"split reply\n", slice_size=5, protocol="udp")
    client: serial_network_client = connected_client(server)
    try:
        client.write(b"request")
        assert client.read() == b"split reply\n"
    finally:
        client.close()


def test_a_udp_transport_reads_a_pack(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server(responder=REPLIES.get, protocol="udp")
    transport: Any = jbd(monkeypatch, server)
    try:
        assert transport.connect()
        assert transport.read_data()["cell_count"] == 17
        assert transport.port == f"{HOST}:{server.port}"
    finally:
        transport.cleanup()


# --------------------------------------------------------------------------- #
# the transport                                                               #
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("size", [1, 5, 20, 512])
def test_replies_are_reassembled_whatever_the_slice_size(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory, size: int) -> None:
    transport: Any = jbd(monkeypatch, serial_server(responder=REPLIES.get, slice_size=size))
    try:
        assert transport.connect()
        data: dict[str, Any] = transport.read_data()
        assert data["cell_count"] == 17
        assert data["state_of_charge"] == 87
    finally:
        transport.cleanup()


def test_a_frame_the_pack_pushed_unasked_is_ignored(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    transport: Any = jbd(monkeypatch, serial_server(responder=_pack_reply, pushed=RESPONSE_05))
    try:
        transport.connect()
        assert transport.read_data()["state_of_charge"] == 87
    finally:
        transport.cleanup()


def test_noise_before_a_frame_is_skipped(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    def noisy_reply(request: bytes) -> bytes | None:
        reply: bytes | None = REPLIES.get(request)
        return b"\x00AT\r\n" + reply if reply is not None else None

    transport: Any = jbd(monkeypatch, serial_server(responder=noisy_reply))
    try:
        transport.connect()
        assert transport.read_data()["cell_count"] == 17
    finally:
        transport.cleanup()


def test_a_device_that_is_not_reachable_does_not_connect_and_does_not_raise(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    transport: Any = jbd(monkeypatch, serial_server(), port=str(free_port()))
    try:
        assert not transport.connect()
        assert not transport.connected
        assert transport.read_data() == {}
    finally:
        transport.cleanup()


def test_a_device_that_appears_later_is_picked_up(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    port: int = free_port()
    transport: Any = jbd(monkeypatch, serial_server(), port=str(port))
    try:
        assert transport.read_data() == {}
        serial_server(responder=REPLIES.get, port=port)
        assert transport.read_data()["cell_count"] == 17
    finally:
        transport.cleanup()


def test_a_connection_the_server_closed_while_idle_costs_no_cycle(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server(responder=REPLIES.get)
    transport: Any = jbd(monkeypatch, server)
    try:
        transport.connect()
        assert transport.read_data()["cell_count"] == 17

        server.drop()
        time.sleep(0.05)
        assert transport.read_data()["cell_count"] == 17
        assert server.connections == 2, "the link was rebuilt"
    finally:
        transport.cleanup()


def test_a_connection_lost_mid_request_marks_the_transport_disconnected_and_is_recovered(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    """The device takes the request and then the connection goes away; the next cycle reconnects."""
    state: dict[str, bool] = {"fail": True}

    def responder(request: bytes) -> bytes | None:
        if state["fail"]:
            server.drop()
            return None
        return REPLIES.get(request)

    server: FakeSerialServer = serial_server(responder=responder)
    transport: Any = jbd(monkeypatch, server)
    try:
        transport.connect()
        assert transport.read_data() == {}
        assert not transport.connected

        state["fail"] = False
        assert transport.read_data()["cell_count"] == 17
        assert transport.connected
        assert server.connections >= 2
    finally:
        transport.cleanup()


def test_an_unanswered_request_is_a_timeout_not_a_crash(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    transport: Any = jbd(monkeypatch, serial_server(responder=lambda request: None), timeout="0.3")
    try:
        transport.connect()
        assert transport.read_data() == {}
    finally:
        transport.cleanup()


def test_cleanup_closes_the_connection_and_evicts_the_client(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    transport: Any = jbd(monkeypatch, serial_server(responder=REPLIES.get))
    transport.connect()
    client: serial_network_client = transport.client
    assert client.is_connected
    assert serial_network.clients

    transport.cleanup()
    assert not client.is_connected
    assert not serial_network.clients
    with pytest.raises(RuntimeError, match="not opened"):
        _ = transport.client


def test_a_cleaned_up_transport_can_be_replaced_by_a_new_one(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    """A web UI reload builds new transports for the same device; they must open it afresh, not reuse the closed client."""
    server: FakeSerialServer = serial_server(responder=REPLIES.get)
    first: Any = jbd(monkeypatch, server)
    first.connect()
    first.cleanup()

    second: Any = serial_network_jbd(DummySettings(host=HOST, port=str(server.port), protocol_version="jbd_bms", timeout="3"))  # type: ignore[arg-type]
    try:
        assert second.connect()
        assert second.read_data()["cell_count"] == 17
    finally:
        second.cleanup()


# --------------------------------------------------------------------------- #
# settings                                                                    #
# --------------------------------------------------------------------------- #

def test_the_target_is_the_host_and_port(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    transport: Any = jbd(monkeypatch, serial_server(), host=" 192.168.1.50 ", port="4196")
    assert transport.port == "192.168.1.50:4196"
    assert transport.scrape_target == "192.168.1.50:4196:jbd_bms:0"


def test_the_port_defaults_to_the_common_module_default(monkeypatch: pytest.MonkeyPatch) -> None:
    install_network_layer(monkeypatch)
    transport: Any = serial_network_jbd(DummySettings(host="192.168.1.50", protocol_version="jbd_bms"))  # type: ignore[arg-type]
    assert transport.port == "192.168.1.50:8899"


def test_an_ipv6_host_is_bracketed(monkeypatch: pytest.MonkeyPatch) -> None:
    install_network_layer(monkeypatch)
    transport: Any = serial_network_jbd(DummySettings(host="fe80::1", port="8899", protocol_version="jbd_bms"))  # type: ignore[arg-type]
    assert transport.port == "[fe80::1]:8899"


@pytest.mark.parametrize("host", ["", "   "])
def test_a_missing_host_is_refused(monkeypatch: pytest.MonkeyPatch, host: str) -> None:
    install_network_layer(monkeypatch)
    with pytest.raises(ValueError, match="host"):
        serial_network_jbd(DummySettings(host=host, protocol_version="jbd_bms"))  # type: ignore[arg-type]


def test_a_config_with_no_host_at_all_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    install_network_layer(monkeypatch)
    with pytest.raises(ValueError, match="host"):
        serial_network_jbd(DummySettings(port="8899", protocol_version="jbd_bms"))  # type: ignore[arg-type]


@pytest.mark.parametrize("port", ["", "abc", "0", "65536", "-1", "/dev/ttyUSB0", "88.99"])
def test_a_port_that_is_not_a_network_port_is_refused(monkeypatch: pytest.MonkeyPatch, port: str) -> None:
    """A leftover serial port path in the setting is the likeliest mistake, so it gets a clear message."""
    install_network_layer(monkeypatch)
    with pytest.raises(ValueError, match="port"):
        serial_network_jbd(DummySettings(host="192.168.1.50", port=port, protocol_version="jbd_bms"))  # type: ignore[arg-type]


@pytest.mark.parametrize("value", ["", "tls", "serial"])
def test_a_network_protocol_that_is_not_tcp_or_udp_is_refused(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    install_network_layer(monkeypatch)
    with pytest.raises(ValueError, match="network_protocol"):
        serial_network_jbd(DummySettings(host="192.168.1.50", network_protocol=value, protocol_version="jbd_bms"))  # type: ignore[arg-type]


def test_the_network_protocol_is_not_case_sensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    install_network_layer(monkeypatch)
    transport: Any = serial_network_jbd(DummySettings(host="192.168.1.50", network_protocol=" UDP ", protocol_version="jbd_bms"))  # type: ignore[arg-type]
    assert transport._network_protocol == "udp"
    assert set(NETWORK_PROTOCOLS) == {"tcp", "udp"}


@pytest.mark.parametrize(("name", "value"), [("timeout", "0"), ("timeout", "-1"), ("connect_timeout", "0")])
def test_a_timeout_that_is_not_positive_is_refused(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    install_network_layer(monkeypatch)
    with pytest.raises(ValueError, match="timeout"):
        serial_network_jbd(DummySettings(**{"host": "192.168.1.50", "protocol_version": "jbd_bms", name: value}))  # type: ignore[arg-type]


def test_the_timeouts_reach_the_client(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    transport: Any = jbd(monkeypatch, serial_server(), timeout="7", connect_timeout="3")
    try:
        transport.connect()
        client: serial_network_client = transport.client
        assert (client.timeout, client.connect_timeout) == (7.0, 3.0)
        assert transport._client_timeout() == 7.0
    finally:
        transport.cleanup()


def test_the_serial_settings_of_a_wired_port_are_not_needed(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    """Baud rate and parity are set on the serial server's module, so a config does not have to carry them."""
    transport: Any = jbd(monkeypatch, serial_server(responder=REPLIES.get))
    try:
        assert transport.connect()
        assert transport.read_data()["cell_count"] == 17
    finally:
        transport.cleanup()


def test_a_transport_does_not_open_the_network_when_it_is_constructed(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server()
    transport: Any = jbd(monkeypatch, server)
    assert server.settled_connections(0, settle=0.2) == 0
    assert not transport.connected


# --------------------------------------------------------------------------- #
# sharing a device                                                            #
# --------------------------------------------------------------------------- #

def test_two_sections_for_one_device_share_one_client(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server(responder=REPLIES.get)
    first: Any = jbd(monkeypatch, server)
    second: Any = serial_network_jbd(DummySettings(host=HOST, port=str(server.port), protocol_version="jbd_bms", timeout="0.3"))  # type: ignore[arg-type]
    try:
        assert first.connect()
        assert second.connect()
        assert second.client is first.client
        assert server.settled_connections(1) == 1
    finally:
        first.cleanup()
        second.cleanup()


def test_a_different_protocol_cannot_share_a_device(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server(responder=REPLIES.get)
    first: Any = jbd(monkeypatch, server)
    clash: Any = serial_network_pace(DummySettings(host=HOST, port=str(server.port), protocol_version="paceex_bms", timeout="0.3"))  # type: ignore[arg-type]
    try:
        assert first.connect()
        assert not clash.connect()
    finally:
        first.cleanup()


def test_tcp_and_udp_to_the_same_port_are_two_clients(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    server: FakeSerialServer = serial_server(responder=REPLIES.get)
    tcp: Any = jbd(monkeypatch, server)
    udp: Any = serial_network_jbd(DummySettings(host=HOST, port=str(server.port), network_protocol="udp", protocol_version="jbd_bms", timeout="0.3"))  # type: ignore[arg-type]
    assert tcp._client_key != udp._client_key
    assert tcp.scrape_target == udp.scrape_target, "one device, so the gateway still groups the sections"


def test_sections_on_different_ports_are_different_devices(monkeypatch: pytest.MonkeyPatch, serial_server: ServerFactory) -> None:
    first: Any = jbd(monkeypatch, serial_server())
    second: Any = serial_network_jbd(DummySettings(host=HOST, port="9", protocol_version="jbd_bms"))  # type: ignore[arg-type]
    assert first.scrape_target != second.scrape_target
