# Algodue UPM209 - MQTT Integration Guide

> **Supported Models:** UPM209 three-phase DIN-rail network analyzer, 1/5 A CT, 80 A direct and Rogowski versions, BASIC and ENH (`algodue_upm209`)
> **Protocol:** Modbus RTU/ASCII over RS485 (the Ethernet version speaks Modbus TCP)
> **Status:** Protocol available in MPG. The map follows the manufacturer's manual as transcribed by the community and has **not** been confirmed on hardware

---

## Table of Contents

1. [Overview](#1-overview)
2. [Meter Settings That Matter](#2-meter-settings-that-matter)
3. [Serial Settings](#3-serial-settings)
4. [What the Map Publishes](#4-what-the-map-publishes)
5. [Startup Read and Read-Disabled Blocks](#5-startup-read-and-read-disabled-blocks)
6. [Word Order and Scaling](#6-word-order-and-scaling)
7. [MPG Configuration](#7-mpg-configuration)
8. [Verification Status](#8-verification-status)
9. [Not Mapped](#9-not-mapped)
10. [Source Documents](#10-source-documents)

---

## 1. Overview

The UPM209 measures three-phase and single-phase networks with four-quadrant imported and exported energy. Every reading is published twice: as a scaled integer from register `0x0000` and as an IEEE float from register `0x1000`. MPG reads the **float copies**, which are already in V, A, W, var, VA and Wh.

---

## 2. Meter Settings That Matter

| Setting | Effect on MPG |
| --- | --- |
| **BASIC or ENH version** | Demand, maximum, minimum and harmonic registers exist only on ENH instruments, so they are read disabled by default. Reading them on a BASIC meter would fail |
| **Sign representation** (ordered option: sign bit or two's complement) | Applies to the integer copies. The float copies MPG reads carry their own IEEE sign, so it does not matter here |
| **CT / PT ratio, wiring, current full scale** | Changing any of them **resets min/max, demand, energy counters, digital outputs and recordings**. The setup block is therefore read-only in MPG |

---

## 3. Serial Settings

| Setting | Value |
| --- | --- |
| Baud | 9600 in the protocol file; selectable 300-57600 on the meter (register `0x2028`) |
| Framing | RTU, 8N1 (the meter can also run ASCII, 7E2, which MPG does not use) |
| Modbus address | 1 by default; 1-247 (register `0x2026`) |
| Function codes | 03 or 04 reads, 16 writes (not used) |
| Maximum read | 127 registers per request in RTU |

The default baud rate is not stated in the sources. If the meter does not answer, check the value on its display or in the setup registers.

---

## 4. What the Map Publishes

| Group | Registers | Read by default |
| --- | --- | --- |
| Real-time values | `0x1000`-`0x105B` | Yes: phase and line voltages, currents, active / apparent / reactive power, power factor, DPF, tangent, THD, frequency |
| Energy counters | `0x1400`-`0x146D` | Yes: imported and exported active, apparent and reactive energy per phase and system, plus balances |
| Instrument | `0x2000`-`0x2016`, `0x201D` | Serial, firmware, hardware, model, port at startup; error flags polled |
| Setup | `0x2026`-`0x2040` | At startup: address, baud, mode, CT, PT, wiring, demand settings |
| Clock | `0x204A` | Every 60 reads |
| Demand values | `0x110E`-`0x115D` | No (ENH only, read disabled) |
| Maximum / minimum values | `0x1200`-`0x12B9` | No (ENH only, read disabled) |
| Harmonics | `0x1500`-`0x163F` | No (ENH only, read disabled) |

Energy is published in kWh, kVAh and kvarh.

---

## 5. Startup Read and Read-Disabled Blocks

Serial number, firmware, hardware version, model, communication port and the whole setup block are read **once per connection**. They change rarely, and the model tells you whether the instrument is BASIC or ENH.

On an ENH instrument, switch the demand, maximum, minimum or harmonic rows from `RD` to `R` in the protocol editor (or an override) to start reading them.

---

## 6. Word Order and Scaling

- Floats are big-endian with the **high word first**, the MPG default, so no `Register_Endian` adjustment is used anywhere in the map.
- Float values are published as received. **The sources do not say whether the floats already include the CT and PT ratios.** Compare the first real-time readings with the instrument display. If they show secondary values, an adjustment using the CT and PT setup rows will be needed.
- Real-time power and reactive power are signed. The sign convention is not confirmed in the sources; the demand and maximum blocks report imported and exported power separately.

---

## 7. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.algodue]
transport = modbus_rtu
protocol_version = algodue_upm209
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Algodue
device_model = UPM209
```

The Ethernet version can be reached through Modbus TCP with the same protocol file.

---

## 8. Verification Status

The map follows the manual's Modbus section (Ed2111) as transcribed in the nobrega8/mbmap-library UPM209 map, and the maximum-value block was cross-checked against the jibrilsharafi/modbus-database table. The manual itself could not be read directly, so **no row has been confirmed on hardware**. Please report your model, firmware and any register that disagrees with the display.

---

## 9. Not Mapped

- The scaled integer copies from `0x0000`
- Command registers (reset max, min, demand and energy counters), which are write-only
- Digital output status (`0x2010`, bit layout not described) and the digital output, recording and parameter-code settings
- Writing any setup register

---

## 10. Source Documents

- Algodue, *UPM209 user manual* Ed2111, MODBUS Communication Protocol part
- nobrega8/mbmap-library, `maps/algodue/upm209.mbmap.json`
- jibrilsharafi/modbus-database, `modbus-tables/algodue/upm209`
- `protocols/algodue/algodue_upm209.json`
- `protocols/algodue/algodue_upm209.holding_registry_map.csv`
