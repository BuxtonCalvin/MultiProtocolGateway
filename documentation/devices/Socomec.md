# Socomec DIRIS and Countis Meters - MQTT Integration Guide

> **Supported Models:** DIRIS A-10 (`socomec_diris`), A14 (`socomec_diris_a14`), A-40 and A-41 firmware 1.7 and later (`socomec_diris_a40`), A-100 in the RJ12 and 333 mV versions (`socomec_diris_a100`), B-10 (`socomec_diris_b10`) and Digiware S-135 (`socomec_diris_digiware_s135`); Countis E03, E04, E13/E14, E18, E24 (also E23 and E28), E43, ECi2 and the P04, P14, P34 and P44 (`socomec_countis_*`)
> **Protocol:** Modbus RTU over RS485 (Modbus TCP on the Ethernet models E18 and E43)
> **Status:** All protocols are available in MPG and are built from Socomec's own communication tables. None has been confirmed on hardware. Not covered: the Countis E44, E50 and E53, the Countis P M-BUS meters (M-BUS is not Modbus), and the DIRIS A-20

---

## Table of Contents

1. [Overview](#1-overview)
   - [DIRIS A-40, A-100, B-10 and Digiware S-135](#diris-a-40-a-100-b-10-and-digiware-s-135)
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

The DIRIS A-10 (DIN rail) is a three-phase multifunction meter with an RS485 Modbus RTU port. Its table (the version of 2026-09) keeps the measurements in a block starting at register 50512 (0xC550) that is affected by the current and voltage transformer ratios, so the values are already in primary units. The same base addresses (identity at 50000 and measurements at 50512) appear in the Countis E and P tables, and in the A14. The A-20 is expected to share the A-10 table but its table was not available.

The DIRIS A14 (the MID meter) uses the same blocks as the A-10 but has total, partial and per-tariff energies; `socomec_diris_a14` publishes the totals in hundredths of a kWh (the block at 50946) and the meter clock at 57600.

### DIRIS A-40, A-100, B-10 and Digiware S-135

Socomec's newer meters share one layout, unlike the older A-10 and A-20 block above. The product identification is at 50000, each **load** (a measured circuit) has 52 instantaneous registers starting at 18432 and its energy meters from 19840, and the network voltages are at 36864. A load's blocks repeat every 2048 registers: load 2 starts at 20480, load 3 at 22528 and load 4 at 24576. Which protocol to use depends on the meter and its firmware:

| Protocol | Meters | Loads | Notes |
| --- | --- | --- | --- |
| `socomec_diris_a40` | DIRIS A-40 and A-41, firmware 1.7 and later | 1 | Also the tariff in progress. Variable names have no load prefix. Earlier A-40 firmware uses the older 0xC550 block, as in `socomec_diris` and `socomec_diris_a14` |
| `socomec_diris_b10` | DIRIS B-10 | 4 | `load_1_` to `load_4_` prefixes, the network voltages and four temperature probe inputs |
| `socomec_diris_digiware_s135` | DIRIS Digiware S-135 | 3 | `load_1_` to `load_3_` prefixes and the meter clock |
| `socomec_diris_a100` | DIRIS A-100, RJ12 and 333 mV versions (identical registers) | 4 | Loads at 13520, 13644, 13768 and 13892; energies at 18128 and every 124 registers; the network voltages at 22416 |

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
| `socomec_countis_e24` | Countis E23, E24 and E28 | Three phases | The E23 and E28 tables match the E24 on every row this protocol maps, so one protocol covers the three |
| `socomec_countis_e18` | Countis E18 | Phase 1 | **Modbus TCP**; frequency in Hz / 1000; the unit ID at 29440 |
| `socomec_countis_e43` | Countis E43 | Three phases | **Modbus TCP**; adds energies per line (`line_1_` to `line_3_`), the network type and the CT ratio; the unit ID at 58368 |
| `socomec_countis_p04`, `_p14` | Countis P04, P14 | Phase 1 | Energies at 25984 (total and partial); serial settings at 57344 |
| `socomec_countis_p34` | Countis P34 | Three phases | As the P04 with three phases |
| `socomec_countis_p44_2qct`, `_p44_4qct` | Countis P44 with two or four measurement channels | Per channel | Variables are prefixed `channel_1_` to `channel_4_`; each channel repeats the measurement block 62 registers apart and has its own energy block |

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
| Setup | 57344-57346 | Network type (1BL, 2BL, 3BL, 3NBL, 4BL, 4NBL) and the current transformer secondary (1 A or 5 A) and primary |
| Voltages | 50514-50524 | Line voltages U12, U23, U31 and phase voltages V1 to V3 |
| Frequency and currents | 50526-50534 | Frequency, I1 to I3 and the neutral current |
| Total power | 50536-50542, 50582 | Active, reactive and apparent power, the power factor and its leading or lagging type |
| Per phase | 50544-50566, 50583-50585 | Active, reactive and apparent power, the power factor and its type for phases 1 to 3 |
| Hour meter | 50512 | Operating time |
| Energy | 50780-50788 | The **partial** (resettable) counters: active import and export, reactive import and export and apparent, in whole kWh, kvarh and kVAh |
| Temperature | 51457 | Module temperature (the table gives no unit; whole degrees are assumed) |
| Inputs and outputs | 51968-51971 | Input and output counts and the open or closed state of each |

**No total energies on the A-10.** The total counters at 50770 to 50778 are reserved in its table, so the A-10 publishes only its partial counters, which restart from zero when the meter's partial counters are reset. The Countis meters and the A14, which use the same blocks, do have totals.

---

## 4. Scaling and Word Order

Socomec writes scales as "unit / divisor" or "unit 10^n". 32-bit values use two registers; the tables do not state the word order and the maps assume the high word first, as Socomec's own examples use.

| Value | Table | Published as |
| --- | --- | --- |
| Voltage | V 10^-2 | 0.01 V |
| Current | m A | 0.001 A |
| Active, reactive and apparent power | W 10 | The register holds tens of watts (10 W, 10 var, 10 VA) |
| Power factor | 0.001 | 0.001; negative is leading, positive is lagging |
| Hour meter | h 10^-2 | 0.01 h |
| Frequency | Hz 10^-2 | 0.01 Hz |

---

## 5. Startup (Static) Registers

Read once per connection: the vendor, product and extended names, the product order ID, product ID, software version, the product version numbers, the network type and the current transformer ratio, and the input and output counts.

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

The rows are built from Socomec's own communication tables, and the generators check every row's address, description, unit and data type against them. The tables do not state the word order of 32-bit values or the serial settings. The maps assume the high word first and keep 9600 baud, so check one voltage and one energy against the meter's display. Nothing has been run against a Socomec meter from this repository.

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

- The second measurement block at 768 (0x0300) of the A-10 and A-20, which holds values not affected by the transformer ratios
- Other DIRIS families (A-20, A-30, I31, U and D series, Digiware M and D modules read directly), earlier A-40 firmware (the older 0xC550 block) and the Countis E44, E50 and E53, whose tables were not available
- The Countis P M-BUS meters (M-BUS is not Modbus) and the SunSpec models and multi-fluid feeders of the A-100
- Alarms, logical inputs and outputs (except the A-10's states), tariffs, setup parameters other than those listed, and the min, max and average tables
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
- Socomec "MODBUS tables of" DIRIS A-10, DIRIS A14, DIRIS A-100 RJ12 and 333 mV (2025-02 and 2026-09, which are identical), Countis E18, E23, E28, E43, P04, P14, P34, P44-2QCT and P44-4QCT
- `protocols/socomec/socomec_diris_a14.json`, `_a100.json`, `socomec_countis_e18.json`, `_e43.json`, `_p04.json`, `_p14.json`, `_p34.json`, `_p44_2qct.json` and `_p44_4qct.json`, each with a `.holding_registry_map.csv`
