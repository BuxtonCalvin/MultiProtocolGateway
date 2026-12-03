# Description: shared base for the SolarMax MaxComm transports: the MaxComm text frame codec and the read loop that turns key queries into protocol map values
# File: serial_maxcomm_base.py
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

# MaxComm (also called MaxTalk) is the text protocol of SolarMax S, P and MT series inverters. The inverter has no
# registers: it answers a list of three or four letter keys with the value of each, in hexadecimal.
#
#   request    {FB;<inverter>;<length>|64:<KEY>;<KEY>;...|<checksum>}
#   response   {<inverter>;FB;<length>|64:<KEY>=<hex>;<KEY>=<hex>;...|<checksum>}
#
#   FB         the master's own address
#   inverter   the inverter's address as two hexadecimal digits (the "address" setting, in decimal)
#   length     the length of the whole frame, braces included, in hexadecimal (two digits while it is below 256)
#   64         the data port: a read. Writes use another port and are not implemented here
#   checksum   the sum of the ASCII codes of everything between "{" and the "|" that precedes the checksum, kept to
#              16 bits and sent as four uppercase hexadecimal digits
#
# One query may carry many keys, but an inverter answers only so many in one frame, so the keys are sent in batches
# (keys_per_query). A key the inverter does not have is left out of the answer. SYS answers two values, "4E28,0"; the
# protocol map names the second one "SYS,1", so a key written "<KEY>,<n>" selects the nth comma separated part.
#
# The protocol is not documented publicly: the manufacturer's interface description is licensed and may not be
# disclosed, and what is here is what the community learned by watching the traffic (the frames, the checksum, and the
# scale of each key). A protocol map is therefore a list of keys with their scales, and the keys a given model supports
# are found by trying them.
#
# serial_maxcomm reads this over RS485 and serial_network_maxcomm over TCP (port 12345 on an inverter with a network
# card, or a serial server on the RS485 bus). Both use this base, which holds everything that does not depend on the
# wire: the codec, the batches, and the decoding. The transports only read.
from types import SimpleNamespace

from classes.protocol_settings import Data_Type, registry_map_entry

from .serial_base import serial_base


class maxcomm_codec():
    '''
    The MaxComm frame: building a request and checking and splitting a reply. Pure functions of strings, with no
    state, so the RS485 and network transports share them and tests can hold them to published frames.
    '''

    SOURCE : str = "FB"
    ''' the address the master writes as its own '''
    PORT : str = "64"
    ''' the data port, which reads values '''

    @staticmethod
    def checksum(text : str) -> int:
        ''' the sum of the ASCII codes, kept to 16 bits '''
        return sum(text.encode("ascii", "replace")) & 0xFFFF

    @staticmethod
    def build_request(address : int, keys : list[str], braces : bool = True) -> str:
        '''
        The request for these keys. The length field counts the whole frame including the braces, and the digits of the
        field itself, so it is worked out for two digits and again for three if the frame is that long.
        '''
        data: str = f"|{maxcomm_codec.PORT}:{';'.join(keys)}|"
        digits: int = 2
        while True:
            length: int = 1 + len(maxcomm_codec.SOURCE) + 1 + 2 + 1 + digits + len(data) + 4 + 1
            if len(f"{length:X}") <= digits:
                break
            digits += 1
        body: str = f"{maxcomm_codec.SOURCE};{address:02X};{length:0{digits}X}{data}"
        frame: str = f"{body}{maxcomm_codec.checksum(body):04X}"
        return "{" + frame + "}" if braces else frame

    @staticmethod
    def parse_reply(frame : str, verify : bool = True) -> tuple[int, str] | None:
        '''
        Checks a reply and returns the inverter address it came from and the data after the "64:" port, or None if it is
        not a valid reply. The braces are optional (the RS485 client removes them). verify=False skips the checksum and
        the length, for a link that is known to corrupt or reformat frames.
        '''
        text: str = frame.strip()
        framed: bool = text.startswith("{") and text.endswith("}")
        if framed:
            text = text[1:-1]
        elif text.startswith("{") or text.endswith("}"):
            return None

        sections: list[str] = text.split("|")
        if len(sections) != 3 or len(sections[2]) != 4:
            return None
        header, data, received = sections
        fields: list[str] = header.split(";")
        if len(fields) != 3 or fields[1].upper() != maxcomm_codec.SOURCE:
            return None
        if not data.startswith(f"{maxcomm_codec.PORT}:"):
            return None

        try:
            address: int = int(fields[0], 16)
            length: int = int(fields[2], 16)
            checksum: int = int(received, 16)
        except ValueError:
            return None

        if verify:
            if checksum != maxcomm_codec.checksum(f"{header}|{data}|"):
                return None
            if length != len(text) + 2:
                return None

        return address, data[len(maxcomm_codec.PORT) + 1:]

    @staticmethod
    def parse_records(data : str) -> dict[str, str]:
        ''' "KEY=value;KEY=value" as key -> value, with keys upper-cased; a key repeated in the answer keeps its last value '''
        records: dict[str, str] = {}
        for item in data.split(";"):
            key, separator, value = item.partition("=")
            if separator and key:
                records[key.strip().upper()] = value.strip()
        return records


