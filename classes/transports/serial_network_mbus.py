# Description: scraper transport for M-Bus meters (Socomec Countis P M-BUS) over TCP, through an Ethernet or Wi-Fi M-Bus gateway or a transparent serial server
# File: serial_network_mbus.py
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

# M-Bus meters over a network. An M-Bus gateway with an Ethernet port, or a serial server on an M-Bus level converter set to
# a transparent TCP server (2400 baud, 8E1), carries the telegrams unchanged, so this reads them exactly as serial_mbus does:
# the telegrams, the multi-telegram read and the map keys are described in serial_mbus_base. Set port to the one the gateway
# listens on; 10001 is only the usual default of serial servers.
#
# A TCP stream delivers an answer in slices of any size; extract_frame joins them by the long frame's own length (68 L L 68 ...
# checksum 16) and returns the single acknowledgment byte E5 as a frame of its own. Several meters can share one gateway by
# their primary address (give each its own section with the same host and port). The protocol map is
# socomec_countis_p_mbus. This transport only reads.
from defs.common import TransportSettings

from .serial_mbus_base import mbus_codec, serial_mbus_base
from .serial_network import serial_network


class serial_network_mbus(serial_mbus_base, serial_network):

    transport_type : str = "scraper"
    ''' declared here, not inherited: the web UI scanner reads this file with ast and does not follow inheritance '''

    DEFAULT_PORT : int = 10001
    ''' the usual TCP port of a serial server; an M-Bus gateway documents its own '''

    def __init__(self, settings : TransportSettings) -> None:
        self._set_mbus_options(
            send_nke=settings.getboolean("send_nke", fallback=True),
            max_telegrams=int(settings.get("max_telegrams", fallback=str(self.DEFAULT_MAX_TELEGRAMS))),
            ignore_checksum_errors=settings.getboolean("ignore_checksum_errors", fallback=False),
        )
        super().__init__(settings)

    @staticmethod
    def extract_frame(buffer : bytearray) -> bytes | None:
        while buffer:
            first: int = buffer[0]
            if first == mbus_codec.ACK:
                del buffer[:1]
                return bytes([mbus_codec.ACK])
            if first != mbus_codec.START_LONG:
                del buffer[:1]  # noise or a short frame
                continue
            if len(buffer) < 4:
                return None
            length: int = buffer[1]
            if length < 3 or buffer[2] != length or buffer[3] != mbus_codec.START_LONG:
                del buffer[:1]
                continue
            total: int = length + 6
            if len(buffer) < total:
                return None
            frame: bytes = bytes(buffer[:total])
            del buffer[:total]
            return frame
        return None

    def _round_trip(self, command : int, info : bytes) -> bytes | None:
        if command == mbus_codec.C_SND_NKE:
            return self._exchange_until(command, lambda frame: frame == bytes([mbus_codec.ACK]), info)

        def is_telegram(frame : bytes) -> bool:
            decoded = self.decode_frame(frame)
            return decoded is not None and not decoded.ack

        return self._exchange_until(command, is_telegram, info)
