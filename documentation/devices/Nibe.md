# NIBE — MQTT Integration Guide

> **Supported Models:** F-series heat pumps (F1145/1245, F1155/1255, F370/470, F730/750) with MODBUS 40  
> **Protocol:** `nibe_f_series_heatpump` (Modbus RTU)  
> **Status:** Built from the open-source `nibe` library's register tables; not yet tested on hardware

---

## Hardware

F-series pumps need the **NIBE MODBUS 40** accessory. S-series pumps have their own Modbus TCP map and are not covered.

## MPG configuration

```ini
[transport.nibe]
transport = modbus_rtu
protocol_version = nibe_f_series_heatpump
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 60
bridge = transport.mqtt
```

## What is mapped

A core set for climate system 1: temperatures, phase currents, priority, compressor and pump state, operating counters and the alarm number. Heat curve, heat offset, hot water comfort mode, operational mode, stop temperatures, room setpoint and temporary lux are writable once write-back is enabled.

Add rows from your pump's own register list for other climate systems and accessories. A manual number maps to `number % 10000 - 1` in the register column.

## Check on a real unit

- If every value looks shifted by one register, report it: the addressing follows the `nibe` library.
- 32-bit values assume the MODBUS 40 word swap default (register 48852 = 1).
- The pump reports the data type's limit (for example -32768) for a sensor that is not fitted.
- MODBUS 40 is slow. Keep `read_interval` long, and see the pump manual about its LOG.SET file for faster reads.

## Sources

- [yozik04/nibe](https://github.com/yozik04/nibe) 2.27.0 (LGPL-3.0), used by the Home Assistant NIBE Heat Pump integration
