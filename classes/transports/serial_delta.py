# Description: Delta Solivia / RPI RS485 transport: reads the measurement and setup data blocks of Delta solar inverters with Delta's public protocol
# File: serial_delta.py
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

# Delta solar inverters (Solivia and RPI families) speak their own RS485 protocol, published by Delta
# Energy Systems (Germany) GmbH as "Public Solar Inverter Communication Protocol (Version 1.2)". It is NOT
# Modbus. A master asks one inverter (addresses 1-254) for a block of data and the inverter answers with it:
#
#   request    STX 0x02  ENQ 0x05  address  length  command  sub-command  data...  CRC lo  CRC hi  ETX 0x03
#   response   STX 0x02  ACK 0x06  address  length  command  sub-command  data...  CRC lo  CRC hi  ETX 0x03
#   refusal    STX 0x02  NAK 0x15  address  length  command  sub-command           CRC lo  CRC hi  ETX 0x03
#
#   length is the number of bytes from the command through the data, so a request without data has 2.
#   The CRC is CRC-16/ARC (initial value 0, reflected polynomial 0xA001) over everything between STX and
#   the CRC, sent low byte first. The guide's test vector: the ASCII string "123456789" gives 0xBB3D.
#   Multi-byte values in the data are big-endian (MSB first). The default link is 19200 baud, 8N1.
#
# The frame is read by its length byte, never by scanning for ETX, because the data is binary and 0x03 can
# appear inside it. That is exactly what serial_length_transport does, and the geometry is the same as JBD's:
# a 4 byte header, the length at index 3 and 3 bytes of trailer (CRC and ETX).
#
# How this module maps onto a registry map: the map's register column is "command.offset", where the command
# is the guide's command and sub-command as one number, (command << 8) | sub_command, and the offset is the
# byte offset into the response data. A whole data block is one request.
#
#   0x6001.N   measurement and statistic data (command 96, sub-command 1); the layout depends on the variant
#   0x6002.N   setup data (command 96, sub-command 2)
#   0x0000.N   identification (command 0, sub-command 0): byte 0 is a type, byte 1 the variant, then the name
#   0x0040.N   software version of the communication controller (command 0, sub-command 64)
#
# Which block layout an inverter uses depends on its variant, which the identification request returns. A
# protocol file lists the variants its map is valid for in its "variants" setting, and on connect this transport
# warns when the inverter's variant is not one of them, because the values would be misread without any error.
#
# The guide's timing table asks the master to leave a gap of at least 48 ms at 2400 baud, 24 ms at 4800, 12 ms at
# 9600, 6 ms at 19200 and 3 ms at 38400 between a response and the next request. That is 115.2 ms divided by the
# baud rate in kilobaud, and this transport waits that long after every exchange.
#
# The transport only reads. Sub-commands of 128 and above are writes (setup, broadcast commands) and are refused.
import time
from collections.abc import Sequence
from types import SimpleNamespace
from typing import Any, cast

from defs.common import TransportSettings

from .serial_length_transport import serial_length_transport

STX: int = 0x02
ETX: int = 0x03
ENQ: int = 0x05
ACK: int = 0x06
NAK: int = 0x15

COMMAND_IDENTIFICATION: int = 0x0000
COMMAND_SOFTWARE_VERSION: int = 0x0040
COMMAND_MEASUREMENT: int = 0x6001
COMMAND_SETUP: int = 0x6002
""" registry commands: (command << 8) | sub_command """

VARIANTS_KEY: str = "variants"
""" the protocol JSON key that lists the variants a map is valid for; it is read from the protocol file, so it is a constant to keep the web UI's scanner from listing it as a transport setting """

WRITE_SUB_COMMAND: int = 0x80
""" sub-commands from 0x80 write to the inverter; this transport never sends them """

