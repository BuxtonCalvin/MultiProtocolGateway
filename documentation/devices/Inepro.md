# Inepro PRO380-Mod - Scraper Setup Guide

> **Supported Models:** PRO380-Mod three-phase DIN-rail energy meter PRO1, PRO2, direct (100 A) and CT versions (`inepro_inepro_pro380`)
> **Protocol:** Modbus RTU over RS485
> **Status:** Protocol available in MPG. The map follows the manufacturer's manual and has **not** been confirmed on hardware

---

## Table of Contents

1. [Overview](#1-overview)
2. [Meter Settings That Matter](#2-meter-settings-that-matter)
3. [Serial Settings](#3-serial-settings)
4. [What the Map Publishes](#4-what-the-map-publishes)
5. [Startup Read and Read-Disabled Rows](#5-startup-read-and-read-disabled-rows)
6. [Word Order, Units and Energy Classes](#6-word-order-units-and-energy-classes)
7. [MPG Configuration](#7-mpg-configuration)
8. [Verification Status](#8-verification-status)
9. [Not Mapped](#9-not-mapped)
10. [Source Documents](#10-source-documents)

---

## 1. Overview

The PRO380 is a MID-approved three-phase meter with forward and reverse active and reactive energy per phase and per tariff (T1 / T2), two S0 pulse outputs and an infrared port. Only the **PRO380-Mod** has the RS485 Modbus port; the PRO380-S has no data port and the PRO380-Mb speaks M-bus. The same meter is sold by KDK Dornscheidt (see [Dornscheidt.md](Dornscheidt.md)) and by Solar-Log, so those units use the same map.

---

## 2. Meter Settings That Matter

| Setting | Effect on MPG |
| --- | --- |
| **CT ratio** (CT versions only) | Set once at installation and cannot be changed afterwards. The meter applies it, so currents, power and energy are primary-side values |
| **Combination code** | Decides how the *total* energy rows (`total_active_energy` and the T1 / T2 / L1 / L2 / L3 totals) are formed from forward and reverse energy. With a net code they can fall. The forward and reverse rows are always direction-specific. Code 10 can be set only once |
| **Tariff** | T1 / T2 is switched by a 230 V signal on terminals 24 / 25, not by Modbus. The `tariff` row shows the active one |
| **Modbus ID, baud rate, parity** | Changing any of them drops the link, so the rows are read-only in MPG |

---

## 3. Serial Settings

| Setting | Value |
| --- | --- |
| Baud | 9600 default; 300-9600 selectable (register `0x4004`) |
| Framing | 8 data bits, **even parity**, 1 stop bit. Data and stop bits cannot be changed; parity can be set to none or odd (register `0x4011`) |
| Modbus address | 1 by default; 1-247 (register `0x4003`) |
| Function codes | 03 reads, 06 and 16 writes (not used) |
| Terminals | 22 and 23. The manual asks for a 120 ohm resistor across them on the meter side when testing through a converter |

**Parity is a transport setting, not part of the protocol file.** The meter defaults to even parity, so add `parity = E` to the transport section. A wrong parity setting is the most common reason for no answer.

---

## 4. What the Map Publishes

| Group | Registers | Read by default |
| --- | --- | --- |
| Setup and status | `0x4000`-`0x401F` | Identity, versions, address, baud, parity, CT ratio, S0 rate, combination code, LCD time at startup; current directions, quadrants and the power down counter polled |
| Instantaneous values | `0x5002`-`0x5031` | Yes: phase voltages, frequency, phase currents, active / reactive / apparent power and power factor, total and per phase |
| Energy counters | `0x6000`-`0x604A` | Yes: active and reactive energy, total / forward / reverse, each as total, T1, T2, L1, L2 and L3, plus the tariff and the resettable day counter |

Power is published in **kW, kvar and kVA** and energy in **kWh and kvarh**, exactly as the manual prints them.

---

## 5. Startup Read and Read-Disabled Rows

Serial number, meter code, address, baud rate, parity, versions, rating, CT ratio, S0 rate, combination code, LCD time, checksum, status word and CT mode are read **once per connection** in one 32-register request. The power down counter is read every 60 cycles.

Three rows are marked **"PRO1 only"** in the manual (`0x4015` error code, `0x5000` voltage, `0x500A` current) and are read disabled. The TapHome template reads `0x5000` as the L1-L2 line voltage and `0x500A` as the total current on the PRO380. If you want them, switch the rows from `RD` to `R` in the protocol editor and check the values against the display.

The protocol file sets `batch_size` to 32. Community reports say the meter does not answer a read that spans two register blocks (`0x4000`, `0x5000`, `0x6000`), and 32-register windows never cross from one block into the next. If you still see timeouts, lower `batch_size` further.

---

## 6. Word Order, Units and Energy Classes

- Every measurement is an IEEE float32, **high word first** (the manual's "Float ABCD"), the MPG default, so no `Register_Endian` adjustment is used.
- Hex-typed registers read as hex digit strings. The serial number (`0x4000`) reads as the printed digits, and the LCD cycle time (`0x4010`) as the seconds (`0025` is 25 s).
- Home Assistant treats the net-energy totals as `total` and the forward, reverse and day-counter rows as `total_increasing`. kvar and kVA rows have no device class because not every Home Assistant release accepts those units for one.
- `l1_current_direction` is the manual's "Current direction" register, taken as phase L1. A `-` on a CT meter usually means a reversed CT.

---

## 7. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.inepro]
transport = modbus_rtu
protocol_version = inepro_inepro_pro380
port = /dev/ttyUSB0
baudrate = 9600
parity = E
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Inepro
device_model = PRO380-Mod
```

---

## 8. Verification Status

The map follows Appendix 3 of the PRO380 manual (v2.18-6). AGG Software's PRO380 table agrees on every address, type and unit, and the TapHome template uses the same measurement and energy addresses. **No row has been confirmed on hardware here.** Where third-party notes disagree with the manual they were not followed: the TapHome notes list different code values for the combination code, parity and baud rate, and a float32 CT ratio. Please report your model, firmware and any register that disagrees with the display.

Rows whose meaning the manual does not describe (meter code, meter amps, CT ratio digits, CT mode, quadrants, checksum, status word) are published as read, with a note.

---

## 9. Not Mapped

- Every write: Modbus ID, baud rate, parity, S0 rate, combination code, LCD time, tariff, power down counter reset and day counter reset
- The older V1.14 register map, which the meter still answers
- Anything on the infrared port or M-bus

---

## 10. Source Documents

- Inepro PRO380 Series user manual v2.18-6, Appendix 3: <https://www.hw-group.com/files/pro380-user-manual-v2.18v6.pdf>
- AGG Software, Inepro PRO380 Modbus map: <https://www.aggsoft.com/modbus-data-logging/inepro-metering.htm>
- TapHome, Inepro PRO380-S-CT template: <https://taphome.com/en/compatibility/inepro-pro380-s-ct/>
- openHAB community, "Modbus device wiring": <https://community.openhab.org/t/modbus-device-wiring/38883>
