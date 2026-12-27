# Renogy Smart Lithium with a BT-1 / BT-2 module - Integration Guide

> **Protocols:** `renogy_bms`
> **Transports:** `serial_bluetooth_renogy`, `serial_network_renogy`
> **Status:** available in MPG, **read-only**; the Bluetooth and network links have not been tested with a live battery by MPG

## Connection

- **Bluetooth Low Energy:** advertised name `BT-TH-xxxx`; service / notify / write `ffd0`+`fff0` / `fff1` / `ffd1`. See [Bluetooth.md](Bluetooth.md) for adapter requirements and settings.
- **Wi-Fi / Ethernet:** through a serial server in transparent mode with `serial_network_renogy`. See [Network.md](Network.md).

Modbus RTU on unit `0x30`.

## Configuration

``` ini
[transport.battery]
transport = serial_bluetooth_renogy
protocol_version = renogy_bms
bluetooth_address = AA:BB:CC:DD:EE:FF
read_interval = 15
bridge = transport.mqtt
```

For a serial server, replace `transport` and `bluetooth_address`:

``` ini
transport = serial_network_renogy
host = 192.168.1.50
```

Close the manufacturer’s phone app first: most batteries accept only one connection.

## Published values

`renogy_bms` (45 rows in `renogy_bms.holding_registry_map.csv`): `current`, `voltage`, `remaining_capacity`, `design_capacity`, `cycle_count`, `cell_count`, `cell_N_voltage`, `temperature_count`, `temperature_N`, `charge_mosfet`, `discharge_mosfet`, `heater`, `serial_number`, `device_name`, `software_version`.

`N` stands for the cell or sensor number.

## Limits

- Alarm bits are not decoded.
- The newer Renogy Pro batteries (`RNGRBP...`) use another protocol that is not covered.

## Source files

- `protocols/renogy/` (protocol files; the map header comments record their sources)
- `classes/transports/serial_bluetooth_renogy.py`
- `classes/transports/serial_network_renogy.py`
