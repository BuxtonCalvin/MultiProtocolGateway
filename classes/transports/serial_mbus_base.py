# Description: shared base for the M-Bus transports: the EN 13757 telegram codec, the multi-telegram read cycle and the decoding of data records into protocol map values
# File: serial_mbus_base.py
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

# M-Bus (EN 13757-2 link layer, EN 13757-3 application layer) is the meter bus that Socomec's Countis P M-BUS meters and
# most utility meters speak. The master asks, the meter answers, and the answer is a list of self-describing data records.
#
#   SND_NKE    10 40 <address> <checksum> 16        reset the link; the meter answers E5
#   REQ_UD2    10 5B|7B <address> <checksum> 16     ask for data; 5B has the frame count bit (FCB) clear, 7B set
#   RSP_UD     68 L L 68 08 <address> 72 <12 byte header> <records> <checksum> 16
#
# A data record is DIF (and DIFE bytes while bit 7 is set), VIF (and VIFE bytes while bit 7 is set) and the value, which is
# little-endian and as long as the DIF says. A DIF of 1F at the end of a telegram means "more data": the master toggles the
# frame count bit and asks again, and the meter answers with its next telegram (a "subtelegram"). A DIF of 0F ends the
# last one. A value of 7F, 7FFF or 7FFFFFFF (all but the sign bit set) means "not available".
#
# MPG does not interpret the record: the protocol map selects it by bytes. A map row's register is
#
#   <telegram>:<DIF> <VIF> [<VIFE> ...][#<n>]       for example   1:04 06   3:04 86 FC 01   3:04 06#2
#
# where <telegram> is the 1-based number of the telegram in the answer (the "subtelegram" of the manufacturer's tables), the
# bytes are the DIF, VIF and VIFE bytes in hex, and #<n> picks the nth record with those bytes in that telegram (the first
# needs no suffix). The unit column carries the record's scale (0.001A, 0.01V), as in any other map.
#
# serial_mbus reads this over an RS485 or M-Bus level converter (2400 baud, 8 data bits, even parity, one stop bit) and
# serial_network_mbus over TCP. The reading cycle never writes to the meter.
from types import SimpleNamespace
from typing import NamedTuple

from classes.protocol_settings import Data_Type, WriteMode, registry_map_entry

from .serial_base import serial_base


class mbus_record(NamedTuple):
    ''' one data record of a telegram '''
    key : str
    ''' the DIF, VIF and VIFE bytes in hex, separated by spaces '''
    data : bytes
    ''' the value bytes as they arrived (little-endian) '''


class mbus_telegram(NamedTuple):
    ''' the decoded answer of one REQ_UD2 '''
    address : int
    records : list[mbus_record]
    more : bool
    ''' True when the telegram ended with 1F: the meter has another one to send '''