VARIANT_NAMES: dict[int, str] = {
    1: "SI 2500",
    3: "SI 3300",
    4: "SI 5000",
    9: "SOLIVIA 2.0 EU G3",
    11: "SI 11kW",
    14: "SOLIVIA 5.0 EU G3",
    15: "SOLIVIA 2.5 EU G3",
    18: "SOLIVIA 3.0 EU G3",
    19: "SOLIVIA 3.3 EU G3",
    20: "SOLIVIA 3.6 EU G3",
    27: "SOLIVIA 15 EU TL",
    28: "SOLIVIA 20 EU TL",
    31: "SOLIVIA 2.5 NA G4",
    34: "SOLIVIA 3.0 NA G4",
    35: "SOLIVIA 3.3 NA G4",
    36: "SOLIVIA 3.6 NA G4",
    38: "SOLIVIA 4.4 NA G4",
    39: "SOLIVIA 5.0 NA G4",
    43: "SOLIVIA 15 EU TL G4",
    44: "SOLIVIA 20 EU TL G4",
    55: "SOLIVIA 2.5 AP G3",
    58: "SOLIVIA 3.0 AP G3",
    59: "SOLIVIA 3.3 AP G3",
    60: "SOLIVIA 3.6 AP G3",
    63: "SOLIVIA 5.0 AP G3",
    85: "SOLIVIA 3.0 EU T4 TL",
    88: "SOLIVIA 5.0 EU T4 TL",
    89: "SOLIVIA 6.0 EU T4 TL",
    90: "SOLIVIA 8.0 EU T4 TL",
    91: "SOLIVIA 10 EU T4 TL",
    93: "SOLIVIA 12 EU T4 TL",
    95: "SOLIVIA 30 EU T4 TL",
    99: "SOLIVIA CS",
    100: "SOLIVIA CM",
    102: "SOLIVIA 2.0 EU G4 TR",
    103: "SOLIVIA 2.5 EU G4 TR",
    105: "SOLIVIA 3.0 EU G4 TR",
    106: "SOLIVIA 3.3 EU G4 TR",
    107: "SOLIVIA 3.6 EU G4 TR",
    109: "SOLIVIA 4.4 EU G4 TR",
    110: "SOLIVIA 5.0 EU G4 TR",
    111: "SOLIVIA 10 EU G4 TR (EVR)",
    113: "SOLIVIA 11 EU G4 TR",
    114: "SOLIVIA 11 EU G4 TR (EVR)",
    120: "SOLIVIA 3.0 NA G4 TL",
    121: "SOLIVIA 3.8 NA G4 TL",
    122: "SOLIVIA 5.0 NA G4 TL",
    123: "SOLIVIA 7.6 NA G4 TL",
    124: "SOLIVIA 5.2 NA G4 TL",
    125: "SOLIVIA 6.6 NA G4 TL",
    158: "DELTA 20 TL",
    159: "DELTA 15 TL",
    160: "DELTA 28 TL",
    161: "DELTA 24 TL",
    200: "RPI M6",
    201: "RPI M8",
    202: "RPI M10",
    203: "RPI M12",
    204: "RPI M15A",
    205: "RPI M20A",
    206: "RPI M30",
    207: "RPI H3",
    208: "RPI H5",
    209: "RPI H3A",
    210: "RPI H4A",
    211: "RPI H5A",
    212: "RPI H3A",
    213: "RPI H4A",
    214: "RPI H5A",
    215: "RPI M6A",
    216: "RPI M8A",
    217: "RPI M10A",
    218: "RPI M50A",
    219: "RPI M30A",
    220: "RPI M15A",
    221: "RPI M20A",
    222: "RPI H3",
}
""" the inverter variants of Delta's public protocol guide, version 1.2, section 5 """


def calculate_crc(data: bytes) -> int:
    """CRC-16/ARC: initial value 0, reflected polynomial 0xA001; the ASCII string "123456789" gives 0xBB3D"""
    crc: int = 0x0000
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 0x0001 else crc >> 1
    return crc


