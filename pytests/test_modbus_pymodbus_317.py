# Description: Modbus transport behavior that depends on pymodbus 3.17, checked against a local TCP server.
# File: test_modbus_pymodbus_317.py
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
Since pymodbus 3.17 the sync TCP client runs the async client on a private thread and has no socket of its own.

These tests use a real client and a small local server, because a mocked client cannot show what changed:
a startup banner can no longer be drained from the socket, and closing the client while another thread is
waiting on it leaves that thread blocked, so the transport must hold the port lock around both.
"""

# These tests build a transport without its settings and reach into its client.
# pyright: strict, reportPrivateUsage=false

from __future__ import annotations

import socket
import struct
import threading
import time
from collections.abc import Generator
from contextlib import contextmanager
from unittest.mock import MagicMock

import pytest
from pymodbus.client import ModbusTcpClient

from classes.protocol_settings import Registry_Type
from classes.transports.modbus_base import ModbusResponseLike, modbus_base
from classes.transports.modbus_tcp import modbus_tcp

VALUE: int = 42


def _serve(connection: socket.socket, banner: bytes, exception: bool, delay: float) -> None:
    """Answer each read request with one register, or with exception code 2."""
    with connection:
        try:
            if banner:
                connection.sendall(banner)
            while request := connection.recv(260):
                time.sleep(delay)
                transaction, unit, function = request[:2], request[6], request[7]
                pdu: bytes = struct.pack(">BBB", unit, function | 0x80, 2) if exception else struct.pack(">BBBH", unit, function, 2, VALUE)
                connection.sendall(transaction + struct.pack(">HH", 0, len(pdu)) + pdu)
        except OSError:
            return


@contextmanager
def _server(*, banner: bytes = b"", exception: bool = False, delay: float = 0.0) -> Generator[int]:
    """Run a one-connection-per-thread server and yield its port."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()

    def accept() -> None:
        while True:
            try:
                connection, _ = listener.accept()
            except OSError:
                return
            threading.Thread(target=_serve, args=(connection, banner, exception, delay), daemon=True).start()

    threading.Thread(target=accept, daemon=True).start()
    try:
        yield listener.getsockname()[1]
    finally:
        listener.close()


def _transport(port: int) -> modbus_tcp:
    """Return a TCP transport around a real client, without the settings it is normally built from."""
    transport = modbus_tcp.__new__(modbus_tcp)
    transport.host = "127.0.0.1"
    transport.port = port
    transport.transport_name = "transport.test"
    transport._log = MagicMock()
    transport._slave_id = "1"
    transport.client = ModbusTcpClient("127.0.0.1", port=port, timeout=2, retries=1)
    return transport


def _read(transport: modbus_tcp) -> ModbusResponseLike | None:
    return transport.read_registers(0, registry_type=Registry_Type.HOLDING)


def test_read_returns_registers() -> None:
    with _server() as port:
        transport = _transport(port)
        assert transport.client is not None
        assert transport.client.connect()
        try:
            response = _read(transport)
            assert response is not None
            assert getattr(response, "registers") == [VALUE]
        finally:
            transport.client.close()


def test_exception_response_is_reported_as_no_data() -> None:
    with _server(exception=True) as port:
        transport = _transport(port)
        assert transport.client is not None
        assert transport.client.connect()
        try:
            assert _read(transport) is None
            # The server answers with exception code 2 to function 3 (whose own number would read as ILLEGAL_VALUE).
            message: str = str(getattr(transport._log, "error").call_args.args[0])
            assert "Read Holding Registers failed with ILLEGAL_ADDRESS" in message
        finally:
            transport.client.close()


def test_startup_banner_is_discarded_after_the_settle_wait() -> None:
    with _server(banner=b"WAVESHARE-ANNOUNCE-28cdc1") as port:
        transport = _transport(port)
        assert transport.client is not None
        assert transport.client.connect()
        try:
            transport._drain_connection_priming_bytes()
            response = _read(transport)
            assert response is not None
            assert getattr(response, "registers") == [VALUE]
        finally:
            transport.client.close()


def test_reconnecting_a_shared_client_waits_for_the_read_in_flight(monkeypatch: pytest.MonkeyPatch) -> None:
    def base_connect(_self: modbus_base) -> None:
        """Stand in for the device detection that needs a full transport."""

    monkeypatch.setattr(modbus_base, "connect", base_connect)
    monkeypatch.setattr(modbus_tcp, "connected", False, raising=False)
    with _server(delay=0.5) as port:
        reading, reconnecting = _transport(port), _transport(port)
        assert reading.client is not None
        reconnecting.client = reading.client
        assert reading.client.connect()
        results: list[ModbusResponseLike | None] = []
        reader = threading.Thread(target=lambda: results.append(_read(reading)), daemon=True)
        reader.start()
        time.sleep(0.1)
        try:
            assert reconnecting.connect()
            reader.join(timeout=5)
            assert not reader.is_alive(), "the read never returned"
            assert results[0] is not None
        finally:
            reading.client.close()


def test_connection_dropped_mid_request_marks_the_transport_disconnected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(modbus_tcp, "connected", True, raising=False)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()

    def drop() -> None:
        connection, _ = listener.accept()
        with connection:
            connection.recv(260)

    threading.Thread(target=drop, daemon=True).start()
    port: int = listener.getsockname()[1]
    transport = _transport(port)
    transport.client = ModbusTcpClient("127.0.0.1", port=port, timeout=0.2, retries=0)
    try:
        assert transport.client.connect()
        assert _read(transport) is None
        assert not transport.connected
    finally:
        transport.client.close()
        listener.close()
