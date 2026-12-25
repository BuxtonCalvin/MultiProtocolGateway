# Description: Read-only Modbus RTU scraper for PACE 5048 devices, which expect every read as function 03.
# File: pace_5048.py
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

"""
PACE 5048 transport.

The wire format is ordinary Modbus RTU, including the standard CRC-16, so
framing, the serial port and error handling all come from modbus_rtu. Two
things differ: every read is sent as function 03 (Read Holding Registers),
including registers a protocol map lists as input registers, and nothing is
ever written to the device.
"""

from __future__ import annotations

from pymodbus.pdu import ModbusPdu

from classes.protocol_settings import Registry_Type
from defs.common import TransportSettings

from .modbus_rtu import modbus_rtu


class pace_5048(modbus_rtu):

    transport_type: str = "scraper"
    """ declared here, not inherited: the web UI scanner reads this file with ast and does not follow inheritance """

    def __init__(self, settings: TransportSettings) -> None:
        super().__init__(settings)
        if self.write_enabled:
            self._log.warning(f"{self.transport_name}: pace_5048 is read-only, so write_enabled is ignored")
            self.write_enabled = False

    def read_registers(self, start: int, count: int = 1, registry_type: Registry_Type = Registry_Type.INPUT, device_id: int | None = None) -> ModbusPdu | None:
        if registry_type == Registry_Type.INPUT:
            registry_type = Registry_Type.HOLDING
        elif registry_type != Registry_Type.HOLDING:
            self._log.debug(f"{self.transport_name}: pace_5048 has no {registry_type.name} registers")
            return None
        return super().read_registers(start, count, registry_type, device_id)

    def write_registers(self, start_register: int, values: list[int], *, variable_name: str | None = None, device_id: int | None = None) -> bool:
        self._log.error(f"{self.transport_name}: pace_5048 is read-only, register {start_register} was not written")
        return False

    def write_coil(self, register: int, value: bool, *, variable_name: str | None = None, device_id: int | None = None) -> bool:
        self._log.error(f"{self.transport_name}: pace_5048 is read-only, coil {register} was not written")
        return False
