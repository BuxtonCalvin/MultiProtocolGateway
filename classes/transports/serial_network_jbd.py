# Description: Wireless and Ethernet transport for JBD (Jiabaida, Xiaoxiang, Overkill Solar) smart BMS: the JBD UART frames carried over a TCP or UDP serial server
# File: serial_network_jbd.py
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

from collections.abc import Iterator

# JBD smart BMS through a Wi-Fi or Ethernet serial server wired to the BMS's UART, RS232 or RS485 port. The server
# is transparent, so the frames are the ones serial_jbd reads from the port, and the protocol map is the same one
# (jbd_bms):
#
#   request    DD  A5  <command>  <length>  <data...>  <checksum:2>  77
#   response   DD  <command>  <status>  <length>  <data...>  <checksum:2>  77
#
# The checksum is 0x10000 minus the sum of every byte from the third byte through the data, high byte
# first. A TCP stream delivers a response in slices of any size; extract_frame joins them by the length byte, never
# by looking for the end byte, because 0x77 can occur inside the data.
#
# Many packs sold under other names use this BMS (Overkill Solar, Xiaoxiang, SBL, Supervolt, Lossigy, Nordstrom and
# others; EG4 12V packs carry a JBD board too). Set protocol_version = jbd_bms. The protocol has no addressing, so
# there is one pack per serial server. The UART protocol has no password; the password of the manufacturer's
# Bluetooth app belongs to the Bluetooth module and is not sent here. This transport only reads; writing to the
# pack is not implemented.
from types import SimpleNamespace

from defs.common import TransportSettings

from .serial_jbd import JbdPackedFieldsMixin
from .serial_network import serial_network


class serial_network_jbd(JbdPackedFieldsMixin, serial_network):


    transport_type : str = "scraper"
    ''' declared here, not inherited: the web UI scanner reads this file with ast and does not follow inheritance '''

    START : int = 0xDD
    END : int = 0x77
    READ : int = 0xA5
    ''' the second byte of a read request '''
    WRITE : int = 0x5A
    ''' the second byte of a write request '''

    CMD_ENTER_FACTORY : int = 0x00
    CMD_EXIT_FACTORY : int = 0x01
    FACTORY_KEY : bytes = b"\x56\x78"
    FACTORY_EXIT_DATA : bytes = b"\x00\x00"

    STATUS_OK : int = 0x00
    STATUS_ERROR : int = 0x80
    MIN_FRAME : int = 7
    ''' DD, command, status, length, 2 checksum bytes and the end marker, with no data '''
    MAX_FRAME : int = 128
    ''' the largest read reply is 71 bytes (32 cell voltages); a stray start byte with a bigger length is noise '''

    PRUNE_SHORT_PAYLOADS : bool = True
    ''' a pack with fewer cells or temperature sensors than the map has rows for simply has no such variables '''

    def __init__(self, settings : TransportSettings) -> None:
        super().__init__(settings)

    @staticmethod
    def calculate_checksum(data : bytes) -> int:
        ''' 0x10000 minus the sum of the bytes, as the 16-bit value the frame carries '''
        return (0x10000 - sum(data)) & 0xFFFF

    @staticmethod
    def extract_frame(buffer : bytearray) -> bytes | None:
        while True:
            start: int = buffer.find(bytes([serial_network_jbd.START]))
            if start < 0:
                buffer.clear()
                return None
            if start > 0:
                del buffer[:start]

            if len(buffer) < 4:
                return None

            total: int = buffer[3] + serial_network_jbd.MIN_FRAME
            if buffer[2] not in (serial_network_jbd.STATUS_OK, serial_network_jbd.STATUS_ERROR) or total > serial_network_jbd.MAX_FRAME:
                del buffer[:1]  # not a real frame start: look for the next one
                continue
            if len(buffer) < total:
                return None
            if buffer[total - 1] != serial_network_jbd.END:
                del buffer[:1]
                continue

            frame: bytes = bytes(buffer[:total])
            del buffer[:total]
            return frame

    def build_frame(self, command : int, info : bytes = b"") -> bytes:
        mode: int = self.WRITE if command in (self.CMD_ENTER_FACTORY, self.CMD_EXIT_FACTORY) else self.READ
        body: bytes = bytes([command, len(info)]) + info
        return bytes([self.START, mode]) + body + self.calculate_checksum(body).to_bytes(2, "big") + bytes([self.END])

    def _forget_startup(self) -> None:
        super()._forget_startup()
        self._eeprom_attempted = False
        self._in_factory = False

    def _read_command(self, command : int) -> bytes | None:
        if command >= 0x10 and (not getattr(self, "_in_factory", False) or not self.connected):
            self._in_factory = False
            return None

        # a pack can push a frame of its own, so only the reply that echoes this command is taken
        frame: bytes | None = self._exchange_until(command, lambda candidate: len(candidate) > 1 and candidate[1] == command)
        if frame is None:
            if command >= 0x10 and not self.connected:
                self._in_factory = False
            return None

        decoded: SimpleNamespace | None = self.decode_frame(frame)
        return bytes(decoded.payload) if decoded is not None else None

    def _poll_commands_iter(self) -> Iterator[tuple[int, bytes | None]]:
        if not self.connected and not self.connect():
            for command in self._poll_commands():
                yield command, None
            return

        pending_eeprom: bool = not getattr(self, "_eeprom_attempted", False) and any(
            cmd >= 0x10 and cmd not in self._startup_payloads
            for cmd in self._startup_commands()
        )
        self._in_factory: bool = False
        if pending_eeprom:
            self._eeprom_attempted = True
            reply: bytes | None = self._exchange_until(
                self.CMD_ENTER_FACTORY,
                lambda candidate: len(candidate) > 1 and candidate[1] == self.CMD_ENTER_FACTORY,
                self.FACTORY_KEY,
            )
            self._in_factory = reply is not None and self.decode_frame(reply) is not None

        try:
            yield from super()._poll_commands_iter()
        finally:
            if self._in_factory:
                self._in_factory = False
                if self.connected:
                    self._exchange_until(
                        self.CMD_EXIT_FACTORY,
                        lambda candidate: len(candidate) > 1 and candidate[1] == self.CMD_EXIT_FACTORY,
                        self.FACTORY_EXIT_DATA,
                    )

    def decode_frame(self, raw_frame : bytes) -> SimpleNamespace | None:
        frame: bytes = bytes(raw_frame)

        if len(frame) < self.MIN_FRAME or frame[0] != self.START or frame[-1] != self.END:
            self._log.warning(f"JBD frame has the wrong start, end or size: {frame.hex()}")
            return None

        length: int = frame[3]
        if len(frame) != length + self.MIN_FRAME:
            self._log.warning(f"JBD frame length byte says {length} data bytes but the frame is {len(frame)} bytes: {frame.hex()}")
            return None

        calculated: int = self.calculate_checksum(frame[2:4 + length])
        received: int = int.from_bytes(frame[4 + length:6 + length], "big")
        if calculated != received:
            self._log.warning(f"JBD checksum error, expected {calculated:04X}, got {received:04X}; frame discarded")
            return None

        status: int = frame[2]
        if status != self.STATUS_OK:
            self._log.warning(f"JBD command {frame[1]:#04x} was refused with status {status:#04x}")
            return None

        return SimpleNamespace(command=frame[1], status=status, payload=frame[4:4 + length])

