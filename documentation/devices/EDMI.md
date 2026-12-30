# EDMI - Scraper Setup Guide

> **Supported Models:** Atlas MK10, Atlas MK7
> **Protocol:** Modbus RTU over RS485
> **Status:** Third-party register list. Not confirmed on hardware

---

## Table of Contents

1. [Protocols](#1-protocols)
2. [Connection Settings](#2-connection-settings)
3. [Startup (Static) Registers](#3-startup-static-registers)
4. [MPG Configuration](#4-mpg-configuration)
5. [Accuracy and Limits](#accuracy-and-limits)
6. [Source Documents](#6-source-documents)

---

## 1. Protocols

| Protocol | Model | Basis | Rows | Read disabled | Startup |
| --- | --- | --- | --- | --- | --- |
| `edmi_atlas_mk10` | Atlas MK10 | AGG Software list | 31 holding | 0 | 1 |
| `edmi_atlas_mk7` | Atlas MK7 | AGG Software list | 15 holding | 0 | 1 |

- The MK7 rows are a subset of the MK10 rows at the same addresses; MK10 adds 16 phase B and C rows. Both are kept.
- The source asks for even read starts and counts, and at most 62 registers per read. An invalid read gets no reply.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 (some models also offer Modbus TCP) |
| Serial | 9600 8N1 (from the third-party list) |
| Unit ID | 1 (assumed) |

---

## 3. Startup (Static) Registers

Identity and transformer-ratio rows are marked `startup` and read once per connection. The table above counts them; `0` means the source lists none.

---

## 4. MPG Configuration

``` ini
[transport.edmi]
transport = modbus_rtu
protocol_version = edmi_atlas_mk10
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = EDMI
device_model = Atlas MK10
```

---

## Accuracy and Limits

- **No map here has been confirmed on hardware**, and no EDMI manual was checked.
- The list states big-endian data but not word order; high word first is assumed.
- Voltage, current and frequency units are inferred from the register names.

---

## 6. Source Documents

- AGG Software, EDMI Atlas MK10 / MK7 register map (opened): <https://www.aggsoft.com/modbus-data-logging/edmi.htm>
- `protocols/edmi/edmi_atlas_mk10.json` and its CSV map(s)
- `protocols/edmi/edmi_atlas_mk7.json` and its CSV map(s)
