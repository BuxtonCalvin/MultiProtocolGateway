# EASUN / ISolar SMG II Inverters - MQTT Integration Guide

> **Supported Models:** ISolar SMG II, EASUN SMG II, and white-label units that report the same register set (SMG III 6.2 kW 48 V mostly, PowMr POW-HVM5.5K-48V, Anenji 3 kW and 6.2 kW)
> **Protocol:** Modbus RTU over RS-232 (`easun_smg_ii`)
> **Interface:** RS-232 RJ45 port on the inverter
> **Status:** Protocol available in MPG. The map follows the manufacturer's protocol document and a field-tested community configuration, and has **not** been run on hardware by the maintainer

---

## Table of Contents

1. [Overview](#1-overview)
2. [Supported Models](#2-supported-models)
3. [Hardware Requirements](#3-hardware-requirements)
4. [Port Identification & Wiring](#4-port-identification--wiring)
5. [What the Map Publishes](#5-what-the-map-publishes)
6. [Startup (Static) Registers](#6-startup-static-registers)
7. [Scaling and Signs](#7-scaling-and-signs)
8. [Changing Settings](#8-changing-settings)
9. [MPG Configuration](#9-mpg-configuration)
10. [Troubleshooting](#10-troubleshooting)
11. [Verification Status](#11-verification-status)
12. [Not Mapped](#12-not-mapped)
13. [Source Documents](#13-source-documents)

---

## 1. Overview

The SMG II answers standard Modbus RTU on its RS-232 port: readings in registers `201` to `234`, settings in `300` to `343`, plus fault and warning bitmaps. Values use the standard byte order and 32-bit values are high word first, so no adjustments are needed. This protocol reads the state every poll, the settings every 6th poll, and writes settings back with function 16, the only write function the manufacturer documents.

---

## 2. Supported Models

| Model | Status |
| --- | --- |
| ISolar SMG II, EASUN SMG II | Covered |
| SMG III 6.2 kW 48 V | Mostly covered; some registers may not answer |
| PowMr POW-HVM5.5K-48V and -P | Reported by the ESPHome project; if it does not answer, try `powmr_hvm` (see [PowMr.md](PowMr.md)) |
| Anenji 3 kW 24 V 120 V (reports output priority 4, SUF), Anenji 6.2 kW | Reported compatible |
| SMG II 6 kW firmware with a USB-A COM port | **Not covered.** It answers a different register set (grid voltage at 80, battery voltage at 345) and needs a proprietary wake-up frame |
| PowMr POW-HVM units with the WIFI-VM dongle | **Not covered.** A different register set at 2400 baud: `powmr_hvm` |

---

## 3. Hardware Requirements

The port uses RS-232 signaling, so an RS-485 adapter will not work.

- A USB to RS-232 adapter, or a TTL serial adapter with a MAX3232 level shifter
- Half of an ethernet cable with an RJ45 plug
- Linux/Raspberry Pi host with an available USB port

---

## 4. Port Identification & Wiring

| RJ45 pin | Purpose |
| --- | --- |
| 1 | Inverter TX |
| 2 | Inverter RX |
| 4 | 12 V supply (for the manufacturer's dongle) |
| 8 | Ground |

``` text
Adapter RX   <-  Inverter TX   (pin 1)
Adapter TX   ->  Inverter RX   (pin 2)
Adapter GND  <-> Inverter GND  (pin 8)
```

Be careful with the colors: T-568A and T-568B cables differ. **Never connect the 12 V pin to the adapter.** The inverter requires a read to start and end on a complete data block, and answers `07` when a write is not allowed in the current working mode.

---

## 5. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| Faults and warnings | `100`, `108` | 32-bit bitmaps, published as numbers, with the set bits named in `_desc` |
| State | `201`-`234` | Working mode, grid, inverter, output, battery and PV values, load, temperatures, battery state of charge |
| Settings | `300`-`343`, `406`, `420` | Output mode and priority, input range, buzzer, backlight, battery type, voltage and current limits, equalization, SOC points, turn-on mode, remote switch (read/write, every 6th poll) |
| Command | `426` | Exit the fault state, write-only and never polled |
| Identity | `186`-`197`, `643` | Serial number and rated power |

---

## 6. Startup (Static) Registers

The serial number (`186`-`197`, always requested as one 12-register block, as the manufacturer requires) and the rated power (`643`) are read once per connection. The community scan of a 2 kW unit got no answer for the serial number block, so it may be missing on some units.

Registers that the manufacturer marks reserved or as internal commands are listed under `unreadable_registers` in the protocol JSON (`102`-`107`, `198`-`200`, `218`, `221`-`222`, `228`, `230`-`231`, `304`, `311`-`312`, `314`-`319`, `328`, `330`, `338`-`340`, `407`-`419`, `421`-`425`), so no request spans them.

---

## 7. Scaling and Signs

- Voltages and currents are in 0.1 units, frequencies in 0.01 Hz, powers in W or VA and temperatures in whole degrees.
- The state registers are signed (negative values are possible).
- **Battery power** (`217`) is positive while charging and negative while discharging, as the ESPHome project uses it. Battery current at `232` is documented the same way; the sign at `216` is not documented.
- **Average inverter power** (`208`): positive is inverter output, negative is inverter input.
- Fault bit 0 is fault code 1, and warning bit numbers follow the manufacturer's table. Bits the manufacturer marks reserved are not published.
- Output priority values `3` (SUB) and `4` (SUF, some models), the battery type (`322`) and the SOC points (`341`-`343`) are not in the manufacturer's document; they come from the ESPHome project.

---

## 8. Changing Settings

Every settings row is read/write and MPG writes with its default function 16 (write multiple registers), the only write function the manufacturer documents. Some of them have a documented range (equalization time `0`-`900` min, timeout `0`-`900` min, interval `1`-`90` days, SOC points `0`-`100`); the voltage and current rows are not range-limited, so enter values within what your battery allows. The manufacturer's example sets the output voltage by writing `2200` to register `320` for 220.0 V. To write a row, enable its **W** toggle in the scraper's protocol table and set `write_enabled = true` on the transport; see [Managing Write-Back](../usage/protocols.md#managing-write-back-via-the-web-ui).

Settings that change the hardware's behavior (output mode, output frequency and voltage, battery type, charging priority) can be refused or can stop the output, so change them with the load disconnected.

---

## 9. MPG Configuration

Follow the MultiProtocolGateway Modbus RTU to MQTT configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples#modbus-rtu-to-mqtt>

``` ini
[transport.easun]
transport = modbus_rtu
port = /dev/ttyUSB0
baudrate = 9600
address = 1
protocol_version = easun_smg_ii
read_interval = 10
bridge = transport.mqtt
device_manufacturer = EASUN
device_model = SMG II
```

The ESPHome project waits 200 ms between requests; keep `batch_delay` at its default rather than lowering it.

---

## 10. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | Wrong pinout, TX and RX swapped, RS-485 adapter | Use an RS-232 adapter, check the pinout, swap TX and RX |
| No response on a 6 kW unit with a USB-A port | Different firmware and register set | Not covered by this protocol |
| Timeouts at 2400 baud | The WIFI-VM family | Use `powmr_hvm` |
| Values look scrambled | A read that does not start and end on a complete data block | Do not read part of the serial number block |
| A write is refused with `07` | Not allowed in the current working mode | Change it in a mode that allows it |
| No serial number | Not answered by some units | Expected on some units |

---

## 11. Verification Status

Every address, type, scale, enumeration and the fault and warning names come from the manufacturer's "Modbus_RTU RS232 communication protocol" (version 1.0, November 2021). The extra registers and the battery power sign come from the `syssi/esphome-smg-ii` ESPHome configuration, and the 3xx scales were checked against its scan of a 2 kW unit. That scan lists the 2xx block one address higher than the manufacturer's table, while its 3xx rows match exactly. The cause is unknown, and I found no other report of shifted addresses: other users' configurations, including 8 kW and 11 kW units, use the manufacturer's addresses. The map therefore uses the manufacturer's addresses with no shift, and the scan's 2xx values were not used as test fixtures; the tests use the manufacturer's own example frame and illustrative state values. **Nothing has been run against an SMG II by the maintainer.**

---

## 12. Not Mapped

- The 6 kW USB-A firmware variant and its wake-up frame
- The warning mask semantics of register `108` (listed as read/write by the manufacturer)
- Registers `340` to `356` seen in the scan but not documented
- Parallel-system specifics beyond the output mode

---

## 13. Source Documents

- ISolar/EASUN, Modbus_RTU RS232 communication protocol, version 1.0 (2021)
- `syssi/esphome-smg-ii` (configuration, scan results)
- `protocols/easun/easun_smg_ii.json`
- `protocols/easun/easun_smg_ii.holding_registry_map.csv`
