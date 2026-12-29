# Cewe - Scraper Setup Guide

> **Supported Models:** CDM, Prometer, Prometer 100
> **Protocol:** Modbus RTU over RS485 (assumed; check your model)
> **Status:** Prometer 100 from the maker's Modbus annex; Prometer and CDM are partial. Not confirmed on hardware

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
| `cewe_prometer` | Prometer | Third-party transcription and one preview row (partial) | 47 holding | 0 | 4 |
| `cewe_prometer_100` | Prometer 100 | Maker's Modbus annex | 267 input | 0 | 10 |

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

### Prometer 100 notes

- Source: Cewe, *Annex - Prometer 100 MODBUS protocol Ver (0B01)*. Opened.
- The maker numbers registers from 1; the map uses the number minus 1. The annex does not say so. The AGG Software transcription and the offsets for the ratio and voltage rows support it.
- The annex does not name the function code. FC04 comes from the AGG Software transcription.
- Word order: the annex prints FLOAT values low word first and unsigned 32/64-bit values high word first. AGG Software says 32-bit values are high word first. The map follows the maker.
- Not mapped: protocol version (the two sources' addressing disagrees), clock, billing date stamps, SIP logger, minute and daily frozen blocks, and time-of-use tables.

### Prometer notes

- Source: AGG Software, *Cewe (Prometer) - MODBUS Mapping*. Opened; it shows 50 of 76 registers. Rows 0-90 are used.
- Registers 92, 94, 96 and 154 (voltage harmonic block) are left out because their layout is not clear.
- Register 464 (imported energy, FLOAT64) is still from the public preview.

### CDM research note

Searched for a Cewe CDM register manual or a third-party transcription and found none, so `cewe_cdm` is unchanged. A later search found a partial register table for the CDM at <https://www.aggsoft.com/modbus-data-logging/cewe.htm>; it has not been used yet. Two documents turned up and were not used because they describe other products: the Cewe Digital Programmable Transducer manual, and the Marcom GW-DLMS-CEWE-INST gateway manual for the Prometer. Neither was opened in full.

---

## 6. Source Documents

- qbs-attribution:cewe_cdm Register preview from Quantum Bit Solutions 'Modbus Device Maps' (cewe/cdm), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:cewe_cdm -->
- qbs-attribution:cewe_prometer Register preview from Quantum Bit Solutions 'Modbus Device Maps' (cewe/prometer), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:cewe_prometer -->
- Cewe, *Annex - Prometer 100 MODBUS protocol Ver (0B01)*: <https://www.metermarket.co.uk/assets/product-downloads/ModBus-Mapping-of-Prometer-100.pdf>
- AGG Software, Cewe register tables: <https://www.aggsoft.com/modbus-data-logging/cewe.htm>
- `protocols/cewe/cewe_cdm.json` and its CSV map(s)
- `protocols/cewe/cewe_prometer.json` and its CSV map(s)
- `protocols/cewe/cewe_prometer_100.json` and its CSV map(s)
