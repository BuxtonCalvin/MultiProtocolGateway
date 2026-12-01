# Vacon 8000 Solar Inverter - MQTT Integration Guide

> **Supported Models:** Vacon 8000 Solar NXV0010 to NXV1200 solar inverter units (`vacon_solar_8000_solar_inverter`)
> **Protocol:** Vacon NX fieldbus over Modbus RTU (OPTC2 RS485 board) or Modbus TCP (OPTCI Ethernet board)
> **Status:** Protocol available in MPG. The map follows the Vacon manuals and has **not** been confirmed on hardware; several register scales are assumptions (see [Scales](#4-scales))

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [What the Map Publishes](#3-what-the-map-publishes)
4. [Scales](#4-scales)
5. [Addressing and Reading Rules](#5-addressing-and-reading-rules)
6. [MPG Configuration](#6-mpg-configuration)
7. [Verification Status](#7-verification-status)
8. [Troubleshooting](#8-troubleshooting)
9. [Not Mapped](#9-not-mapped)
10. [Source Documents](#10-source-documents)

---

## 1. Overview

The Vacon 8000 Solar is built from Vacon NX inverter units running the Solar Multimaster application. A system has one to five units, each of which can carry a fieldbus board; larger systems add a TA70 touch panel that coordinates the units over a system bus. MPG talks to a unit's own fieldbus board, so each unit is its own Modbus slave. The map publishes the same values as the keypad Monitoring menu (V1.1 to V1.15 in the manual) plus the active fault code.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Board | OPTC2 (RS485) in slot D or E, or OPTCI (Modbus/TCP, default IP 192.168.0.10) |
| Modbus address | 1 by default; 1-247 (board parameter P7.5.1.2) |
| Baud | 9600 by default; 300 to 38400 (P7.5.1.3) |
| Parity | None by default (P7.5.1.4) |
| Function codes | 03, 04, 06 and 16 |

The board parameters are set from the unit's keypad in menu M7. The communication protocol parameter must be Modbus RTU (not N2), and the communication timeout (default 20 s) raises a fieldbus fault if polling stops for longer.

---

## 3. What the Map Publishes

| Value | Unit | Notes |
| --- | --- | --- |
| Output power | kW | LCL filter losses compensated |
| Energy today, energy yesterday | kWh | Fed into the grid |
| DC-link voltage, DC voltage reference | V, % | The reference is a percentage of the nominal DC voltage (1.35 x supply voltage) |
| AC voltage, AC frequency | V, Hz | Grid side of the main contactor; the frequency sign gives the phase order and is valid only while the unit runs |
| Output current | A | Leaving the cabinet |
| Unit temperature | °C | |
| Run time today and yesterday | h | |
| Standby remaining | s | Only when standby mode is active |
| Fault code | | Described from the manual's fault list; 0 is no fault |

---

## 4. Scales

A Modbus register holds the value without decimals, and the Solar manuals give the IDs, ranges and units but not the resolution. The map uses these scales:

| Value | Scale | Basis |
| --- | --- | --- |
| Output power | 0.1 kW | The manual's display example shows 19.4 kW |
| Energy today and yesterday | 0.1 kWh | The documented range is 0 to 6553.5 |
| AC frequency | 0.01 Hz | Documented as ##.## Hz |
| DC voltage reference | 0.01 % | **Assumed**, from the 2-decimal manual DC reference parameter |
| DC-link and AC voltage | 1 V | **Assumed**, from the integer voltage parameters |
| Output current | 0.1 A | **Assumed**, from the generic NX process data table |
| Unit temperature | 1 °C | **Assumed** |

Compare the first values with the unit's keypad and correct any that differ by a power of ten.

---

## 5. Addressing and Reading Rules

- **Address = ID - 1.** A Vacon parameter ID is read at wire address ID minus one, so output power (ID 1707) is register 1706.
- **Consecutive IDs only.** The manual says several values can be read in one request only when their IDs are consecutive. The protocol file therefore lists every gap between the mapped registers as `unreadable_registers`, and a request never spans one. IDs 1707 to 1709 share one read, as do IDs 1731 to 1733 and IDs 1834 and 1835, but the other values are read individually.
- **Modbus TCP.** The OPTCI manual excerpt used here gives its example addresses one higher than the OPTC2 wire address. If every value is off by one register on a TCP connection, tell the maintainer.

---

## 6. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.vacon_unit1]
transport = modbus_rtu
protocol_version = vacon_solar_8000_solar_inverter
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Vacon
device_model = 8000 Solar NXV0200 unit 1
```

Add one transport per inverter unit, each with its own address.

---

## 7. Verification Status

The IDs, units, ranges and fault codes come from the Vacon 8000 Solar user manuals; the addressing comes from the Vacon NX OPTC2/C8 option board manual. Nothing has been run against a Vacon inverter. The scales in the table above marked as assumed are the main risk.

---

## 8. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | Wrong address, baud rate or parity; board not activated; A/B reversed | Check board parameters P7.5.1.x and the board status LEDs |
| Values off by a power of ten | An assumed scale is wrong | See the Scales table and compare with the keypad |
| Exception 02 (illegal data address) | A request included an ID that is not available in this application version | Report the register; the gap list may need an addition |
| Frequency reads 0 | The unit is not in the RUN state | Wait until the unit generates power |

---

## 9. Not Mapped

- The 32-bit counters: total energy (ID 1837), run time total (ID 1836) and grid connections (ID 1706). The manuals do not say how a 32-bit value is split over Modbus registers. Use the daily energy values with a utility meter until this is confirmed.
- Static identity and rating registers; the Solar manuals document none.
- Control (start, stop, reset, power limit) and every settable parameter
- The multimaster TA70 touch panel, the system bus and the datalogger
- The diagnostic status words and MPPT values of the sibling Power Generation application, which are not listed in the Solar manuals

---

## 10. Source Documents

- *Vacon 8000 Solar user manual*, NXV0125 to NXV1200 (DPD00728B)
- *Vacon 8000 Solar user's manual*, NXV0010 to NXV0100 (DPD00426A), for the same monitoring table
- *Vacon NX OPTC2/C8 Modbus/N2 option board user manual* (DPD00899A), for the register mapping
- `protocols/vacon/vacon_solar_8000_solar_inverter.json`
- `protocols/vacon/vacon_solar_8000_solar_inverter.holding_registry_map.csv`
