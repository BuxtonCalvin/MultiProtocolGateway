# Cewe - Scraper Setup Guide

> **Supported Models:** CDM, Prometer, Prometer 100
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
| `cewe_cdm` | CDM | Preview only (partial) | 12 holding | 0 | 0 |
| `cewe_prometer` | Prometer | Preview only (partial) | 12 holding | 0 | 0 |
| `cewe_prometer_100` | Prometer 100 | Preview only (partial) | 12 input | 0 | 0 |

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
[transport.cewe]
transport = modbus_rtu
protocol_version = cewe_cdm
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Cewe
device_model = CDM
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

### CDM research note

Searched for a Cewe CDM register manual or a third-party transcription and found none, so `cewe_cdm` is unchanged. Two documents turned up and were not used because they describe other products: the Cewe Digital Programmable Transducer manual, and the Marcom GW-DLMS-CEWE-INST gateway manual for the Prometer. Neither was opened in full.

---

## 6. Source Documents

- qbs-attribution:cewe_cdm Register preview from Quantum Bit Solutions 'Modbus Device Maps' (cewe/cdm), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:cewe_cdm -->
- qbs-attribution:cewe_prometer Register preview from Quantum Bit Solutions 'Modbus Device Maps' (cewe/prometer), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:cewe_prometer -->
- qbs-attribution:cewe_prometer_100 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (cewe/prometer-100), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:cewe_prometer_100 -->
- `protocols/cewe/cewe_cdm.json` and its CSV map(s)
- `protocols/cewe/cewe_prometer.json` and its CSV map(s)
- `protocols/cewe/cewe_prometer_100.json` and its CSV map(s)