class mbus_codec():
    '''
    The M-Bus frames: building the requests and checking and splitting an answer. Pure functions of bytes, with no state,
    so both transports share them and the tests can hold them to published frames.
    '''

    START_SHORT : int = 0x10
    START_LONG : int = 0x68
    STOP : int = 0x16
    ACK : int = 0xE5

    C_SND_NKE : int = 0x40
    C_REQ_UD2_FCB0 : int = 0x5B
    C_REQ_UD2_FCB1 : int = 0x7B
    C_RSP_UD : int = 0x08
    CI_VARIABLE_LSB : int = 0x72

    HEADER_LENGTH : int = 12
    ''' identification (4), manufacturer (2), version, medium, access number, status, signature (2) '''

    DATA_LENGTHS : dict[int, int] = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 4, 6: 6, 7: 8, 8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 14: 6}
    ''' the length of a value by the low nibble of its DIF; 13 is variable length and 15 is special '''

    @staticmethod
    def checksum(data : bytes) -> int:
        ''' the sum of the bytes modulo 256 '''
        return sum(data) & 0xFF

    @staticmethod
    def short_frame(control : int, address : int) -> bytes:
        ''' a short frame, the one the master uses for SND_NKE and REQ_UD2 '''
        return bytes([mbus_codec.START_SHORT, control, address, (control + address) & 0xFF, mbus_codec.STOP])

    @staticmethod
    def long_frame(control : int, address : int, ci : int, data : bytes = b"") -> bytes:
        ''' a long frame (what a meter answers with); the length counts C, A, CI and the data '''
        body: bytes = bytes([control, address, ci]) + data
        return bytes([mbus_codec.START_LONG, len(body), len(body), mbus_codec.START_LONG]) + body + bytes([mbus_codec.checksum(body), mbus_codec.STOP])

    @staticmethod
    def parse_long(frame : bytes, verify : bool = True) -> tuple[int, int, int, bytes] | None:
        '''
        Checks a long frame and returns (control, address, ci, data), or None if it is not valid. verify=False skips the
        checksum, for a link that is known to corrupt it.
        '''
        if len(frame) < 9 or frame[0] != mbus_codec.START_LONG or frame[3] != mbus_codec.START_LONG or frame[1] != frame[2]:
            return None
        length: int = frame[1]
        if length < 3 or len(frame) != length + 6 or frame[-1] != mbus_codec.STOP:
            return None
        body: bytes = frame[4:4 + length]
        if verify and mbus_codec.checksum(body) != frame[4 + length]:
            return None
        return body[0], body[1], body[2], bytes(body[3:])

    @staticmethod
    def parse_records(data : bytes, known_keys : tuple[bytes, ...] = ()) -> tuple[list[mbus_record], bool]:
        '''
        Splits the data after the 12 byte header into records and returns them with the "more telegrams follow" flag. Stops
        at 0F or 1F (what follows is manufacturer data). A record that runs past the end ends the list.

        known_keys are the DIF and VIF bytes of the records the protocol map names. The Countis P ends one VIF, the system
        power factor FD BA F3, on a byte whose extension bit is set but is not followed by a VIFE (its phase records, FD BA F3
        FC 01, are), so the end of a key cannot always be told from its bytes. A record that starts with a known key is
        taken to be that key (the longest that matches); anything else is split by the standard rules.
        '''
        records: list[mbus_record] = []
        position: int = 0
        size: int = len(data)

        while position < size:
            dif: int = data[position]
            if dif in (0x0F, 0x1F):
                return records, dif == 0x1F
            if dif == 0x2F:
                position += 1  # idle filler
                continue

            start: int = position
            known: bytes | None = next((key for key in known_keys if data.startswith(key, start)), None)
            if known is not None:
                position = start + len(known)
                coding_known: int = dif & 0x0F
                if coding_known == 13:
                    if position >= size:
                        break
                    length_known: int = data[position]
                    position += 1
                else:
                    length_known = mbus_codec.DATA_LENGTHS.get(coding_known, 0)
                if position + length_known > size:
                    break
                records.append(mbus_record(" ".join(f"{byte:02X}" for byte in known), bytes(data[position:position + length_known])))
                position += length_known
                continue
            position += 1
            while data[position - 1] & 0x80 and position < size:  # DIFE bytes
                position += 1
            if position >= size:
                break

            first: int = data[position]
            position += 1
            if first in (0x7C, 0xFC):  # plain text VIF: a length byte and that many characters
                if position >= size:
                    break
                position += 1 + data[position]
            while data[position - 1] & 0x80 and position < size:  # VIFE bytes
                position += 1
            if position > size:
                break
            key_bytes: bytes = data[start:position]

            coding: int = dif & 0x0F
            if coding == 13:
                if position >= size:
                    break
                length: int = data[position]
                position += 1
            else:
                length = mbus_codec.DATA_LENGTHS.get(coding, 0)
            if position + length > size:
                break
            records.append(mbus_record(" ".join(f"{byte:02X}" for byte in key_bytes), bytes(data[position:position + length]), ))
            position += length

        return records, False

    @staticmethod
    def not_available(value : bytes) -> bool:
        ''' 7F, 7FFF or 7FFFFFFF: every bit but the sign bit set, which is how an M-Bus meter says it has no such value '''
        return len(value) > 0 and value[:-1] == b"\xff" * (len(value) - 1) and value[-1] == 0x7F

    @staticmethod
    def telegram(frame : bytes, verify : bool = True, known_keys : tuple[bytes, ...] = ()) -> mbus_telegram | None:
        ''' a RSP_UD frame as its address, records and "more" flag; None if it is not a valid variable-data answer '''
        parsed: tuple[int, int, int, bytes] | None = mbus_codec.parse_long(frame, verify)
        if parsed is None:
            return None
        control, address, ci, data = parsed
        if control & 0x0F != mbus_codec.C_RSP_UD or ci != mbus_codec.CI_VARIABLE_LSB or len(data) < mbus_codec.HEADER_LENGTH:
            return None
        records, more = mbus_codec.parse_records(data[mbus_codec.HEADER_LENGTH:], known_keys)
        return mbus_telegram(address, records, more)

    @staticmethod
    def keys(telegram_number : int, records : list[mbus_record]) -> dict[str, bytes]:
        ''' the records of one telegram by their map key ("1:04 06", "1:04 06#2" for the second with the same bytes) '''
        seen: dict[str, int] = {}
        keyed: dict[str, bytes] = {}
        for record in records:
            seen[record.key] = seen.get(record.key, 0) + 1
            suffix: str = "" if seen[record.key] == 1 else f"#{seen[record.key]}"
            keyed[f"{telegram_number}:{record.key}{suffix}"] = record.data
        return keyed


