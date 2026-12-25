# Description: scraper transport for Schüco SGI and Kaco Powador string inverters through a serial server over TCP or UDP, using the Kaco standard protocol
# File: serial_network_kaco.py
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

# Kaco inverters behind a Wi-Fi or Ethernet serial server on their RS485 bus, set to transparent mode. The frames,
# the map keys and the polling are described in serial_kaco_base, shared with serial_kaco. Baud rate (9600 8N1) is
# configured on the module. Several inverters can share one server by their address (one section each, same host and
# port). This transport only reads.
#
# A stream arrives in slices and the frame finder is not told which command is waiting, so it goes by the reply's
# header: a command 0 reply ends at the first CR after its checksum byte (which may itself be CR or LF), every
# other reply at its first CR. A command 9 reply whose checksum is CR leaves one stray CR, discarded as noise.
from defs.common import TransportSettings

from .serial_kaco_base import kaco_codec, serial_kaco_base
from .serial_network import serial_network


class serial_network_kaco(serial_kaco_base, serial_network):

    transport_type : str = "scraper"
    ''' declared here, not inherited: the web UI scanner reads this file with ast and does not follow inheritance '''

    MAX_FRAME : int = 256
    ''' a frame that grows beyond this without ending is noise '''

    def __init__(self, settings : TransportSettings) -> None:
        self.ignore_checksum_errors = settings.getboolean("ignore_checksum_errors", fallback=False)
        super().__init__(settings)
        self._apply_default_address()

    @staticmethod
    def extract_frame(buffer : bytearray) -> bytes | None:
        start: int = buffer.find(b"\n")
        if start < 0:
            buffer.clear()
            return None
        del buffer[:start]

        end: int = -1
        is_header: bool = bytes(buffer[1:2]) == b"*"
        if not (is_header and len(buffer) < 5):  # a short header cannot yet say which command it answers
            measurement: bool = is_header and bytes(buffer[4:5]) == b"0"
            end = buffer.find(b"\r", kaco_codec.CMD0_CHECKSUM_OFFSET + 1 if measurement else 1)

        if end < 0:
            if len(buffer) > serial_network_kaco.MAX_FRAME:
                buffer.clear()
            return None

        frame: bytes = bytes(buffer[:end + 1])
        del buffer[:end + 1]
        return frame

    def _round_trip(self, command : int) -> bytes | None:
        return self._exchange_until(command, lambda frame: self.decode_frame(frame, chr(command)) is not None)
