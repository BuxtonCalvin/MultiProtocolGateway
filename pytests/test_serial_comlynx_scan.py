# Description: Tests for the ComLynx network scan: the guide's ping scan of networks, subnets and addresses against a simulated RS485 bus
# File: test_serial_comlynx_scan.py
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
Unit tests for serial_comlynx's network scan (guide chapter 4.3.2.1 and appendix D.1).

A simulated bus answers like the guide's example: a broadcast ping to a network or subnet is answered by every node
in it at once (unreadable when there are several), a ping to one address by that node, and Get Node Information by
the node asked. The transport runs through its real HDLC client and a fake serial port.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import pytest
from conftest import approx
from serial_support import FakePort
from test_serial_comlynx import MASTER, content_of, make, message, wire

from classes.transports import serial_comlynx as serial_comlynx_module
from classes.transports.serial_comlynx import comlynx_node

Address = tuple[int, int, int]
Nodes = dict[Address, tuple[str, str]]

GARBLE: bytes = b"\x7e\x01\x02\x03\x04\x05\x06\x07\x08\x7e"
""" what the master sees when two nodes answer at the same time: bytes with no valid checksum """

TWO_NODES: Nodes = {
    (1, 1, 4): ("A0020000204", "002200H0705"),
    (1, 1, 9): ("A0020000204", "004400H0705"),
}
ONE_NODE: Nodes = {(1, 2, 3): ("A0020000303", "123400H2106")}


def node_bytes(address: Address) -> bytes:
    return bytes([(address[0] << 4) | address[1], address[2]])


def information(address: Address, nodes: Nodes) -> bytes:
    product, serial = nodes[address]
    return message(
        node_bytes(address),
        MASTER,
        0x93,
        product.rjust(11).encode()
        + b"\x00"
        + serial.rjust(11).encode()
        + b"\x00"
        + bytes([address[0], address[1], address[2], 0, 0]),
    )


def bus(
    nodes: Nodes,
    parameters: dict[int, bytes] | None = None,
    *,
    silent_information: bool = False,
) -> Callable[[bytes], bytes | None]:
    """A bus with these nodes on it; every node answers a parameter request with `parameters`."""
    values: dict[int, bytes] = parameters or {}

    def members(destination: bytes) -> list[Address]:
        network, subnet, address = (
            destination[0] >> 4,
            destination[0] & 0xF,
            destination[1],
        )
        return [
            node
            for node in nodes
            if node[0] == network
            and (subnet == 0xF or node[1] == subnet)
            and (address == 0xFF or node[2] == address)
        ]

    def respond(written: bytes) -> bytes | None:
        request: bytes = content_of(written)
        destination: bytes = request[4:6]
        found: list[Address] = members(destination)
        if not found:
            return None
        if len(found) > 1:
            return GARBLE
        node: Address = found[0]
        kind: int = request[7]
        if kind == 0x15:
            return wire(message(node_bytes(node), MASTER, 0x95, b""))
        if kind == 0x13:
            return None if silent_information else wire(information(node, nodes))
        if kind == 0x01:
            command: int = (request[9] << 16) | (request[11] << 8) | request[12]
            value: bytes | None = values.get(command)
            flags: int = 0x40 | 0x07 if value is not None else 0x40 | 0x20
            data: bytes = bytes(
                [
                    0xC8,
                    0x0D,
                    (command >> 16) << 4,
                    (command >> 8) & 0xFF,
                    command & 0xFF,
                    flags,
                ]
            ) + (value or bytes(4))
            return wire(message(node_bytes(node), MASTER, 0x01, data))
        return None

    return respond


@pytest.fixture(autouse=True)
def short_scan(monkeypatch: pytest.MonkeyPatch) -> None:
    """The scan visits 255 addresses of every subnet that answers; ten keep the tests quick (one test uses all of them)."""
    monkeypatch.setattr(serial_comlynx_module, "ADDRESSES", range(0, 10))


def scanner(
    monkeypatch: pytest.MonkeyPatch,
    nodes: Nodes,
    parameters: dict[int, bytes] | None = None,
    **values: Any,
) -> tuple[Any, FakePort]:
    port: FakePort = FakePort(responder=bus(nodes, parameters))
    merged: dict[str, Any] = {"scan": True, "scan_timeout": "0.004", **values}
    return make(monkeypatch, port, **merged), port


