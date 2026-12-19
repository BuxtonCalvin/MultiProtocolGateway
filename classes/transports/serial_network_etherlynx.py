# Description: Danfoss EtherLynx transport: reads TLX Pro, FLX and SLX solar inverters over their Ethernet port, one parameter per UDP request, with the same registry maps as the RS485 ComLynx transport
# File: serial_network_etherlynx.py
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

# EtherLynx is the Ethernet version of the Danfoss ComLynx protocol: the inverter's Ethernet port answers UDP
# datagrams on port 48004 (TLX Pro, TLX Pro+, FLX and SLX; UniLynx has no Ethernet port). It is specified in the
# Danfoss "ComLynx and EtherLynx User Guide" (L00410320-04_01), chapter 5 and appendix D.2, which this module
# follows. The reference implementation volschin/Danfoss-TLX-2-HA (etherlynx.py) was used to cross-check it.
#
# A datagram is a 52 byte header followed by the data:
#
#   0-11    source serial number, zero terminated (a master that is not an inverter makes one up)
#   12-35   destination serial number, zero terminated (empty in a full broadcast)
#   36      data offset in 32 bit words (13, the header size, bits 0-4)
#   37      flags: 0x01 E error, 0x02 SB single broadcast, 0x04 GB group, 0x08 FB full broadcast, 0x10 SYN,
#           0x20 RES response wanted, 0x40 R this is a response
#   38      transaction number: a new request gets a new number, a retransmission keeps it, a response repeats it
#   39      message id: 1 ping, 2 get or set parameters, 3 get or set text
#   40-43   total data length, big endian
#   44-51   sequence and acknowledge number, zero here
#
# Ping (message 1) has no data. The inverter answers with the same message, and its own serial number in the
# source field. This is how the inverter is found: the serial number is needed to address it afterwards.
#
# Get parameters (message 2) carries the number of parameters in the first data byte and, for each parameter, 8 bytes:
#
#   attributes (bit 0 error, bits 1-4 type, bit 5 set)   modules (destination in the high nibble)   index   sub-index
#   value, 4 bytes, big endian (a small value is right aligned)
#
# The request leaves the value at zero; the response has the value, or an error code when the error bit is set.
#
# How this module maps onto a registry map: exactly as serial_comlynx does. The map's register column is 0xMMIISS.N,
# the module, index and sub-index of the parameter and the byte offset into its 4 value bytes, so the maps for
# serial_comlynx (danfoss_tlx and danfoss_slx) are read unchanged. The value bytes are reversed on arrival,
# because the maps expect the ComLynx order (LSB first) and EtherLynx sends them most significant first.
# What is different:
#
#   * there is no Get Node Information message. The serial number row (0x13.12) is filled from the serial number the
#     ping returned, and the product number row is not published.
#   * each parameter is one datagram and one reply, like the RS485 transport. The guide does not give the largest
#     datagram an inverter accepts, so parameters are not batched.
#
# Settings read here are declared to the web UI through classes/WebServer/transport_defaults.json: host is the
# inverter's IP address, port defaults to 48004 and network_protocol must be udp.
import select
import socket
import time
from types import SimpleNamespace

from classes.protocol_settings import registry_map_entry
from defs.common import TransportSettings

from .serial_comlynx import (
    COMMAND_NODE_INFORMATION,
    COMMAND_PING,
    MODULE_MAX,
    NODE_INFORMATION_LENGTH,
    parameter_command,
)
from .serial_network import serial_network

ETHERLYNX_PORT: int = 48004
HEADER_SIZE: int = 52
""" 13 words of 4 bytes: the smallest header, and the one the guide describes """
DATA_OFFSET_WORDS: int = 13
MAX_FRAME: int = 1024
""" a datagram larger than this is not an EtherLynx datagram (the client reads at most this many bytes of one) """

SOURCE_SERIAL_LENGTH: int = 12
DESTINATION_LENGTH: int = 24

FLAG_ERROR: int = 0x01
FLAG_SINGLE_BROADCAST: int = 0x02
FLAG_FULL_BROADCAST: int = 0x08
FLAG_RESPONSE_NEEDED: int = 0x20
FLAG_RESPONSE: int = 0x40

MESSAGE_PING: int = 1
MESSAGE_PARAMETER: int = 2

PARAMETER_BYTES: int = 8
""" attributes, modules, index, sub-index and the 4 value bytes """
ATTRIBUTE_ERROR: int = 0x01

