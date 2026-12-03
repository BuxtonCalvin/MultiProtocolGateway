# Description: HDLC-framed serial base transport: 0x7E flags, 0x7D byte stuffing and a PPP FCS-16 checksum, for protocols such as Danfoss ComLynx
# File: serial_hdlc_transport.py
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

# This module is the HDLC framing family of serial_base, and holds its two layers:
#
#   serial_hdlc_client      the wire. One instance per physical serial port. Frames are delimited by the
#                           flag byte 0x7E, the bytes 0x7E and 0x7D inside a frame are escaped (RFC 1662
#                           byte stuffing: 0x7D followed by the byte XOR 0x20), and the last two bytes
#                           before the closing flag are a 16-bit PPP frame check sequence, low byte first.
#                           The client adds all of that when it writes and removes it when it reads, so a
#                           protocol only ever sees the message content.
#   serial_hdlc_transport   the transport. One instance per config section (per device). A command/response
#                           protocol subclasses it and implements build_frame() and decode_frame().
#
# The start and end flag are the same byte, which is why this family cannot be built on
# serial_frame_transport: that client finds the end of a frame by searching for the end marker after the
# start marker, and here the first match would be the start flag itself.
#
# Half-duplex RS485 adapters often echo what they transmit. The client remembers the last message it wrote
# and drops an incoming frame that is identical to it, so the echo is never mistaken for the reply.
#
# The settings this family reads are declared to the web UI through the "_serial_base" and
# "serial_hdlc_transport" entries in classes/WebServer/transport_defaults.json, because the UI's AST
# scanner reads each transport file on its own and does not follow Python inheritance. A concrete protocol
# must also declare its own literal transport_type = "scraper" for the same reason.
import time
from types import SimpleNamespace
from typing import Any

import serial

from defs.common import TransportSettings

from .serial_base import SerialClient, serial_base

FLAG: int = 0x7E
''' frame delimiter; it only ever appears as the first and the last byte of a frame '''
ESCAPE: int = 0x7D
''' byte stuffing escape; the byte that follows it is XORed with ESCAPE_XOR '''
ESCAPE_XOR: int = 0x20

FCS_INITIAL: int = 0xFFFF
''' PPP FCS-16 starting value '''
FCS_GOOD: int = 0xF0B8
''' value the checksum takes after running over a message and its own two FCS bytes '''


def _build_fcs_table() -> tuple[int, ...]:
    ''' the 256 entry table of the reflected polynomial 0x8408 (x^16 + x^12 + x^5 + 1), as in RFC 1662 and Danfoss appendix B '''
    table: list[int] = []
    for byte in range(256):
        value: int = byte
        for _ in range(8):
            value = (value >> 1) ^ 0x8408 if value & 1 else value >> 1
        table.append(value)
    return tuple(table)


FCS_TABLE: tuple[int, ...] = _build_fcs_table()


def fcs16(data: bytes, fcs: int = FCS_INITIAL) -> int:
    ''' running PPP FCS-16 over data; start from FCS_INITIAL, and pass the previous result to continue '''
    for byte in data:
        fcs = (fcs >> 8) ^ FCS_TABLE[(fcs ^ byte) & 0xFF]
    return fcs


def calculate_fcs(content: bytes) -> bytes:
    ''' the two FCS bytes for a message, low byte first, as they are sent on the wire '''
    return (fcs16(content) ^ 0xFFFF).to_bytes(2, "little")


def stuff(data: bytes) -> bytes:
    ''' escapes every flag and escape byte: 0x7E becomes 0x7D 0x5E and 0x7D becomes 0x7D 0x5D '''
    out: bytearray = bytearray()
    for byte in data:
        if byte in (FLAG, ESCAPE):
            out.append(ESCAPE)
            out.append(byte ^ ESCAPE_XOR)
        else:
            out.append(byte)
    return bytes(out)


def unstuff(data: bytes) -> bytes | None:
    ''' reverses stuff(); None when the data ends with a dangling escape byte, which can never occur on a correct bus '''
    out: bytearray = bytearray()
    escaped: bool = False
    for byte in data:
        if escaped:
            out.append(byte ^ ESCAPE_XOR)
            escaped = False
        elif byte == ESCAPE:
            escaped = True
        else:
            out.append(byte)
    if escaped:
        return None
    return bytes(out)


