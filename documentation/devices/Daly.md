# Daly smart BMS - Integration Guide

> **Protocols:** `daly_bms_d2`, `daly_bms_x81`
> **Transports:** `serial_bluetooth_daly`, `serial_network_daly`
> **Status:** available in MPG, **read-only**; the Bluetooth and network links have not been tested with a live battery by MPG

## Connection

- **Bluetooth Low Energy:** older boards advertise as `DL-xxxx`; service / notify / write `fff0` / `fff1` / `fff2`. See [Bluetooth.md](Bluetooth.md) for adapter requirements and settings.
- **Wi-Fi / Ethernet:** through a serial server in transparent mode with `serial_network_daly`. See [Network.md](Network.md).

Modbus RTU. D2 boards use unit `0xD2`; X81 boards are asked on `0x81` and answer from `0x51`.

## Configuration

``` ini
[transport.battery]
transport = serial_bluetooth_daly
protocol_version = daly_bms_d2
bluetooth_address = AA:BB:CC:DD:EE:FF
read_interval = 15
bridge = transport.mqtt
```

For a serial server, replace `transport` and `bluetooth_address`:

``` ini
transport = serial_network_daly
host = 192.168.1.50
```

Close the manufacturer’s phone app first: most batteries accept only one connection.

## Published values

`daly_bms_d2` (55 rows in `daly_bms_d2.holding_registry_map.csv`): `cell_N_voltage`, `temperature_N`, `voltage`, `current`, `state_of_charge`, `remaining_capacity`, `cell_count`, `temperature_count`, `cycle_count`, `balancer`, `charge_mosfet`, `discharge_mosfet`, `cell_voltage_delta`, `problem_code`, `mosfet_temperature`, `software_version`, `hardware_version`.

`daly_bms_x81` (71 rows in `daly_bms_x81.holding_registry_map.csv`): `cell_N_voltage`, `temperature_N`, `voltage`, `current`, `state_of_charge`, `cell_count`, `temperature_count`, `remaining_capacity`, `cycle_count`, `balancer`, `charge_mosfet`, `discharge_mosfet`, `heater`, `problem_code`, `software_version`, `hardware_version`, `serial_number`.

`N` stands for the cell or sensor number.

## Limits

- Choose `daly_bms_d2` (older boards) or `daly_bms_x81` (newer boards) yourself. A board of the other kind does not answer.
- Fault codes are published as numbers, not decoded.

## Source files

- `protocols/daly/` (protocol files; the map header comments record their sources)
- `classes/transports/serial_bluetooth_daly.py`
- `classes/transports/serial_network_daly.py`
