# Sunways Hybrid Inverters - MQTT Integration Guide

> **Supported Models:** Sunways STH 4-12KTL-HT three-phase hybrid inverters (document models WTS-4 to 12KW-3P) and the single-phase WTS-3 to 8KW-1P (`sunwaytech_inverters`)
> **Protocol:** Modbus RTU over RS485 ("Hybrid Inverter EMS Protocol" V00.03.02)
> **Status:** Protocol available in MPG. The map follows the vendor register document and has **not** been confirmed on hardware

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [What the Map Publishes](#3-what-the-map-publishes)
4. [Scaling and Word Order](#4-scaling-and-word-order)
5. [Startup (Static) Registers](#5-startup-static-registers)
6. [Controls](#6-controls)
7. [Reading Rules](#7-reading-rules)
8. [MPG Configuration](#8-mpg-configuration)
9. [Troubleshooting](#9-troubleshooting)
10. [Not Mapped](#10-not-mapped)
11. [Source Documents](#11-source-documents)

---

## 1. Overview

The inverter exposes its EMS (energy management system) port as an RS485 Modbus RTU slave. The register table covers the inverter, the grid meter, the backup port, the battery and its BMS, plus the settings an EMS uses to control the inverter. This is the same register table the community ESPHome project for Sunways inverters uses.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Baud | 9600 |
| Framing | 8 data bits, no parity, 1 stop bit |
| Slave address | 1-247; the ESPHome README reports 247 as the default |
| Function codes | 03, 06 and 16 (up to 125 registers per read) |
| Reply time | Within 5 s |

The EMS port is the RS485 terminal on the inverter's communication panel; the user manual shows the pinout.

---

## 3. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| Identity | 10000-10011, 42000-42004 | Serial number, equipment type and model, firmware, battery type, strings, protocol, BMS versions |
| Status and faults | 10104-10120, 18000 | Running status, grid regulation, fault flags 1 to 3 and the ARM fault flags |
| Grid meter | 10994-11005 | Power per phase and total, and the total energy injected and purchased |
| Grid and inverter | 11006-11028 | Line and phase voltages, phase currents, frequency, AC power, PV energy and run time |
| PV and temperature | 11032-11065 | Four temperature sensors, PV1 and PV2 voltage, current and power |
| Backup port and inverter phases | 40200-40249 | Voltage, current, frequency and power per phase, and the inverter phase powers |
| Battery | 40254-40259, 43000-43019 | Voltage, current, mode, power, SOC, SOH, temperatures, cell voltage extremes, BMS error and warning flags |
| Energy counters | 41000-41118 | Daily and lifetime grid, backup, battery, PV and load energy |

---

## 4. Scaling and Word Order

- **The accuracy column is a divisor.** A power listed as kW with accuracy 1000 is a register in W; energy listed as kWh with accuracy 10 is 0.1 kWh; battery SOC and SOH with accuracy 100 are 0.01 %.
- **32-bit values put the high word first** (the lower register holds the high word), so no endian adjustment is needed.
- **Signs.** Battery current and power are signed, with a negative battery power meaning charging. The document does not state a sign convention for the grid meter power, so compare the first readings with the inverter display.
- **Grid meter energy.** The document gives accuracy 100 (0.01 kWh); the community ESPHome configuration publishes the same registers unscaled and labels them kW, which the document does not support.

---

## 5. Startup (Static) Registers

Read once per connection: the serial number, equipment type and model (the high and low bytes of register 10008), the firmware version, the grid regulation code, the battery type, the number of battery strings, the battery protocol and the BMS software and hardware versions. The inverter clock (10100-10102) is read every 60 polls and is read-only; the writable RTC is at 20000-20002 as three whole words and is not mapped.

---

## 6. Controls

Registers marked read/write are exposed with the `config` category and read every 60 polls:

| Registers | Control |
| --- | --- |
| 25100, 25103 | Grid injection power limit switch and value (0.0 to 100.0 %) |
| 50000 | Working mode: general, economic, UPS, off-grid and the four EMS modes |
| 50001, 50004-50007, 50009 | EPS/UPS switch, off-grid voltage and frequency, asymmetric output, peak load shifting, maximum grid power |
| 50202-50211 | EMS power settings; they only act in the matching EMS mode (50000 = 0x0301 for AC control, 0x0303 for battery control, 0x0304 for off-grid) |
| 52500-52505 | Battery configuration and the on-grid and off-grid SOC protection and depth of discharge |
| 53006-53048 | Scheduled charge and discharge: an enable word and six periods of mode, charge source, power limit, start time and stop time |
| 50200, 50201 | Write-only: off-grid function switch and clearing the off-grid overload flag |

Schedule start and stop times are one register each: the high byte is the hour and the low byte the minute, so 0x0A1E is 10:30. They are exposed as whole registers so a write sets both bytes together.

---

## 7. Reading Rules

The vendor table is abbreviated ("......" and "..." mark omitted rows), and a request that includes an unavailable register may fail. The protocol file therefore declares every undocumented gap between mapped registers as `unreadable_registers`, so a request never spans one. Contiguous blocks, such as 11000-11023, are still read together.

---

## 8. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.sunways_hybrid]
transport = modbus_rtu
protocol_version = sunwaytech_inverters
port = /dev/ttyUSB0
baudrate = 9600
address = 247
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Sunways
device_model = STH 8KTL-HT
```

---

## 9. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | Wrong address (try 247 and 1), A/B reversed, wrong baud | Check the EMS port wiring; the inverter must be powered |
| CRC errors | Unshielded cable | Use shielded twisted pair |
| Exception from a read | A register is not present on this firmware | Report the register; the gap list may need an addition |
| Grid power sign inverted | The document gives no sign convention | Compare with the display and apply an adjustment |
| EMS setting has no effect | The working mode does not match | Set 50000 to the EMS mode that uses the register |

---

## 10. Not Mapped

- The EMS-supplied data: BMS information for an EMS-controlled battery (53500-53522, marked "Only for EMS") and the meter power an EMS writes to the inverter (25104-25109)
- The RTC write registers (20000-20002)
- The BMS protection code (the document lists it only at the EMS write register 53511)
- Registers the vendor table omits ("......" and "...")

---

## 11. Source Documents

- *Hybrid Inverter EMS Protocol*, version 00.03.02 (2022), Tables 3.1 to 3.9 and Annex 1
- *STH 4~12KTL-HT User Manual* (for the EMS port)
- github.com/budisek/ESPHome-modbus-solar-inverter-Sunways (cross-check)
- `protocols/sunwaytech/sunwaytech_inverters.json`
- `protocols/sunwaytech/sunwaytech_inverters.holding_registry_map.csv`
