# Delab - Scraper Setup Guide

> **Supported Models:** PQM-1000s (`delab_pqm`)
> **Protocol:** Modbus RTU over RS485 (plug-in module A-01s or A-01sp)
> **Status:** Map from the maker's register map 2.0.02. Not confirmed on hardware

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
| `delab_pqm` | PQM-1000s | Maker's register map | 312 holding | 0 | 5 |

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 through the A-01s / A-01sp module |
| Baud | 9600 in the protocol file (assumed) |
| Unit ID | 1 (assumed) |

---

## 3. Startup (Static) Registers

Device code, version, CT ratio, VT ratio and demand interval are read once per connection.

---

## 4. MPG Configuration

``` ini
[transport.delab]
transport = modbus_rtu
protocol_version = delab_pqm
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Delab
device_model = PQM
```

---

## Accuracy and Limits

- **Nothing has been confirmed on hardware.**
- The register map does not state the function code, word order, baud rate or unit ID. FC03, high word first, 9600 and 1 are assumed.
- The maker marks only the harmonic spectrum values as secondary side. MPG multiplies voltage harmonics by the VT ratio and current harmonics by the CT ratio, and applies no ratio elsewhere.
- Energies are 64-bit (8 bytes) in the maker's map.
- The settings are printed at both `0x0F00` and `0xFF00`; MPG reads `0x0F00`.
- Not mapped: waveform blocks and the odd-order copy of the harmonics.

---

## 6. Source Documents

- Delab, *PQM-1000s Register Map Ver 2.0.02*: <https://www.delab.com.my/wp-content/uploads/2020/08/Modbus-Reg-Map-PQM1000s-2.0.02-.pdf> (opened)
- `protocols/delab/delab_pqm.json` and its CSV map
