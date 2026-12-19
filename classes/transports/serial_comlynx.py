# Description: Danfoss ComLynx RS485 transport: reads TLX, TLX Pro, TLX Pro+ and other Danfoss solar inverter parameters one request at a time
# File: serial_comlynx.py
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

# Danfoss ComLynx is the RS485 protocol of Danfoss solar inverters (UniLynx, TripleLynx, TLX, TLX Pro,
# TLX Pro+, FLX and ULX). It is NOT Modbus: a master asks an inverter for one parameter at a time and the
# inverter answers with that parameter. The protocol is specified in Danfoss "ComLynx and EtherLynx User
# Guide" (L00410320-04_01), chapters 3 and 4 and appendices B and C, which this module follows.
#
# What a message looks like (message content; the framing family adds the flags, byte stuffing and FCS):
#
#   0xFF 0x03   source (2)   destination (2)   size (1)   type (1)   data (size bytes)
#
#   Addresses are 16 bits: network (bits 15-12), subnet (bits 11-8) and node address (bits 7-0). The
#   master of the guide's examples is node (0, 0, 2).
#
#   Ping (type 0x15)                  data is empty; the reply (0x95) proves the node is there.
#   Get Node Information (type 0x13)  data is 29 wildcard bytes (0xFF); the reply holds the product number
#                                     (11 characters), a NUL, the serial number (11 characters), a NUL, and
#                                     the network, subnet and address.
#   Embedded CAN Kingdom (type 0x01)  how a parameter is read. The 10 data bytes are
#                                         0xC8  destination module (low nibble)  source module and page
#                                         parameter index  parameter sub-index  flags and data type
#                                         4 value bytes, LSB first
#                                     The inverter forwards the request over its internal CAN bus to the
#                                     module that holds the parameter and returns its answer.
#
# How this module maps onto a registry map (protocols/danfoss/danfoss_tlx.registry_map.csv): the map's
# register column is the "command", and the byte after the dot is the offset into the reply's 4 value bytes.
#
#   0xMMIISS.0   a parameter: MM destination module (1-13; 8 is the TLX communication board), II parameter
#                index, SS parameter sub-index
#   0x13.0       the Get Node Information data (product number at offset 0, serial number at offset 12)
#
# Parameter values arrive LSB first, so the protocol file sets "byteorder": "little_endian_byte_swap-DCBA".
#
# The inverters sleep at night: there is no reply, which is not an error. A failed ping leaves the
# transport disconnected and it is tried again on the next cycle.
#
# Finding a node: with scan = true the transport scans the RS485 network the way the guide's chapter 4.3.2.1
# and appendix D.1 do, before it first pings the configured node. A broadcast ping goes to each network (1-14);
# for a network that answers, to each of its subnets (0-14); for a subnet that answers, a ping to each of its
# 255 addresses, and a Get Node Information to every node that answers. Nodes that answer a broadcast do so at
# the same time, so what the master sees is unreadable and is only taken as "somebody answered"; an individual
# ping is answered by one node and is read. Every node found is logged. If the configured network, subnet and
# address are not among them and exactly one node answered, that node is used.
import re
import threading
import time
from dataclasses import dataclass
from types import SimpleNamespace

from defs.common import TransportSettings

from .serial_hdlc_transport import serial_hdlc_client, serial_hdlc_transport

HEADER: bytes = b"\xff\x03"
''' ComLynx address and control bytes that start every message '''

COMMAND_NODE_INFORMATION: int = 0x13
''' registry command for the Get Node Information message; it is also the message type id '''
COMMAND_PING: int = 0x15
''' not a registry command: only the handshake sends it; it is also the message type id '''
MESSAGE_EMBEDDED_CAN: int = 0x01
''' message type id of the Embedded CAN Kingdom message, which carries parameter requests '''

NODE_INFORMATION_LENGTH: int = 29
''' data bytes of a Get Node Information message '''
PARAMETER_DATA_LENGTH: int = 10
''' data bytes of an Embedded CAN Kingdom parameter message '''

DOCUMENT_NUMBER: int = 0xC8
''' first data byte of every Embedded CAN Kingdom message '''
SOURCE_MODULE_RS485: int = 0xD
''' the module id of the RS485 interface, used as the source module of requests '''

FLAG_REPLY_REQUESTED: int = 0x80
''' z bit: set in requests '''
FLAG_REPLY: int = 0x40
''' r bit: set in replies '''
FLAG_FAILURE: int = 0x20
''' s bit: set in a reply when the parameter does not exist or is not supported '''

