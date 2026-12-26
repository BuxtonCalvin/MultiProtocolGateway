# Chisage ESS Inverters - MQTT Integration Guide

> **Supported Models:** Jup single-phase hybrid (`chisage_jup`)  
> **Protocol:** Modbus RTU over RS485  
> **Status:** Map built from the vendor protocol V1.0.5; not tested from this repository

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [Register Groups](#3-register-groups)
4. [Startup (Static) Registers](#4-startup-static-registers)
5. [Why Read-Only](#5-why-read-only)
6. [Known Vendor Table Issues](#6-known-vendor-table-issues)
7. [MPG Configuration](#7-mpg-configuration)
8. [Source Documents](#8-source-documents)

---

## 1. Overview

The vendor's Jup Modbus protocol is published in a community ESPHome project that reads a Jup inverter with it. The Mars three-phase series is not covered.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Port | D-B/485 (Eniris) |
| Baud / format | 9600, 8N1 |
| Address | 1 (community project) |
| Function codes | 03 read, 16 write |

---

## 3. Register Groups

0 to 90 inverter unit, 2000 to 2090 DC unit (energy totals, alarms, faults), and settings from 641 to 10038.

---

## 4. Startup (Static) Registers

Software versions and all settings are read once per connection. Restart MPG to pick up settings changed on the inverter.

---

## 5. Why Read-Only

The inverter accepts settings as whole pages written to register 5000 (a page number followed by every value on the page). MPG writes single registers, so a write could overwrite neighboring settings. All rows are read-only.

---

## 6. Known Vendor Table Issues

Energy counters are printed in `kW` and are mapped as 0.1 kWh, as the community project reads them. Status bits marked for debugging are only partly named.

---

## 7. MPG Configuration

```ini
[transport.chisage]
transport = modbus_rtu
protocol_version = chisage_jup
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
```

---

## 8. Source Documents

- [chisage-jup-esphome](https://github.com/SipT1k/chisage-jup-esphome), including `TI_20250306_Jup Modbus Protocol_V1.0.5_EN.xlsx`
- [Eniris, Chisage](https://docs.eniris.com/en/Controller/Devices/PV-hybrid-and-battery-inverters/Chisage)
