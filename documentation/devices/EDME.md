# EDME - Scraper Setup Guide

> **Supported Models:** Genius Mk6
> **Protocol:** Modbus RTU over RS485 (assumed)
> **Status:** Third-party register list. Not confirmed on hardware

---

## Table of Contents

1. [Protocols](#1-protocols)
2. [Connection Settings](#2-connection-settings)
3. [Startup (Static) Registers](#3-startup-static-registers)
4. [MPG Configuration](#4-mpg-configuration)
5. [Accuracy and Limits](#accuracy-and-limits)
6. [Source Documents](#6-source-documents)

---

## 1. Protocols

| Protocol | Model | Basis | Rows | Read disabled | Startup |
| --- | --- | --- | --- | --- | --- |
| `edme_genius_mk6` | Genius Mk6 | AGG Software list and EDMI setup guide excerpt | 22 holding | 0 | 0 |

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 (some models also offer Modbus TCP) |
| Baud | 9600 in the protocol file (assumed) |
| Unit ID | 1 (assumed) |

---

## 3. Startup (Static) Registers

Identity and transformer-ratio rows are marked `startup` and read once per connection. The table above counts them; `0` means the source lists none.

---

## 4. MPG Configuration

``` ini
[transport.edme]
transport = modbus_rtu
protocol_version = edme_genius_mk6
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = EDME
device_model = Genius Mk6
```

---

## Accuracy and Limits

- **Not confirmed on hardware.** The maker is EDMI; `EDME` is the spelling in the device list.
- The sources disagree. The AGG list says FC04 and big endian. An EDMI setup guide (search excerpt only) says FC03, swapped floats and a ModScan base of 9002 (wire 9001); the map follows it.
- If reads fail, switch to input registers. If floats look scrambled, set `byteorder` to `big`.
- Voltage, current and frequency units are inferred from the register names.

---

## 6. Source Documents

- AGG Software, EDME Genius Mk6 register map (opened): <https://www.aggsoft.com/modbus-data-logging/edme.htm>
- EDMI ModBus Meter Setup Guide (search excerpt only; page body not retrieved): <https://www.scribd.com/document/884221767/Mod-Bus-for-Ed-Mi-Meters>
- SBS Modbus Duo quick start guide (search excerpt only): <https://manuals.plus/m/0102a3e0115e3b3a3889509c7b25b128f927350c90fab5a935df7ff0dd4b3b8b>
- `protocols/edme/edme_genius_mk6.json` and its CSV map(s)
