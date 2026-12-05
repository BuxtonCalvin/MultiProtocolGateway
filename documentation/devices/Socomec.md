# Socomec DIRIS and Countis Meters - MQTT Integration Guide

> **Supported Models:** DIRIS A-10 and A-20 (`socomec_diris`); DIRIS A-40 and A-41, firmware 1.7 and later (`socomec_diris_a40`); DIRIS B-10 (`socomec_diris_b10`); DIRIS Digiware S-135 (`socomec_diris_digiware_s135`); Countis E03 (`socomec_countis_e03`), E04 (`socomec_countis_e04`), E13 and E14 (`socomec_countis_e13`), E24 (`socomec_countis_e24`) and ECi2 (`socomec_countis_eci2`)
> **Protocol:** Modbus RTU over RS485 (and Modbus TCP on the Ethernet models)
> **Status:** All protocols are available in MPG. All except the A-10/A-20 are built from Socomec's own communication tables; the A-10/A-20 map from excerpts of theirs. None has been confirmed on hardware. The Countis E23, E43, E44, E50 and E53 are not covered yet

---

## Table of Contents

1. [Overview](#1-overview)
   - [DIRIS A-40, B-10 and Digiware S-135](#diris-a-40-b-10-and-digiware-s-135)
   - [Countis E-series and ECi2](#countis-e-series-and-eci2)
2. [Connection Settings (Modbus TCP)](#2-connection-settings-modbus-tcp)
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

### DIRIS A-40, B-10 and Digiware S-135

Socomec's newer meters share one layout, unlike the older A-10 and A-20 block above. The product identification is at 50000, each **load** (a measured circuit) has 52 instantaneous registers starting at 18432 and its energy meters from 19840, and the network voltages are at 36864. A load's blocks repeat every 2048 registers: load 2 starts at 20480, load 3 at 22528 and load 4 at 24576. Which protocol to use depends on the meter and its firmware:

| Protocol | Meters | Loads | Notes |
| --- | --- | --- | --- |
| `socomec_diris_a40` | DIRIS A-40 and A-41, firmware 1.7 and later | 1 | Also the tariff in progress. Variable names have no load prefix. Earlier A-40 firmware uses the older block, so use `socomec_diris` there |
| `socomec_diris_b10` | DIRIS B-10 | 4 | `load_1_` to `load_4_` prefixes, the network voltages and four temperature probe inputs |
| `socomec_diris_digiware_s135` | DIRIS Digiware S-135 | 3 | `load_1_` to `load_3_` prefixes and the meter clock |

For each load the maps publish the system and phase voltages, the line voltages, the currents and neutral current, the frequency, the total and per-phase active, reactive and apparent power and power factor (with the leading or lagging type), and the total and partial-free energy meters: active import and export, reactive import and export, apparent, and the lagging and leading reactive energies. Registers are scaled from the table's unit column: V 10^-2 is hundredths of a volt, "m A" milliamps, "m Hz" millihertz, "- / 1000" thousandths, and "k Wh" and "varh 10^3" are whole kWh and kvarh. The energy residuals (below one kWh), the min, max and average tables, harmonics, quality events, waveforms, logs, alarms, inputs and outputs, setup and command registers are not mapped.

``` ini
[transport.socomec_diris_b10]
transport = modbus_rtu
protocol_version = socomec_diris_b10
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Socomec
device_model = DIRIS B-10
```

The tables do not state the word order of 32-bit values or the serial settings. The maps assume the high word first (as the older Socomec tables and their examples use) and the protocol files keep 9600 baud; set the transport to match the meter, and check one voltage and one energy against the display. The gaps between documented registers are declared `unreadable_registers`, so a request never spans one.

---

### Countis E-series and ECi2

The Countis energy meters keep the common block of Socomec's older tables, the same one the DIRIS A-10 and A-20 use (product identification at 50000, measurements at 50512, total energies at 50946), but their tables differ from model to model, so each has its own protocol:

| Protocol | Meter | Measures | Notes |
| --- | --- | --- | --- |
| `socomec_countis_e03` | Countis E03 | Phase 1 | Frequency in Hz / 1000; serial settings at 36865 |
| `socomec_countis_e04` | Countis E04 | Phase 1 | Frequency in **Hz / 100**; serial settings at 36865 |
| `socomec_countis_e13` | Countis E13 and E14 | Phase 1 | The two tables are identical; serial settings at 57344 |
| `socomec_countis_e24` | Countis E24 | Three phases | Line and phase voltages, three currents, per-phase power, and the system values; serial settings at 57344 |
| `socomec_countis_eci2` | Countis ECi2 | Seven pulse or logical inputs | Counts pulses from other meters; it does not measure the network |

The E-series maps publish the voltages, currents, frequency, total and per-phase active, reactive and apparent power and power factor, and the total energy counters (active import and export, reactive import and export, and on the E24 apparent), plus the product identification and the meter's RS485 address, speed, stop bits and parity, read once at startup. The scales follow the tables: `V / 100` is hundredths of a volt, `A / 1000` milliamps, `W / 0.1` tens of watts, and the energy counters are in hundredths of a kWh (the table's `Wh / 0.1`). The partial energies, the energies per tariff and per line, the energy balance and the setup and command registers are not mapped.

The ECi2 publishes, for each of its seven inputs, the mode (pulse meter, logical state, or synchro input on input 7), the unit, the weight and the total and partial 64-bit counts, plus the input and output state, the meter clock and the product identification. The table does not say whether a count is already multiplied by the weight, so the raw count is published together with its weight and unit.

``` ini
[transport.socomec_countis]
transport = modbus_rtu
protocol_version = socomec_countis_e24
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Socomec
device_model = Countis E24
```

---

## 2. Connection Settings (Modbus TCP)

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
- Other DIRIS families (A-30, I31, U and D series, Digiware M and D modules read directly), earlier A-40 firmware (use `socomec_diris`) and the Countis models whose tables were not available: E23 (probably the E24 map), E43, E44, E50, E53 and the P series
- Alarms, logical inputs and outputs, and the meter's setup parameters other than the network type
- Writing the meter's settings

---

## 10. Source Documents

- Socomec "MODBUS tables of Diris A-10" and "Diris A-20" (socomec.fr, socomec.us), as excerpted by search
- AutomationDirect *DIRIS A Multifunction Meters* manual (a worked read of 0xC550)
- AGG Software register maps for Socomec Countis E and DIRIS meters (the common product block)
- `protocols/socomec/socomec_diris.json`
- `protocols/socomec/socomec_diris.holding_registry_map.csv`
- Socomec "MODBUS tables of DIRIS A-40" (v1.7.4, 2022-01), "DIRIS B-10" (v1.5.0, 2022-05) and "DIRIS Digiware S-135" (v1.4.0, 2022-05)
- Quantum Bit Solutions, DIRIS A40/A41 RS485 device map (cross-check of the older A-40 block)
- `protocols/socomec/socomec_diris_a40.json` and `.holding_registry_map.csv`
- `protocols/socomec/socomec_diris_b10.json` and `.holding_registry_map.csv`
- `protocols/socomec/socomec_diris_digiware_s135.json` and `.holding_registry_map.csv`
- Socomec "MODBUS tables of Countis E03, E04, E13, E14, E24 and ECi2"
- `protocols/socomec/socomec_countis_e03.json`, `_e04`, `_e13`, `_e24` and `_eci2`, each with a `.holding_registry_map.csv`
