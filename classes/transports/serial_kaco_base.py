# Description: the Kaco standard protocol (series "00") shared by serial_kaco (RS485) and serial_network_kaco (TCP or UDP)
# File: serial_kaco_base.py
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

# The Kaco standard protocol is ASCII command/response, 9600 8N1. The inverter has no registers.
#
#   request     #<address, two digits><command><CR>
#   command 0   <LF>*<aa>0 <status> <Udc> <Idc> <Pdc> <Uac> <Iac> <Pac> <T> <E day> <checksum byte>[ <type>]<CR>
#   command 3   <LF>[*<aa>3 ]<peak W> <E day> <counter> <E total> <h today> <h counter> <h total><CR>
#   command 8   <LF>*<aa>8 <firmware><CR>
#   command 9   <LF>*<aa>9 <type> <checksum byte><CR>
#
# The command 0 fields are fixed width, and the checksum is one byte: the sum of everything from "*" to the space
# before it, modulo 256. That byte can be any value, CR and LF included, so a reply is not cut at the first CR.
#
# The protocol map is text keyed: "0,1" is the first value of command 0, and a command with a single value is its
# own key ("9"). The series "000xi" park inverters (command byte 4) and the CRC16 "generic protocol" of the newer
# Kaco units (command byte n) use other layouts and are not read. This transport only reads.
from types import SimpleNamespace

from classes.protocol_settings import Data_Type, WriteMode, registry_map_entry

from .serial_base import serial_base


class kaco_codec():
    ''' The Kaco frames: pure functions of bytes, so tests can hold them to captured replies. '''

    CMD0_CHECKSUM_OFFSET : int = 57
    ''' index of the checksum byte, counted from the leading LF '''
    CMD0_FIELDS : tuple[tuple[int, int], ...] = ((6, 9), (10, 15), (16, 21), (22, 27), (28, 33), (34, 39), (40, 45), (46, 49), (50, 56))
    ''' status, Udc, Idc, Pdc, Uac, Iac, Pac, temperature, daily energy '''
    CMD3_FIELD_COUNT : int = 7

    @staticmethod
    def build_request(address : int, command : str) -> bytes:
        return f"#{address:02d}{command}\r".encode("ascii")

    @staticmethod
    def is_complete(raw : bytes, command : str) -> bool:
        ''' True when raw (starting at its LF) is a whole reply; False when only silence can tell '''
        if command == "0":
            # The checksum byte may itself be CR, so the terminator is the first CR after it.
            return raw.find(b"\r", kaco_codec.CMD0_CHECKSUM_OFFSET + 1) >= 0
        if command in ("3", "8"):
            return b"\r" in raw
        return False  # command 9 ends with a checksum byte that may itself be CR

    @staticmethod
    def _header(raw : bytes, command : str) -> int | None:
        ''' the address in a "<LF>*<aa><command>" header, or None if raw has no such header '''
        if len(raw) < 5 or not raw.startswith(b"\n*") or raw[4:5] != command.encode("ascii") or not raw[2:4].isdigit():
            return None
        return int(raw[2:4])

    @staticmethod
    def parse_reply(raw : bytes, command : str, verify : bool = True) -> tuple[int | None, list[str]] | None:
        '''
        The address a reply came from and its values as text, or None if it is not a valid reply to this command.
        The address is None for a command 3 reply without a header. verify=False skips the command 0 checksum.
        '''
        address: int | None = kaco_codec._header(raw, command)

        if command == "0":
            offset: int = kaco_codec.CMD0_CHECKSUM_OFFSET
            if address is None or len(raw) <= offset:
                return None
            if verify and sum(raw[1:offset]) & 0xFF != raw[offset]:
                return None
            values: list[str] = [raw[start:end].decode("ascii", "replace").strip() for start, end in kaco_codec.CMD0_FIELDS]
            return address, values

        if command == "3":
            if not raw.startswith(b"\n"):
                return None
            line: bytes = raw[1:].split(b"\r", 1)[0]
            if line.startswith(b"*"):
                if address is None:
                    return None
                line = line[4:]
            values = line.decode("ascii", "replace").split()
            return (address, values) if len(values) == kaco_codec.CMD3_FIELD_COUNT else None

        if address is None:
            return None
        body: bytes = raw[5:]
        if command == "9":
            end: int = body.rfind(b"\r")
            body = body[:end] if end >= 0 else body
            if body[-2:-1] == b" ":
                body = body[:-2]  # the trailing " <checksum>"
        else:
            body = body.split(b"\r", 1)[0]
        text: str = body.decode("ascii", "replace").strip()
        return (address, [text]) if text else None


