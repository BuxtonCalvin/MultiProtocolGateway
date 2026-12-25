# Description: scraper for Modbus TCP devices, inheriting from modbus_base and implementing TCP-specific client setup and register access logic.
# File: modbus_tcp.py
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

import time
from threading import RLock

# scraper for Modbus TCP devices, inheriting from modbus_base and implementing TCP-specific client setup and register access logic.
from pymodbus.client import ModbusTcpClient
from pymodbus.client.base import ModbusBaseSyncClient
from pymodbus.exceptions import ConnectionException, ModbusException
from pymodbus.pdu import ModbusPdu, PDUexception

from classes.protocol_settings import Registry_Type
from defs.common import TransportSettings

from .modbus_base import interpret_modbus_exception_code, modbus_base

# How long connect() waits for a bridge's unsolicited startup banner before the first request.
CONNECTION_SETTLE_SECONDS: float = 0.25


class modbus_tcp(modbus_base):

    transport_type: str = "scraper"

    def __init__(self, settings : TransportSettings ) -> None:
        super().__init__(settings)

        self.host = settings.get("host", "")
        if not self.host:
            raise ValueError("Host is not set")

        self.port = settings.getint("port", fallback=502)

        client_str: str = f"{self.host}-tcp-{self.port}"
        #check if client is already initialized
        with self._clients_lock:
            if client_str in modbus_base.clients:
                self.client = modbus_base.clients[client_str]
                self._log.debug(f"Reusing cached client for '{client_str}' (id={id(self.client)})" )
                return

        timeout: int = settings.getint("timeout", fallback=7)
        retries: int = settings.getint("retries", fallback=3)
        self.client = ModbusTcpClient(host=self.host, port=self.port, timeout=timeout, retries=retries)
        self._log.debug(f"Created new client for '{client_str}' (id={id(self.client)})")

        #add to clients (thread-safe)
        with self._clients_lock:
            modbus_base.clients[client_str] = self.client

    def read_registers(self, start: int, count: int = 1, registry_type: Registry_Type = Registry_Type.INPUT, device_id: int | None = None) -> ModbusPdu | None:
        if self.client is None:
            self._log.error("read_registers called before client was initialized")
            return None

        sync_client: ModbusBaseSyncClient = self.client
        resolved_device_id: int = self._get_device_id(device_id)
        result: ModbusPdu | None = None

        # Held for the whole call: since pymodbus 3.17, closing the shared client
        # while another thread is waiting on it leaves that thread blocked forever.
        port_lock: RLock = self._get_port_lock()
        with port_lock:
            # Proactively verify socket health before making the call
            if hasattr(self.client, 'connected') and not getattr(self.client, 'connected'):
                self._log.warning(f"Socket closed before read for {self.transport_name}. Triggering reconnect.")
                self.connected = False
                return None

            try:
                if registry_type == Registry_Type.INPUT:
                    result = sync_client.read_input_registers(start, count=count, device_id=resolved_device_id)
                elif registry_type == Registry_Type.HOLDING:
                    result = sync_client.read_holding_registers(start, count=count, device_id=resolved_device_id)
                elif registry_type == Registry_Type.COIL:
                    result = sync_client.read_coils(start, count=count, device_id=resolved_device_id)
                elif registry_type == Registry_Type.DISCRETE:
                    result = sync_client.read_discrete_inputs(start, count=count, device_id=resolved_device_id)
                else:
                    self._log.warning(f"read_registers: unsupported registry_type '{registry_type.name}' for TCP transport — returning None")
                    return None

            except ConnectionException:
                self._log.error(f"Connection lost to {self.transport_name} at {self.host}:{self.port}")
                self._log.error(f"❌ [Communication Lost] --- Name: {self.transport_name} ---")
                self.connected = False
                return None
            except (BrokenPipeError, ConnectionResetError, ConnectionError) as e:
                # Explicitly catch the OS-level socket disconnection errors
                self._log.error(f"Socket pipe broken for {self.transport_name}: {e}")
                self._log.error(f"❌ [Communication Lost] --- Name: {self.transport_name} ---")

                # Safely tear down the dead client state internally
                try:
                    self.client.close()
                except Exception:
                    self._log.error(f"❌ [Could not close client] --- Name: {self.transport_name} ---")
                    pass

                self.connected = False
                return None
            except ModbusException as e:
                self._log.error(f"General Modbus error on {self.transport_name}: {e}")
                # Since pymodbus 3.17 a connection dropped mid-request raises
                # ModbusIOException, not ConnectionException, so ask the client.
                if not getattr(self.client, "connected", False):
                    self._log.error(f"❌ [Communication Lost] --- Name: {self.transport_name} ---")
                    self.connected = False
                return None
            except Exception as e:
                self._log.error(f"Unexpected error during read: {e}")
                return None

        if isinstance(result, PDUexception):
            self._log.error(interpret_modbus_exception_code(result.function_code, result.exception_code))
            return None

        # Use hasattr to safely check for the error attribute/method
        is_error: bool = result.isError() if hasattr(result, "isError") else bool(getattr(result, "is_error", False))

        if is_error:
            self._log.error(f"Modbus Error: {result}")
            return None

        return result


    def _drain_connection_priming_bytes(self) -> None:
        """
        Give a Modbus-TCP bridge time to send its startup banner before the first request.

        Some bridges (observed on a Waveshare RS485-to-TCP unit) send a one-time,
        unsolicited banner as soon as a client attaches. If it arrives after the
        first request has been sent, it is parsed as part of the response and
        can corrupt an early detection read.

        Since pymodbus 3.17 the sync TCP client no longer owns a socket
        (``client.socket`` stays ``None``), so there is nothing to read from
        here. pymodbus receives on its own thread and clears its receive buffer
        before sending each request, so waiting is enough: a banner that arrives
        during the wait is discarded.
        """
        time.sleep(CONNECTION_SETTLE_SECONDS)

    def connect(self) -> bool:
        if self.client is None:
            self._log.error(f"Cannot connect {self.transport_name} — client not initialized")
            self.connected = False
            return False

        try:
            # Close and reconnect under the port lock, so a sibling transport
            # sharing this client is never mid-request while it is torn down.
            port_lock: RLock = self._get_port_lock()
            with port_lock:
                # Ensure old socket hooks are entirely wiped out before reconnecting
                try:
                    self.client.close()
                except Exception:
                    self._log.error(f"Failed to close TCP connection to {self.host}:{self.port}")

                # pymodbus connect() usually returns True/False
                self.connected = bool(self.client.connect())

            if self.connected:
                self._log.info(f"Modbus TCP connected: {self.connected} for {self.transport_name}")
                # Must run before super().connect(), which triggers
                # init_after_connect() — serial-number/EG4 hardware-kind
                # detection reads happen there, and those are exactly the
                # reads a priming-byte-corrupted first response would
                # otherwise misinform (see docstring above).
                self._drain_connection_priming_bytes()
                super().connect()
            else:
                self._log.error(f"Failed to establish TCP connection to {self.host}:{self.port}")

        except Exception as e:
            self._log.error(f"Exception during connection: {e}")
            self.connected = False
            return False

        return self.connected
