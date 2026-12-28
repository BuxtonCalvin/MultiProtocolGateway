# Saci - Scraper Setup Guide

> **Supported Models:** AHM1, ANG96, M2DL2, TCIL2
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
| `saci_ahm1` | AHM1 | Preview only (partial) | 12 input | 0 | 0 |
| `saci_ang96` | ANG96 | Preview only (partial) | 12 input | 0 | 0 |
| `saci_m2dl2` | M2DL2 | Preview only (partial) | 12 input | 0 | 0 |
| `saci_tcil2` | TCIL2 | Preview only (partial) | 12 input | 0 | 0 |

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
[transport.saci]
transport = modbus_rtu
protocol_version = saci_ahm1
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Saci
device_model = AHM1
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

- qbs-attribution:saci_ahm1 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (saci/ahm1), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:saci_ahm1 -->
- qbs-attribution:saci_ang96 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (saci/ang96), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:saci_ang96 -->
- qbs-attribution:saci_m2dl2 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (saci/m2dl2), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:saci_m2dl2 -->
- qbs-attribution:saci_tcil2 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (saci/tcil2), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:saci_tcil2 -->
- `protocols/saci/saci_ahm1.json` and its CSV map(s)
- `protocols/saci/saci_ang96.json` and its CSV map(s)
- `protocols/saci/saci_m2dl2.json` and its CSV map(s)
- `protocols/saci/saci_tcil2.json` and its CSV map(s)