ERROR_TRANSMISSION: int = 0x40
ERROR_APPLICATION: int = 0x20
ERROR_NAMES: dict[int, str] = {
    0x01: "FCS checksum error",
    0x02: "framing error",
    0x03: "buffer overflow",
    0x04: "byte timeout",
    0x10: "message not supported",
    0x11: "request was not carried out",
    0x12: "illegal number of data bytes",
    0xA0: "missing CAN reply (module absent or off)",
}
''' error codes carried by a reply with an error bit set (guide chapter 4.2.3) '''

MODULE_MAX: int = 0xF

ADDRESS_BROADCAST: int = 0xFF
SUBNET_BROADCAST: int = 0xF
''' wildcard address and subnet numbers (guide chapter 4.2.1.1) '''
NETWORKS: range = range(1, 15)
SUBNETS: range = range(0, 15)
ADDRESSES: range = range(0, 255)
''' what a scan visits: networks 1-14, subnets 0-14 and addresses 0-254 '''
SCAN_RETRY_SECONDS: float = 600.0
''' a scan that finds nothing (the inverters sleep at night) is not repeated sooner than this '''


@dataclass(frozen=True)
class comlynx_node:
    ''' a node found by a network scan '''

    network: int
    subnet: int
    address: int
    product: str
    serial: str

    def __str__(self) -> str:
        return f"{self.network}.{self.subnet}.{self.address} (product {self.product or '?'}, serial {self.serial or '?'})"


def parameter_command(module: int, index: int, sub_index: int) -> int:
    ''' packs a parameter into its registry command: 0xMMIISS '''
    return (module << 16) | (index << 8) | sub_index


