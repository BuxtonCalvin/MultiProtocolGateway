# Description: scraper transport for Schüco SGI and Kaco Powador string inverters over RS485, using the Kaco standard protocol (series "00")
# File: serial_kaco.py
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

from __future__ import annotations

# Kaco inverters on an RS485 adapter. The frames, the map keys and the polling are described in serial_kaco_base,
# shared with serial_network_kaco (the same protocol through a serial server). This transport only reads.
import time
from typing import Any

import serial

from defs.common import TransportSettings

from .serial_base import SerialClient
from .serial_kaco_base import kaco_codec, serial_kaco_base


class serial_kaco_client():
    ''' Owns one serial port, shared by every inverter on that bus (see serial_base). '''

    timeout : float = 3.0
    ''' seconds to wait for a reply to start '''

    READ_SLICE : float = 0.05
    REPLY_GAP : float = 0.4
    ''' silence that ends a reply whose end cannot be told from its bytes '''

    def __init__(self, port : str, baud : int, **kwrgs : Any) -> None:
        self.client = serial.Serial(port, baud, timeout=self.READ_SLICE, **kwrgs)
        self._command: str = ""

    def connect(self) -> bool:
        return True

    def close(self) -> None:
        if self.client.is_open:
            self.client.close()

    def write(self, data : bytes) -> None:
        self._command = data[3:4].decode("ascii", "replace")
        self.client.reset_input_buffer()  # a late reply to an earlier request must not answer this one
        self.client.write(data)

    def read(self, reset_buffer : bool = True, frames : int = 1) -> bytes | None:
        ''' one reply starting at its LF, or None if nothing arrived in time '''
        buffer: bytearray = bytearray()
        deadline: float = time.monotonic() + self.timeout
        last_data: float = 0.0
        while True:
            chunk: bytes = self.client.read(max(1, self.client.in_waiting))
            now: float = time.monotonic()
            if chunk:
                buffer += chunk
                last_data = now
                start: int = buffer.find(b"\n")
                if start >= 0 and kaco_codec.is_complete(bytes(buffer[start:]), self._command):
                    break
            elif buffer and now - last_data >= self.REPLY_GAP:
                break
            if now >= deadline:
                break
        start = buffer.find(b"\n")
        return bytes(buffer[start:]) if start >= 0 else None


class serial_kaco(serial_kaco_base):

    transport_type : str = "scraper"
    ''' declared here, not inherited: the web UI scanner reads this file with ast and does not follow inheritance '''

    DEFAULT_BAUDRATE : int = 9600
    DEFAULT_CLIENT_TIMEOUT : float = 3.0
    OPEN_ON_INIT : bool = False
    ''' the inverter is off at night, and a missing adapter is retried every cycle '''

    def __init__(self, settings : TransportSettings) -> None:
        self._timeout: float = float(settings.get("timeout", fallback=str(self.DEFAULT_CLIENT_TIMEOUT)))
        self.ignore_checksum_errors = settings.getboolean("ignore_checksum_errors", fallback=False)
        super().__init__(settings)
        self._apply_default_address()

    # ------------------------------------------------------------------ #
    # serial_base interface                                                #
    # ------------------------------------------------------------------ #

    def _create_client(self) -> serial_kaco_client:
        return serial_kaco_client(self.port, self.baudrate, **self._serial_parameters())

    def _check_shared_client(self, shared : SerialClient) -> None:
        if not isinstance(shared, serial_kaco_client):
            msg: str = f"{type(self).__name__} on {self.port} cannot share the port with another protocol"
            raise ValueError(msg)  # noqa: TRY004 - connect() retries on ValueError

    def _prepare_client(self, client : SerialClient) -> None:
        client.timeout = self._timeout

    def _client_timeout(self) -> float:
        return self._timeout
