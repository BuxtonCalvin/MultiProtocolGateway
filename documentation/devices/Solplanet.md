# Solplanet ASW LT Inverters - MQTT Integration Guide

> **Supported Models:** Solplanet (AISWEI) ASW 110-125K-LT three-phase string inverters and the other non-storage models of the AISWEI profile (`solplanet_asw_lt_125kw`)
> **Protocol:** AISWEI Modbus profile (MB001_ASW GEN-Modbus V2.1.3), Modbus RTU over RS485
> **Status:** Protocol available in MPG. The map follows the vendor document and has **not** been confirmed on hardware

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [Addressing](#3-addressing)
4. [What the Map Publishes](#4-what-the-map-publishes)
5. [Startup (Static) Registers](#5-startup-static-registers)
6. [Settings (Holding Registers)](#6-settings-holding-registers)
7. [MPG Configuration](#7-mpg-configuration)
8. [Verification Status](#8-verification-status)
9. [Troubleshooting](#9-troubleshooting)
10. [Not Mapped](#10-not-mapped)
11. [Source Documents](#11-source-documents)

---

## 1. Overview

Solplanet is the AISWEI brand. The AISWEI Modbus profile publishes telemetry in input registers and settings in holding registers, and the same profile is exposed by the Ai-Logger. This protocol covers the string inverter values (grid, PV inputs, strings, temperatures, energy, faults) and a limited set of controls.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Framing | 1 start bit, 8 data bits, 1 stop bit, no parity |
| Baud | Not stated in the document; the protocol file uses 9600 |
| Modbus address | Default 3 |
| Function codes | 03, 04, 06, 10 (and 10 as a broadcast) |

---

## 3. Addressing

The document lists each register as a 5-digit address with a 3x (input) or 4x (holding) prefix. Remove the prefix and subtract one for the register MPG uses: 31001 is input register 1000, and 41001 is holding register 1000. The gain column multiplies the register value, so a voltage with gain 0.1 is published as `0.1V`. The word order of the 32-bit values is not stated; high word first is assumed.

---

## 4. What the Map Publishes

| Group | Input registers (document address) | Notes |
| --- | --- | --- |
| Identity | 31001-31072 | Device type, Modbus address, serial number, machine type, grid code, rated power, software and safety versions, manufacturer and brand |
| Energy and state | 31303-31310 | Energy today and total, run time, device state, connect time |
| Temperatures | 31311-31317 | Air, inverter phase U, V and W, boost, DC/DC converter temperature and bus voltage |
| PV | 31319-31338, 31339-31358 | PV1 to PV10 voltage and current, string 1 to 20 current |
| Grid | 31359-31375 | Phase voltages and currents, line voltages, frequency, apparent, active and reactive power, power factor |
| Faults | 31377-31379 | Internal fault flag, error message and warning message, described from the document's tables |

Entries the document marks "(*)" are model dependent. Unsupported entries are expected to read as the NaN value (0xFFFF for unsigned 16-bit values), so a PV or string input your inverter does not have may show 6553.5 V.

---

## 5. Startup (Static) Registers

Read once per connection: device type, Modbus address, serial number, machine type, grid code (a table of 45 grid standards), rated power, master and slave software versions, safety version, manufacturer, brand, and the grid rated voltage and frequency.

---

## 6. Settings (Holding Registers)

Read every 60 polls and exposed with the `config` category where writable:

| Register (document address) | Setting |
| --- | --- |
| 40201 | Remote switch: power off, power on, initialization |
| 41001-41006 | Real-time clock (year, month, day, hour, minute, seconds); the document does not say whether the year is four-digit or two-digit |
| 44001-44027 | Function switches: active power control, EEG, slope load, voltage and frequency power reduction, reactive power control, LVRT, HVRT, 10-minute overvoltage protection, islanding, PE check, AFCI, string current monitoring, overload, SPD, shadow MPPT, external input, SunSpec write |
| 45403 | Active power set point in % of rated power (gain 0.01) |
| 46520-46523 | AFCI self-test result, sensitivity, reset method and manual fault clear |

Some of these only act when the inverter's power control function is enabled.

---

## 7. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.solplanet_asw125]
transport = modbus_rtu
protocol_version = solplanet_asw_lt_125kw
port = /dev/ttyUSB0
baudrate = 9600
address = 3
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Solplanet
device_model = ASW 125K-LT
```

---

## 8. Verification Status

The map comes from the AISWEI document (V2.1.3), which is valid for AISWEI inverters generally. Nothing has been run against an ASW 125K-LT. The unconfirmed points are the baud rate, the 32-bit word order and which model-dependent (*) registers the 125K-LT supports. The Ai-Logger document (UM0058) describes a newer layout of the same profile, including registers such as MPPT and string counts (wire registers 1073 and 1074), that the V2.1.3 table does not list; they are not mapped.

---

## 9. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | Wrong address (default 3), baud or A/B | Check the RS485 settings in the inverter menu |
| Values 6553.5 for PV or string inputs | The input does not exist on this model (NaN value) | Disable those entries in the protocol editor |
| Power or energy off by a power of two | Word order differs | Report it; a word-order adjustment may be needed |
| A request fails | A register is not present on this firmware | Report the register; the gap list may need an addition |

---

## 10. Not Mapped

- The storage inverter registers (31601-31681 and 41102-41156), because this is not a storage inverter
- Grid protection limits (45201-45255), the grid code setting, the power control curves and the LVRT/HVRT parameters (45401-45619): they define the certified grid behavior and a wrong write can violate the installation approval
- Registers the document omits

---

## 11. Source Documents

- AISWEI *MB001_ASW GEN-Modbus-en_V2.1.3* (sections 3.3 to 3.6)
- AISWEI *UM0058 Ai-Logger Modbus TCP manual*, for the cross-check of the profile
- `protocols/solplanet/solplanet_asw_lt_125kw.json`
- `protocols/solplanet/solplanet_asw_lt_125kw.input_registry_map.csv`
- `protocols/solplanet/solplanet_asw_lt_125kw.holding_registry_map.csv`