MASTER_SERIAL: str = "MPG"
""" the guide asks a master that is not an inverter for a serial number that is not in the network """
BROADCAST_ADDRESS: str = "255.255.255.255"


def padded(text: str, length: int) -> bytes:
    """a zero terminated string in a field of `length` bytes: bytes after the terminating zero must be zero"""
    return text.encode("ascii", errors="replace")[: length - 1].ljust(length, b"\x00")


def build_header(
    source: str,
    destination: str,
    flags: int,
    transaction: int,
    message_id: int,
    data_length: int,
) -> bytes:
    """the 52 byte header of any EtherLynx message"""
    return (
        padded(source, SOURCE_SERIAL_LENGTH)
        + padded(destination, DESTINATION_LENGTH)
        + bytes([DATA_OFFSET_WORDS, flags, transaction & 0xFF, message_id])
        + data_length.to_bytes(4, "big")
        + bytes(8)
    )


def ping_packet(source: str, transaction: int) -> bytes:
    """a ping with the full broadcast flag, as the guide's network scan sends it, and a response wanted"""
    return build_header(
        source,
        "",
        FLAG_FULL_BROADCAST | FLAG_RESPONSE_NEEDED,
        transaction,
        MESSAGE_PING,
        0,
    )


def parameter_packet(
    source: str,
    destination: str,
    module: int,
    index: int,
    sub_index: int,
    transaction: int,
) -> bytes:
    """a get request for one parameter, addressed to one inverter by its serial number"""
    data: bytes = (
        bytes([1, 0, 0, 0])
        + bytes([0x00, (module << 4) | module, index, sub_index])
        + bytes(4)
    )
    return (
        build_header(
            source,
            destination,
            FLAG_SINGLE_BROADCAST | FLAG_RESPONSE_NEEDED,
            transaction,
            MESSAGE_PARAMETER,
            len(data),
        )
        + data
    )


def response_matches(frame: bytes, message_id: int, transaction: int) -> bool:
    """whether a datagram is the response to the request with this message id and transaction number: late, duplicate and foreign datagrams are not"""
    return (
        len(frame) >= HEADER_SIZE
        and bool(frame[37] & FLAG_RESPONSE)
        and frame[39] == message_id
        and frame[38] == transaction & 0xFF
    )


def source_serial(frame: bytes) -> str:
    """the serial number of the node that sent a datagram"""
    return (
        frame[:SOURCE_SERIAL_LENGTH].split(b"\x00")[0].decode("ascii", errors="replace")
    )


def scan_ethernet(
    address: str, port: int, timeout: float, source: str = MASTER_SERIAL
) -> list[tuple[str, str]]:
    """
    The guide's EtherLynx network scan (appendix D.2): one full broadcast ping, and every inverter on the network
    answers it. Returns the (IP address, serial number) of each that answered within `timeout` seconds. The
    full duplex Ethernet keeps the replies intact however many arrive at once.
    """
    found: list[tuple[str, str]] = []
    sock: socket.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.bind(("", 0))
        sock.sendto(ping_packet(source, 0), (address, port))
        deadline: float = time.monotonic() + timeout
        while True:
            remaining: float = deadline - time.monotonic()
            if remaining <= 0 or not select.select([sock], [], [], remaining)[0]:
                break
            data, sender = sock.recvfrom(MAX_FRAME)
            serial: str = source_serial(data)
            if (
                response_matches(data, MESSAGE_PING, 0)
                and serial
                and (str(sender[0]), serial) not in found
            ):
                found.append((str(sender[0]), serial))
    except OSError:
        return found
    finally:
        sock.close()
    return found


