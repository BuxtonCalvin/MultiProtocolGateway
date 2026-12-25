# Remeha — MQTT Integration Guide

> **Supported Models:** Heat pumps and boilers behind a GTW-08 gateway  
> **Protocol:** `remeha_heatpump` (Modbus RTU)  
> **Status:** Built from the manufacturer's manual; not yet tested on hardware

---

## Hardware

Remeha appliances expose Modbus through the **GTW-08** gateway, which connects to the appliance L-Bus. The same gateway is used by other BDR Thermea brands.

| Setting | Value |
| --- | --- |
| Baud rate | 9600 (default), 19200, 38400 or 57600 by DIP switches 1-2 |
| Parity | None by default (DIP switches 3-4) |
| Address | 100 plus the rotary knob position (100-115) |

## MPG configuration

```ini
[transport.remeha]
transport = modbus_rtu
protocol_version = remeha_heatpump
port = /dev/ttyUSB0
baudrate = 9600
address = 100
read_interval = 30
bridge = transport.mqtt
```

## What is mapped

Temperatures, water pressure, status and sub status, output bit fields, operating and energy counters, service and error indicators, and zones 1-3. The board count, board type and zone count are read once per connection.

## Writing

`algorithm_type`, `heat_demand_type`, `power_setpoint`, `temperature_setpoint` and each zone's mode, flow setpoint and room setpoint are writable once write-back is enabled. Set `algorithm_type` first: with 3 (monitoring only) the other demand registers are ignored. A gateway-controlled demand overrides the zone demands. The manual describes a fallback heat demand (21020-21025) for loss of communication; those registers are not mapped.

## Check on a real unit

- The manual does not state the word order of 32-bit values. MPG reads the high word at the lower address; compare a counter with the display.
- Zones or functions the appliance does not have may answer with a Modbus exception. Disable those rows in the protocol editor.
- The cascade registers (7000-7228) are not mapped.

## Sources

- Remeha, [GTW-08 Modbus configuration manual 7854678 v.01](https://tools.remeha.nl/wp-content/uploads/sites/11/2024/07/configuratiehandleiding-GTW-08.pdf)
- [evcc discussion 25479](https://github.com/evcc-io/evcc/discussions/25479), [UIMBaxiConnect-GTW08](https://github.com/martinsdan/UIMBaxiConnect-GTW08), [aio-remeha-modbus](https://github.com/houthacker/aio-remeha-modbus)
