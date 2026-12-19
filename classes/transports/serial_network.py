# Description: Wireless and Ethernet base transport built on serial_base: one shared TCP or UDP client per device, stale data draining, reconnection, locking, lifecycle cleanup, scheduling and command/response polling for devices that put a serial port on the network through a serial server
# File: serial_network.py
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

# serial_network is the Wi-Fi and Ethernet framing family of serial_base. A great many batteries (and other devices)
# reach the network through a serial server: a module with a UART on one side and a TCP or UDP socket on the other
# (an Elfin EW11, a USR-TCP232, a Waveshare RS485 to Ethernet gateway, an ESP32 running a serial bridge, or the
# Wi-Fi or Ethernet module a manufacturer builds into the battery). In its transparent mode, which is what these
# modules do by default, the bytes on the socket are exactly the bytes the device would speak on a wire. That is
# what serial_base models, so everything that is not specific to a network link is inherited:
#
#   * the shared client per device, so several config sections can read one device
#   * the per-device lock, plus the gateway's bus_lock in interleaved mode
#   * scrape_target, startup rows, cycle bookkeeping, read_data / read_data_iter, cleanup()
#
# What this module adds is the socket side. serial_network_client opens a TCP connection to the serial server (or
# connects a UDP socket to it) and reads the stream on demand, without a background thread: a TCP stream arrives in
# arbitrary slices, so the client collects them and asks the protocol, through its frame finder, whether a whole
# frame has arrived. That is the same job serial_bluetooth_client does for the slices of a BLE notification.
#
# A manufacturer's protocol is a subclass of serial_network. It writes a frame finder (extract_frame), and implements
# build_frame() / decode_frame() / _read_command(), as a serial protocol does. It must also declare its own literal
# transport_type = "scraper", and have an entry in classes/WebServer/transport_defaults.json that extends
# "_network_base", because the web UI's AST scanner reads each transport file on its own and does not follow
# inheritance. Protocols that are Modbus RTU on the wire share serial_network_modbus.
#
# Three things differ from a wire and are worth knowing:
#
#   * Most serial servers accept one TCP client at a time. If another gateway, a vendor tool or a monitoring app is
#     connected to the same socket, this transport cannot connect, and the other way round.
#   * A serial server closes a connection that has been idle for a while (the timeout is a setting of the module).
#     The client notices before the next request is written and reconnects once, so a long read_interval does not
#     cost a failed cycle.
#   * The serial server does not carry the serial settings: baud rate, parity and stop bits are configured on the
#     module, and must match the device. They are not settings of this transport.
#
# A serial server that converts to Modbus TCP (an MBAP header and no CRC) is not transparent and is not read here;
# modbus_tcp reads it. Listening for a serial server that connects to the gateway, instead of the gateway connecting
# to it, is not implemented.
#
# Settings read here are declared to the web UI through the "_network_base" entry in
# classes/WebServer/transport_defaults.json.
import contextlib
import select
import socket
import threading
import time
from collections.abc import Callable
from types import SimpleNamespace

from classes.protocol_settings import registry_map_entry
from defs.common import TransportSettings

from .serial_base import SerialClient, serial_base

FrameFinder = Callable[[bytearray], bytes | None]
'''
Takes the bytes received so far, removes everything it consumes (noise before a frame, then the frame
itself) and returns the frame; returns None, leaving a partial frame in place, until a whole one has arrived.
'''

NETWORK_PROTOCOLS : tuple[str, ...] = ("tcp", "udp")
''' the transports a serial server offers: a TCP stream or UDP datagrams '''


