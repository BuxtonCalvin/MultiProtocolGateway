# Solarwatt Inverter Vision One - MQTT Integration Guide

> **Supported Models:** SOLARWATT Inverter vision one 1.0 (VSN ONE, 7-10.5 kW, single phase) (`solarwatt_vision_one`)
> **Protocol:** FoxESS H3-Smart holding registers over Modbus TCP or RS485
> **Status:** Protocol available in MPG. No Solarwatt register document is public; the map is derived from community FoxESS definitions and has **not** been confirmed on a Vision One

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [What the Map Publishes](#3-what-the-map-publishes)
4. [Startup (Static) Registers](#4-startup-static-registers)
5. [Scaling and Word Order](#5-scaling-and-word-order)
6. [The BMS Registers](#6-the-bms-registers)
7. [MPG Configuration](#7-mpg-configuration)
8. [Verification Status](#8-verification-status)
9. [Troubleshooting](#9-troubleshooting)
10. [Not Mapped](#10-not-mapped)
11. [Source Documents](#11-source-documents)

---

## 1. Overview

The Inverter vision one is a rebadged FoxESS hybrid inverter: the foxess_modbus project describes it as based on the H1-G2 WL variant, which uses the H3-Smart register set. The three-phase Inverter vision three is a rebadged FoxESS H3 Smart. This protocol covers the single-phase Vision One: two PV inputs, one battery and BMS, and one grid, EPS and load phase.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | Modbus TCP (Ethernet) or RS485 on the AUX port |
| Function codes | 03 (holding registers) |
| Baud | 9600 for RS485 |
| Slave address | Not documented; other integrations use 247 on FoxESS units |
| Inverter setting | SunSpec mode must be off (PROT-F, not PROT-S) |
| Firmware | The Eniris controller documentation lists master 1.62 and manager 1.34 as the minimum |

---

## 3. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| Status and faults | 39063-39069 | Standby, operation and fault bits; the off-grid flag; three fault words, named in their `_desc` fields |
| PV | 39070-39073, 39279-39282 | PV1 and PV2 voltage, current and power |
| Grid and inverter | 39123-39141, 39264-39265, 38814-38815 | Grid voltage, inverter current, power, reactive and apparent power, frequency, temperature and the grid CT power |
| EPS and load | 39201-39226 | EPS voltage, current, power and frequency; load power |
| Battery (inverter side) | 39227-39238 | Voltage, current, battery 1 power and total battery power (negative while charging) |
| Energy | 39601-39620 | Solar, battery charge and discharge, feed-in and grid consumption, total and today |
| BMS | 37609-37632 | Voltage, current, temperatures, SoC, SoH, cell extremes and remaining energy |

---

## 4. Startup (Static) Registers

Read once per connection: the master, slave and manager firmware versions (36001-36003). Nothing else in the register set is documented as static.

---

## 5. Scaling and Word Order

- **32-bit values put the high word at the lower register.** The foxess_modbus source lists each pair low word first, so the map reads them high word first and needs no endian adjustment.
- **Powers are in W, currents in 0.001 A.** The H3-Smart registers use a 0.001 A scale for the inverter, EPS and battery currents. The pull request for the VSN ONE reused the H1 0.1 scale for four of them, and the foxess_modbus reviewer flagged this, so confirm the current values against the display.
- **Grid CT power** is a register in units of 0.1 W; its sign is not stated in the source.
- **Battery power** is negative while charging and positive while discharging.

---

## 6. The BMS Registers

The foxess_modbus project reads the H3-Smart BMS registers (37609-37620 and 37632-37636) one at a time because the firmware rejects batched reads of them. MPG batches reads, so if the BMS rows (including the battery SoC) do not appear, set `batch_size` to `1` in `solarwatt_vision_one.json`; every register is then read individually, which is slower but safe. The inverter-side battery registers (39227-39238) are not affected.

---

## 7. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.solarwatt_vision]
transport = modbus_tcp
protocol_version = solarwatt_vision_one
host = 192.168.1.60
port = 502
address = 247
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Solarwatt
device_model = Inverter vision one 1.0
```

For RS485 use `transport = modbus_rtu` with `port` and `baudrate = 9600`.

---

## 8. Verification Status

Solarwatt does not publish a register document. The map is derived from the merged H3-Smart definitions in the foxess_modbus project and its still-unmerged pull request for the Vision One. The project reports that the Vision One has only one BMS and two MPPT inputs, and that its remote control change was awaiting register verification. Nothing has been run against a Vision One from this repository.

---

## 9. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | Wrong address, SunSpec mode on, wrong port | Turn SunSpec off (PROT-F); try address 247 |
| Battery rows missing | The firmware rejects batched BMS reads | Set `batch_size` to 1 |
| Currents off by a factor of 100 | The H1 and H3-Smart scales differ | Compare with the display and adjust |
| Power sign inverted | Source does not state the grid CT sign | Apply an adjustment in the protocol editor |

---

## 10. Not Mapped

- The three-phase Vision three (S and T phase registers, PV3-PV4, second battery)
- Writable controls: work mode (49203), charge and discharge current limits, minimum and maximum SoC, import and export limits (46xxx) and the charge periods (41xxx)
- Load energy and total yield counters, whose scale on this model is not clear from the source
- The three-phase grid CT split, the CT reactive, apparent and power factor registers, and the EPS S and T phases

---

## 11. Source Documents

- nathanmarlor/foxess_modbus: `entities/entity_descriptions.py` and `entities/modbus_fault_sensor.py` (H3-Smart definitions) and pull request #979 (SOLARWATT Inverter vision one and three)
- Eniris controller documentation, Solarwatt page (supported devices and firmware)
- `protocols/solarwatt/solarwatt_vision_one.json`
- `protocols/solarwatt/solarwatt_vision_one.holding_registry_map.csv`
