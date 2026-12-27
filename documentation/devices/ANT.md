# ANT BMS - Integration Guide

> **Protocols:** `ant_bms`
> **Transports:** `serial_bluetooth_ant`
> **Status:** available in MPG, **read-only**; the Bluetooth link has not been tested with a live battery by MPG

## Connection

- **Bluetooth Low Energy:** advertised name `ANT-BLE24...`, `ANT-BLE3...`; service / notify / write `ffe0` / `ffe1` / `ffe1`. See [Bluetooth.md](Bluetooth.md) for adapter requirements and settings.
- There is no wired or network transport for this battery.

One request (`0x01`). The reply has no fixed layout, so the transport builds fixed blocks for the map.

## Configuration

``` ini
[transport.battery]
transport = serial_bluetooth_ant
protocol_version = ant_bms
bluetooth_address = AA:BB:CC:DD:EE:FF
read_interval = 15
bridge = transport.mqtt
```

Close the manufacturer’s phone app first: most batteries accept only one connection.

## Published values

`ant_bms` (55 rows in `ant_bms.registry_map.csv`): `charge_state`, `temperature_count`, `cell_count`, `cell_N_voltage`, `temperature_N`, `mosfet_temperature`, `balancer_temperature`, `voltage`, `current`, `state_of_charge`, `state_of_health`, `discharge_mosfet`, `charge_mosfet`, `balancer`, `design_capacity`, `remaining_capacity`, `total_charge`, `power`, `cell_voltage_delta`.

`N` stands for the cell or sensor number.

## Limits

- `password` is needed only for a locked board. ANT never answers a wrong password, so it shows up as no data.
- The device information request (hardware and software version) is not implemented.

## Source files

- `protocols/ant/` (protocol files; the map header comments record their sources)
- `classes/transports/serial_bluetooth_ant.py`