class serial_maxcomm_base(serial_base):

    transport_type : str = "base class"
    ''' abstract; the wire transports declare their own transport_type = "scraper" '''

    MIN_ADDRESS : int = 0
    MAX_ADDRESS : int = 255
    ''' the inverter address is two hexadecimal digits '''

    DEFAULT_KEYS_PER_QUERY : int = 16
    MAX_KEYS_PER_QUERY : int = 40

    FRAME_BRACES : bool = True
    ''' whether build_frame writes the braces: the RS485 client adds them itself, a network stream does not '''

    TEXT_TYPES : tuple[Data_Type, ...] = (Data_Type.ASCII, Data_Type.STRING, Data_Type.STRING16, Data_Type.STRING32)
    SIGNED_TYPES : tuple[Data_Type, ...] = (Data_Type.SHORT, Data_Type.INT, Data_Type.INT64)

    def _set_maxcomm_options(self, keys_per_query : int, ignore_checksum_errors : bool) -> None:
        '''
        Stores the settings the wire transports read. They read them in their own __init__, not here, because the web UI
        scanner finds a transport's settings by reading that transport's file and does not follow inheritance.
        '''
        if not 1 <= keys_per_query <= self.MAX_KEYS_PER_QUERY:
            msg: str = f"{type(self).__name__} keys_per_query must be 1 to {self.MAX_KEYS_PER_QUERY}, got {keys_per_query}"
            raise ValueError(msg)
        self._keys_per_query: int = keys_per_query
        self.ignore_checksum_errors: bool = ignore_checksum_errors
        ''' accept replies that fail the checksum or the length check; off by default '''

    # ------------------------------------------------------------------ #
    # frames                                                               #
    # ------------------------------------------------------------------ #

    def build_frame(self, command : int, info : bytes = b"") -> bytes:
        ''' the request for the keys in info (key;key;...); the command is only a batch number and is not sent '''
        keys: list[str] = [key for key in info.decode("ascii").split(";") if key]
        return maxcomm_codec.build_request(self.address, keys, self.FRAME_BRACES).encode("ascii")

    def decode_frame(self, raw_frame : bytes) -> SimpleNamespace | None:
        ''' validates a reply from this transport's inverter; the payload is its "KEY=value;KEY=value" data '''
        parsed: tuple[int, str] | None = maxcomm_codec.parse_reply(raw_frame.decode("ascii", "replace"), verify=not self.ignore_checksum_errors)
        if parsed is None:
            self._log.warning(f"MaxComm reply is malformed or fails its checksum or length: {raw_frame!r}")
            return None

        address, data = parsed
        if address != self.address:
            self._log.debug(f"MaxComm reply from inverter {address:02X}, not {self.address:02X}; ignored")
            return None
        return SimpleNamespace(address=address, payload=data.encode("ascii"))

    def _round_trip(self, command : int, info : bytes) -> bytes | None:
        ''' one request and the reply to it; each wire transport implements it with its own exchange '''
        raise NotImplementedError

    # ------------------------------------------------------------------ #
    # batches                                                              #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _base_key(register_key : str) -> str:
        ''' the key sent to the inverter: "SYS,1" is the second value of SYS '''
        return register_key.split(",", 1)[0].strip().upper()

    def _batches(self) -> list[tuple[bool, list[str]]]:
        '''
        The queries a cycle sends, as (startup, keys). The map's keys are taken in order of first appearance and split
        into the keys that are read once per connection (every row of the key is a startup row) and the rest, then each
        group into queries of at most keys_per_query. A query's number is its place in this list, startup queries first,
        so a startup query never carries a key that has to be read every cycle.
        '''
        startup: dict[str, bool] = {}
        for entry in self._registry_map():
            if entry.description_source or not entry.register_key:
                continue
            key: str = self._base_key(entry.register_key)
            startup[key] = startup.get(key, True) and entry.read_at_startup

        once: list[str] = [key for key, only_startup in startup.items() if only_startup]
        polled: list[str] = [key for key, only_startup in startup.items() if not only_startup]
        size: int = self._keys_per_query
        batches: list[tuple[bool, list[str]]] = [(True, once[i:i + size]) for i in range(0, len(once), size)]
        batches += [(False, polled[i:i + size]) for i in range(0, len(polled), size)]
        return batches

    def _poll_commands(self) -> list[int]:
        return list(range(len(self._batches())))

    def _startup_commands(self) -> set[int]:
        return {number for number, (startup, _keys) in enumerate(self._batches()) if startup}

    # ------------------------------------------------------------------ #
    # reading                                                              #
    # ------------------------------------------------------------------ #

    def _read_command(self, command : int) -> bytes | None:
        batches: list[tuple[bool, list[str]]] = self._batches()
        if not 0 <= command < len(batches):
            return None

        frame: bytes | None = self._round_trip(command, ";".join(batches[command][1]).encode("ascii"))
        if frame is None:
            return None

        decoded: SimpleNamespace | None = self.decode_frame(frame)
        return bytes(decoded.payload) if decoded is not None else None

    def _encode_value(self, entry : registry_map_entry, text : str) -> bytes | None:
        '''
        The bytes the protocol map decodes this entry's value from, or None if the text is not a value of that type.
        MaxComm numbers are hexadecimal without padding; a signed type takes the two's complement of its own width.
        '''
        data_type: Data_Type = entry.data_type
        if data_type in self.TEXT_TYPES:
            return text.encode("ascii", "replace")

        try:
            number: int = int(text, 16)
            size: int = max(1, Data_Type.getSize(data_type) // 8)
            if data_type in self.SIGNED_TYPES and number >= 1 << (8 * size - 1):
                number -= 1 << (8 * size)
            return number.to_bytes(size, "big", signed=data_type in self.SIGNED_TYPES)
        except (ValueError, OverflowError):
            return None

    def _process_raw(self, raw_data : dict[int, bytes]) -> dict[str, int | float | str]:
        if self.protocolSettings is None:
            return {}

        records: dict[str, str] = {}
        for payload in raw_data.values():
            records.update(maxcomm_codec.parse_records(payload.decode("ascii", "replace")))
        if not records:
            return {}

        entries: list[registry_map_entry] = self._registry_map()
        values: dict[int, bytes] = {}
        for entry in entries:
            if entry.description_source or not entry.register_key:
                continue
            text: str | None = records.get(self._base_key(entry.register_key))
            if text is None:
                continue

            # A value of several parts is "4E28,0": the key alone is the first part, "SYS,1" the second.
            _key, _separator, part = entry.register_key.partition(",")
            pieces: list[str] = text.split(",")
            index: int = int(part) if part.strip().isdecimal() else 0
            if index >= len(pieces):
                continue
            text = pieces[index]

            encoded: bytes | None = self._encode_value(entry, text)
            if encoded is not None:
                values[entry.register] = encoded

        return self.protocolSettings.process_registery(values, registry_map=entries) if values else {}
