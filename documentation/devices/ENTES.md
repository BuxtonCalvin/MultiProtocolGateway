# ENTES - Scraper Setup Guide

> **Supported Models:** EMM, EPM-07, EPR04, ES32, MPR1 Series, MPR60, MPR7 Series
> **Protocol:** Modbus RTU over RS485 (assumed; check your model)
> **Status:** EMM built from the maker's register map and EPM-07 has a core block; the others are partial maps. Not confirmed on hardware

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
| `entes_emm` | EMM | ENTES EMM Register Map V1.0 | 277 holding | 0 | 17 |
| `entes_epm_07` | EPM-07 | Core block (ENTES EPM-07S map) | 68 holding | 12 | 0 |
| `entes_epr04` | EPR04 | Preview only (partial) | 12 holding | 0 | 2 |
| `entes_es32` | ES32 | Preview only (partial) | 8 holding | 0 | 0 |
| `entes_mpr1_series` | MPR1 Series / MPR2 Series / MPR3 Series,  MPR4 Series | Preview only (partial) | 12 holding | 0 | 0 |
| `entes_mpr60` | MPR60 / MPR63 | Preview only (partial) | 12 holding | 0 | 0 |
| `entes_mpr7` | MPR7 Series | Preview only (partial) | 12 holding | 0 | 0 |

---

- `entes_emm`: EMM Register Map V1.0. Currents in the measurement block are in mA (scaled to A). CT and VT settings are read at startup and not applied again. Word order is assumed. The document lists no energy registers.
- `entes_epm_07`: from the EPM-07S map A3919/Rev.2, applied to the EPM-07 (assumed). The copy opened ends at address 150, so the preview rows above it are read disabled. The 64-bit energy positions (86-117) are derived from the table layout; check them first. The preview shows 16-bit types for some rows where the maker's 2-register spacing indicates 32-bit.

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
[transport.entes]
transport = modbus_rtu
protocol_version = entes_emm
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = ENTES
device_model = EMM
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

- ENTES, EMM Register Map V1.0. Opened. <https://www.entes.com.tr/uploads/files/EMM_Register_Map_V1.0.pdf>
- ENTES, EPM-07S Modbus Register Map, A3919/Rev.2. Opened (addresses 0-150). <https://www.entes.com.tr/uploads/files/EPM-07S_Multimeter_Modbus_Register_Map_EN.pdf>
- qbs-attribution:entes_epm_07 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (entes/epm-07), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:entes_epm_07 -->
- qbs-attribution:entes_epr04 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (entes/epr04), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:entes_epr04 -->
- qbs-attribution:entes_es32 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (entes/es32), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:entes_es32 -->
- qbs-attribution:entes_mpr1_series Register preview from Quantum Bit Solutions 'Modbus Device Maps' (entes/mpr1-series), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:entes_mpr1_series -->
- qbs-attribution:entes_mpr60 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (entes/mpr60), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:entes_mpr60 -->
- qbs-attribution:entes_mpr7 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (entes/mpr7-series), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:entes_mpr7 -->
- `protocols/entes/entes_emm.json` and its CSV map(s)
- `protocols/entes/entes_epm_07.json` and its CSV map(s)
- `protocols/entes/entes_epr04.json` and its CSV map(s)
- `protocols/entes/entes_es32.json` and its CSV map(s)
- `protocols/entes/entes_mpr1_series.json` and its CSV map(s)
- `protocols/entes/entes_mpr60.json` and its CSV map(s)
- `protocols/entes/entes_mpr7.json` and its CSV map(s)