class serial_network_etherlynx(serial_network):
    transport_type: str = "scraper"

    DEFAULT_PORT: int = ETHERLYNX_PORT
    DEFAULT_NETWORK_PROTOCOL: str = "udp"
    DEFAULT_TIMEOUT: float = 3.0
    """ seconds a response may take: the inverter answers a datagram within milliseconds, so this only matters when one is lost """
    DEFAULT_SCAN_TIMEOUT: float = 2.0

    def __init__(self, settings: TransportSettings) -> None:
        scan_timeout: float = float(
            settings.get("scan_timeout", fallback=str(self.DEFAULT_SCAN_TIMEOUT))
        )
        if scan_timeout <= 0:
            msg: str = f"{type(self).__name__} scan_timeout must be greater than 0, got {scan_timeout}"
            raise ValueError(msg)

        self._inverter_serial: str | None = None
        """ the serial number the ping returned; the inverter is addressed by it """
        self._transaction_counter: int = 0
        self._transaction: int = 0
        self._scan: bool = settings.getboolean("scan", fallback=False)
        """ broadcast a ping when connecting and log every inverter that answers """
        self._scan_timeout: float = scan_timeout
        self._scan_address: str = settings.get(
            "scan_address", fallback=BROADCAST_ADDRESS
        ).strip()
        self._scanned: bool = False
        self.inverters: list[tuple[str, str]] = []
        """ the (IP address, serial number) of each inverter the last scan found """
        super().__init__(settings)
        if self._network_protocol != "udp":
            msg = f"{type(self).__name__} network_protocol must be udp, got '{self._network_protocol}'"
            raise ValueError(msg)

    @property
    def inverter_serial(self) -> str | None:
        """the serial number of the inverter that answered the last ping"""
        return self._inverter_serial

    # ------------------------------------------------------------------ #
    # frames                                                               #
    # ------------------------------------------------------------------ #

    @staticmethod
    def extract_frame(buffer: bytearray) -> bytes | None:
        """one datagram: the header says how long it is; bytes that are not a datagram are discarded"""
        if len(buffer) < HEADER_SIZE:
            return None
        header_size: int = (buffer[36] & 0x1F) * 4
        total: int = header_size + int.from_bytes(buffer[40:44], "big")
        if header_size < HEADER_SIZE or total > MAX_FRAME:
            buffer.clear()
            return None
        if len(buffer) < total:
            return None
        frame: bytes = bytes(buffer[:total])
        del buffer[:total]
        return frame

    def _next_transaction(self) -> int:
        """a new request gets the next transaction number; a retransmission keeps its number"""
        self._transaction_counter = (self._transaction_counter + 1) & 0xFF
        return self._transaction_counter

    def build_frame(self, command: int, info: bytes = b"") -> bytes:
        """the request for a registry command, with the current transaction number: a parameter read or a ping"""
        if command == COMMAND_PING:
            return ping_packet(MASTER_SERIAL, self._transaction)
        module: int = (command >> 16) & 0xFF
        if command > 0xFFFFFF or not 1 <= module <= MODULE_MAX:
            msg: str = f"{type(self).__name__} command {command:#x} is neither a ping nor 0xMMIISS with a module 1-{MODULE_MAX}"
            raise ValueError(msg)
        if self._inverter_serial is None:
            msg = (
                f"{type(self).__name__} does not know the inverter's serial number yet"
            )
            raise ValueError(msg)
        return parameter_packet(
            MASTER_SERIAL,
            self._inverter_serial,
            module,
            (command >> 8) & 0xFF,
            command & 0xFF,
            self._transaction,
        )

    def decode_frame(self, raw_frame: bytes) -> SimpleNamespace | None:
        """
        Validates a response and returns its command and payload, or None. A ping response has an empty payload and
        carries the serial number. A parameter response's payload is the 4 value bytes, turned round to LSB first.
        A parameter the inverter reports an error for (it does not have it) is dropped quietly.
        """
        if len(raw_frame) < HEADER_SIZE or not raw_frame[37] & FLAG_RESPONSE:
            self._log.debug(
                f"{type(self).__name__} dropped a datagram that is not a response: {raw_frame.hex()}"
            )
            return None
        if raw_frame[37] & FLAG_ERROR:
            self._log.debug(
                f"{type(self).__name__} inverter reported an error for message {raw_frame[39]}: {raw_frame[HEADER_SIZE : HEADER_SIZE + 4].hex()}"
            )
            return None

        message_id: int = raw_frame[39]
        if message_id == MESSAGE_PING:
            return SimpleNamespace(
                command=COMMAND_PING, payload=b"", serial=source_serial(raw_frame)
            )
        if message_id != MESSAGE_PARAMETER:
            self._log.warning(
                f"{type(self).__name__} dropped a response of unknown message {message_id}"
            )
            return None

        data: bytes = raw_frame[(raw_frame[36] & 0x1F) * 4 :]
        if len(data) < 4 + PARAMETER_BYTES or data[0] < 1:
            self._log.warning(
                f"{type(self).__name__} dropped a parameter response with {len(data)} data bytes"
            )
            return None
        attributes: int = data[4]
        module: int = data[5] & 0x0F
        index: int = data[6]
        sub_index: int = data[7]
        command: int = parameter_command(module, index, sub_index)
        if attributes & ATTRIBUTE_ERROR:
            self._log.debug(
                f"{type(self).__name__} parameter {command:#08x} does not exist or is not supported by this inverter (error {data[8:12].hex()})"
            )
            return None
        return SimpleNamespace(
            command=command,
            payload=bytes(reversed(data[8:12])),
            data_type=(attributes >> 1) & 0x0F,
        )

    def _poll_commands(self) -> list[int]:
        """the registry map's commands, without any that this protocol cannot send: those are reported once and skipped"""
        commands: list[int] = []
        for command in super()._poll_commands():
            if command == COMMAND_NODE_INFORMATION or (
                command <= 0xFFFFFF and 1 <= command >> 16 <= MODULE_MAX
            ):
                commands.append(command)
            else:
                self._log.warning(
                    f"{type(self).__name__} ignores registry command {command:#x}: expected 0xMMIISS with a module 1-{MODULE_MAX}, or {COMMAND_NODE_INFORMATION:#x}"
                )
        return commands

    def _registry_map(self) -> list[registry_map_entry]:
        """the protocol's map without the product number row: EtherLynx has no Get Node Information, so the product number is not known"""
        return self._drop_entries(super()._registry_map(), {"product_number"})

    # ------------------------------------------------------------------ #
    # reading                                                              #
    # ------------------------------------------------------------------ #

    def _node_information(self) -> bytes | None:
        """the Get Node Information data the map reads the serial number from: built from the serial number the ping returned"""
        if self._inverter_serial is None:
            return None
        serial: bytes = self._inverter_serial.encode("ascii", errors="replace")[
            :11
        ].ljust(11)
        return (
            b" " * 11 + b"\x00" + serial + b"\x00" + bytes(NODE_INFORMATION_LENGTH - 24)
        )

    def _read_command(self, command: int) -> bytes | None:
        """
        Reads one parameter: the request is sent, and sent once more with the same transaction number if no response
        comes (a datagram can be lost; the guide keeps the number on a retransmission). Only the response with that
        transaction number is taken, so a late answer to an earlier request is never mistaken for this one.
        """
        if command == COMMAND_NODE_INFORMATION:
            return self._node_information()

        transaction: int = self._next_transaction()
        self._transaction = transaction
        frame: bytes | None = None
        for _ in range(2):
            frame = self._exchange_until(
                command,
                lambda candidate: response_matches(
                    candidate, MESSAGE_PARAMETER, transaction
                ),
            )
            if frame is not None:
                break
        if frame is None:
            return None

        decoded: SimpleNamespace | None = self.decode_frame(frame)
        if decoded is None:
            return None
        if decoded.command != command:
            self._log.warning(
                f"{type(self).__name__} asked for {command:#08x} but the response is for {decoded.command:#08x}; ignored"
            )
            return None
        return bytes(decoded.payload)

    # ------------------------------------------------------------------ #
    # connection                                                           #
    # ------------------------------------------------------------------ #

    def _handshake(self) -> bool:
        """pings the inverter; True when it answers, and its serial number is kept for addressing it. An inverter that is off does not answer."""
        transaction: int = self._next_transaction()
        self._transaction = transaction
        frame: bytes | None = self._exchange_until(
            COMMAND_PING,
            lambda candidate: response_matches(candidate, MESSAGE_PING, transaction),
        )
        serial: str = source_serial(frame) if frame else ""
        if not serial:
            self._log.debug(
                f"{type(self).__name__} inverter at {self.port} did not answer a ping"
            )
            return False

        self._inverter_serial = serial
        self._log.info(f"EtherLynx inverter at {self.port}: serial {serial}")
        if self._scan and not self._scanned:
            self._scan_network()
        return True

    def _scan_network(self) -> None:
        """broadcasts one ping (guide appendix D.2) and logs every inverter that answers"""
        self._scanned = True
        self.inverters = scan_ethernet(
            self._scan_address, self._network_port, self._scan_timeout
        )
        if not self.inverters:
            self._log.info(
                f"{type(self).__name__} scan to {self._scan_address} found no inverter; broadcasts may not cross to this network"
            )
            return
        for address, serial in self.inverters:
            self._log.info(f"EtherLynx inverter found: {address}, serial {serial}")
