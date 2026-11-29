# Description: A fake serial server on a loopback socket and helpers, so the serial_network transports can be tested through their real client (no hardware)
# File: network_support.py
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
"""A fake serial server for the serial_network tests: the real client, sockets and frame reassembly run against it."""

from __future__ import annotations

import contextlib
import socket
import threading
import time
from collections.abc import Callable
from typing import Any, Protocol

import pytest

from classes.transports import serial_network as serial_network_module
from classes.transports.serial_network import serial_network

HOST: str = "127.0.0.1"

Responder = Callable[[bytes], bytes | None]



class ServerFactory(Protocol):
    """What the serial_server fixture returns: a factory for FakeSerialServer, with its options spelled out so a lambda responder infers its parameter."""

    def __call__(
        self,
        responder: Responder | None = None,
        slice_size: int = 0,
        pushed: bytes = b"",
        protocol: str = "tcp",
        port: int = 0,
    ) -> FakeSerialServer: ...


class FakeSerialServer:
    """
    A serial server on a loopback socket (TCP or UDP) with a device behind it. Every request it receives is
    answered through `responder`, and the reply is delivered the way a network does: in slices of `slice_size`
    bytes (0 sends it whole), each written separately. `pushed` is sent unasked after every request, ahead of the
    reply, as a device that streams does. `requests` records what was written to the device.
    """

    def __init__(
        self,
        responder: Responder | None = None,
        slice_size: int = 0,
        pushed: bytes = b"",
        protocol: str = "tcp",
        port: int = 0,
    ) -> None:
        self.responder: Responder | None = responder
        self.slice_size: int = slice_size
        self.pushed: bytes = pushed
        self.protocol: str = protocol
        self.requests: list[bytes] = []
        self.connections: int = 0

        self._closing: threading.Event = threading.Event()
        self._accepted: threading.Event = threading.Event()
        self._connection: socket.socket | None = None
        self._lock: threading.Lock = threading.Lock()
        self._handlers: list[threading.Thread] = []

        kind: int = socket.SOCK_STREAM if protocol == "tcp" else socket.SOCK_DGRAM
        self._listener: socket.socket = socket.socket(socket.AF_INET, kind)
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._listener.bind((HOST, port))
        self._listener.settimeout(0.05)
        self.port: int = self._listener.getsockname()[1]
        if protocol == "tcp":
            self._listener.listen(5)
        self._thread: threading.Thread = threading.Thread(target=self._serve_tcp if protocol == "tcp" else self._serve_udp, daemon=True)
        self._thread.start()

    # ------------------------------------------------------------------ #
    # what a test does to the device                                       #
    # ------------------------------------------------------------------ #

    def send(self, data: bytes) -> None:
        """The device sends something nobody asked for."""
        self._accepted.wait(1)  # the accept runs on the server's thread
        connection: socket.socket | None = self._connection
        if connection is not None:
            self._deliver(connection.sendall, data)

    def drop(self) -> None:
        """The serial server closes the connection, as a module does when it has been idle too long."""
        self._accepted.wait(1)
        with self._lock:
            connection: socket.socket | None = self._connection
            self._connection = None
            self._accepted.clear()
        if connection is not None:
            with contextlib.suppress(OSError):
                connection.shutdown(socket.SHUT_RDWR)
            connection.close()

    def close(self) -> None:
        self._closing.set()
        self._accepted.set()  # nothing to wait for any more
        self.drop()
        self._thread.join(2)
        for handler in self._handlers:
            handler.join(2)
        self._listener.close()

    def settled_connections(self, expected: int, timeout: float = 2.0, settle: float = 0.1) -> int:
        """
        The number of connections the server has accepted, once it has had time to notice them. A client's connect()
        returns when the operating system completes the handshake, which is before this server's thread has accepted
        the connection, so reading `connections` straight away can see too few. This waits until `expected` have been
        accepted (or the timeout passes), then waits `settle` longer so that an unwanted extra one is counted too.
        """
        deadline: float = time.monotonic() + timeout
        while self.connections < expected and time.monotonic() < deadline:
            time.sleep(0.005)
        time.sleep(settle)
        return self.connections

    def __enter__(self) -> FakeSerialServer:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    # ------------------------------------------------------------------ #
    # the server                                                           #
    # ------------------------------------------------------------------ #

    def _deliver(self, send: Callable[[bytes], Any], data: bytes) -> None:
        size: int = self.slice_size or len(data)
        for start in range(0, len(data), size):
            send(data[start:start + size])
            if self.slice_size:
                time.sleep(0.002)  # a separate segment per slice

    def _answer(self, request: bytes, send: Callable[[bytes], Any]) -> None:
        self.requests.append(request)
        if self.pushed:
            self._deliver(send, self.pushed)
        reply: bytes | None = self.responder(request) if self.responder is not None else None
        if reply:
            self._deliver(send, reply)

    def _serve_tcp(self) -> None:
        while not self._closing.is_set():
            try:
                connection, _ = self._listener.accept()
            except (TimeoutError, OSError):
                continue
            connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            connection.settimeout(0.05)
            with self._lock:
                self._connection = connection
                self.connections += 1
                self._accepted.set()
            handler: threading.Thread = threading.Thread(target=self._handle, args=(connection,), daemon=True)
            self._handlers.append(handler)
            handler.start()

    def _handle(self, connection: socket.socket) -> None:
        while not self._closing.is_set():
            try:
                request: bytes = connection.recv(4096)
            except TimeoutError:
                continue
            except OSError:
                return
            if not request:
                return
            try:
                self._answer(request, connection.sendall)
            except OSError:
                return

    def _serve_udp(self) -> None:
        while not self._closing.is_set():
            try:
                request, address = self._listener.recvfrom(4096)
            except (TimeoutError, OSError):
                continue
            self._answer(request, lambda data, address=address: self._listener.sendto(data, address))


def install_network_layer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolates the shared-client registries, so one test's client never leaks into the next."""
    monkeypatch.setattr(serial_network, "clients", {})
    monkeypatch.setattr(serial_network, "_port_locks", {})


def make_transport(cls: type[Any], monkeypatch: pytest.MonkeyPatch, server: FakeSerialServer, **values: Any) -> Any:
    """A transport of `cls` on a fake serial server; settings override the defaults."""
    from unittest.mock import MagicMock

    from conftest import DummySettings

    install_network_layer(monkeypatch)
    # A short timeout keeps the tests that wait one out quick, but a device that delivers its reply in slices needs time to
    # finish, and on a loaded runner the server's thread can start late; those tests get a timeout nothing should reach.
    timeout: str = "3"
    merged: dict[str, Any] = {"host": HOST, "port": str(server.port), "network_protocol": server.protocol, "timeout": timeout, "connect_timeout": "1", **values}
    transport: Any = cls(DummySettings(**merged))
    transport._log = MagicMock()
    return transport


__all__: list[str] = ["HOST", "FakeSerialServer", "Responder", "ServerFactory", "install_network_layer", "make_transport", "serial_network_module"]
