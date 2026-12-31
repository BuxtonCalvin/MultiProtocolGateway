# Socomec DIRIS, Countis and ATyS aM - Scraper Setup Guide

> **Supported Models:** DIRIS A-10 (`socomec_diris`), A-20 (`socomec_diris_a20`), A14 (`socomec_diris_a14`), A-40 and A-41 firmware 1.7 and later (`socomec_diris_a40`), A-100 in the RJ12 and 333 mV versions (`socomec_diris_a100`, and `socomec_diris_a100_sunspec` for the same meter with its SunSpec models), B-10 and B-30 (`socomec_diris_b10`) and Digiware S-135 (`socomec_diris_digiware_s135`), Digiware I-31, U-10, U-20 and U-30 (`socomec_diris_i31`, `_u10`, `_u20`, `_u30`), Masterys and NETYS/ITYS UPS (`socomec_masterys`, `socomec_netys_pr_netys_rt_itys`), Multis L40 (`socomec_multis_l20_multis_l40`, partial) and the ATyS aM transfer switch controller (`socomec_atys_am`); Countis E03, E04, E13/E14, E18, E24 (also E23 and E28), E43 (also E44), E50 (also E53, E50R and E53R), ECi2, the P04, P14, P34 and P44, and the P06, P36 and P46 M-BUS meters (`socomec_countis_*`)
> **Protocol:** Modbus RTU over RS485 (Modbus TCP on the Ethernet models E18 and E43/E44), and M-Bus for the Countis P M-BUS
> **Status:** All protocols are available in MPG. Except where marked as a preview or third-party map, they are built from Socomec's own communication tables and manuals. None has been confirmed on hardware. Not covered: the Socomec devices that are not energy meters (Digiware R-60 RCM and U-32DC modules, ISOM insulation monitors and fault locating, and the RESYS B40), and the DIRIS A-40 firmware before 1.7

---

## Table of Contents

