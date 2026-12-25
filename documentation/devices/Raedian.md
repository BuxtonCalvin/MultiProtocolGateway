# RAEDIAN — MQTT Integration Guide

> **Supported Models:** NEO AC wallbox  
> **Protocol:** `raedian_neo` (Modbus RTU)  
> **Status:** Built from third-party implementations of the maker's protocol v0.3; not yet tested on hardware

---

## Setup

Enable **Modbus RTU** in the charger settings and set the unit ID. Serial settings are 9600 8N1.

## MPG configuration

```ini
[transport.raedian]
transport = modbus_rtu
protocol_version = raedian_neo
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
```

## Values and controls

Serial number, firmware version and rated current are read once per connection. Charging state, currents, voltages, power, session energy and limits are polled.

`set_max_current` (A; 0 pauses) and `set_phases` are write-only. The charger has a communication timeout and a fallback current limit, so a controller should keep reading it.

The start/stop register (33029) is **not** mapped: the evcc source comment says 0 starts and 1 stops, while a user report and another map say the opposite.

## Check on a real unit

Firmware may differ. An evcc user with a NEO reported an illegal data address when a newer register was read; disable `modbus_current_limit` if it answers with an exception.

## Sources

- [evcc RAEDIAN driver](https://github.com/evcc-io/evcc/blob/master/charger/raedian.go), which cites *Modbus Protocol RAEDIAN AC Wallbox v0.3* (the document could not be retrieved)
- [mbmap-library NEO map](https://github.com/nobrega8/mbmap-library/blob/main/maps/raedian/neo.mbmap.json), [evcc discussion 28261](https://github.com/evcc-io/evcc/discussions/28261), [Eniris](https://docs.eniris.com/en/Controller/Devices/EV-charging-station/Raedian)
