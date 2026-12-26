# Hypontech Inverters - MQTT Integration Guide

> **Supported Models:** HPS, HPK and HPT on-grid string inverters (`hypontech_pv_ongrid_inverter_1_phase`)  
> **Protocol:** Modbus RTU over RS485  
> **Status:** Community-derived map; not tested from this repository

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [Startup (Static) Registers](#3-startup-static-registers)
4. [Writing](#4-writing)
5. [Night Behavior](#5-night-behavior)
6. [MPG Configuration](#6-mpg-configuration)
7. [Source Documents](#7-source-documents)

---

## 1. Overview

No vendor document could be downloaded. The map follows a Home Assistant integration run on an HPT-10000 per HYPONTECH Modbus Protocol V1.5, cross-checked against the AGG Software register list. Hybrid battery rows come from the second source only and are disabled (`RD`).

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Baud / format | 9600, 8N1 |
| Address | 1 to 16 (the integration's installation uses 3) |
| Function code | 03 (AGG Software lists 04; try `input` if 03 is rejected) |

---

## 3. Startup (Static) Registers

Part number, manufacturer, model, serial number, type codes, ratings, versions and ramp rates are read once per connection. 30007 to 30009 are marked unreadable because the integration never reads them.

---

## 4. Writing

`power_control_mode`, `meter_limit_power`, `meter_type`, `active_power_setpoint` and `run_command` are writable. `run_command` = 1 stops the inverter.

---

## 5. Night Behavior

The inverter is powered from the PV side and does not answer without sun.

---

## 6. MPG Configuration

```ini
[transport.hypontech]
transport = modbus_rtu
protocol_version = hypontech_pv_ongrid_inverter_1_phase
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
```

---

## 7. Source Documents

- [ha-hypon-inverter](https://github.com/Szajerxyz/ha-hypon-inverter)
- [AGG Software, Hypontech register list](https://www.aggsoft.com/modbus-data-logging/hypontech.htm)