def parse_variants(value: Any) -> frozenset[int]:
    """the variants a protocol file lists, from a JSON list or a comma separated string; empty when none are listed"""
    if value is None or value == "":
        return frozenset()
    items: list[object]
    if isinstance(value, (list, tuple)):
        items = list(cast("Sequence[object]", value))
    else:
        items = list(str(value).replace(";", ",").split(","))
    variants: set[int] = set()
    for item in items:
        text: str = str(item).strip()
        if text:
            variants.add(int(text))
    return frozenset(variants)


class serial_delta(serial_length_transport):
    transport_type: str = "scraper"
    """ declared here, not inherited: the web UI scanner reads this file with ast and does not follow inheritance """

    START: bytes = b"\x02"
    END: int = ETX
    LENGTH_OFFSET: int = 3
    LENGTH_SIZE: int = 1
    LENGTH_ADJUST: int = 4
    """ a frame is STX, ENQ/ACK/NAK, address and length (4 bytes), then command, sub-command and data (length bytes), then the 2 CRC bytes and ETX """
    MAX_FRAME: int = 262
    """ 255 bytes of command, sub-command and data plus 7 bytes of framing """
    MIN_FRAME: int = 9
    """ STX, ENQ, address, length, command, sub-command, 2 CRC bytes and ETX, with no data """

    MIN_ADDRESS: int = 1
    MAX_ADDRESS: int = 254
    """ 255 is the broadcast address, which only carries write commands """
    DEFAULT_BAUDRATE: int = 19200
    """ the protocol default; 2400, 4800, 9600 and 38400 are also possible """
    DEFAULT_TIMEOUT: float = 1.0
    """ replies come within milliseconds; an inverter that is asleep never answers, so waiting longer only slows the night-time retries """

    def __init__(self, settings: TransportSettings) -> None:
        super().__init__(settings)
        self._gap: float = self.frame_gap(self.baudrate)
        """ seconds to leave between a response and the next request """

    @staticmethod
    def frame_gap(baudrate: int) -> float:
        """the guide's minimum time between frames: 48 ms at 2400 baud, 6 ms at 19200, 3 ms at 38400"""
        return 115.2 / max(baudrate, 1)

    def _read_command(self, command: int) -> bytes | None:
        try:
            return super()._read_command(command)
        finally:
            time.sleep(self._gap)

    # ------------------------------------------------------------------ #
    # requests                                                             #
    # ------------------------------------------------------------------ #

    @staticmethod
    def calculate_crc(data: bytes) -> int:
        return calculate_crc(data)

    def build_frame(self, command: int, info: bytes = b"") -> bytes:
        """the read request for a registry command, (command << 8) | sub_command"""
        if not 0 <= command <= 0xFFFF:
            msg: str = f"{type(self).__name__} command {command:#x} is not a 16 bit (command << 8) | sub_command"
            raise ValueError(msg)
        if command & 0xFF >= WRITE_SUB_COMMAND:
            msg = f"{type(self).__name__} only reads: sub-command {command & 0xFF:#04x} of command {command >> 8} is a write"
            raise ValueError(msg)
        body: bytes = (
            bytes([ENQ, self.address, len(info) + 2, command >> 8, command & 0xFF])
            + info
        )
        return (
            bytes([STX])
            + body
            + self.calculate_crc(body).to_bytes(2, "little")
            + bytes([ETX])
        )

    def _poll_commands(self) -> list[int]:
        """the registry map's commands, without any that would write to the inverter: those are reported once and skipped"""
        commands: list[int] = []
        for command in super()._poll_commands():
            if 0 <= command <= 0xFFFF and command & 0xFF < WRITE_SUB_COMMAND:
                commands.append(command)
            else:
                self._log.warning(
                    f"{type(self).__name__} ignores registry command {command:#x}: only read sub-commands (below 0x80) are supported"
                )
        return commands

    # ------------------------------------------------------------------ #
    # responses                                                            #
    # ------------------------------------------------------------------ #

    def decode_frame(self, raw_frame: bytes) -> SimpleNamespace | None:
        """
        Validates a response and returns its command and data, or None. The payload is the data after the
        command and sub-command, without the CRC and the end byte. A NAK, which the inverter sends only for an
        invalid command or sub-command, carries no data and returns None.
        """
        frame: bytes = bytes(raw_frame)

        if len(frame) < self.MIN_FRAME or frame[0] != STX or frame[-1] != ETX:
            self._log.warning(
                f"Delta frame has the wrong start, end or size: {frame.hex()}"
            )
            return None

        length: int = frame[3]
        if length < 2 or len(frame) != length + 7:
            self._log.warning(
                f"Delta frame length byte says {length} bytes of command and data but the frame is {len(frame)} bytes: {frame.hex()}"
            )
            return None

        calculated: int = self.calculate_crc(frame[1:-3])
        received: int = int.from_bytes(frame[-3:-1], "little")
        if calculated != received:
            self._log.warning(
                f"Delta CRC error, expected {calculated:04X}, got {received:04X}; frame discarded"
            )
            return None

        if frame[2] != self.address:
            self._log.debug(
                f"{type(self).__name__} ignored a response from address {frame[2]} while waiting for {self.address}"
            )
            return None

        command: int = (frame[4] << 8) | frame[5]
        if frame[1] == NAK:
            self._log.warning(
                f"Delta inverter {self.address} refused command {frame[4]} sub-command {frame[5]} (not acknowledged)"
            )
            return None
        if frame[1] != ACK:
            self._log.warning(
                f"Delta response has an unknown link byte {frame[1]:#04x}: {frame.hex()}"
            )
            return None

        return SimpleNamespace(command=command, payload=frame[6:-3])

    # ------------------------------------------------------------------ #
    # connection                                                           #
    # ------------------------------------------------------------------ #

    def _expected_variants(self) -> frozenset[int]:
        """the variants the protocol file's map is valid for, from its "variants" setting"""
        settings: Any = getattr(self.protocolSettings, "settings", None)
        if not isinstance(settings, dict):
            return frozenset()
        try:
            return parse_variants(settings.get(VARIANTS_KEY))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        except ValueError:
            self._log.warning(
                f"{type(self).__name__} cannot read the protocol's variants setting; the variant check is skipped"
            )
            return frozenset()

    def _handshake(self) -> bool:
        """
        Asks the inverter to identify itself (command 0, sub-command 0) and logs its variant and name.
        True when it answers. Warns when its variant is not one the protocol's map is valid for.
        """
        payload: bytes | None = self._read_command(COMMAND_IDENTIFICATION)
        if payload is None:
            self._log.debug(
                f"{type(self).__name__} inverter {self.address} on {self.port} did not answer the identification request"
            )
            return False
        if len(payload) < 2:
            self._log.warning(
                f"{type(self).__name__} inverter {self.address} sent a short identification: {payload.hex()}"
            )
            return True

        variant: int = payload[1]
        name: str = "".join(chr(b) for b in payload[2:] if 0x20 <= b < 0x7F).strip(
            " ,"
        ) or VARIANT_NAMES.get(variant, "unknown")
        self._log.info(
            f"Delta inverter {self.address} on {self.port}: variant {variant}, {name}"
        )

        expected: frozenset[int] = self._expected_variants()
        if expected and variant not in expected:
            listed: str = VARIANT_NAMES.get(variant, "an unlisted variant")
            self._log.warning(
                f"{type(self).__name__} inverter {self.address} is variant {variant} ({listed}), which this protocol's map is not valid for "
                f"(it covers {', '.join(str(v) for v in sorted(expected))}); values will be misread. Choose the protocol for this variant."
            )
        return True
