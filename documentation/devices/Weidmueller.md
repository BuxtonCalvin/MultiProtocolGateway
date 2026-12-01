# Weidmüller Energy Meter 610 - MQTT Integration Guide

> **Supported Models:** Energy Meter 610-24, 610-230, 610-PB-24 and 610-PB-230 (`weidmueller_energy_meter_610`)
> **Protocol:** Modbus RTU slave over RS485
> **Status:** Protocol available in MPG. The map follows the manufacturer's manual and has **not** been confirmed on hardware

---

## Table of Contents

1. [Overview](#1-overview)
2. [Serial Settings](#2-serial-settings)
3. [What the Map Publishes](#3-what-the-map-publishes)
4. [Startup (Static) Registers](#4-startup-static-registers)
5. [Scaling and Word Order](#5-scaling-and-word-order)
6. [MPG Configuration](#6-mpg-configuration)
7. [Verification Status](#7-verification-status)
8. [Troubleshooting](#8-troubleshooting)
9. [Not Mapped](#9-not-mapped)
10. [Source Documents](#10-source-documents)

---

## 1. Overview

The Energy Meter 610 is a 96 x 96 mm panel-mounted three-phase network analyzer with four current inputs (I4 measures apparent current only), a clock, recordings and six digital outputs. The 610-PB adds a Profibus port, which MPG does not use. The map reads the meter over its RS485 Modbus RTU port.

---

## 2. Serial Settings

| Setting | Value |
| --- | --- |
| Baud | 115200 in the protocol file (the meter's factory setting); 9.6, 19.2, 38.4, 57.6 or 115.2 kbps selectable (register 1) |
| Framing | 8 data bits; the meter's default is no parity and 2 stop bits (register 3 also offers 1 stop bit, even or odd parity) |
| Modbus address | 1 by default; 1-247 (register 0) |
| Function codes | The manual lists 04, 06, 16 and 23 and shows an 03 read; MPG reads holding registers (03) |
| Limits | No broadcast; messages of at most 256 bytes |

If the meter does not answer, check the address, baud rate and stop bits on the display (parameters 0, 1 and 3).

---

## 3. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| Voltage and current | 19000-19018 | L-N and L-L voltages, phase currents, and the vector sum of the currents (`neutral_current`) |
| Power | 19020-19042 | Real, apparent and fundamental reactive power per phase and in total |
| Power factor and frequency | 19044-19052 | Fundamental CosPhi per phase, frequency, rotation field (1 right, 0 none, -1 left) |
| Energy | 19054-19108 | Net real energy, consumed and delivered real energy, apparent energy, net, inductive and capacitive reactive energy, per phase and in total |
| Distortion | 19110-19120 | Voltage THD (L-N) and current THD per phase |
| Status | 600 | Metering range exceedance, published as the raw bit field |

Energy registers hold Wh, VAh and varh as floats; the map scales them to kWh, kVAh and kvarh. The net energies (real energy L1..L3 and reactive energy) are listed in the manual as energy "without a backstop", so they use the `total` state class and can fall; the consumed, delivered, apparent, inductive and capacitive registers are `total_increasing`. Register 19068 is labeled "consumed, rate 1" (tariff 1) in the manual, and the manual does not say whether the other tariffs have registers.

**Power sign.** The manual gives no sign convention. It says a negative real power means that a current transformer is connected the wrong way round or energy is being exported. Compare the first values with the display.

---

## 4. Startup (Static) Registers

Read once per connection and read-only in MPG: the Modbus address, baud rate, master flag and stop bits (0-3), the current transformer ratios for I1 to I4 and voltage transformer ratios for V1 to V3 (10-32 and 20022-20024), the frequency setting (34), the three averaging times (40-42), the current response threshold (45), the terminal assignments (500-505), the voltage and current connection diagrams (509, 510), the THD voltage reference (511), the software release (750), the serial number (754) and the production number (756). The clock (512-517) is read every 60 cycles.

These are read-only because a wrong value breaks communication or the measurement. Registers 506, 507 and 508 are write-only commands: clear the minimum and maximum values, clear the energy meters (the data is lost), and force the energy and min/max values to be stored (the meter otherwise stores them every 5 minutes).

---

## 5. Scaling and Word Order

Measured values are 32-bit IEEE 754 floats with the high word first (high byte before low byte), so no endian adjustment is needed. The manual states that float values already contain the transformer ratios, so the CT and VT rows are informational and never used to scale. The integer measured values do not include the ratios and are not mapped.

---

## 6. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.weidmueller_em610]
transport = modbus_rtu
protocol_version = weidmueller_energy_meter_610
port = /dev/ttyUSB0
baudrate = 115200
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Weidmüller
device_model = Energy Meter 610
```

---

## 7. Verification Status

The rows come from the printed Table 1 and Table 2 of the Energy Meter 610/610-PB manual (edition 02-2018). The manual refers to a separate "Modbus Address List" document for the full parameter and measured value list; it was not available, so only the registers printed in the manual are mapped. The serial and production numbers are format `SERNR`, whose size the manual excerpt does not give; they are treated as 32-bit unsigned values as on the closely related Janitza UMG 604. Nothing has been run against a Weidmüller meter.

---

## 8. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | Wrong address, baud rate or stop bits; A/B reversed; no termination | Check parameters 0, 1 and 3 on the display; swap A and B; terminate the bus with 120 ohm |
| All values zero | No L1-N voltage above about 20 V, or a transformer ratio of 0 | Check the measuring voltage and the ratios (registers 10-32) |
| Power sign inverted | A current transformer is reversed, or energy is being exported | Check the CT connections or the terminal assignment (500-502; a negative value inverts a phase) |
| Frequency error 500 on the display | The mains frequency could not be determined | Set a fixed frequency in register 34 |

---

## 9. Not Mapped

- Integer measured values, minimum, maximum and harmonic values, the drag indicator, and the recordings (the manual points to a separate Modbus address list)
- The display, backlight, password, digital output and pulse parameters
- Writing the setup parameters and the clock
- Profibus (610-PB)
- Comparators and digital inputs and outputs

---

## 10. Source Documents

- *Energy Meter 610/610-PB Manual*, 2576780000/00/02-2018 (Table 1 parameter list, Table 2 Modbus address list)
- `protocols/weidmueller/weidmueller_energy_meter_610.json`
- `protocols/weidmueller/weidmueller_energy_meter_610.holding_registry_map.csv`
