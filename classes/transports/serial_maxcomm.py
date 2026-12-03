# Description: scraper transport for SolarMax S, P and MT series inverters over their RS485 port, using the MaxComm text protocol
# File: serial_maxcomm.py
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

# SolarMax inverters on an RS485 bus, read with the MaxComm text protocol. The frame, the checksum and the keys are
# described in serial_maxcomm_base, which this shares with serial_network_maxcomm (the same protocol over TCP).
#
# The RS485 bus has one master and the inverters only answer when asked, so this is the delimiter family of
# serial_base with a command/response protocol, like serial_pylon: "{" and "}" are the frame markers and the client
# adds them to a request and removes them from a reply. Several inverters share a bus by their address: give each its
# own section with its own address, on the same port. The protocol map is solarmax_maxcomm. This transport only reads.
from typing import cast

from defs.common import TransportSettings

from .serial_base import SerialClient
from .serial_frame_transport import serial_frame_client, serial_frame_transport
from .serial_maxcomm_base import serial_maxcomm_base


class serial_maxcomm(serial_maxcomm_base, serial_frame_transport):

    transport_type : str = "scraper"
    ''' declared here, not inherited: the web UI scanner reads this file with ast and does not follow inheritance '''

    SOI : bytes = b"{"
    EOI : bytes = b"}"

    LISTEN_ONLY : bool = False
    ''' MaxComm is command/response: an inverter only answers when asked '''
    FRAME_BRACES : bool = False
    ''' the frame client adds the markers to a request and removes them from a reply '''
    EXCLUSIVE_PORT : bool = True
    ''' nothing else on the machine may open the port while the gateway polls the bus '''

    DEFAULT_BAUDRATE : int = 9600
    ''' the usual RS485 speed of these inverters; check the one set on the inverter '''
    MAX_REPLY : int = 1024
    ''' the largest reply the client keeps while waiting for the closing marker: 40 keys of 12 characters and a header are well under it '''

    def __init__(self, settings : TransportSettings) -> None:
        # Set first: serial_base may open the port during construction.
        self._set_maxcomm_options(
            keys_per_query=int(settings.get("keys_per_query", fallback=str(self.DEFAULT_KEYS_PER_QUERY))),
            ignore_checksum_errors=settings.getboolean("ignore_checksum_errors", fallback=False),
        )
        super().__init__(settings)

    def _prepare_client(self, client : SerialClient) -> None:
        super()._prepare_client(client)
        cast(serial_frame_client, client).max_frame_size = self.MAX_REPLY

    def _round_trip(self, command : int, info : bytes) -> bytes | None:
        return self._exchange(command, info)