def destinations(port: FakePort, kind: int) -> list[bytes]:
    """The destination of every message of a type that the transport wrote."""
    return [
        content_of(frame)[4:6] for frame in port.written if content_of(frame)[7] == kind
    ]


# --------------------------------------------------------------------------- #
# the scan                                                                    #
# --------------------------------------------------------------------------- #


def test_the_scan_finds_every_node_and_reads_its_information(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport, _ = scanner(monkeypatch, TWO_NODES)
    assert transport.scan_network() == [
        comlynx_node(1, 1, 4, "A0020000204", "002200H0705"),
        comlynx_node(1, 1, 9, "A0020000204", "004400H0705"),
    ]


def test_the_scan_follows_the_guides_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    transport, port = scanner(monkeypatch, TWO_NODES)
    transport.connect()
    pings: list[bytes] = destinations(port, 0x15)
    scanned: list[bytes] = pings[
        :-1
    ]  # the last ping is the handshake's, to the configured node

    # step 1: a broadcast ping to every network, 1 to 14
    assert [ping for ping in scanned if ping[1] == 0xFF and ping[0] & 0xF == 0xF] == [
        bytes([(network << 4) | 0xF, 0xFF]) for network in range(1, 15)
    ]
    # steps 2 and 4: every subnet of a network that answered
    assert [ping for ping in scanned if ping[1] == 0xFF and ping[0] & 0xF != 0xF] == [
        bytes([0x10 | subnet, 0xFF]) for subnet in range(15)
    ]
    # step 3: every address of the one subnet that answered, then Get Node Information from the two that did
    assert [ping[1] for ping in scanned if ping[1] != 0xFF] == list(range(10))
    assert destinations(port, 0x13) == [bytes([0x11, 4]), bytes([0x11, 9])]


def test_the_whole_address_range_is_visited(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(serial_comlynx_module, "ADDRESSES", range(0, 255))
    transport, port = scanner(monkeypatch, ONE_NODE, scan_timeout="0.0005")
    transport.scan_network()
    assert [
        ping[1]
        for ping in destinations(port, 0x15)
        if ping[0] == 0x12 and ping[1] != 0xFF
    ] == list(range(255))


def test_a_node_that_answers_a_ping_but_not_information_is_still_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port: FakePort = FakePort(responder=bus(ONE_NODE, silent_information=True))
    transport: Any = make(monkeypatch, port, scan=True, scan_timeout="0.004")
    assert transport.scan_network() == [comlynx_node(1, 2, 3, "", "")]


def test_a_node_is_found_at_any_network_subnet_and_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    nodes: Nodes = {(14, 14, 7): ("195N1040", "645100P3608")}
    transport, _ = scanner(monkeypatch, nodes)
    assert transport.scan_network() == [
        comlynx_node(14, 14, 7, "195N1040", "645100P3608")
    ]


def test_an_empty_bus_finds_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    transport, port = scanner(monkeypatch, {})
    assert transport.scan_network() == []
    assert len(port.written) == 14, "one broadcast ping per network and nothing more"


def test_a_ping_answered_by_a_different_node_is_not_taken_for_the_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def liar(written: bytes) -> bytes | None:
        request: bytes = content_of(written)
        if request[4:6] == bytes([0x12, 0xFF]) or request[4:6] == bytes([0x1F, 0xFF]):
            return wire(message(bytes([0x12, 3]), MASTER, 0x95, b""))
        if request[7] == 0x15 and request[5] != 0xFF:
            return wire(
                message(bytes([0x12, 3]), MASTER, 0x95, b"")
            )  # always node 3, whoever was asked
        return None

    transport: Any = make(
        monkeypatch, FakePort(responder=liar), scan=True, scan_timeout="0.004"
    )
    nodes: list[comlynx_node] = transport.scan_network()
    assert [node.address for node in nodes] == [3]


# --------------------------------------------------------------------------- #
# what connecting does with the result                                        #
# --------------------------------------------------------------------------- #


def test_the_configured_node_is_kept_when_the_scan_finds_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport, _ = scanner(monkeypatch, TWO_NODES, network=1, subnet=1, address=9)
    assert transport.connect() is True
    assert (transport.network, transport.subnet, transport.address) == (1, 1, 9)
    assert len(transport.nodes) == 2
    logged: str = " | ".join(
        str(call.args[0]) for call in transport._log.info.call_args_list
    )
    assert "1.1.4 (product A0020000204, serial 002200H0705)" in logged
    assert "1.1.9 (product A0020000204, serial 004400H0705)" in logged
    transport._log.warning.assert_not_called()


def test_the_only_node_found_is_used_when_the_configured_one_is_not_there(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    values: dict[int, bytes] = {0x040102: bytes.fromhex("000E2707")}
    transport, port = scanner(
        monkeypatch, ONE_NODE, values, network=1, subnet=0, address=200
    )
    assert transport.connect() is True
    assert (transport.network, transport.subnet, transport.address) == (1, 2, 3)
    assert transport.addresses == [3]
    assert "did not answer; using the only node found, 1.2.3" in str(
        transport._log.warning.call_args.args[0]
    )
    assert destinations(port, 0x15)[-1] == bytes([0x12, 3]), (
        "the handshake pings the node the scan found"
    )


def test_several_nodes_and_none_of_them_the_configured_one_changes_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport, _ = scanner(monkeypatch, TWO_NODES, network=1, subnet=1, address=200)
    assert transport.connect() is False
    assert (transport.network, transport.subnet, transport.address) == (1, 1, 200)
    assert "2 other nodes did" in str(transport._log.warning.call_args.args[0])


def test_an_adopted_node_is_read_like_a_configured_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    values: dict[int, bytes] = {0x080102: bytes.fromhex("000E2707")}
    nodes: Nodes = {(1, 2, 3): ("A0020000303", "123400H2106")}
    nodes_on_bus: Nodes = {
        (8, 8, 8): ("A0020000303", "123400H2106")
    }  # a bus that has a different node than the configured one
    transport: Any = make(
        monkeypatch,
        FakePort(responder=bus(nodes_on_bus, {0x080102: values[0x080102]})),
        scan=True,
        scan_timeout="0.004",
    )
    transport.connect()
    assert (transport.network, transport.subnet, transport.address) == (8, 8, 8)
    assert transport.read_data()["total_energy"] == approx(120000.0)
    assert nodes


# --------------------------------------------------------------------------- #
# when it scans                                                               #
# --------------------------------------------------------------------------- #


def test_nothing_is_scanned_unless_scan_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    port: FakePort = FakePort(responder=bus(ONE_NODE))
    transport: Any = make(monkeypatch, port)
    assert transport.connect() is True
    assert len(port.written) == 2, "a ping and Get Node Information"


def test_a_scan_that_found_nothing_waits_before_it_is_repeated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport, port = scanner(monkeypatch, {})
    assert transport.connect() is False
    scan_requests: int = len(port.written)
    assert scan_requests == 15, "14 scan pings and the handshake's"
    assert transport._next_scan > time.monotonic()

    assert transport.connect() is False
    assert len(port.written) == scan_requests + 1, (
        "only the handshake's ping the second time"
    )

    transport._next_scan = 0.0
    assert transport.connect() is False
    assert len(port.written) == 2 * scan_requests + 1, (
        "scanned again once the wait is over"
    )


def test_a_scan_that_found_nodes_is_not_repeated_on_reconnection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport, port = scanner(monkeypatch, ONE_NODE, network=1, subnet=2, address=3)
    transport.connect()
    first: int = len(port.written)
    transport.connect()
    assert len(port.written) - first == 2, "a ping and Get Node Information, no scan"


def test_the_scan_timeout_must_be_positive(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError, match="scan_timeout"):
        make(monkeypatch, scan_timeout="0")


def test_the_scan_leaves_the_port_timeout_as_it_was(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport, _ = scanner(monkeypatch, ONE_NODE, timeout="0.05")
    transport.scan_network()
    assert transport.client.timeout == 0.05
