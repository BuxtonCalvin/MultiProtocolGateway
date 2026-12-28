# Elmeasure - Scraper Setup Guide

> **Supported Models:** Basic Power Meters,Alpha Plus,Omega, Energy Process Monitor, Little Genius Plus, MPS8000,MPU5110, Prepaid 1P,Prepaid 3P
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
| `elmeasure_basic` | Basic Power Meters,Alpha Plus,Omega | Preview only (partial) | 12 holding | 0 | 0 |
| `elmeasure_energy_process_monitor` | Energy Process Monitor | Preview only (partial) | 12 holding | 0 | 0 |
| `elmeasure_little_genius_plus` | Little Genius Plus | Preview only (partial) | 12 holding | 0 | 0 |
| `elmeasure_mps8000_mpu5110` | MPS8000,MPU5110 | Preview only (partial) | 12 holding | 0 | 0 |
| `elmeasure_prepaid_1p_prepaid_3p` | Prepaid 1P,Prepaid 3P | Preview only (partial) | 12 holding | 0 | 0 |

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
[transport.elmeasure]
transport = modbus_rtu
protocol_version = elmeasure_basic
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Elmeasure
device_model = Basic Power Meters,Alpha Plus,Omega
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

- qbs-attribution:elmeasure_basic Register preview from Quantum Bit Solutions 'Modbus Device Maps' (elmeasure/basic-power-meters-alpha-plus-omega), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:elmeasure_basic -->
- qbs-attribution:elmeasure_energy_process_monitor Register preview from Quantum Bit Solutions 'Modbus Device Maps' (elmeasure/energy-process-monitor), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:elmeasure_energy_process_monitor -->
- qbs-attribution:elmeasure_little_genius_plus Register preview from Quantum Bit Solutions 'Modbus Device Maps' (elmeasure/little-genius-plus), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:elmeasure_little_genius_plus -->
- qbs-attribution:elmeasure_mps8000_mpu5110 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (elmeasure/mps8000-mpu5110), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:elmeasure_mps8000_mpu5110 -->
- qbs-attribution:elmeasure_prepaid_1p_prepaid_3p Register preview from Quantum Bit Solutions 'Modbus Device Maps' (elmeasure/prepaid-1p-prepaid-3p), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:elmeasure_prepaid_1p_prepaid_3p -->
- `protocols/elmeasure/elmeasure_basic.json` and its CSV map(s)
- `protocols/elmeasure/elmeasure_energy_process_monitor.json` and its CSV map(s)
- `protocols/elmeasure/elmeasure_little_genius_plus.json` and its CSV map(s)
- `protocols/elmeasure/elmeasure_mps8000_mpu5110.json` and its CSV map(s)
- `protocols/elmeasure/elmeasure_prepaid_1p_prepaid_3p.json` and its CSV map(s)