class serial_mbus_base(serial_base):

    transport_type : str = "base class"
    ''' abstract; the wire transports declare their own transport_type = "scraper" '''

    MIN_ADDRESS : int = 0
    MAX_ADDRESS : int = 250
    ''' primary addresses; 251 to 255 are reserved for network layer use and broadcast '''

    DEFAULT_MAX_TELEGRAMS : int = 8
    MAX_TELEGRAMS : int = 32

    SIGNED_TYPES : tuple[Data_Type, ...] = (Data_Type.SHORT, Data_Type.INT, Data_Type.INT64)

    def _set_mbus_options(self, send_nke : bool, max_telegrams : int, ignore_checksum_errors : bool) -> None:
        '''
        Stores the settings the wire transports read. They read them in their own __init__, not here, because the web UI
        scanner finds a transport's settings by reading that transport's file and does not follow inheritance.
        '''
        if not 1 <= max_telegrams <= self.MAX_TELEGRAMS:
            msg: str = f"{type(self).__name__} max_telegrams must be 1 to {self.MAX_TELEGRAMS}, got {max_telegrams}"
            raise ValueError(msg)
        self.send_nke: bool = send_nke
        ''' reset the link with SND_NKE before every read, so the telegram count always starts at the first '''
        self._max_telegrams: int = max_telegrams
        self.ignore_checksum_errors: bool = ignore_checksum_errors
        ''' accept answers that fail their checksum; off by default '''

    # ------------------------------------------------------------------ #
    # frames                                                               #
    # ------------------------------------------------------------------ #

    def build_frame(self, command : int, info : bytes = b"") -> bytes:
        ''' a short frame: the command is the control field (SND_NKE or REQ_UD2 with the frame count bit) '''
        return mbus_codec.short_frame(command, self.address)

    def decode_frame(self, raw_frame : bytes) -> SimpleNamespace | None:
        ''' validates the answer of this transport's meter; the payload is its telegram's data '''
        if raw_frame == bytes([mbus_codec.ACK]):
            return SimpleNamespace(ack=True, payload=b"")

        telegram: mbus_telegram | None = mbus_codec.telegram(raw_frame, verify=not self.ignore_checksum_errors, known_keys=self._known_keys())
        if telegram is None:
            self._log.warning(f"M-Bus answer is not a valid RSP_UD (length, checksum or control field): {raw_frame.hex(' ')}")
            return None
        if telegram.address != self.address:
            self._log.debug(f"M-Bus answer from address {telegram.address}, not {self.address}; ignored")
            return None
        return SimpleNamespace(ack=False, payload=raw_frame, telegram=telegram)

    def _round_trip(self, command : int, info : bytes) -> bytes | None:
        ''' one request and the answer to it; each wire transport implements it with its own exchange '''
        raise NotImplementedError

    # ------------------------------------------------------------------ #
    # reading                                                              #
    # ------------------------------------------------------------------ #

    def _active_entries(self) -> list[registry_map_entry]:
        ''' the rows that name an M-Bus record and are not switched off (a row shipped read-disabled is not read, so its telegram is not either) '''
        return [
            entry for entry in self._registry_map()
            if entry.register_key and not entry.description_source and entry.write_mode != WriteMode.READDISABLED
        ]

    def _known_keys(self) -> tuple[bytes, ...]:
        ''' the DIF and VIF bytes of the active rows' records, longest first, for the parser (see mbus_codec.parse_records) '''
        keys: set[bytes] = set()
        for entry in self._active_entries():
            _telegram, _separator, text = entry.register_key.partition(":")
            try:
                keys.add(bytes.fromhex(text.split("#", 1)[0].replace(" ", "")))
            except ValueError:
                continue
        return tuple(sorted(keys, key=len, reverse=True))

    def _has_startup_rows(self) -> bool:
        return any(entry.read_at_startup for entry in self._active_entries())

    def _needed_telegrams(self, startup : bool) -> int:
        '''
        The highest telegram the protocol map has a row in, so a read stops there and does not collect the rest. The rows that
        are read once per connection (the meter's information telegram) and the rows read every cycle are counted apart,
        because the telegrams cannot be skipped: reaching telegram 7 means reading 1 to 6 first.
        '''
        needed: int = 0
        for entry in self._active_entries():
            if entry.read_at_startup != startup:
                continue
            head: str = entry.register_key.split(":", 1)[0]
            if head.isdecimal():
                needed = max(needed, int(head))
        return min(needed or 1, self._max_telegrams)

    def _poll_commands(self) -> list[int]:
        ''' command 0 reads the telegrams the polled rows need; command 1 reads those of the startup rows, once '''
        return [0, 1] if self._has_startup_rows() else [0]

    def _startup_commands(self) -> set[int]:
        return {1} if self._has_startup_rows() else set()

    def _read_command(self, command : int) -> bytes | None:
        '''
        One read of the meter: reset the link, then ask for telegrams until the meter says there are no more (or the map
        needs no more), toggling the frame count bit each time. Returns the records as "key=hex" lines, or None if the
        first telegram never arrived.
        '''
        if self.send_nke:
            self._round_trip(mbus_codec.C_SND_NKE, b"")  # the E5 answer is not needed; a lost one costs nothing

        wanted: int = self._needed_telegrams(startup=command == 1)
        lines: list[str] = []
        control: int = mbus_codec.C_REQ_UD2_FCB1  # after a reset the first request has the frame count bit set
        for number in range(1, wanted + 1):
            frame: bytes | None = self._round_trip(control, b"")
            decoded: SimpleNamespace | None = self.decode_frame(frame) if frame is not None else None
            if decoded is None or decoded.ack:
                self._log.warning(f"M-Bus telegram {number} from address {self.address} did not arrive; {number - 1} read")
                break
            telegram: mbus_telegram = decoded.telegram
            lines += [f"{key}={value.hex()}" for key, value in mbus_codec.keys(number, telegram.records).items()]
            if not telegram.more:
                break
            control = mbus_codec.C_REQ_UD2_FCB0 if control == mbus_codec.C_REQ_UD2_FCB1 else mbus_codec.C_REQ_UD2_FCB1

        return "\n".join(lines).encode("ascii") if lines else None

    def _encode_value(self, entry : registry_map_entry, value : bytes) -> bytes | None:
        '''
        The bytes the protocol map decodes this entry's value from: the record's little-endian value as a number of the
        entry's own width and sign. None for a value the meter marks "not available".
        '''
        if mbus_codec.not_available(value):
            return None
        data_type : Data_Type = entry.data_type
        try:
            signed: bool = data_type in self.SIGNED_TYPES
            number: int = int.from_bytes(value, "little", signed=signed)
            size: int = max(1, Data_Type.getSize(data_type) // 8)
            return number.to_bytes(size, "big", signed=signed)
        except OverflowError:
            return None

    def _process_raw(self, raw_data : dict[int, bytes]) -> dict[str, int | float | str]:
        if self.protocolSettings is None:
            return {}

        records: dict[str, bytes] = {}
        for payload in raw_data.values():
            for line in payload.decode("ascii", "replace").splitlines():
                key, separator, text = line.partition("=")
                if separator:
                    try:
                        records[key] = bytes.fromhex(text)
                    except ValueError:
                        continue
        if not records:
            return {}

        entries: list[registry_map_entry] = self._registry_map()
        values: dict[int, bytes] = {}
        for entry in self._active_entries():
            value: bytes | None = records.get(entry.register_key)
            if value is None:
                continue
            encoded: bytes | None = self._encode_value(entry, value)
            if encoded is not None:
                values[entry.register] = encoded

        return self.protocolSettings.process_registery(values, registry_map=entries) if values else {}
