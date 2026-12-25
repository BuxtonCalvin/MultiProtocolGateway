# Legrand EMDX3 Meters - MQTT Integration Guide

> **Supported Models:** EMDX3 multifunction meter Cat. No. 046 76 (`legrand_emdx3`)  
> **Protocol:** Modbus RTU over RS485  
> **Status:** Map built from the Legrand Modbus table v1.01; not tested from this repository

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [Startup (Static) Registers](#3-startup-static-registers)
4. [Scaling](#4-scaling)
5. [Writing](#5-writing)
6. [MPG Configuration](#6-mpg-configuration)
7. [Not Mapped](#7-not-mapped)
8. [Source Documents](#8-source-documents)

---

## 1. Overview

The EMDX3 name covers several meters with different register tables (for example 4 120 51 to 4 120 53, 4 120 74 and 4 120 75, and 146 69). This map is for Cat. No. 046 76 only.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485, two-wire |
| Baud | 2400, 4800, 9600, 19200 or 38400, programmable |
| Format | 8 data bits; no, odd or even parity; 1 or 2 stop bits |
| Address | 1 to 247 |
| Function codes | 03 read; 06 and 16 write |

The table states no factory default. Match MPG to the meter's setup menu.

---

## 3. Startup (Static) Registers

Identification, network type, CT ratios, demand periods, pulse output and alarm settings are read once per connection. `relay_state` is polled.

---

## 4. Scaling

Voltages and frequency are 0.01, currents are mA, powers are 0.01 kW / kvar / kVA, and power factor is 0.001 with negative meaning leading. The 32-bit measurements already include the CT ratio, so no adjustment uses it.

---

## 5. Writing

Configuration rows are writable, but the meter keeps a change only after `system_action` is written with 161 (0xA1); 178 (0xB2) reboots it. `reset_command` clears maxima and energy counters and cannot be undone.

---

## 6. MPG Configuration

```ini
[transport.emdx3]
transport = modbus_rtu
protocol_version = legrand_emdx3
port = /dev/serial/by-id/usb-1a86_USB_Serial-if00-port0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Legrand
device_model = EMDX3 046 76
```

---

## 7. Not Mapped

- The 16-bit copy of the measurements that ignores the CT ratio (0xC851 to 0xC86B)
- The CT correction tables (0x1002 to 0x1079)
- Alarm registers after 0x8D50: the printed addresses conflict with the printed sizes

The table has gaps between groups. If the meter answers a block read with exception 02, lower `batch_size`.

---

## 8. Source Documents

- [Legrand EMDX3 046 76 Modbus table v1.01](https://assets.legrand.com/general/mediagrp/np-ft-gt/modbustable%20en%20v1.01.pdf)
- `protocols/legrand/legrand_emdx3.json`
- `protocols/legrand/legrand_emdx3.holding_registry_map.csv`
