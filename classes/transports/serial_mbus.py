# Description: scraper transport for M-Bus meters (Socomec Countis P M-BUS) over RS485 or an M-Bus level converter, reading every telegram the meter has
# File: serial_mbus.py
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

# M-Bus meters on a serial line: 2400 baud, 8 data bits, even parity, one stop bit. The telegrams, the multi-telegram read
# and the map keys are described in serial_mbus_base, which this shares with serial_network_mbus (the same protocol over TCP).
#
# Frames are binary and carry their own length, so this is the length-prefixed family of serial_base: a long frame starts
# with 68, repeats its length, and is 6 bytes longer than that length. The link answers a reset with the single byte E5,
# which is not a long frame, so the client below also returns it, but only while the transport is waiting for it: a stale
# E5 that arrives later would otherwise be taken for the answer to the next request.
#
# Several meters share a bus by their primary address: give each its own section with its own address on the same port.
# The protocol map is socomec_countis_p_mbus. This transport only reads.
from defs.common import TransportSettings

from .serial_base import SerialClient
from .serial_length_transport import serial_length_client, serial_length_transport
from .serial_mbus_base import mbus_codec, serial_mbus_base


class mbus_client(serial_length_client):
    ''' the length client that also hands over the E5 acknowledgment when the transport asks for it '''

    accept_ack : bool = False
    ''' set by the transport only around a SND_NKE '''

    def _take_frame(self, header_size : int) -> bytes | None:
        while self._buffer:
            first: int = self._buffer[0]
            if first == mbus_codec.ACK:
                del self._buffer[:1]
                if self.accept_ack:
                    return bytes([mbus_codec.ACK])
                continue
            if first != mbus_codec.START_LONG:
                del self._buffer[:1]  # noise, a short frame, or the echo of our own request
                continue
            if len(self._buffer) < 4:
                return None
            length: int = self._buffer[1]
            if length < 3 or self._buffer[2] != length or self._buffer[3] != mbus_codec.START_LONG:
                del self._buffer[:1]
                continue
            total: int = length + 6
            if len(self._buffer) < total:
                return None
            frame: bytes = bytes(self._buffer[:total])
            del self._buffer[:total]
            return frame
        return None


class serial_mbus(serial_mbus_base, serial_length_transport):

    transport_type : str = "scraper"
    ''' declared here, not inherited: the web UI scanner reads this file with ast and does not follow inheritance '''

    START : bytes = bytes([mbus_codec.START_LONG])
    LENGTH_OFFSET : int = 1
    LENGTH_SIZE : int = 1
    LENGTH_ADJUST : int = 5
    ''' a long frame is 68 L L 68 and L bytes and a checksum and 16, so 6 bytes longer than L: 1 + L + 5 '''
    MAX_FRAME : int = 261

    EXCLUSIVE_PORT : bool = True
    ''' nothing else on the machine may open the port while the gateway polls the bus '''
    DEFAULT_BAUDRATE : int = 2400
    ''' the M-Bus speed; the meter can be set to others '''

    def __init__(self, settings : TransportSettings) -> None:
        # Set first: serial_base may open the port during construction.
        self._set_mbus_options(
            send_nke=settings.getboolean("send_nke", fallback=True),
            max_telegrams=int(settings.get("max_telegrams", fallback=str(self.DEFAULT_MAX_TELEGRAMS))),
            ignore_checksum_errors=settings.getboolean("ignore_checksum_errors", fallback=False),
        )
        super().__init__(settings)

    def _create_client(self) -> serial_length_client:
        return mbus_client(self.port, self.baudrate, self.START, self.LENGTH_OFFSET, self.LENGTH_SIZE,
                           self.LENGTH_ADJUST, self.MAX_FRAME, **self._serial_parameters())

    def _serial_parameters(self) -> dict[str, object]:
        parameters: dict[str, object] = super()._serial_parameters()
        parameters["parity"] = "E"  # M-Bus is 8E1; pyserial's PARITY_EVEN
        return parameters

    def _round_trip(self, command : int, info : bytes) -> bytes | None:
        if self._client is None and not self.connect():
            return None
        client: SerialClient | None = self._client
        waiting_for_ack: bool = command == mbus_codec.C_SND_NKE
        if isinstance(client, mbus_client):
            client.accept_ack = waiting_for_ack
        try:
            return self._exchange(command, info)
        finally:
            if isinstance(client, mbus_client):
                client.accept_ack = False
