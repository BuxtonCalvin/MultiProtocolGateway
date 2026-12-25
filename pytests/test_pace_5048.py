# Description: The pace_5048 transport, checked byte for byte over a socket:// serial port.
# File: test_pace_5048.py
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

"""pace_5048 is standard Modbus RTU that reads everything with function 03 and never writes."""

from __future__ import annotations

import importlib
import socket
import struct
import threading
from collections.abc import Generator
from typing import cast

import pytest
from pymodbus import ModbusPdu
from pymodbus.framer.base import FramerRTU

from classes.protocol_settings import Registry_Type
from classes.transports.pace_5048 import pace_5048
from defs.common import TransportSettings
from protocol_gateway import CustomConfigParser


def _frame(body: bytes) -> bytes:
    return body + FramerRTU.compute_CRC(body).to_bytes(2, "big")


@pytest.fixture
def device() -> Generator[tuple[str, list[bytes]]]:
    """
    A serial device that records each request and answers function 03 with one register.

    It is reached through pyserial's socket:// port, which works on Windows as well as Linux.
    """
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    listener.settimeout(5)
    requests: list[bytes] = []

    def serve() -> None:
        try:
            connection, _ = listener.accept()
            with connection:
                while request := connection.recv(256):
                    requests.append(request)
                    connection.sendall(_frame(struct.pack(">BBBH", request[0], 3, 2, 42)))
        except OSError:
            return

    server = threading.Thread(target=serve, daemon=True)
    server.start()
    try:
        yield f"socket://127.0.0.1:{listener.getsockname()[1]}", requests
    finally:
        server.join(timeout=2)
        listener.close()


def _transport(port: str, **extra: str) -> Generator[pace_5048]:
    parser = CustomConfigParser()
    parser["transport.pace"] = {"transport": "pace_5048", "protocol_version": "pace_bms_v1.3", "port": port, "address": "1", **extra}
    settings: TransportSettings = cast(TransportSettings, parser["transport.pace"])
    transport = pace_5048(settings)
    assert transport.client is not None
    assert transport.client.connect()
    try:
        yield transport
    finally:
        transport.cleanup()


@pytest.mark.parametrize("registry_type", [Registry_Type.INPUT, Registry_Type.HOLDING])
def test_registers_are_read_with_function_03_and_the_standard_crc(device: tuple[str, list[bytes]], registry_type: Registry_Type) -> None:
    port, requests = device
    for transport in _transport(port):
        response: ModbusPdu | None = transport.read_registers(5, registry_type=registry_type)
        assert response is not None
        assert getattr(response, "registers") == [42]
    assert requests == [_frame(bytes.fromhex("010300050001"))]


def test_coils_and_writes_send_nothing(device: tuple[str, list[bytes]]) -> None:
    port, requests = device
    for transport in _transport(port, write_enabled="true"):
        assert not transport.write_enabled
        assert transport.read_registers(0, registry_type=Registry_Type.COIL) is None
        assert not transport.write_registers(0, [1])
        assert not transport.write_coil(0, value=True)
    assert requests == []


def test_the_gateway_can_load_the_class_by_transport_name() -> None:
    module = importlib.import_module("classes.transports.pace_5048")
    assert getattr(module, "pace_5048") is pace_5048
