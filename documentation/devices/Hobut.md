# Hobut - Scraper Setup Guide

> **Supported Models:** M550,M560, M553, M850 DC, M850 LTHN, M880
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
| `hobut_m550_m560` | M550,M560 | Preview only (partial) | 12 input | 0 | 0 |
| `hobut_m553` | M553 / M850 MP1 | Preview only (partial) | 12 input | 0 | 0 |
| `hobut_m850_dc` | M850 DC | Preview only (partial) | 10 input | 0 | 0 |
| `hobut_m850_lthn` | M850 LTHN | Preview only (partial) | 12 input | 0 | 0 |
| `hobut_m880` | M880 | Preview only (partial) | 12 input | 0 | 0 |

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
[transport.hobut]
transport = modbus_rtu
protocol_version = hobut_m550_m560
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Hobut
device_model = M550,M560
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

- qbs-attribution:hobut_m550_m560 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (hobut/m550-m560), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:hobut_m550_m560 -->
- qbs-attribution:hobut_m553 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (hobut/m553), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:hobut_m553 -->
- qbs-attribution:hobut_m850_dc Register preview from Quantum Bit Solutions 'Modbus Device Maps' (hobut/m850-dc), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:hobut_m850_dc -->
- qbs-attribution:hobut_m850_lthn Register preview from Quantum Bit Solutions 'Modbus Device Maps' (hobut/m850-lthn), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:hobut_m850_lthn -->
- qbs-attribution:hobut_m880 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (hobut/m880), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:hobut_m880 -->
- `protocols/hobut/hobut_m550_m560.json` and its CSV map(s)
- `protocols/hobut/hobut_m553.json` and its CSV map(s)
- `protocols/hobut/hobut_m850_dc.json` and its CSV map(s)
- `protocols/hobut/hobut_m850_lthn.json` and its CSV map(s)
- `protocols/hobut/hobut_m880.json` and its CSV map(s)
