# AlphaESS SMILE Inverters - MQTT Integration Guide

> **Supported Models:** AlphaESS SMILE household hybrid inverters and batteries: SMILE-G3, SMILE-S5 / SMILE5, SMILE-Hi, SMILE-M5, SMILE-T10 and Storion (`alphaess_smile_series`)
> **Protocol:** Modbus RTU over RS485, or Modbus TCP when enabled in the AlphaESS app
> **Interface:** Inverter RS485 port, or the inverter's Ethernet / Wi-Fi Modbus TCP server
> **Status:** Protocol available in MPG. The map follows public community implementations of AlphaESS's register list and has **not** been confirmed on hardware by the maintainer

---

## Table of Contents

1. [Overview](#1-overview)
2. [Supported Models](#2-supported-models)
3. [Connection Settings](#3-connection-settings)
4. [What the Map Publishes](#4-what-the-map-publishes)
5. [Startup (Static) Registers](#5-startup-static-registers)
6. [Word Order, Scaling and Signs](#6-word-order-scaling-and-signs)
7. [The Dispatch Block](#7-the-dispatch-block)
8. [MPG Configuration](#8-mpg-configuration)
9. [Troubleshooting](#9-troubleshooting)
10. [Verification Status](#10-verification-status)
11. [Not Mapped](#11-not-mapped)
12. [Source Documents](#12-source-documents)

---

## 1. Overview

AlphaESS SMILE systems publish everything through Modbus **holding registers**: grid meter, battery, inverter, PV strings, identity and settings. This protocol reads the monitoring values, the identity registers once per connection, and the current dispatch state. Every row is read-only.

---

## 2. Supported Models

| Model family | Status |
| --- | --- |
| SMILE-G3 (S3.6, S5, B5, T10), SMILE-S5 / SMILE5, SMILE-Hi, SMILE-M5, Storion | Covered; the register layout is shared across the family |
| SMILE-B3, SMILE-B3-PLUS | **Not covered.** They report some scale factors (grid voltage and inverter power) differently, and the details are not in the public sources |

---

## 3. Connection Settings

| Setting | Value |
| --- | --- |
| Baud | 9600 (RS485) |
| Modbus slave address | 85 (`0x55`) by default; stored in register `0x080F` on the B3 |
| Modbus TCP | Port 502, enabled in the AlphaESS app under Settings, Communication |
| Function code | 03 for every row |

---

## 4. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| Grid meter | `0x0010`-`0x0021` | Feed-in and consumption energy, three voltages, currents, frequency, phase and total power |
| Battery | `0x0100`-`0x0127` | Voltage, current, SOC, SOH, cell voltages and temperatures, charge limits, charge and discharge energy, power, remaining time |
| Inverter | `0x0400`-`0x044D` | Output and backup voltage, current and power, frequency, PV1-PV3, temperature, total PV energy, work mode |
| Faults | `0x011C`-`0x011E`, `0x043A`-`0x044D`, `0x0701` | Raw fault bitmaps; the vendor bit tables are not public |
| Settings | `0x0800`-`0x0861` | Feed-in limit, charge cutoff, charge and discharge time periods, UPS reserve (read every 60 polls) |
| Dispatch | `0x0880`-`0x0888` | Dispatch state, power, mode, target SOC and remaining time |
| PV meter | `0x0090`-`0x00A1` | AC-coupled PV meter. **Read disabled** because it is optional hardware |

---

## 5. Startup (Static) Registers

Read once per connection: inverter master and slave software versions, inverter serial number (`0x0640`-`0x0653`), EMS serial number and version, BMU, LMU and ISO software versions, battery capacity, type and module count, PV capacities, and the grid meter CT enable and ratio.

---

## 6. Word Order, Scaling and Signs

- 32-bit values are two registers, **high word first**, the MPG default, so no `Register_Endian` change is used.
- Grid energy counters use 0.01 kWh; battery and PV energy counters use 0.1 kWh. Voltage, current and temperature use 0.1, frequency 0.01, SOC and SOH 0.1 %.
- **Grid power is positive when importing.** **Battery power is negative when charging** and battery current is positive when discharging.
- Where the ioBroker list and the field-tested Home Assistant library disagree, the map follows the library and the row note says so (total backup power, the system fault register, the UPS reserve scale).

---

## 7. The Dispatch Block

AlphaESS controls the battery by writing the block from `0x0880`: start, power, mode, target SOC and duration. MPG only **reads** it. Dispatch power is stored with a **32000 offset** (below 32000 charges, above discharges), so the map applies `{"Offset": -32000}` and publishes discharge-positive watts. The target SOC is 0.4 % per bit on most units (255 = 102 %, 250 = 100 %); SMILE-B3 units have been measured at 0.392 %. The inverter reverts to normal operation when the duration expires.

---

## 8. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.alphaess]
transport = modbus_rtu
protocol_version = alphaess_smile_series
port = /dev/ttyUSB0
baudrate = 9600
address = 85
read_interval = 10
bridge = transport.mqtt
device_manufacturer = AlphaESS
device_model = SMILE-G3-S5
```

For Modbus TCP use `transport = modbus_tcp` with the inverter's `host` and port 502.

---

## 9. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | Wrong slave address, Modbus TCP not enabled, A/B reversed | Use address 85, enable Modbus TCP in the app, swap A and B |
| Grid voltage or inverter power looks wrong | A SMILE-B3 or B3-PLUS, which uses different scale factors | Not covered by this protocol |
| Battery power sign looks inverted | AlphaESS reports negative while charging | Compare with the app; apply an adjustment in the protocol editor if needed |
| Reads fail on an older inverter | Older firmware exposes a shorter grid block | Report the firmware version |

---

## 10. Verification Status

The addresses were cross-checked between the AlphaESS household register list as transcribed for ioBroker, the field-tested `mike1703/alpha-ess-modbus` library (SMILE-G3-S5), and the dispatch descriptions in the `ramonvanraaij` and `senalse` Home Assistant integrations. The vendor document itself was not available and **nothing has been run against an AlphaESS system by the maintainer**. Rows seen in only one source say so in their notes.

---

## 11. Not Mapped

- Writing anything: dispatch control, time periods, feed-in limit, UPS reserve, charge cutoff
- SMILE-B3 and B3-PLUS scale differences
- Fault and warning bit meanings (the vendor tables are not public)
- Inverter phase L2 and L3 power, backup L2 and L3, PV4 (not documented in the sources)
- The UPS reserve mirror at `0x0850`, whose scale conflicts between sources
- The system time year base (the year byte is published raw)

---

## 12. Source Documents

- AlphaESS, *Household Register parameter list* (Modbus), as transcribed in the ioBroker `modbus-templates` Alpha-ESS definition
- `mike1703/alpha-ess-modbus` (register library, field-tested on a SMILE-G3-S5)
- `ramonvanraaij/ha-alphaess-modbus` and `senalse/ha-alphaess-modbus` (dispatch block, model variants)
- evcc, [Alpha ESS Storion SMILE](https://docs.evcc.io/en/meters/alpha-ess-storion-smile/) template
- `protocols/alphaess/alphaess_smile_series.json`
- `protocols/alphaess/alphaess_smile_series.holding_registry_map.csv`