1. [Overview](#1-overview)
   - [DIRIS A-40, A-100, B-10 and Digiware S-135](#diris-a-40-a-100-b-10-and-digiware-s-135)
   - [Countis E-series and ECi2](#countis-e-series-and-eci2)
   - [A-100 SunSpec](#a-100-sunspec)
   - [ATyS aM](#atys-am)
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

The DIRIS A-10 (DIN rail) is a three-phase multifunction meter with an RS485 Modbus RTU port. Its table (the version of 2026-09) keeps the measurements in a block starting at register 50512 (0xC550) that is affected by the current and voltage transformer ratios, so the values are already in primary units. The same base addresses (identity at 50000 and measurements at 50512) appear in the Countis E and P tables, and in the A14. The DIRIS A-20 has its own protocol, `socomec_diris_a20`: its table adds the system values (I Sys, U Sys and V Sys) and the 2NBL network type, and has no module temperature.

The DIRIS A14 (the MID meter) uses the same blocks as the A-10 but has total, partial and per-tariff energies; `socomec_diris_a14` publishes the totals in hundredths of a kWh (the block at 50946) and the meter clock at 57600.

### DIRIS A-40, A-100, B-10 and Digiware S-135

Socomec's newer meters share one layout, unlike the older A-10 block above. The product identification is at 50000, each **load** (a measured circuit) has 52 instantaneous registers starting at 18432 and its energy meters from 19840, and the network voltages are at 36864. A load's blocks repeat every 2048 registers: load 2 starts at 20480, load 3 at 22528 and load 4 at 24576. Which protocol to use depends on the meter and its firmware:

| Protocol | Meters | Loads | Notes |
| --- | --- | --- | --- |
| `socomec_diris_a40` | DIRIS A-40 and A-41, firmware 1.7 and later | 1 | Also the tariff in progress. Variable names have no load prefix. Earlier A-40 firmware uses the older 0xC550 block, as in `socomec_diris` and `socomec_diris_a14` |
| `socomec_diris_b10` | DIRIS B-10 and B-30 (the B-30 table maps to the same 226 rows) | 4 | `load_1_` to `load_4_` prefixes, the network voltages and four temperature probe inputs |
| `socomec_diris_digiware_s135` | DIRIS Digiware S-135 | 3 | `load_1_` to `load_3_` prefixes and the meter clock |
| `socomec_diris_a100` | DIRIS A-100, RJ12 and 333 mV versions (identical registers) | 4 | Loads at 13520, 13644, 13768 and 13892; energies at 18128 and every 124 registers; the network voltages at 22416 |
| `socomec_diris_a100_sunspec` | DIRIS A-100, RJ12 and 333 mV versions | 4 | The `socomec_diris_a100` map plus the SunSpec rows, with SunSpec discovery. See [A-100 SunSpec](#a-100-sunspec) |
| `socomec_atys_am` | ATyS aM0 automatic transfer switch controller | 1 | ATS status, timers, source 1 and 2 voltages, counters, alarms and settings. See [ATyS aM](#atys-am) |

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

The Countis energy meters keep the common block of Socomec's older tables, the same one the DIRIS A-10 uses (product identification at 50000, measurements at 50512, total energies at 50946), but their tables differ from model to model, so each has its own protocol:

| Protocol | Meter | Measures | Notes |
| --- | --- | --- | --- |
| `socomec_countis_e03` | Countis E03 | Phase 1 | Frequency in Hz / 1000; serial settings at 36865 |
| `socomec_countis_e04` | Countis E04 | Phase 1 | Frequency in **Hz / 100**; serial settings at 36865 |
| `socomec_countis_e13` | Countis E13 and E14 | Phase 1 | The two tables are identical; serial settings at 57344 |
| `socomec_countis_e24` | Countis E24 | Three phases | Line and phase voltages, three currents, per-phase power, and the system values; serial settings at 57344 |
| `socomec_countis_eci2` | Countis ECi2 | Seven pulse or logical inputs | Counts pulses from other meters; it does not measure the network |
| `socomec_countis_e24` | Countis E23, E24 and E28 | Three phases | The E23 and E28 tables match the E24 on every row this protocol maps, so one protocol covers the three |
| `socomec_countis_e18` | Countis E18 | Phase 1 | **Modbus TCP**; frequency in Hz / 1000; the unit ID at 29440 |
| `socomec_countis_e43` | Countis E43 and E44 (identical tables) | Three phases | **Modbus TCP**; adds energies per line (`line_1_` to `line_3_`), the network type and the CT ratio; the unit ID at 58368 |
| `socomec_countis_e50` | Countis E50, E53, E50R and E53R | Three phases | Totals and partials in whole kWh, kvarh and kVAh at 50770; no frequency and no serial settings in the table |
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

### Countis P M-BUS (P06, P36, P46)

The Countis P M-BUS meters speak M-Bus (EN 13757) instead of Modbus, so they use the `serial_mbus` transport (RS485 or an M-Bus level converter at 2400 baud, 8E1) or `serial_network_mbus` (TCP) with the `socomec_countis_p_mbus` protocol. The meter answers each request with the next of seven telegrams of data records: telegram 1 holds the system energies, the power and the voltages and currents; 3 the energies per phase and the partial and balance counters; 4 the voltage and current averages and the frequency; 5 the power factors and the power per phase; 6 the angles and the demand values; 7 the meter's information and setup.

The map publishes the system and per-phase energies (import, export, reactive and apparent), the partial and balance counters, the power, voltages, currents, frequency and power factors, and, read once per connection from telegram 7, the model, firmware, serial number, wiring mode and the CT and PT ratios. The demand and angle rows of telegram 6 ship read-disabled, because they cost a sixth telegram. The energies per tariff (telegram 2) are not mapped: the meter writes them with the same bytes as the system energies, so the map could only tell them apart by position. The meter's settings are written with SND_UD commands, which MPG does not send. See [Serial M-Bus](../usage/transports.md#serial-m-bus) for the transport and its settings.

### A-100 SunSpec

`socomec_diris_a100_sunspec` is the `socomec_diris_a100` map (rows copied unchanged) plus the SunSpec sections of the same communication table (addresses 40000 to 40323). Use it when the gateway should read the A-100 as a SunSpec meter as well; the native rows remain the more complete set.

| Part | Registers | Rows |
| --- | --- | --- |
| Common block | 40004 to 40068 | `sunspec_manufacturer`, `sunspec_model`, `sunspec_options`, `sunspec_version` and `sunspec_serial_number` (ASCII, read at startup) and `sunspec_device_address` |
| Integer meter model 203 | header at 40070 | `meter_1_` rows: int16 values, acc32 energies, each with a Context adjustment that reads its scale factor (`meter_1_current_sf`, `_voltage_sf`, `_frequency_sf`, `_power_sf`, `_apparent_power_sf`, `_reactive_power_sf`, `_power_factor_sf`, `_energy_sf`, `_apparent_energy_sf`, `_reactive_energy_sf`) and the events |
| Float meter model 213 | header at 40177 | `meter_float_1_` rows, float32 big-endian, shipped read disabled (`RD`) because they repeat model 203; enable them in the protocol editor if you prefer them |
| Socomec vendor model | 40305 to 40322 | `vendor_ct1_rated_current` to `vendor_ct4_on_load`: CT rated current, CT way, integration time, network type, CT connected and CT on load, published raw |

The meter rows are template rows: the SunSpec discovery (`discovery: sunspec`, base address 40000) finds the 203 and 213 models in the model chain and falls back to the table's own addresses (`meter_1_base` 40070 and `meter_float_1_base` 40177) when it cannot. Notes from the table:

- The table gives no unit ('-') for any SunSpec point; the units are the SunSpec definitions (A, V, Hz, W, VA, var, % for power factor, Wh, VAh, varh).
- The float model lists the third voltage point as `IV1AvgInst` at 40191, which is a label error in the table. The position is `PhVphB` in SunSpec model 213 and the row is named `meter_float_1_voltage_bn`.
- The table does not give the vendor model ID or any code list for the vendor registers, so they are not decoded further.
- `unreadable_registers` no longer covers 40000 to 40323; the ranges around it are unchanged.

---

### ATyS aM

`socomec_atys_am` maps the ATyS aM0 transfer switch controller from Socomec's table v1.2.0 (2026-02). It is read only: the product identification and the settings are read once per connection, and everything else is polled.

| Part | Registers | Rows |
| --- | --- | --- |
| Identification | 50004 to 50066 | Product order and product ID, table and software versions, serial parts, version numbers, the VLO strings, vendor, product and extended names |
| ATS status | 20480 to 20494 | `operating_mode`, `switch_position`, `priority`, `source_1_state`, `source_2_state`, `test_in_progress`, `alarm_fault_summary`, `active_fault`, `last_switch_over_cause`, `product_available`, the generator start relay and the raw source defect bitfields; coded values also publish a `_desc` text |
| Timers | 21248 to 21261 | The running timers (`timer_state_` prefix): 1FT, 1RT, 2FT, 2RT, 2CT, 2ST, 0DT and the test on load and off load timers |
| Source voltages | 36864 and 36908 | `source_1_` and `source_2_`: system and phase voltages, line voltages, neutral voltage, frequency and integration time |
| Fundamental voltages | 37120 and 37296 | `source_1_fundamental_` and `source_2_fundamental_`: first-harmonic voltages and their phase angles |
| Counters | 512, 23296 to 23318, 23552 to 23566 | Operating hours, time in each switch position, time each source supplied the load, generator start and run time, cycle and switch counters |
| Diagnostics | 12320 to 12338, 880 to 885, 560 to 567, 1328 to 1330 | Computed and diagnosed network type, voltage, frequency and rotation per source, the Modbus request counters, the log sizes, the retry counter and the internal temperature |
| Alarms | 5952, 5975, 5998 and 6021 | `alarm_1_` to `alarm_4_`: acknowledge ID, status, type, cause, criticality, start date and duration |
| Settings | 12288, 22016 to 22066, 22272 to 22287, 57344 to 57347 | Network type, nominal voltage and frequency, phase rotation, voltage and frequency thresholds, timers, application type, priorities, slave address, baud rate, stop bits and parity (`setting_` prefix where they could clash with a status row) |
| Meter clock | 57600 to 57605 | `clock_day` to `clock_second` |

Notes from the table:

- The table's DATETIME values are seconds since 2000-01-01 and are published as that count, not converted to a calendar time. A U8 register holds its value in the low byte, so it is read as a 16-bit value.
- 32-bit values (U32 and the F32 temperature) are two registers with the high word first; the table's decoding pseudo-code states it.
- The table lists no bit meanings for the two source defect bitfields, so they are published raw.
- Nothing that writes is mapped. The command registers (operating mode, position, priority, remote commands, system actions, locking, USB, resets and the blinking LED) move or reconfigure a transfer switch and stay out of the map; `unreadable_registers` keeps requests clear of them.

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
device_model = DIRIS A-10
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

- The second measurement block at 768 (0x0300) of the A-10, which holds values not affected by the transformer ratios
- Other DIRIS families (A-30, D series, Digiware M and D modules read directly), earlier A-40 firmware (the older 0xC550 block) and the Countis E44, E50 and E53, whose tables were not available
- The multi-fluid feeders of the A-100. The SunSpec models are mapped by `socomec_diris_a100_sunspec` (see [A-100 SunSpec](#a-100-sunspec))
- Alarms, logical inputs and outputs (except the A-10's states), tariffs, setup parameters other than those listed, and the min, max and average tables
- Writing the meter's settings
- The ATyS aM command, system, lock, USB and reset registers, the product build date (DATETIME_3), the Net ID, the code table at 50013 and the bit lists of the source defect registers

---

## 10. Source Documents

- Socomec "MODBUS tables of DIRIS A-10" (2026-09)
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
- Socomec "MODBUS tables of" DIRIS A-10, A-20, A14, B-30 (checked against the B-10 map), Countis E44 (identical to the E43) and E50 / E53 / E50R / E53R, DIRIS A14, DIRIS A-100 RJ12 and 333 mV (2025-02 and 2026-09, which are identical), Countis E18, E23, E28, E43, P04, P14, P34, P44-2QCT and P44-4QCT
- `protocols/socomec/socomec_diris_a14.json`, `_a100.json`, `socomec_diris_a100_sunspec.json`, `socomec_countis_e18.json`, `_e43.json`, `_p04.json`, `_p14.json`, `_p34.json`, `_p44_2qct.json` and `_p44_4qct.json`, each with a `.holding_registry_map.csv`
- Socomec "COUNTIS P - M-BUS Communication Tables" (2025-10), `protocols/socomec/socomec_countis_p_mbus.json` and `.holding_registry_map.csv`, and `classes/transports/serial_mbus.py`, `serial_network_mbus.py` and `serial_mbus_base.py`
- `protocols/socomec/socomec_diris_a20.json`, `socomec_countis_e50.json`, each with a `.holding_registry_map.csv`
- Socomec "MODBUS tables of ATyS aM0" (v1.2.0, 2026-02) and `protocols/socomec/socomec_atys_am.json` with its `.holding_registry_map.csv`

---

### DIRIS Digiware I-31, U-10, U-20, U-30, UPS and Multis

| Protocol | Model | Basis | Rows | Startup |
| --- | --- | --- | --- | --- |
| `socomec_diris_i31` | DIRIS Digiware I-31 | Manufacturer table | 156 | 16 |
| `socomec_diris_u10` | DIRIS Digiware U-10 | Manufacturer table | 23 | 14 |
| `socomec_diris_u20` | DIRIS Digiware U-20 | Manufacturer table | 43 | 14 |
| `socomec_diris_u30` | DIRIS Digiware U-30 | Manufacturer table | 63 | 14 |
| `socomec_masterys` | Masterys UPS | Manufacturer manual | 76 | 21 |
| `socomec_multis_l20_multis_l40` | Multis L40 | Third-party transcription (partial) | 45 | 0 |
| `socomec_netys_pr_netys_rt_itys` | NETYS PR, NETYS RT, ITYS UPS | Manufacturer manual | 38 | 18 |

All are read only and none has been tested on hardware.

**Digiware modules.** The earlier "DIRIS I31, U10, U20, U30" names are taken to be the DIRIS Digiware I-31, U-10, U-20 and U-30: the registers match. The tables give no word order or serial settings, so high word first and 9600 baud are assumed. U-10 publishes a subset of the U-20 rows. The I-31 map has three loads; its energy block starts with Ea+ at 19841, unlike `socomec_diris_digiware_s135`, which has an hour meter there.

**UPS (Masterys, NETYS, ITYS).** The manual gives 9600 baud, 8 data bits, no parity, 1 stop bit, slave 1, FC03. The maps use the 0x1000 (module 1) area, which the manual lists as the single-unit map. The AGG Software transcription starts at the 0x0060 broadcast area; if 0x1060 returns an illegal address, try that. Other limits:

- A measurement that is not available reads 0xFFFF and is published as 65535, or 6553.5 on a tenths row.
- The manual gives the status table as 4 words in its general definition and 6 words in the Masterys TCP map. The maps read 4.
- The NETYS table prints % as the unit of M06, a phase voltage. The maps publish V, as the Masterys table does.
- The identifier table is 12 words long but lists a 13th word (JBUS code), which is not read.

**Multis L40.** Socomec's register table was not found. The map holds rows from the 50 of 114 registers that a third party lists, without the minimum values. The Socomec catalog gives RS485 to the L40 only. Offsets start at 0. The source prints var as the unit of apparent power and of the average power factors, and labels all three power factor rows L1.

#### Sources

All were opened.

- Socomec "MODBUS tables of DIRIS Digiware I-31", v1.10.1 (2022-05): <https://www.socomec.us/sites/default/files/2022-05/DIRIS-DIGIWARE-I-31-1.10.1_COMMUNICATION-TABLE_2022-05_CMT_EN.html>
- Socomec "MODBUS tables of DIRIS Digiware U-10", v1.9.2 (2025-02): <https://emea.socomec.com/sites/default/files/2025-02/DIRIS-DIGIWARE-U-10---VOLTAGE-MEASUREMENT-MODULE_COMMUNICATION-TABLE_2025-02_CMT-1.9.2_EN.html>
- Socomec "MODBUS tables of DIRIS Digiware U-20", v1.7.2 (2025-02): <https://www.socomec.ch/sites/default/files/2025-02/DIRIS-DIGIWARE-U-20---VOLTAGE-MEASUREMENT-MODULE_COMMUNICATION-TABLE_2025-02_CMT-1.7.2_EN.html>
- Socomec "MODBUS tables of DIRIS Digiware U-30", v1.11.5 (2025-02): <https://www.socomec.it/sites/default/files/2025-02/DIRIS-DIGIWARE-U-30---VOLTAGE-MEASUREMENT-MODULE_COMMUNICATION-TABLE_2025-02_CMT-1.11.5_EN.html>
- Socomec "JBUS/MODBUS Installation and operating manual", IOMMASOPXX03-GB 01 (01.2015): <https://www.socomec.co.uk/sites/default/files/2021-02/JBUS-MODBUS-FOR-NETYS,-ITYS,-MASTERYS_INSTALLATION-AND-OPERATING-MANUAL_2010-05_IOM-2003-12_EN-GB.pdf>
- AGG Software, Socomec register listings: <https://www.aggsoft.com/modbus-data-logging/socomec.htm>
- jibrilsharafi/modbus-database (Multis and NETYS listings taken from AGG Software): <https://github.com/jibrilsharafi/modbus-database>

## Countis ECi3, Countis E63 and the DIRIS Digiware D displays

| Protocol | Model | Basis | Rows | Read disabled | Startup |
| --- | --- | --- | --- | --- | --- |
| `socomec_countis_e63` | Countis E63 | Third-party listing (partial) | 49 holding | 0 | 26 |
| `socomec_countis_eci3` | Countis ECi3 | Manufacturer table | 124 holding | 0 | 71 |

Configuration follows the usual form; change `protocol_version` to the protocol you need.

``` ini
[transport.socomec]
transport = modbus_rtu
protocol_version = socomec_countis_eci3
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Socomec
device_model = Countis ECi3
```

Neither has been confirmed on hardware.

### Countis ECi3

- Seven pulse or logical inputs, each read from its own block (37120, then every 128 registers), two analog inputs, ten event modes and the identity. Counts are raw; the weight and unit are published beside them.
- The table states no word order or serial settings; high word first and 9600 baud are assumed.
- The table also repeats totals in a summary block at 36864, the layout `socomec_countis_eci2` uses. That block, monthly counts, load curves, event logs and commands are not mapped.

### Countis E63

- A partial map: the third-party listing shows 50 of 134 registers. Three single-phase feeders share the meter, so `_l1` to `_l3` are the three circuits.
- Reactive power, neutral current, reactive energy and the phase 3 power factor were not listed.
- Socomec's E63 communication table was not found.

### DIRIS Digiware D displays (use the module's protocol)

Socomec's technical note says the D-50 and D-70 are gateways with no measurement register map of their own: each connected module answers on its own Modbus address. Use the protocol of that module (`socomec_diris_i31`, `socomec_diris_u10`, `_u20`, `_u30`, `socomec_diris_digiware_s135` or `socomec_diris_b10`).

MPG therefore has no separate D-30, D-50 or D-70 protocol. The technical note does not name the D-30; it is pointed to the module maps on the same basis, which is not confirmed.

### Sources for These Protocols

- Socomec, "MODBUS tables of Countis_ECI3", V 200.84 (2017-08), opened: <https://www.socomec.co.uk/sites/default/files/2021-05/COUNTIS-ECI3-MODBUS_COMMUNICATION-TABLE_2017-08_CMT_EN.html>
- AGG Software, "Socomec (Countis E63) - Measurement Data", opened: <https://www.aggsoft.com/modbus-data-logging/socomec-1.htm>
- Socomec, "COUNTIS E63" catalog pages, DCG143041 (2016-10), seen as search excerpts: <https://www.socomec.fr/sites/default/files/2020-11/COUNTIS-E63_CATALOGUE---PAGES_2016-10_DCG143041_FR-FR.pdf>
- Socomec, "How to read measurement data via Modbus" technical note (2026-03), seen as search excerpts: <https://www.socomec.us/sites/default/files/2026-03/How-to-read-measurement-data-via-Modbus-_TECHNICAL-NOTE_2026-03-02-10-00-42_English---US_C-USA.pdf>
- `protocols/socomec/socomec_countis_e63` and `socomec_countis_eci3` JSON and CSV files