class serial_network_client():
    '''
    The wire layer for one network device: one instance per host, port and transport, shared by every config
    section that reads it (see serial_base). Owns the socket and knows nothing about what the bytes mean beyond the
    frame finder it is given.

    It implements the SerialClient interface, so serial_base drives it like a serial port: connect() brings the link
    up (and raises OSError when it cannot), write() sends a request and read() waits for one complete frame.

    Reading is done on demand by the caller's thread, which holds the per-device lock, so there is no reader thread.
    What the device sent between two exchanges is therefore waiting in the operating system's buffer; write()
    discards it, because a reply to an earlier request is stale and must never be taken for the answer to the next.
    '''

    timeout : float = 5.0
    ''' seconds to wait for a complete frame '''
    connect_timeout : float = 10.0
    ''' seconds the connection attempt may take '''

    MAX_BUFFER : int = 4096
    ''' bytes kept when nothing is reading, so a device that streams cannot grow the buffer without end '''
    RECEIVE_SIZE : int = 1024
    ''' bytes asked of the socket at a time; a UDP datagram larger than this would be truncated, and no serial server sends one '''
    KEEPALIVE_IDLE : int = 30
    KEEPALIVE_INTERVAL : int = 10
    KEEPALIVE_COUNT : int = 3
    ''' TCP keepalive: probe after this many idle seconds, then every interval, and give up after this many; a Wi-Fi module that vanishes does not close the socket, and keepalive is how the gateway finds out '''

    def __init__(self, host : str, port : int, network_protocol : str, find_frame : FrameFinder) -> None:
        self.host: str = host
        self.port: int = port
        self.network_protocol: str = network_protocol
        self._find_frame: FrameFinder = find_frame

        self._buffer: bytearray = bytearray()
        self._request_pending: bool = False
        ''' a request was written and its reply has not been read yet, so the buffer must not be discarded '''
        self._lost: bool = False
        ''' the device closed the connection or the socket failed since the link was made '''

        self._socket_lock: threading.Lock = threading.Lock()
        self._socket: socket.socket | None = None

    @property
    def signature(self) -> tuple[str, FrameFinder]:
        ''' what makes two transports able to share this client: the kind of socket and how it finds a frame '''
        return (self.network_protocol, self._find_frame)

    @property
    def is_connected(self) -> bool:
        return self._socket is not None and not self._lost

    @property
    def endpoint(self) -> str:
        ''' the device as it is written in a log message '''
        return f"[{self.host}]:{self.port}" if ":" in self.host else f"{self.host}:{self.port}"

    # ------------------------------------------------------------------ #
    # SerialClient interface                                               #
    # ------------------------------------------------------------------ #

    def connect(self) -> bool:
        '''
        Brings the link up. A link that is already up is left alone. Raises OSError when the device cannot be
        reached, so serial_base retries on the next cycle. A UDP socket has no connection to make, so for UDP this
        only fixes the address the datagrams go to: whether the device is there is found out by its first reply.
        '''
        if self.is_connected:
            return True
        self._open()
        return True

    def close(self) -> None:
        ''' drops the link; safe to call more than once '''
        with self._socket_lock:
            sock: socket.socket | None = self._socket
            self._socket = None
        if sock is None:
            return

        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_RDWR)  # wakes a reader blocked on another thread
        with contextlib.suppress(OSError):
            sock.close()

    def write(self, data : bytes) -> None:
        '''
        Sends one request exactly as the protocol built it. Anything received before the request is stale, so it is
        discarded first; the reply that follows is kept for read(). If the device closed the connection while it was
        idle, the connection is made again once, so the request is not lost to a timeout the module set.
        '''
        sock: socket.socket | None = self._socket
        if sock is None or self._lost:
            msg: str = f"Network device {self.endpoint} is not connected"
            raise OSError(msg)

        if self._drain(sock):
            self._open()
            sock = self._socket
            if sock is None:
                msg = f"Network device {self.endpoint} is not connected"
                raise OSError(msg)

        self._request_pending = True
        try:
            sock.settimeout(self.timeout)
            sock.sendall(data)
        except (OSError, ValueError) as err:
            self._lost = True
            msg = f"Network write to {self.endpoint} failed: {err}"
            raise OSError(msg) from err

    def read(self, reset_buffer : bool = True, frames : int = 1) -> list[bytes] | bytes | None:
        '''
        Waits for one complete frame (or `frames` of them, returned as a list) and returns it whole, or None if
        none arrived within the timeout. Raises OSError if the device closes the connection while waiting.

        reset_buffer: discard whatever arrived before this call, for a device that speaks on its own and should be
        heard fresh. It does nothing after write(): the reply to that request may already be in the buffer, because
        the device can answer before this call is made.
        '''
        sock: socket.socket | None = self._socket
        if sock is None:
            msg: str = f"Network device {self.endpoint} is not connected"
            raise OSError(msg)

        deadline: float = time.monotonic() + self.timeout
        found: list[bytes] = []

        if reset_buffer and not self._request_pending and self._drain(sock):
            self._lost = True
            msg = f"Network device {self.endpoint} closed the connection"
            raise OSError(msg)
        self._request_pending = False

        while True:
            frame: bytes | None = self._find_frame(self._buffer)
            if frame is not None:
                found.append(frame)
                if len(found) >= frames:
                    return found[0] if frames == 1 else found
                continue

            remaining: float = deadline - time.monotonic()
            if remaining <= 0:
                return found or None
            self._receive(sock, remaining)

    # ------------------------------------------------------------------ #
    # the socket                                                           #
    # ------------------------------------------------------------------ #

    def _open(self) -> None:
        ''' closes whatever is open and makes a new socket; every failure reaches the caller as OSError '''
        self.close()
        try:
            sock: socket.socket = self._open_udp() if self.network_protocol == "udp" else self._open_tcp()
        except (OSError, UnicodeError) as err:
            msg: str = f"Cannot reach network device {self.endpoint} over {self.network_protocol}: {err}"
            raise OSError(msg) from err

        self._buffer.clear()
        self._request_pending = False
        self._lost = False
        with self._socket_lock:
            self._socket = sock

    def _open_tcp(self) -> socket.socket:
        sock: socket.socket = socket.create_connection((self.host, self.port), timeout=self.connect_timeout)
        with contextlib.suppress(OSError):
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)  # a request is one small write: send it now
        with contextlib.suppress(OSError):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            for name, value in (("TCP_KEEPIDLE", self.KEEPALIVE_IDLE), ("TCP_KEEPINTVL", self.KEEPALIVE_INTERVAL), ("TCP_KEEPCNT", self.KEEPALIVE_COUNT)):
                option: int | None = getattr(socket, name, None)  # not every platform has them
                if option is not None:
                    sock.setsockopt(socket.IPPROTO_TCP, option, value)
        return sock

    def _open_udp(self) -> socket.socket:
        family, kind, protocol, _, address = socket.getaddrinfo(self.host, self.port, type=socket.SOCK_DGRAM)[0]
        sock: socket.socket = socket.socket(family, kind, protocol)
        try:
            sock.settimeout(self.connect_timeout)
            sock.connect(address)
        except BaseException:
            sock.close()
            raise
        return sock

    def _drain(self, sock : socket.socket) -> bool:
        '''
        Discards what the device sent since the last exchange, from the operating system's buffer and from the
        client's. Returns True when the device has closed the connection (or the socket has failed), which for a
        TCP connection shows up as a read that returns nothing.
        '''
        self._buffer.clear()
        try:
            while select.select([sock], [], [], 0)[0]:
                if not sock.recv(self.RECEIVE_SIZE) and self.network_protocol == "tcp":
                    return True
        except (OSError, ValueError):
            return True
        return False

    def _receive(self, sock : socket.socket, timeout : float) -> None:
        ''' waits up to `timeout` seconds for the device to send something and adds it to the buffer '''
        try:
            if not select.select([sock], [], [], timeout)[0]:
                return
            data: bytes = sock.recv(self.RECEIVE_SIZE)
        except (OSError, ValueError) as err:  # ValueError: the socket was closed from another thread
            self._lost = True
            msg: str = f"Network read from {self.endpoint} failed: {err}"
            raise OSError(msg) from err

        if not data:
            if self.network_protocol == "tcp":
                self._lost = True
                msg = f"Network device {self.endpoint} closed the connection"
                raise OSError(msg)
            return  # an empty datagram carries nothing

        self._buffer += data
        if len(self._buffer) > self.MAX_BUFFER:
            del self._buffer[:len(self._buffer) - self.MAX_BUFFER]


