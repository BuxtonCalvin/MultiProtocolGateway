# SmartProcess - Scraper Setup Guide

> **Supported Models:** SMARTRAIL X835
> **Protocol:** Modbus RTU over RS485
> **Status:** Not confirmed on hardware

---

## Table of Contents

1. [Protocols](#1-protocols)
2. [Connection Settings](#2-connection-settings)
3. [Startup (Static) Registers](#3-startup-static-registers)
4. [MPG Configuration](#4-mpg-configuration)
5. [Accuracy and Limits](#5-accuracy-and-limits)
6. [Source Documents](#6-source-documents)

---

## 1. Protocols

| Protocol | Model | Basis | Rows | Read disabled | Startup |
| --- | --- | --- | --- | --- | --- |
| `smartprocess_smartrail_x835` | SMARTRAIL X835 | Manufacturer protocol | 16 holding, 86 input | 0 | 15 |

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485, FC04 for measurements, FC03 for settings |
| Serial | 9600 baud, no parity, 1 stop bit (meter default) |
| Unit ID | 1 (meter default) |

---

## 3. Startup (Static) Registers

The meter settings and serial number are read once per connection. The energy units prefix (kilo or mega) is one of them; the energy rows use it, so they are always published in kWh, kvarh or kVAh.

---

## 4. MPG Configuration

``` ini
[transport.smartprocess]
transport = modbus_rtu
protocol_version = smartprocess_smartrail_x835
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = SmartProcess
device_model = SMARTRAIL X835
```

---

## 5. Accuracy and Limits

- **No value here has been confirmed on hardware.**
- Values are IEEE754 floats, high word first. The meter lets the word order be changed (holding register 40041); the map assumes the default.
- The protocol states that every value is a float. If the serial number reads as nonsense, change those two rows to `UINT`.
- The protocol table gives the hex start address of System Volts, System Current and System Type two or three words away from their register numbers. The register numbers are used.
- Individual harmonics (30403 to 31060), the KF and CF values, the maximum demand time stamp, password, reset, clock and tariff schedule registers are not mapped.
- The 40 input rows of `tyco_integra_1630`, `ff_le_03mq`, `frako_ema1496` and `ziegler_delta_energy` have the same addresses, types and names here. Those belong to other manufacturers and are kept as separate maps.

---

## 6. Source Documents

- Smart Process & Control, "SMART X835 Smart Meter Modbus Protocol" (no document number or revision printed), opened: <https://elektramat.nl/amfile/file/download/file/5040/product/1265038>
- Smart Process & Control, "SMARTRAIL X835-MID Protocol", 2016, Camax UK copy, seen as search excerpts (float format and word order): <https://www.camax.co.uk/downloads/Camax_SMARTRAIL-X835-MID_Protocol.pdf>
