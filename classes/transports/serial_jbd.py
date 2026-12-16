# Description: scraper transport for JBD (Xiaoxiang / Overkill Solar) battery management systems over their UART, RS232 or RS485 serial protocol
# File: serial_jbd.py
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
from types import SimpleNamespace

# JBD frames are binary and carry their own length:
#
#   request    DD  A5  <command>  <length>  <data...>  <checksum:2>  77
#   response   DD  <command>  <status>  <length>  <data...>  <checksum:2>  77
#
# The checksum is 0x10000 minus the sum of every byte from the third byte (the command in a
# request, the status in a response) through the data, sent high byte first. Because the data is
# binary, 0x77 can appear inside it (a 2.935 V cell is the two bytes 0B 77), so a frame is read by
# its length, never by scanning for the end byte; serial_length_transport does that.
#
# The commands this transport polls come from the protocol's registry map: 0x03 (pack status),
# 0x04 (cell voltages) and 0x05 (hardware version). JBD has no addressing, so there is one pack
# per port. Writing to the pack (MOSFET control, parameters) is not implemented.
from typing import Any

from defs.common import TransportSettings

from .serial_length_transport import serial_length_transport

_JBD_DELAY_FIELDS: tuple[tuple[str, str], ...] = (
    ("charge_temperature_delays_raw", "charge_temperature"),
    ("discharge_temperature_delays_raw", "discharge_temperature"),
    ("pack_voltage_delays_raw", "pack_voltage"),
    ("cell_voltage_delays_raw", "cell_voltage"),
    ("charge_over_current_delays_raw", "charge_over_current"),
    ("discharge_over_current_delays_raw", "discharge_over_current"),
)


def _decode_jbd_packed_date(raw: int) -> str | None:
    """Decode JBD bit-packed date ((year - 2000) << 9 | month << 5 | day) to YYYY-MM-DD."""
    year: int = 2000 + ((raw >> 9) & 0x7F)
    month: int = (raw >> 5) & 0x0F
    day: int = raw & 0x1F
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None
    return f"{year:04d}-{month:02d}-{day:02d}"


class JbdPackedFieldsMixin:
    """Decodes bit-packed JBD date and protection-delay registers into synthetic fields."""

    @property
    def synthetic_fields_metadata(self) -> list[tuple[str, str, float, str, str]]:
        fields: list[tuple[str, str, float, str, str]] = [
            ("production_date", "ASCII", 1.0, "Synthetic: production date decoded from production_date_raw (YYYY-MM-DD).", ""),
            ("manufacture_date", "ASCII", 1.0, "Synthetic: configured manufacture date decoded from manufacture_date_raw (YYYY-MM-DD).", ""),
        ]
        for raw_name, prefix in _JBD_DELAY_FIELDS:
            fields.append((f"{prefix}_trigger_delay", "USHORT", 1.0, f"Synthetic: trigger delay in seconds from {raw_name} high byte.", ""))
            fields.append((f"{prefix}_release_delay", "USHORT", 1.0, f"Synthetic: release delay in seconds from {raw_name} low byte.", ""))
        return fields

    def post_process_data(self, info: dict[str, int | float | str]) -> dict[str, int | float | str]:
        super_post: Any = getattr(super(), "post_process_data", None)
        if callable(super_post):
            result: Any = super_post(info)
            info = result

        for raw_key, out_key in (("production_date_raw", "production_date"), ("manufacture_date_raw", "manufacture_date")):
            raw_val: int | float | str | None = info.get(raw_key)
            if isinstance(raw_val, int):
                decoded_date: str | None = _decode_jbd_packed_date(raw_val)
                if decoded_date is not None:
                    info[out_key] = decoded_date

        for raw_key, prefix in _JBD_DELAY_FIELDS:
            raw_val = info.get(raw_key)
            if isinstance(raw_val, int):
                info[f"{prefix}_trigger_delay"] = (raw_val >> 8) & 0xFF
                info[f"{prefix}_release_delay"] = raw_val & 0xFF

        return info

class serial_jbd(JbdPackedFieldsMixin, serial_length_transport):

    transport_type : str = "scraper"
    ''' declared here, not inherited: the web UI scanner reads this file with ast and does not follow inheritance '''

    START : bytes = b"\xdd"
    END : int = 0x77
    LENGTH_OFFSET : int = 3
    LENGTH_SIZE : int = 1
    LENGTH_ADJUST : int = 4
    ''' a frame is DD, command, status and length (4 bytes), then the data, then 2 checksum bytes and the end marker (3 bytes) '''
    MAX_FRAME : int = 128
    ''' the largest read reply is 71 bytes (32 cell voltages); a stray start byte with a bigger length is noise '''

    MAX_ADDRESS : int = 0
    ''' the protocol has no address field '''
    DEFAULT_BAUDRATE : int = 9600

    PRUNE_SHORT_PAYLOADS : bool = True
    ''' a pack with fewer cells or temperature sensors than the map has rows for simply has no such variables '''

    READ : int = 0xA5
    ''' the second byte of a read request '''
    WRITE : int = 0x5A
    ''' the second byte of a write request '''
    STATUS_OK : int = 0x00
    ''' a response whose status is anything else (0x80 is "error") carries no data '''

    MIN_FRAME : int = 7
    ''' DD, command, status, length, 2 checksum bytes and the end marker, with no data '''

    # EEPROM startup commands (>= 0x10) are only sent once, so if they are not cached, the pack must be unlocked to read them.
    CMD_ENTER_FACTORY : int = 0x00
    FACTORY_KEY : bytes = b"\x56\x78"
    CMD_EXIT_FACTORY : int = 0x01
    FACTORY_EXIT_DATA : bytes = b"\x00\x00"

    def __init__(self, settings : TransportSettings) -> None:
        super().__init__(settings)

    @staticmethod
    def calculate_checksum(data : bytes) -> int:
        ''' 0x10000 minus the sum of the bytes, as the 16-bit value the frame carries '''
        return (0x10000 - sum(data)) & 0xFFFF

    def build_frame(self, command : int, info : bytes = b"") -> bytes:
        mode: int = self.WRITE if command in (self.CMD_ENTER_FACTORY, self.CMD_EXIT_FACTORY) else self.READ
        body: bytes = bytes([command, len(info)]) + info
        return bytes([self.START[0], mode]) + body + self.calculate_checksum(body).to_bytes(2, "big") + bytes([self.END])

    def _forget_startup(self) -> None:
        super()._forget_startup()
        self._eeprom_attempted = False
        self._in_factory = False

    def _read_command(self, command : int) -> bytes | None:
        if command >= 0x10 and (not getattr(self, "_in_factory", False) or not self.connected):
            self._in_factory = False
            return None

        payload: bytes | None = super()._read_command(command)
        if payload is None and command >= 0x10 and not self.connected:
            self._in_factory = False
        return payload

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
            reply: bytes | None = self._exchange(self.CMD_ENTER_FACTORY, self.FACTORY_KEY)
            decoded: SimpleNamespace | None = self.decode_frame(reply) if reply is not None else None
            self._in_factory = decoded is not None and getattr(decoded, "command", None) == self.CMD_ENTER_FACTORY

        try:
            yield from super()._poll_commands_iter()
        finally:
            if self._in_factory:
                self._in_factory = False
                if self.connected:
                    self._exchange(self.CMD_EXIT_FACTORY, self.FACTORY_EXIT_DATA)


    def decode_frame(self, raw_frame : bytes) -> SimpleNamespace | None:
        frame: bytes = bytes(raw_frame)

        if len(frame) < self.MIN_FRAME or frame[0] != self.START[0] or frame[-1] != self.END:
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
