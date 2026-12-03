# Description: scraper transport for SolarMax S, P and MT series inverters over TCP, using the MaxComm text protocol (port 12345 of an inverter with a network card, or a serial server on the RS485 bus)
# File: serial_network_maxcomm.py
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

# SolarMax inverters over a network, read with the MaxComm text protocol. Inverters with a network card (the MaxWeb
# or Ethernet option) listen on TCP port 12345; an RS485 bus can be reached through a Wi-Fi or Ethernet serial server
# set to a transparent TCP server, in which case set port to the one the server uses. The frame, the checksum and the
# keys are described in serial_maxcomm_base, shared with serial_maxcomm (the same protocol over RS485).
#
#   request    {FB;<inverter>;<length>|64:<KEY>;<KEY>;...|<checksum>}
#   response   {<inverter>;FB;<length>|64:<KEY>=<hex>;<KEY>=<hex>;...|<checksum>}
#
# A TCP stream delivers a reply in slices of any size; extract_frame joins them by the braces, which cannot occur inside
# the data. Several inverters can share one connection by their address (give each its own section, with the same host
# and port), but an inverter accepts only one connection at a time, so close any other client (the vendor's software,
# another integration) before starting. The protocol map is solarmax_maxcomm. This transport only reads.
from defs.common import TransportSettings

from .serial_maxcomm_base import serial_maxcomm_base
from .serial_network import serial_network


class serial_network_maxcomm(serial_maxcomm_base, serial_network):

    transport_type : str = "scraper"
    ''' declared here, not inherited: the web UI scanner reads this file with ast and does not follow inheritance '''

    DEFAULT_PORT : int = 12345
    ''' the MaxComm TCP port of an inverter with a network card '''
    FRAME_BRACES : bool = True
    ''' a network stream carries the braces, so the request includes them and the frame finder returns them '''

    MAX_FRAME : int = 2048
    ''' a frame that grows beyond this without its closing brace is noise '''

    def __init__(self, settings : TransportSettings) -> None:
        # Set first: serial_base may open the port during construction.
        self._set_maxcomm_options(
            keys_per_query=int(settings.get("keys_per_query", fallback=str(self.DEFAULT_KEYS_PER_QUERY))),
            ignore_checksum_errors=settings.getboolean("ignore_checksum_errors", fallback=False),
        )
        super().__init__(settings)

    @staticmethod
    def extract_frame(buffer : bytearray) -> bytes | None:
        while True:
            start: int = buffer.find(b"{")
            if start < 0:
                buffer.clear()
                return None
            if start > 0:
                del buffer[:start]

            end: int = buffer.find(b"}")
            restart: int = buffer.find(b"{", 1)
            if restart != -1 and (end == -1 or restart < end):
                del buffer[:restart]  # an opening brace inside a frame: the first one was noise
                continue
            if end == -1:
                if len(buffer) > serial_network_maxcomm.MAX_FRAME:
                    buffer.clear()
                return None

            frame: bytes = bytes(buffer[:end + 1])
            del buffer[:end + 1]
            return frame

    def _round_trip(self, command : int, info : bytes) -> bytes | None:
        return self._exchange_until(command, lambda frame: self.decode_frame(frame) is not None, info)