class serial_network(serial_base):

    transport_type : str = "base class"
    ''' abstract; a protocol subclass declares its own transport_type = "scraper" '''

    DEFAULT_PORT : int = 8899
    ''' the TCP or UDP port used when the config does not set port: the factory default of several common serial-to-Wi-Fi modules (Elfin EW11, USR-WIFI232); a module has no standard port, so check the one you configured '''
    DEFAULT_NETWORK_PROTOCOL : str = "tcp"
    ''' the socket kind used when the config does not set network_protocol; a protocol that is carried by UDP datagrams declares "udp" '''
    DEFAULT_TIMEOUT : float = 5.0
    ''' seconds a response may take '''
    DEFAULT_CONNECT_TIMEOUT : float = 10.0
    RESPONSE_ATTEMPTS : int = 4
    ''' frames examined for the one a request is waiting for: a device that also pushes frames of its own gets that many chances '''

    OPEN_ON_INIT : bool = False
    ''' the network is only used in connect(), so a device that is not up at start-up is retried every cycle '''
    MAX_ADDRESS : int = 0
    ''' a network device is addressed by its host and port, not a bus address; a protocol with a unit id raises this '''

    def __init__(self, settings : TransportSettings) -> None:
        # Set first: serial_base resolves the port during construction.
        self._timeout: float = float(settings.get("timeout", fallback=str(self.DEFAULT_TIMEOUT)))
        self._connect_timeout: float = float(settings.get("connect_timeout", fallback=str(self.DEFAULT_CONNECT_TIMEOUT)))
        if self._timeout <= 0 or self._connect_timeout <= 0:
            msg: str = f"{type(self).__name__} timeout and connect_timeout must be greater than 0"
            raise ValueError(msg)

        host: str = settings.get("host", fallback="").strip()
        if not host:
            msg = f"{type(self).__name__} needs host set to the IP address or hostname of the serial server"
            raise ValueError(msg)
        self._host: str = host

        port: str = settings.get("port", fallback=str(self.DEFAULT_PORT)).strip()
        if not port.isdecimal() or not 1 <= int(port) <= 65535:
            msg = f"{type(self).__name__} needs port set to the TCP or UDP port number of the serial server (1-65535), got '{port}'"
            raise ValueError(msg)
        self._network_port: int = int(port)

        network_protocol: str = settings.get("network_protocol", fallback=self.DEFAULT_NETWORK_PROTOCOL).strip().lower()
        if network_protocol not in NETWORK_PROTOCOLS:
            msg = f"{type(self).__name__} network_protocol must be tcp or udp, got '{network_protocol}'"
            raise ValueError(msg)
        self._network_protocol: str = network_protocol

        super().__init__(settings)
        self._port_setting = self._endpoint

    @property
    def _endpoint(self) -> str:
        ''' host and port, the way serial_base identifies a device in logs and in its scrape_target '''
        return f"[{self._host}]:{self._network_port}" if ":" in self._host else f"{self._host}:{self._network_port}"

    # ------------------------------------------------------------------ #
    # serial_base interface                                                #
    # ------------------------------------------------------------------ #

    def _resolve_port(self) -> None:
        ''' there is no port to look for: the "port" is the device's host and port, and reaching it is the client's job '''
        self.port = self._endpoint
        self._client_key = f"{self.port}({self._network_protocol})"

    def _create_client(self) -> serial_network_client:
        return serial_network_client(self._host, self._network_port, self._network_protocol, type(self).extract_frame)

    def _check_shared_client(self, shared : SerialClient) -> None:
        if not isinstance(shared, serial_network_client):
            # ValueError, not TypeError: serial_base.connect() treats it as "cannot share this device" and retries
            msg: str = f"{type(self).__name__} on {self.port} cannot share a client that is not a network client"
            raise ValueError(msg)  # noqa: TRY004

        if shared.signature != (self._network_protocol, type(self).extract_frame):
            msg = f"{type(self).__name__} on {self.port} uses different frames than the section that connected to the device"
            raise ValueError(msg)

    def _prepare_client(self, client : SerialClient) -> None:
        if not isinstance(client, serial_network_client):
            msg: str = f"{type(self).__name__} needs a serial_network_client, got {type(client).__name__}"
            raise TypeError(msg)
        client.timeout = self._timeout
        client.connect_timeout = self._connect_timeout

    def _client_timeout(self) -> float:
        return self._timeout

    # ------------------------------------------------------------------ #
    # command/response                                                     #
    # ------------------------------------------------------------------ #

    @staticmethod
    def extract_frame(buffer : bytearray) -> bytes | None:
        '''
        The frame finder (see FrameFinder): removes noise and one complete frame from the front of the
        bytes received so far and returns it, or returns None while a frame is still incomplete. A
        protocol must implement it, as a static method, because transports that share a device must
        agree on it.
        '''
        raise NotImplementedError

    def build_frame(self, command : int, info : bytes = b"") -> bytes:
        ''' the complete request, exactly as it is written to the device '''
        raise NotImplementedError

    def decode_frame(self, raw_frame : bytes) -> SimpleNamespace | None:
        ''' validates a complete response and returns a namespace whose `payload` is the data the protocol map reads from; None if it is invalid '''
        raise NotImplementedError

    def connect(self) -> bool:
        '''
        serial_base.connect() plus one rule: if the connection came up but the handshake did not succeed, the link
        is taken down again. Otherwise the next cycle would find the link up and read the device without the
        handshake that decides whether this transport understands it.
        '''
        connected: bool = super().connect()
        if not connected and self._link_up():
            self.connected = False
            client: SerialClient | None = self._client
            if client is not None:
                client.close()
        return connected

    def _link_up(self) -> bool:
        '''
        Whether the connection is up right now. This is asked of the client, not of `connected`, because
        connect() runs the handshake before it sets `connected`, and the handshake exchanges frames: going by
        `connected` would reconnect from inside the connection attempt.
        '''
        client: SerialClient | None = self._client
        return isinstance(client, serial_network_client) and client.is_connected

    def _exchange_until(self, command : int, accept : Callable[[bytes], bool], info : bytes = b"") -> bytes | None:
        '''
        Sends a command and returns the first frame `accept` approves of, or None.

        A device can send frames nobody asked for (a status push, an acknowledgement, the answer to an
        earlier request that timed out), so unlike a serial read this looks at up to RESPONSE_ATTEMPTS
        frames for the right one. The bus_lock (interleaved mode) and the per-device lock are held for the
        whole round trip, as in serial_base._exchange.

        A transport whose link is down connects here, so a device that was off the network at start-up
        simply returns None until it is back. A network failure marks the transport disconnected, and the
        gateway reconnects on the next cycle.
        '''
        if not self._link_up() and not self.connect():
            return None

        bus_lock: threading.Lock | None = self.bus_lock
        if bus_lock is not None:
            bus_lock.acquire()
        try:
            with self._get_port_lock():
                try:
                    self.send_command(command, info)
                    for attempt in range(self.RESPONSE_ATTEMPTS):
                        reply: list[bytes] | bytes | None = self.client.read(reset_buffer=attempt == 0)
                        if reply is None:
                            return None
                        frame: bytes = b"".join(reply) if isinstance(reply, list) else reply
                        if accept(frame):
                            return frame
                        self._log.debug(f"Ignored an unexpected frame from {self.port}: {frame.hex()}")
                except OSError as err:
                    self._log.warning(f"Network exchange with {self.port} failed: {err}")
                    self.connected = False
                    return None
        finally:
            if bus_lock is not None:
                bus_lock.release()
        return None

    def _exchange(self, command : int, info : bytes = b"") -> bytes | None:
        return self._exchange_until(command, lambda frame: True, info)

    @staticmethod
    def _drop_entries(entries : list[registry_map_entry], names : set[str]) -> list[registry_map_entry]:
        ''' the map rows except those named in `names`; for the rows of a cell or sensor the device does not have '''
        return [entry for entry in entries if entry.variable_name not in names]
