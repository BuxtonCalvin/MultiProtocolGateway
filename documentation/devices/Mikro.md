# Mikro - Scraper Setup Guide

> **Supported Models:** DPM380, DPM680, PFRLCD
> **Protocol:** Modbus RTU over RS485 (assumed; check your model)
> **Status:** **Partial maps only.** Not confirmed on hardware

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
| `mikro_dpm380` | DPM380 | Preview only (partial) | 12 holding | 0 | 0 |
| `mikro_dpm680` | DPM680 | Preview only (partial) | 12 holding | 0 | 3 |
| `mikro_pfrlcd` | PFRLCD | Preview only (partial) | 12 holding | 0 | 0 |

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
[transport.mikro]
transport = modbus_rtu
protocol_version = mikro_dpm380
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Mikro
device_model = DPM380
```

---

## Accuracy and Limits

- **No map here has been confirmed on hardware.**
- A *preview only* map holds just the representative registers that a public device preview publishes (usually 12). It is a starting point, not a complete map. Integer values are published raw, without units, because the preview gives no scale.
- A *secondary-source block* map covers a core measurement block taken from an open-source driver, a shared MPG layout or a layout match. See the notes for each protocol.
- The preview does not state word order, baud rate or unit ID. High word first, 9600 baud and unit ID 1 are assumptions.
- If every value reads one register off, or floats look scrambled, adjust the CSV. The [Live Analysis tool](../../README.md#live-device-analysis) helps.
- The manufacturer's own register manual was not reviewed for these maps unless the notes say so. Request it from the maker to finish a map.

---

## 6. Source Documents

- qbs-attribution:mikro_dpm380 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (mikro/dpm380), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:mikro_dpm380 -->
- qbs-attribution:mikro_dpm680 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (mikro/dpm680), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:mikro_dpm680 -->
- qbs-attribution:mikro_pfrlcd Register preview from Quantum Bit Solutions 'Modbus Device Maps' (mikro/pfrlcd), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:mikro_pfrlcd -->
- `protocols/mikro/mikro_dpm380.json` and its CSV map(s)
- `protocols/mikro/mikro_dpm680.json` and its CSV map(s)
- `protocols/mikro/mikro_pfrlcd.json` and its CSV map(s)
