# Marstek Venus C Battery - MQTT Integration Guide

> **Supported Models:** Marstek Venus C home battery (`marstek_venus_c`), and the Venus E v1/v2, which share the same generation 2 register layout
> **Protocol:** Modbus RTU over RS485, or Modbus TCP through an RS485 to Ethernet / WiFi gateway
> **Interface:** Battery RS485 port
> **Status:** Protocol available in MPG. The map follows public community implementations of the Marstek register list and has **not** been confirmed on hardware by the maintainer

---

## Table of Contents

1. [Overview](#1-overview)
2. [Supported Models](#2-supported-models)
3. [Connection Settings](#3-connection-settings)
4. [What the Map Publishes](#4-what-the-map-publishes)
5. [Startup (Static) Registers](#5-startup-static-registers)
6. [Scaling, Signs and Adjustments](#6-scaling-signs-and-adjustments)
7. [Controlling the Battery](#7-controlling-the-battery)
8. [MPG Configuration](#8-mpg-configuration)
9. [Troubleshooting](#9-troubleshooting)
10. [Verification Status](#10-verification-status)
11. [Not Mapped](#11-not-mapped)
12. [Source Documents](#12-source-documents)

---

## 1. Overview

The Venus C publishes everything through Modbus **holding registers**: battery and AC measurements, energy counters, temperatures, state, alarms, identity, settings and the control block. This protocol reads the monitoring values, the identity registers once per connection, and the settings and schedules at a slow rate. Control and setting rows are marked read/write; MPG writes them only when write-back is enabled for the row in the web UI.

---

## 2. Supported Models

| Model | Status |
| --- | --- |
| Venus C | Covered. evcc lists it as a generation 2 battery |
| Venus E v1 / v2 (Gen 2.0) | Covered; the register layout is shared with the Venus C |
| Venus E v3, Venus D, Venus A | **Not covered.** They use a different layout (30000 and 34000 blocks, per-pack cell voltages, MPPT inputs) |

---

## 3. Connection Settings

| Setting | Value |
| --- | --- |
| Baud | 115200, 8N1 in the field-tested setups |
| Modbus slave address | 1 by default (register `41100`) |
| Modbus TCP | Through an RS485 to TCP gateway, port 502 |
| Function codes | 03 to read; 06 to write one register |

The protocol stub shipped 9600 baud; the map sets 115200 because that is what the community setups use. Match the baud rate set on your battery and gateway.

---

## 4. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| Network | `30300`-`30303` | WiFi, Bluetooth and cloud state, WiFi signal strength |
| Battery | `32100`-`32105` | Voltage, current, power, SOC, total energy |
| AC grid side | `32200`-`32204` | Voltage, current, power, frequency |
| Backup output | `32300`-`32303` | Voltage, current, power |
| Energy | `33000`-`33011` | Total, daily and monthly charge and discharge energy |
| Temperatures | `35000`-`35002`, `35010`-`35011` | Internal, two MOSFETs, highest and lowest cell |
| State | `35100` | Sleep, standby, charge, discharge, backup, OTA upgrade, bypass |
| Alarms and faults | `36000`-`36103` | Raw bitmaps; the vendor bit tables are not public |
| Cells | `37007`-`37008` | Highest and lowest cell voltage |
| Control | `42000`-`42021`, `43000` | RS485 control mode, force mode, target SOC, forced power, work mode |
| Schedules | `43100`-`43129` | Six time-of-use schedules (read every 60 polls) |
| Settings | `41010`, `41200`, `44000`-`44100` | Backup, cutoffs, maximum powers, grid standard (read every 60 polls) |
| Commands | `41000`, `41001` | Reset and factory reset, write-only and never polled |

---

## 5. Startup (Static) Registers

Read once per connection: device name (`31000`-`31009`), serial number (`31200`-`31209`), software, EMS and BMS versions (`31100`-`31102`), Bluetooth MAC address (`30402`-`30407`), communication module firmware (`30800`-`30805`) and the Modbus address (`41100`).

Battery total energy (`32105`) and the energy counters are read every 6th poll rather than at startup, because the community integration treats them as slow-changing, not static.

The battery drops requests that follow each other too closely, and which undocumented registers it answers is not known. The protocol JSON therefore lists the undocumented gaps (`35003`-`35009`, `41002`-`41009`, `42001`-`42009`, `42012`-`42019`) under `unreadable_registers`, so MPG never reads across them. Keep the transport `batch_delay` at its default.

---

## 6. Scaling, Signs and Adjustments

- 32-bit and 64-bit values are **high word first**, the MPG default, so no `Register_Endian` change is used.
- Battery voltage uses 0.01 V, battery current and AC current 0.01 A, AC voltage 0.1 V, AC frequency 0.01 Hz, energy counters 0.01 kWh, cell voltages 0.001 V, temperatures 0.1 °C (cell temperatures are whole degrees on this layout) and the charge and discharge cutoffs 0.1 %.
- **EMS version** is the one row with an adjustment: `{"High_Low": "x?(-1,999]->x x?(999,65535]->x/10"}`. Values of 1000 and above carry one decimal, so `1476` is published as `147.6`, matching the vendor app.
- **WiFi signal strength** is stored as a magnitude, so its unit multiplier is `-1` and it is published as negative dBm.
- The sign of battery current, battery power and AC power is not confirmed in the sources. Compare with the Marstek app while charging.
- The discharge counters (`33002`, `33006`, `33010`) are read as signed 32-bit values, as the field-tested integration does; they should read as non-negative.

---

## 7. Controlling the Battery

Writes to the `42000` block work only while RS485 control mode is on. The order the community integration uses for a forced charge or discharge:

1. Write `21930` (`0x55AA`) to `42000` (RS485 control mode on).
2. Optionally write the target SOC to `42011`.
3. Write the power in watts to `42020` (charge) or `42021` (discharge).
4. Write `1` (charge) or `2` (discharge) to `42010`.
5. To stop, write `0` to `42010`, then write `21947` (`0x55BB`) to `42000`.

Other notes:

- Backup function (`41200`) is inverted: `0` means enabled and `1` means disabled.
- Schedule days (`43100` and every fifth register after) is a bitmask, `b0` Monday to `b6` Sunday. Times are 24-hour HHMM integers (`830` is 08:30). Schedule mode is signed watts: `-1` self consumption, negative charges, positive discharges.
- After selecting trade mode (2) in `43000`, the register can keep reporting the previous mode while the vendor app shows the new one.
- The value ranges on the control and setting rows follow the community integration's controls, not a vendor limit.
- `41000` and `41001` restart and factory reset the battery when `21930` is written. Factory reset is destructive.

To write a row, enable its **W** toggle in the scraper's protocol table and set `write_enabled = true` on the transport; see [Managing Write-Back](../usage/protocols.md#managing-write-back-via-the-web-ui).

---

## 8. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.marstek]
transport = modbus_rtu
protocol_version = marstek_venus_c
port = /dev/ttyUSB0
baudrate = 115200
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Marstek
device_model = Venus C
```

For Modbus TCP use `transport = modbus_tcp` with the gateway's `host` and port 502.

---

## 9. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | Wrong baud rate or slave address, A/B reversed | Use 115200 baud and address 1, swap A and B |
| Some requests fail or time out | Requests sent too close together | Keep `batch_delay` at its default; do not lower it |
| Writes to `42010` have no effect | RS485 control mode is off | Write `21930` to `42000` first |
| Values look wrong on a Venus E v3, D or A | A different register layout | Not covered by this protocol |
| Battery power sign looks inverted | The sign convention is not confirmed | Compare with the app; apply an adjustment in the protocol editor if needed |
| Backup function shows the opposite state | `0` means enabled | See the code table |

---

## 10. Verification Status

The addresses come from the `e_v12` register set of the `ViperRNMC/marstek_venus_modbus` integration, with the alarm, fault, limit and control addresses cross-checked against two other Home Assistant Modbus packages. The vendor document itself was not available and **nothing has been run against a Venus C by the maintainer**. Rows resting on one source say so in their notes.

---

## 11. Not Mapped

- Fault and alarm bit meanings (the vendor tables are not public)
- Cell voltages of individual packs and MPPT inputs (Venus D and A only)
- Venus E v3, D and A register layouts
- The BMS charge and discharge current limits (`35111`, `35112`), seen on the v3 only
- WiFi SSID (`41500`)
- Unknown registers `35110`, `32106` to `32109`

---

## 12. Source Documents

- `ViperRNMC/marstek_venus_modbus` (Home Assistant integration, `e_v12` register set)
- `WargamingPlayer/HA-Marstek-Venus-E-Modbus` and `du.nkel.dev` Marstek Venus E guide (alarm, fault, limit and control addresses)
- `reschcloud/marstek_venus_e_modbus_home_assistant` (serial settings)
- evcc, [Marstek Venus E](https://docs.evcc.io/en/meters/marstek-venus-e) template (generation 2 grouping)
- `protocols/marstek/marstek_venus_c.json`
- `protocols/marstek/marstek_venus_c.holding_registry_map.csv`
