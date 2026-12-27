# LiTime, Redodo, ECO-WORTHY T-series and Starry Sea BMS - Integration Guide

> **Protocols:** `litime_bms`
> **Transports:** `serial_bluetooth_litime`
> **Status:** available in MPG, **read-only**; the Bluetooth link has not been tested with a live battery by MPG

## Connection

- **Bluetooth Low Energy:** advertised name `L-12...`, `LT-...`, `P-...`, `R-...`, `T-...`, `S-...`; service / notify / write `ffe0` / `ffe1` / `ffe2`. See [Bluetooth.md](Bluetooth.md) for adapter requirements and settings.
- There is no wired or network transport for this battery.

One request (`0x13`) returning one little-endian status frame.

## Configuration

``` ini
[transport.battery]
transport = serial_bluetooth_litime
protocol_version = litime_bms
bluetooth_address = AA:BB:CC:DD:EE:FF
read_interval = 15
bridge = transport.mqtt
```

Close the manufacturer’s phone app first: most batteries accept only one connection.

## Published values

`litime_bms` (31 rows in `litime_bms.registry_map.csv`): `voltage`, `cell_N_voltage`, `current`, `temperature_N`, `remaining_capacity`, `design_capacity`, `heater`, `problem_code`, `balancer`, `state_of_charge`, `state_of_health`, `cycle_count`.

`N` stands for the cell or sensor number.

## Limits

- Temperature sensors are counted as they show non-zero readings.

## Source files

- `protocols/litime/` (protocol files; the map header comments record their sources)
- `classes/transports/serial_bluetooth_litime.py`
