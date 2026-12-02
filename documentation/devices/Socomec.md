# Socomec DIRIS A-10 / A-20 Multifunction Meters - MQTT Integration Guide

> **Supported Models:** Socomec DIRIS A-10 and DIRIS A-20 multifunction power meters (`socomec_diris`)
> **Protocol:** Modbus RTU over RS485
> **Status:** Protocol available in MPG. The map follows Socomec's communication tables as far as they could be read, and has **not** been confirmed on hardware. The larger DIRIS A-40/A-41, DIRIS B, Digiware and Countis families are not covered

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [What the Map Publishes](#3-what-the-map-publishes)
4. [Scaling and Word Order](#4-scaling-and-word-order)
5. [Startup (Static) Registers](#5-startup-static-registers)
6. [MPG Configuration](#6-mpg-configuration)
7. [Verification Status](#7-verification-status)
8. [Troubleshooting](#8-troubleshooting)
9. [Not Mapped](#9-not-mapped)
10. [Source Documents](#10-source-documents)

---

## 1. Overview

The DIRIS A-10 (DIN rail) and A-20 are three-phase multifunction meters with an RS485 Modbus RTU port. Socomec publishes a Modbus table for each model. The measured values are in a block starting at register 50512 (0xC550) that is affected by the current and voltage transformer ratios, so the values are already in primary units. The same base addresses (identity at 50000 and powers at 50512 and above) appear in the Countis and Atys tables.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Transport | Modbus RTU over RS485, function code 03 |
| Baud, parity, address | Set on the meter; the protocol file uses 9600 baud |
| Example from a vendor manual | Slave 1, 38.4 kbps, 8 data bits, odd parity, 1 stop bit |

Set the transport to match the meter's own communication settings.

---

## 3. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| Identity | 50004-50065 | Vendor, product and extended names, product order ID (DIRIS is 400), product ID, software and product versions |
| Setup | 36352 | Network type (1BL, 2BL, 3BL, 3NBL, 4BL, 4NBL, 2NBL) |
| Voltages | 50514-50524 | Line voltages U12, U23, U31 and phase voltages V1 to V3 |
| Frequency and currents | 50526-50534 | Frequency, I1 to I3 and the neutral current |
| Total power | 50536-50542 | Active, reactive and apparent power and the power factor |
| Per phase | 50544-50566 | Active, reactive and apparent power and the power factor for phases 1 to 3 |
| Hour meter | 50512 | Operating time |
| Energy | 50770-50776 | Positive and negative active and positive reactive energy, **read disabled** |

---

## 4. Scaling and Word Order

Socomec writes scales as "unit / divisor". 32-bit values use two registers with the high word first, so no word swap is needed.

| Value | Table | Published as |
| --- | --- | --- |
| Voltage | V / 100 | 0.01 V |
| Current | A / 1000 | 0.001 A |
| Active, reactive and apparent power | W / 0.1 | The register holds tens of watts (10 W, 10 var, 10 VA) |
| Power factor | - / 1000 | 0.001; negative is leading, positive is lagging |
| Hour meter | h / 100 | 0.01 h |
| Frequency | not shown in the excerpts | 0.01 Hz, **assumed** |

---

## 5. Startup (Static) Registers

Read once per connection: the vendor, product and extended names, the product order ID, product ID, software version, the four product version numbers and the network type setting.

---

## 6. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.socomec_diris]
transport = modbus_rtu
protocol_version = socomec_diris
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Socomec
device_model = DIRIS A-20
```

---

## 7. Verification Status

The A-10 and A-20 HTML tables were blocked from direct download, so the rows come from Socomec's own table excerpts, a vendor manual that reads the 0xC550 block, and the common Socomec product block. Items to confirm on a real meter:

- The frequency scale, which is not shown in any excerpt (0.01 Hz is assumed).
- The energy counter addresses and resolution. They come from the common Countis block, so the three energy rows ship read disabled; enable them and compare with the display.

Nothing has been run against a DIRIS meter from this repository.

---

## 8. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | Address, baud or parity differ from the meter | Check the meter's communication menu |
| Power 10x too small | The register holds tens of watts | The map already scales this; check the CT ratio |
| Frequency reads 10x off | Assumed scale is wrong | Report the raw register value |
| Illegal address exception | A register is not present on this model | Report the register |

---

## 9. Not Mapped

- The second measurement block at 768 (0x0300), which holds values that are not affected by the transformer ratios
- Other DIRIS families: A-40/A-41 (tables from 5467 upward), B, Digiware, I31, U and D series, and the Countis E and P meters
- Alarms, logical inputs and outputs, and the meter's setup parameters other than the network type
- Writing the meter's settings

---

## 10. Source Documents

- Socomec "MODBUS tables of Diris A-10" and "Diris A-20" (socomec.fr, socomec.us), as excerpted by search
- AutomationDirect *DIRIS A Multifunction Meters* manual (a worked read of 0xC550)
- AGG Software register maps for Socomec Countis E and DIRIS meters (the common product block)
- `protocols/socomec/socomec_diris.json`
- `protocols/socomec/socomec_diris.holding_registry_map.csv`