class serial_comlynx(serial_hdlc_transport):

    transport_type: str = "scraper"

    DEFAULT_BAUDRATE: int = 19200
    ''' the ComLynx RS485 speed; the guide specifies 8 data bits, no parity and 1 stop bit '''
    DEFAULT_TIMEOUT: float = 1.0
    ''' replies come within 60 ms, so a second is generous '''
    MIN_ADDRESS: int = 0
    MAX_ADDRESS: int = 254
    ''' node addresses; 255 is the broadcast address '''

    DEFAULT_NETWORK: int = 1
    DEFAULT_SUBNET: int = 0
    DEFAULT_MASTER_ADDRESS: int = 2
    ''' the master of the guide's examples is node (0, 0, 2) '''

    def __init__(self, settings: TransportSettings) -> None:
        # Set first: serial_base validates the address and may open the port during construction.
        network: int = settings.getint("network", fallback=self.DEFAULT_NETWORK)
        subnet: int = settings.getint("subnet", fallback=self.DEFAULT_SUBNET)
        master_address: int = settings.getint("master_address", fallback=self.DEFAULT_MASTER_ADDRESS)
        if not 1 <= network <= 14:
            msg: str = f"{type(self).__name__} network must be 1-14, got {network}"
            raise ValueError(msg)
        if not 0 <= subnet <= 14:
            msg = f"{type(self).__name__} subnet must be 0-14, got {subnet}"
            raise ValueError(msg)
        if not self.MIN_ADDRESS <= master_address <= self.MAX_ADDRESS:
            msg = f"{type(self).__name__} master_address must be {self.MIN_ADDRESS}-{self.MAX_ADDRESS}, got {master_address}"
            raise ValueError(msg)

        scan_timeout: float = float(settings.get("scan_timeout", fallback="0.2"))
        if scan_timeout <= 0:
            msg = f"{type(self).__name__} scan_timeout must be greater than 0, got {scan_timeout}"
            raise ValueError(msg)

        self.network: int = network
        self.subnet: int = subnet
        self._master: bytes = bytes([0x00, master_address])
        ''' the master is node (0, 0, master_address) '''
        self._scan: bool = settings.getboolean("scan", fallback=False)
        ''' scan the RS485 network for nodes when connecting '''
        self._scan_timeout: float = scan_timeout
        ''' seconds each scan ping waits for a reply; UniLynx answers a ping within 70 ms '''
        self._scanned: bool = False
        self._next_scan: float = 0.0
        self.nodes: list[comlynx_node] = []
        ''' the nodes the last scan found '''
        super().__init__(settings)

    # ------------------------------------------------------------------ #
    # addressing                                                           #
    # ------------------------------------------------------------------ #

    @property
    def _node(self) -> bytes:
        ''' the 16 bit address of the inverter this transport talks to: network, subnet and node address '''
        return bytes([(self.network << 4) | self.subnet, self.address])

    # ------------------------------------------------------------------ #
    # requests                                                             #
    # ------------------------------------------------------------------ #

    def _message(self, message_type: int, data: bytes) -> bytes:
        ''' header, addresses, size, type and data '''
        return self._message_to(self._node, message_type, data)

    def _message_to(self, destination: bytes, message_type: int, data: bytes) -> bytes:
        ''' a message from the master to any destination address, which may be a broadcast '''
        return HEADER + self._master + destination + bytes([len(data), message_type]) + data

    def build_frame(self, command: int, info: bytes = b"") -> bytes:
        ''' the request for a registry command: a parameter read, Get Node Information or Ping '''
        if command == COMMAND_PING:
            return self._message(COMMAND_PING, b"")
        if command == COMMAND_NODE_INFORMATION:
            return self._message(COMMAND_NODE_INFORMATION, b"\xff" * NODE_INFORMATION_LENGTH)

        module: int = (command >> 16) & 0xFF
        index: int = (command >> 8) & 0xFF
        sub_index: int = command & 0xFF
        if command > 0xFFFFFF or not 1 <= module <= MODULE_MAX:
            msg: str = f"{type(self).__name__} command {command:#x} is neither a node command nor 0xMMIISS with a module 1-{MODULE_MAX}"
            raise ValueError(msg)

        data: bytes = bytes(
            [
                DOCUMENT_NUMBER,
                module,
                SOURCE_MODULE_RS485 << 4,
                index,
                sub_index,
                FLAG_REPLY_REQUESTED,
                0x00,
                0x00,
                0x00,
                0x00,
            ]
        )
        return self._message(MESSAGE_EMBEDDED_CAN, data)

    def _poll_commands(self) -> list[int]:
        ''' the registry map's commands, without any that this protocol cannot send: those are reported once and skipped '''
        commands: list[int] = []
        for command in super()._poll_commands():
            if command in (COMMAND_NODE_INFORMATION, COMMAND_PING) or (command <= 0xFFFFFF and 1 <= command >> 16 <= MODULE_MAX):
                commands.append(command)
            else:
                self._log.warning(f"{type(self).__name__} ignores registry command {command:#x}: expected 0xMMIISS with a module 1-{MODULE_MAX}, or {COMMAND_NODE_INFORMATION:#x}")
        return commands

    # ------------------------------------------------------------------ #
    # replies                                                              #
    # ------------------------------------------------------------------ #

    def decode_frame(self, raw_frame: bytes) -> SimpleNamespace | None:
        '''
        Validates a reply and returns its command and payload, or None. The payload is the 4 parameter value
        bytes (LSB first) of a parameter read, the 29 data bytes of Get Node Information, and empty for a Ping.

        The direction is decided by the addresses (a reply is addressed to the master and comes from the node
        asked), not by the type byte's reply bit, because the guide's own example of a parameter reply leaves
        that bit clear.
        '''
        if len(raw_frame) < 8 or raw_frame[:2] != HEADER:
            self._log.warning(f"{type(self).__name__} dropped a message that does not start with {HEADER.hex(' ')}: {raw_frame.hex(' ')}")
            return None

        source: bytes = raw_frame[2:4]
        destination: bytes = raw_frame[4:6]
        size: int = raw_frame[6]
        message_type: int = raw_frame[7]
        data: bytes = raw_frame[8:]

        if destination != self._master:
            return None  # for another master on the bus
        if source != self._node:
            self._log.debug(f"{type(self).__name__} ignored a reply from node {source.hex()} while waiting for {self._node.hex()}")
            return None
        if len(data) != size:
            self._log.warning(f"{type(self).__name__} reply declares {size} data bytes but carries {len(data)}")
            return None

        if message_type & (ERROR_TRANSMISSION | ERROR_APPLICATION):
            self._log_error(message_type, data)
            return None

        kind: int = message_type & 0x1F
        if kind == COMMAND_PING:
            return SimpleNamespace(command=COMMAND_PING, payload=b"")
        if kind == COMMAND_NODE_INFORMATION:
            if size != NODE_INFORMATION_LENGTH:
                self._log.warning(f"{type(self).__name__} node information reply has {size} data bytes, expected {NODE_INFORMATION_LENGTH}")
                return None
            return SimpleNamespace(command=COMMAND_NODE_INFORMATION, payload=data)
        if kind == MESSAGE_EMBEDDED_CAN:
            return self._decode_parameter(data)

        self._log.warning(f"{type(self).__name__} dropped a reply of unknown message type {message_type:#04x}")
        return None

    def _decode_parameter(self, data: bytes) -> SimpleNamespace | None:
        ''' the 10 data bytes of an Embedded CAN Kingdom reply '''
        if len(data) != PARAMETER_DATA_LENGTH or data[0] != DOCUMENT_NUMBER:
            self._log.warning(f"{type(self).__name__} dropped a malformed parameter reply: {data.hex(' ')}")
            return None

        module: int = data[2] >> 4
        index: int = data[3]
        sub_index: int = data[4]
        flags: int = data[5]
        command: int = parameter_command(module, index, sub_index)

        if not flags & FLAG_REPLY:
            self._log.warning(f"{type(self).__name__} dropped a parameter message that is not a reply: {data.hex(' ')}")
            return None
        if flags & FLAG_FAILURE:
            self._log.debug(f"{type(self).__name__} parameter {command:#08x} does not exist or is not supported by this inverter")
            return None

        return SimpleNamespace(command=command, payload=bytes(data[6:10]), data_type=flags & 0x0F)

    def _log_error(self, message_type: int, data: bytes) -> None:
        ''' reports an error reply; a missing CAN reply is only debug, because inverter modules are off at night '''
        code: int = data[0] if data else 0
        name: str = ERROR_NAMES.get(code, "unknown error")
        kind: str = "transmission" if message_type & ERROR_TRANSMISSION else "application"
        text: str = f"{type(self).__name__} node {self._node.hex()} replied with a {kind} error {code:#04x}: {name}"
        if code == 0xA0:
            self._log.debug(text)
        else:
            self._log.warning(text)

    # ------------------------------------------------------------------ #
    # connection                                                           #
    # ------------------------------------------------------------------ #

    def _handshake(self) -> bool:
        ''' pings the inverter; True when it answers, and its identity is logged. An inverter that is asleep does not answer. '''
        if self._scan and not self._scanned and time.monotonic() >= self._next_scan:
            self._scan_and_choose()
        frame: bytes | None = self._exchange(COMMAND_PING)
        decoded: SimpleNamespace | None = self.decode_frame(frame) if frame else None
        if decoded is None or decoded.command != COMMAND_PING:
            self._log.debug(f"{type(self).__name__} node {self._node.hex()} on {self.port} did not answer a ping")
            return False

        information: bytes | None = self._read_command(COMMAND_NODE_INFORMATION)
        if information:
            product: str = re.sub(r"[^\x20-\x7e]", "", information[0:11].decode("ascii", errors="replace")).strip()
            serial: str = re.sub(r"[^\x20-\x7e]", "", information[12:23].decode("ascii", errors="replace")).strip()
            self._log.info(f"ComLynx node {self.network}.{self.subnet}.{self.address} on {self.port}: product {product}, serial {serial}")
        return True

    # ------------------------------------------------------------------ #
    # scanning the network                                                 #
    # ------------------------------------------------------------------ #

    def _probe(self, destination: bytes, message_type: int, data: bytes) -> tuple[bytes | None, bool]:
        '''
        Sends one message to any destination and waits scan_timeout for the reply. Returns the reply's message content
        (None when no valid frame came) and whether anything was heard at all: several nodes that answer a broadcast
        at once produce bytes that are not a valid frame, and those still mean that somebody is there.
        '''
        if self._client is None:
            try:  # a scan can be asked for before connect(): open the port the way connect() does, without its handshake
                opened: object = self._acquire_client()
                self._prepare_client(self._hdlc_client_of(opened))
                self._hdlc_client_of(opened).connect()
            except (OSError, ValueError) as err:
                self._log.warning(f"{type(self).__name__} cannot scan: failed to open serial port {self.port}: {err}")
                return None, False
        client: serial_hdlc_client = self._hdlc_client_of(self._client)
        request: bytes = self._message_to(destination, message_type, data)

        bus_lock: threading.Lock | None = self.bus_lock
        if bus_lock is not None:
            bus_lock.acquire()
        try:
            with self._get_port_lock():
                saved: float = client.timeout
                errors: int = client.fcs_errors
                client.timeout = self._scan_timeout
                try:
                    client.write(request)
                    frame: bytes | None = client.read()
                finally:
                    client.timeout = saved
                heard: bool = frame is not None or client.fcs_errors > errors
        finally:
            if bus_lock is not None:
                bus_lock.release()
        return frame, heard

    def _hdlc_client_of(self, client: object) -> serial_hdlc_client:
        if not isinstance(client, serial_hdlc_client):
            msg: str = f"{type(self).__name__} needs a serial_hdlc_client, got {type(client).__name__}"
            raise TypeError(msg)
        return client

    def _reply_data(self, frame: bytes | None, source: bytes, kind: int) -> bytes | None:
        ''' the data of a reply of this kind that came from `source` and is addressed to the master, else None '''
        if frame is None or len(frame) < 8 or frame[:2] != HEADER:
            return None
        if frame[2:4] != source or frame[4:6] != self._master or frame[7] & 0x1F != kind or frame[7] & (ERROR_TRANSMISSION | ERROR_APPLICATION):
            return None
        data: bytes = frame[8:]
        return data if len(data) == frame[6] else None

    def _pings_back(self, network: int, subnet: int, address: int) -> bool:
        ''' whether somebody answers a ping to this address; a wildcard address (see ADDRESS_BROADCAST) is answered by any node there '''
        destination: bytes = bytes([(network << 4) | subnet, address])
        frame, heard = self._probe(destination, COMMAND_PING, b"")
        if address == ADDRESS_BROADCAST or subnet == SUBNET_BROADCAST:
            return heard
        return self._reply_data(frame, destination, COMMAND_PING) is not None

    def _identify(self, network: int, subnet: int, address: int) -> comlynx_node:
        ''' asks a node that answered a ping for its Get Node Information; a node that does not answer it is still reported, with no names '''
        destination: bytes = bytes([(network << 4) | subnet, address])
        frame, _ = self._probe(destination, COMMAND_NODE_INFORMATION, b"\xff" * NODE_INFORMATION_LENGTH)
        data: bytes | None = self._reply_data(frame, destination, COMMAND_NODE_INFORMATION)
        if data is None or len(data) != NODE_INFORMATION_LENGTH:
            return comlynx_node(network, subnet, address, "", "")
        product: str = re.sub(r"[^\x20-\x7e]", "", data[0:11].decode("ascii", errors="replace")).strip()
        serial: str = re.sub(r"[^\x20-\x7e]", "", data[12:23].decode("ascii", errors="replace")).strip()
        return comlynx_node(network, subnet, address, product, serial)

    def scan_network(self) -> list[comlynx_node]:
        '''
        Finds the nodes on the RS485 network the way the guide does (chapter 4.3.2.1): a broadcast ping to each
        network, then to each subnet of a network that answered, then a ping to every address of a subnet that
        answered, and Get Node Information from each node that answered. Takes about scan_timeout seconds for
        every ping nobody answers, so a subnet with a node on it costs about a minute at the default.
        '''
        found: list[comlynx_node] = []
        for network in NETWORKS:
            if not self._pings_back(network, SUBNET_BROADCAST, ADDRESS_BROADCAST):
                continue
            for subnet in SUBNETS:
                if not self._pings_back(network, subnet, ADDRESS_BROADCAST):
                    continue
                for address in ADDRESSES:
                    if self._pings_back(network, subnet, address):
                        found.append(self._identify(network, subnet, address))
        return found

    def _scan_and_choose(self) -> None:
        '''
        Runs the scan, logs what it found and, if the configured node is not there but exactly one node is,
        uses that one. A scan that finds nothing (the inverters sleep at night) is tried again after SCAN_RETRY_SECONDS.
        '''
        self._log.info(f"{type(self).__name__} is scanning the ComLynx network on {self.port}; this takes a while")
        self.nodes = self.scan_network()
        if not self.nodes:
            self._next_scan = time.monotonic() + SCAN_RETRY_SECONDS
            self._log.info(f"{type(self).__name__} found no node on {self.port}; the inverters may be asleep")
            return

        self._scanned = True
        for node in self.nodes:
            self._log.info(f"ComLynx node found on {self.port}: {node}")

        configured: tuple[int, int, int] = (self.network, self.subnet, self.address)
        if configured in {(node.network, node.subnet, node.address) for node in self.nodes}:
            return
        if len(self.nodes) == 1:
            only: comlynx_node = self.nodes[0]
            self._log.warning(f"ComLynx node {self.network}.{self.subnet}.{self.address} did not answer; using the only node found, {only.network}.{only.subnet}.{only.address}")
            self.network, self.subnet, self.address = only.network, only.subnet, only.address
            self.addresses = [only.address]
        else:
            self._log.warning(f"ComLynx node {self.network}.{self.subnet}.{self.address} did not answer and {len(self.nodes)} other nodes did; set network, subnet and address to one of them")
