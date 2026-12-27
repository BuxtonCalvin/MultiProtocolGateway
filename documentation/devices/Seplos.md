# Seplos V2 BMS - Integration Guide

> **Protocols:** `seplos_bms_v2`
> **Transports:** `serial_bluetooth_seplos`, `serial_network_seplos`
> **Status:** available in MPG, **read-only**; the Bluetooth and network links have not been tested with a live battery by MPG

## Connection

- **Bluetooth Low Energy:** advertised name `BP02...` to `BP29...`; service / notify / write `ff00` / `ff01` / `ff02`. See [Bluetooth.md](Bluetooth.md) for adapter requirements and settings.
- **Wi-Fi / Ethernet:** through a serial server in transparent mode with `serial_network_seplos`. See [Network.md](Network.md).

One request (`0x61`, telemetry of one pack), `7E ... 0D` frames with CRC-16/XMODEM.

## Configuration

``` ini
[transport.battery]
transport = serial_bluetooth_seplos
protocol_version = seplos_bms_v2
bluetooth_address = AA:BB:CC:DD:EE:FF
read_interval = 15
bridge = transport.mqtt
```

For a serial server, replace `transport` and `bluetooth_address`:

``` ini
transport = serial_network_seplos
host = 192.168.1.50
```

Close the manufacturer’s phone app first: most batteries accept only one connection.

## Published values

`seplos_bms_v2` (33 rows in `seplos_bms_v2.registry_map.csv`): `cell_count`, `cell_N_voltage`, `temperature_count`, `temperature_N`, `current`, `voltage`, `remaining_capacity`, `state_of_charge`, `design_capacity`, `cycle_count`, `state_of_health`.

`N` stands for the cell or sensor number.

## Limits

- Only V2 boards are covered, not the V3 protocol.
- At most 16 cells and 8 sensors are read. MOSFET states, alarms, the pack count and the model are not decoded.

## Source files

- `protocols/seplos/` (protocol files; the map header comments record their sources)
- `classes/transports/serial_bluetooth_seplos.py`
- `classes/transports/serial_network_seplos.py`
