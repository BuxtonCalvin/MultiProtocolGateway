# Mastervolt SunMaster Inverters - MQTT Integration Guide

> **Supported Models:** SunMaster ES 2.2TL to 5.0TL (including ES4.6), XS, WM, XL, QS and CS TL (`mastervolt_sunmaster_es4_6`)  
> **Protocol:** SunMaster protocol converted to Modbus RTU by a CEL-MAR ADA-4040PC3  
> **Status:** Map built from the converter manual; not tested from this repository

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [Wiring](#3-wiring)
4. [Startup (Static) Registers](#4-startup-static-registers)
5. [Scaling and Known Inconsistencies](#5-scaling-and-known-inconsistencies)
6. [MPG Configuration](#6-mpg-configuration)
7. [Source Documents](#7-source-documents)

---

## 1. Overview

The inverter does not speak Modbus. The ADA-4040PC3 converter polls it over RS485 and serves 15 registers as a Modbus slave. Without the converter this protocol will not work.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Inverter side | RS485, 9600 8N1 (manual wiring figures) |
| Gateway side | Set with ADAConfig; 19200 8N1 in the manual's example |
| Address | 1 to 247, set with ADAConfig; the inverter's SunMaster address can be mapped |
| Function codes | 03 and 04 return the same registers; MPG uses 03 |

---

## 3. Wiring

Connect the inverter to the converter's `SUN` port and MPG's RS485 adapter to its `RTU` port (`Tx+/A`, `Tx-/B`, plus `Rx+`/`Rx-` on a 4-wire bus). Power the converter with 10 to 30 V DC.

---

## 4. Startup (Static) Registers

`inverter_type` (register 0) is read once per connection.

---

## 5. Scaling and Known Inconsistencies

Scales follow the manual's divider table. One worked example in section 8.3.1.1 divides the panel voltage by 100, against the table and section 8.3.1.3, which use 10. The impedance unit prints as `W` and is read as ohms. `reclose_time_or_open_voltage` has two meanings and is published raw.

If the inverter does not answer, the converter returns Modbus exception 04; this is normal at night.

---

## 6. MPG Configuration

```ini
[transport.sunmaster]
transport = modbus_rtu
protocol_version = mastervolt_sunmaster_es4_6
port = /dev/serial/by-id/usb-1a86_USB_Serial-if00-port0
baudrate = 19200
address = 17
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Mastervolt
device_model = SunMaster ES4.6
```

Use the address you gave the converter (17 is the manual's example).

---

## 7. Source Documents

- [CEL-MAR ADA-4040PC3 user manual v1.05](https://cel-mar.pl/files/io/io_ada-4040pc3_en.pdf)
- `protocols/mastervolt/mastervolt_sunmaster_es4_6.json`
- `protocols/mastervolt/mastervolt_sunmaster_es4_6.holding_registry_map.csv`