class serial_kaco_base(serial_base):

    transport_type : str = "base class"
    ''' abstract; the wire transports declare their own transport_type = "scraper" '''

    MIN_ADDRESS : int = 0
    MAX_ADDRESS : int = 32
    ''' the inverter is numbered 1-32; 0 (the address setting left out) means 1 '''

    TEXT_TYPES : tuple[Data_Type, ...] = (Data_Type.ASCII, Data_Type.STRING, Data_Type.STRING16, Data_Type.STRING32)

    ignore_checksum_errors : bool = False
    ''' accept a command 0 reply that fails its checksum; each wire transport reads the setting in its own __init__, where the web UI scanner can see it '''

    def _apply_default_address(self) -> None:
        ''' called by the wire transports once serial_base has read the address '''
        if self.address == 0:
            self.address = 1
            self.addresses = [1]

    def _round_trip(self, command : int) -> bytes | None:
        ''' one request and the reply to it '''
        return self._exchange(command)

    # ------------------------------------------------------------------ #
    # frames                                                               #
    # ------------------------------------------------------------------ #

    def build_frame(self, command : int, info : bytes = b"") -> bytes:
        ''' command is the character code of the Kaco command '''
        return kaco_codec.build_request(self.address, chr(command))

    def decode_frame(self, raw_frame : bytes, command : str = "0") -> SimpleNamespace | None:
        ''' validates a reply from this transport's inverter; the payload is its values joined by newlines '''
        parsed: tuple[int | None, list[str]] | None = kaco_codec.parse_reply(raw_frame, command, verify=not self.ignore_checksum_errors)
        if parsed is None:
            self._log.warning(f"Kaco reply to command {command} is malformed or fails its checksum: {raw_frame!r}")
            return None

        address, values = parsed
        if address is not None and address != self.address:
            self._log.debug(f"Kaco reply from inverter {address}, not {self.address}; ignored")
            return None
        return SimpleNamespace(address=address, payload="\n".join(values).encode("ascii", "replace"))

    # ------------------------------------------------------------------ #
    # polling                                                              #
    # ------------------------------------------------------------------ #

    def _keyed_entries(self) -> list[registry_map_entry]:
        return [entry for entry in self._registry_map() if entry.register_key and not entry.description_source]

    def _poll_commands(self) -> list[int]:
        ''' the commands the map's keys name, in order, without those whose rows are all read disabled '''
        commands: list[int] = []
        for entry in self._keyed_entries():
            command: int = ord(entry.register_key[0])
            if entry.write_mode != WriteMode.READDISABLED and command not in commands:
                commands.append(command)
        return commands

    def _startup_commands(self) -> set[int]:
        flags: dict[int, bool] = {}
        for entry in self._keyed_entries():
            command: int = ord(entry.register_key[0])
            flags[command] = flags.get(command, True) and entry.read_at_startup
        return {command for command, startup in flags.items() if startup}

    def _read_command(self, command : int) -> bytes | None:
        frame: bytes | None = self._round_trip(command)
        if frame is None:
            return None
        decoded: SimpleNamespace | None = self.decode_frame(frame, chr(command))
        return bytes(decoded.payload) if decoded is not None else None

    def _encode_value(self, entry : registry_map_entry, text : str) -> bytes | None:
        ''' The bytes the protocol map decodes this value from: a printed decimal becomes the integer the unit column scales. '''
        if entry.data_type in self.TEXT_TYPES:
            return text.encode("ascii", "replace")
        try:
            number: int = round(float(text) / (entry.unit_mod or 1.0))
            size: int = max(2, Data_Type.getSize(entry.data_type) // 8)
            return number.to_bytes(size, "big", signed=entry.data_type == Data_Type.SHORT)
        except (ValueError, OverflowError):
            return None

    def _process_raw(self, raw_data : dict[int, bytes]) -> dict[str, int | float | str]:
        if self.protocolSettings is None:
            return {}

        replies: dict[str, list[str]] = {chr(command): payload.decode("ascii", "replace").split("\n") for command, payload in raw_data.items()}
        entries: list[registry_map_entry] = self._registry_map()
        values: dict[int, bytes] = {}
        for entry in self._keyed_entries():
            command, _separator, position = entry.register_key.partition(",")
            fields: list[str] = replies.get(command, [])
            index: int = int(position) - 1 if position.isdecimal() else 0
            if not 0 <= index < len(fields):
                continue
            encoded: bytes | None = self._encode_value(entry, fields[index])
            if encoded is not None:
                values[entry.register] = encoded

        return self.protocolSettings.process_registery(values, registry_map=entries) if values else {}
