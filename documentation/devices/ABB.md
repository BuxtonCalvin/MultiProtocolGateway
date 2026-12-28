# ABB B21 / B23 / B24 Energy Meter - Scraper Setup Guide

> **Supported Models:** ABB B21 (single phase), B23 and B24 (three phase) energy meters with RS485 Modbus
> **Protocol:** Modbus RTU over RS485 (`abb_b21` for B21, `abb_b23` for B23 / B24)
> **Interface:** 3-pole RS485 terminal block on the meter
> **Status:** Protocol available in MPG. `abb_b23` follows the manufacturer manual; neither map has been confirmed on hardware (section 8)
> ABB inverters (TRIO, REACT2, VSN300) are a separate protocol family. See [ABB_Fimer.md](ABB_Fimer.md).

---

## Table of Contents

1. [Overview](#1-overview)
2. [Supported Models & Protocol Versions](#2-supported-models--protocol-versions)
3. [Hardware Requirements](#3-hardware-requirements)
4. [Wiring](#4-wiring)
5. [Serial Settings](#5-serial-settings)
6. [What the Map Publishes](#6-what-the-map-publishes)
7. [MPG Configuration](#7-mpg-configuration)
8. [Verification Status](#8-verification-status)
9. [Troubleshooting](#9-troubleshooting)
10. [Not Mapped](#10-not-mapped)
11. [Source Documents](#11-source-documents)

---

## 1. Overview

The ABB B-series are DIN-rail energy meters with an optional RS485 Modbus RTU interface. The `abb_b21` protocol reads the meter with function code 03 only. Energy counters are 64-bit values (four registers), power quantities are 32-bit, and the meter returns `FFFF...` or `7FFF...` rather than an exception for a register it does not support.

Meters sold for Victron systems must be of the "Silver" class (or better) **with Modbus RS485**; a B-series meter without the RS485 option cannot be read.

---

## 2. Supported Models & Protocol Versions

| Model | Protocol Version | Notes |
| --- | --- | --- |
| ABB B21 | `abb_b21` | Single phase. Fully covered by the map |
| ABB B23 / B24 | `abb_b23` | Three phase. All phases, per-phase energy, identity rows read at startup |

The address layout is the ABB A/B-series layout (voltage at `0x5B00`, current at `0x5B0C`, power at `0x5B14`, frequency at `0x5B2C`, energies at `0x5000` onward), cross-checked against the Victron `dbus-modbus-client` driver, which has been validated on B21, B23 and B24 hardware.

---

## 3. Hardware Requirements

- USB to RS485 adapter (an isolated adapter is recommended) or an RS485 to Ethernet bridge
- Shielded twisted pair for runs longer than a few metres, with 120 ohm termination at both ends of the bus
- Linux/Raspberry Pi host

---

## 4. Wiring

The meter uses three RS485 terminals (per a third-party controller wiring guide):

| Signal | Meter terminal |
| --- | --- |
| A | 37 |
| B | 36 |
| C (GND) | 35 |

Match meter A to adapter A and meter B to adapter B. One user connecting a **B23** to an EV charger found that the A and B wires had to be swapped; if a three-phase meter does not answer, swap them before suspecting anything else.

---

## 5. Serial Settings

The sources disagree about the factory serial settings, so **check the meter**:

| Source | Baud | Parity | Stop bits |
| --- | --- | --- | --- |
| Third-party controller B-series guide | 19200 | Even | 2 |
| ABB Terra AC charger load-management guide (factory defaults) | 19200 | Even | 1 |
| ABB EV-meter document used for the map | 9600 | Even | 1 |
| Victron (parity only) | - | Even (factory) | - |

On the meter, press **SET**, choose **RS-485**, then **Prot**, **baud** and **Parity** to see the current values. The Modbus address defaults to 1.

> **Important:** `modbus_rtu` takes its baud rate from the `baudrate` setting in your transport section (default 9600), **not** from the protocol JSON. The JSON ships `baud = 9600`, which will not match a meter still at 19200. Always set `baudrate`, `parity` (`E`) and, if needed, `stopbits` explicitly.

---

## 6. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| Active energy | `0x5000`-`0x5008` | Import, export, net (signed), 64-bit, 0.01 kWh |
| Reactive energy | `0x500C`-`0x5014` | Import, export, net, 0.01 kvarh |
| Apparent energy | `0x5018`-`0x5020` | Import, export, net, 0.01 kVAh |
| Tariff energy (B21) | `0x5170`-`0x517C`, `0x5190`-`0x519C` | Active import and export for tariffs 1-4. Zero when a tariff is unused |
| Instantaneous L1 | `0x5B00`-`0x5B3A` | Voltage (0.1 V), current (0.01 A), active power (0.01 W, negative = export), reactive power, apparent power, frequency (0.01 Hz), power factor |
| Identity and status | `0x8900`, `0x8A13` | Serial number, 64 error flags (bit 0 is an EEPROM error) |

Registers are published as holding registers (`send_holding_register = true`). The map has 26 rows, all read-only.

---

## 7. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.abb_meter]
transport = modbus_rtu
protocol_version = abb_b21
port = /dev/ttyUSB0
baudrate = 19200
parity = E
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = ABB
device_model = B21
```

Add `stopbits = 2` if the meter is set to two stop bits.

---

## 8. Verification Status

The map was built from ABB's EV-meter Modbus map (9AKK107991A9529 Rev B, the same A/B-series layout), the energy-register offsets listed by AggSoft and Quantum Bit Solutions, and the Victron driver. The `abb_b23` map was built from ABB's *B23/B24 User Manual* 2CMC485003M0201, section 9.3, which also confirms the `abb_b21` addresses marked INFERRED. The manual does not state factory serial settings.

Rows marked INFERRED in the CSV were placed by layout contiguity and should be confirmed on a meter: **reactive power at `0x5B1C` and apparent power at `0x5B24`**. The power factor register is read as signed so that a negative value (export) is not lost; ABB's EV-meter document shows it unsigned.

---

## 9. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | Baud or parity mismatch, A/B swapped, wrong address | Match `baudrate`, `parity`, `stopbits` to the meter menu; swap A and B |
| Values of `65535` / `-1` / `32767` | Register not supported by this meter | Expected for tariff or reactive/apparent rows on some models |
| Reactive or apparent power looks wrong | Inferred addresses | Compare with the meter display and report back |
| L2 / L3 missing on a B23 / B24 | Using `abb_b21` | Change `protocol_version` to `abb_b23` |

---

## 10. Not Mapped

In `abb_b23`: CO2 and currency counters, resettable energies, inputs and outputs, event logs and the DMTME-compatible registers.

---

## 11. Source Documents

- ABB, [B23/B24 User Manual 2CMC485003M0201](https://library.e.abb.com/public/6d7783fdb45ace75c1257c3f00474022/B23_B24_User_Manual.pdf.pdf) (`abb_b23`)
- ABB, EV-meter Modbus map 9AKK107991A9529 Rev B
- Victron Energy, [ABB B21, B23 and B24 energy meter](https://www.victronenergy.com/media/pg/Energy_Meter_ABB_B21_B23_and_B24/sv/abb-b21,-b23-and-b24-energy-meter.html) and the `dbus-modbus-client` `abb.py` driver
- Teltonika Energy Wiki, [ABB settings](https://wiki.teltonika-energy.com/view/ABB_settings)
- ABB, Terra AC load-management quick installation guide
- `protocols/abb/abb_b21.json`
- `protocols/abb/abb_b21.holding_registry_map.csv`

---

## Additional ABB Protocols

| Protocol | Model | Basis | Rows | Read disabled | Startup |
| --- | --- | --- | --- | --- | --- |
| `abb_a41_a42` | A41 / A42 | Transcription of ABB manual 2CMC484002M0201 | 48 holding | 0 | 9 |
| `abb_m4m` | M4M 20 / M4M 30 | Transcription of ABB mapping table 9AKK107492A7627 | 126 holding | 0 | 9 |

Configuration follows the usual form; change `protocol_version` to the protocol you need.

``` ini
[transport.abb]
transport = modbus_rtu
protocol_version = abb_a41_a42
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = ABB
device_model = A41 / A42
```

### Accuracy and Limits

Neither map has been confirmed on hardware. Both were transcribed by a third party from ABB documents, which were not opened directly (the M4M Modbus manual was, for addressing and flag registers).

### Sources for These Protocols

- Easy Modbus, [ABB A41 / A42](https://easymodbus.com/modbus-register-maps/abb/a41-a42)
- Easy Modbus, [ABB M4M 20 / M4M 30](https://easymodbus.com/modbus-register-maps/abb/m4m-20-30)
- ABB, [M4M Modbus manual 2CSG445050D0201](https://library.e.abb.com/public/ca20a071b8514cc484e55c46ac191436/Modbus%20manual%20v.%201.05.pdf)
