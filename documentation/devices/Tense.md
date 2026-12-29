# Tense - Scraper Setup Guide

> **Supported Models:** TPM 05
> **Protocol:** Modbus RTU over RS485
> **Status:** Not confirmed on hardware.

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

| Protocol | Model | Basis | Rows | Startup |
| --- | --- | --- | --- | --- |
| `tense_tpm_05` | TPM 05 | Maker's register list plus secondary sources | 98 holding | 2 |

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 |
| Baud | 9600 in the protocol file (assumed) |
| Unit ID | 1 (assumed) |
| Addresses | 0-based, FC03 |

---

## 3. Startup (Static) Registers

`ct_ratio` (4000) and `vt_ratio` (4001) are read once per connection.

---

## 4. MPG Configuration

``` ini
[transport.tense]
transport = modbus_rtu
protocol_version = tense_tpm_05
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Tense
device_model = TPM 05
```

---

## Accuracy and Limits

- **Not confirmed on hardware.** All rows are read only.
- Voltage is scaled by `vt_ratio`, current by `ct_ratio`, and power by both, as the register list states. Energy is published as the meter reports it.
- Active, reactive and apparent power are unsigned 16-bit in the register list, so export cannot be told apart and large values may wrap.
- 32-bit energy word order is high word first, from the OmniCore map (its stated default); the maker's list does not say.
- The harmonic block from 2000 has only the rows the secondary source lists (orders 2, 3, 4 and the last one for each channel). Other orders are not mapped. Register 2000 itself has no listed name.
- The last VL3 harmonic is labeled 64 by the source; its position suggests 63.
- THD appears twice: at 4080-4087 (maker) and at 2001-2007 (`_harmonic_block` rows).

---

## 6. Source Documents

| Source | Revision | Used for | Opened |
| --- | --- | --- | --- |
| [TPM05 Energy Analyser Basic Data Modbus Address](https://storage.ua.prom.st/1905601_tpm05_modbus_register_list.pdf) | Not stated | 4000-4087 (energy addresses did not extract) | Yes |
| [OmniCoreST/omniconsole `tense-tpm05.toml`](https://github.com/OmniCoreST/omniconsole/blob/main/modbus-library/tense-tpm05.toml) | main branch | Energy addresses 4040-4078 | Yes |
| [aggsoft register list](https://www.aggsoft.com/modbus-data-logging/tense.htm) | Web page | 2000 block | Yes |