class serial_hdlc_client():
    '''
    The wire layer for HDLC framed messages: one instance per physical serial port, shared by every
    transport on that port (see serial_base). Knows nothing about protocols.
    '''

    timeout: float = 5.0
    ''' seconds to wait for a valid frame '''

    READ_SLICE: float = 0.05
    ''' seconds the port waits for data on each read, so the overall timeout is honored '''

    client: serial.Serial
    ''' the serial port '''

    fcs_errors: int = 0
    ''' frames discarded because their checksum did not match, since the port was opened '''

    def __init__(self, port: str, baud: int, max_frame: int, **kwrgs: Any) -> None:
        self.port: str = port
        self.baud: int = baud
        self.max_frame: int = max_frame
        self._buffer: bytearray = bytearray()
        self._last_written: bytes = b""
        self.client = serial.Serial(port, baud, timeout=self.READ_SLICE, **kwrgs)

    @property
    def signature(self) -> tuple[int]:
        ''' what makes two transports able to share this client; the framing itself is fixed, so only the frame limit '''
        return (self.max_frame,)

    def connect(self) -> bool:
        ''' nothing to start: frames are read on demand '''
        return True

    def close(self) -> None:
        ''' release the serial port; safe to call more than once '''
        if self.client.is_open:
            self.client.close()

    def write(self, data: bytes) -> None:
        ''' sends one message content: the client appends the FCS, stuffs the bytes and adds the flags '''
        self._last_written = bytes(data)
        frame: bytes = bytes([FLAG]) + stuff(data + calculate_fcs(data)) + bytes([FLAG])
        self.client.write(frame)

    def read(self, reset_buffer: bool = True, frames: int = 1) -> bytes | None:
        '''
        Waits for one valid frame and returns its message content (flags, stuffing and FCS removed), or None
        if none arrived within the timeout. A frame whose checksum is wrong, that ends with a dangling
        escape, or that is longer than max_frame is discarded and the wait continues, as is the echo of
        the last message this client wrote.

        reset_buffer: discard anything left over from an earlier read first. The operating system's input
        buffer is not touched, because a request has already been sent and its reply may be in it.
        '''
        if reset_buffer:
            self._buffer.clear()

        deadline: float = time.monotonic() + self.timeout
        while True:
            content: bytes | None = self._take_frame()
            if content is not None:
                return content
            if time.monotonic() >= deadline:
                return None
            self._buffer += self.client.read(max(1, self.client.in_waiting))

    def _take_frame(self) -> bytes | None:
        ''' removes frames from the buffer until a valid, non-echo one is found, or returns None when more bytes are needed '''
        while True:
            start: int = self._buffer.find(FLAG)
            if start < 0:
                self._buffer.clear()  # nothing but noise
                return None
            if start > 0:
                del self._buffer[:start]

            end: int = self._buffer.find(FLAG, 1)
            if end < 0:
                if len(self._buffer) > self.max_frame * 2 + 4:
                    del self._buffer[:1]  # a start flag that never ends: look for the next one
                    continue
                return None
            if end == 1:
                del self._buffer[:1]  # two flags in a row: the second one starts the real frame
                continue

            stuffed: bytes = bytes(self._buffer[1:end])
            del self._buffer[:end]  # keep the closing flag: a sender that shares one flag between frames still works

            content: bytes | None = self._validate(stuffed)
            if content is None or content == self._last_written:
                continue
            return content

    def _validate(self, stuffed: bytes) -> bytes | None:
        ''' unstuffs one frame, checks its FCS and returns its content; None when it is not a valid frame '''
        raw: bytes | None = unstuff(stuffed)
        if raw is None or len(raw) < 3:
            return None
        if fcs16(raw) != FCS_GOOD:
            self.fcs_errors += 1
            return None
        content: bytes = raw[:-2]
        if len(content) > self.max_frame:
            return None
        return content


class serial_hdlc_transport(serial_base):

    transport_type: str = "base class"
    ''' abstract; a protocol subclass declares its own transport_type = "scraper" '''

    MAX_FRAME: int = 261
    ''' longest message content accepted: 255 data bytes plus the 6 header bytes; anything longer is noise '''
    DEFAULT_TIMEOUT: float = 5.0
    ''' seconds a response may take; a protocol sets the speed of its devices '''

    OPEN_ON_INIT: bool = False
    PRUNE_SHORT_PAYLOADS: bool = True

    def __init__(self, settings: TransportSettings) -> None:
        # Set first: serial_base opens the port during construction when OPEN_ON_INIT is True.
        self._timeout: float = float(settings.get("timeout", fallback=str(self.DEFAULT_TIMEOUT)))
        super().__init__(settings)

    # ------------------------------------------------------------------ #
    # serial_base interface                                                #
    # ------------------------------------------------------------------ #

    def _create_client(self) -> serial_hdlc_client:
        return serial_hdlc_client(self.port, self.baudrate, self.MAX_FRAME, **self._serial_parameters())

    def _check_shared_client(self, shared: SerialClient) -> None:
        if isinstance(shared, serial_hdlc_client) and shared.signature != (self.MAX_FRAME,):
            msg: str = f"{type(self).__name__} on {self.port} frames messages differently from the section that opened the port"
            raise ValueError(msg)

    def _prepare_client(self, client: SerialClient) -> None:
        if not isinstance(client, serial_hdlc_client):
            msg: str = f"{type(self).__name__} needs a serial_hdlc_client, got {type(client).__name__}"
            raise TypeError(msg)
        client.timeout = self._timeout

    def _client_timeout(self) -> float:
        return self._timeout

    # ------------------------------------------------------------------ #
    # command/response                                                     #
    # ------------------------------------------------------------------ #

    def build_frame(self, command: int, info: bytes = b"") -> bytes:
        ''' the request's message content; the client adds the FCS, the byte stuffing and the flags '''
        raise NotImplementedError

    def decode_frame(self, raw_frame: bytes) -> SimpleNamespace | None:
        '''
        Validates a response's message content and returns a namespace whose `payload` is the data the
        protocol map reads from; None if the message is invalid or the device reported an error. If the
        protocol echoes the request's command, also set `command`, and a reply to a different command is dropped.
        '''
        raise NotImplementedError

    def _read_command(self, command: int) -> bytes | None:
        frame: bytes | None = self._exchange(command)
        if not frame:
            return None

        decoded: SimpleNamespace | None = self.decode_frame(frame)
        if decoded is None:
            return None

        # a protocol whose replies echo the command can say so, and a reply to something else is dropped
        echoed: Any = getattr(decoded, "command", None)
        if echoed is not None and echoed != command:
            self._log.warning(f"{type(self).__name__} sent command {command:#08x} but the reply is for {echoed:#08x}; ignored")
            return None

        payload: Any = decoded.payload
        return bytes(payload) if payload is not None else None
