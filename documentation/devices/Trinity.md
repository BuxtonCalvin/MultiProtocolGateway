# Trinity - Scraper Setup Guide

> **Supported Models:** EM9400, Goblin, Infinity, NF29, PowerPro, Xpert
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
| `trinity_em9400` | EM9400 | Preview only (partial) | 12 holding | 0 | 0 |
| `trinity_goblin` | Goblin | Preview only (partial) | 12 holding | 0 | 0 |
| `trinity_infinity` | Infinity | Preview only (partial) | 12 holding | 0 | 0 |
| `trinity_nf29` | NF29 | Preview only (partial) | 12 holding | 0 | 0 |
| `trinity_powerpro` | PowerPro | Preview only (partial) | 12 holding | 0 | 0 |
| `trinity_xpert` | Xpert | Preview only (partial) | 12 holding | 0 | 0 |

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
[transport.trinity]
transport = modbus_rtu
protocol_version = trinity_em9400
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Trinity
device_model = EM9400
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

- qbs-attribution:trinity_em9400 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (trinity/em9400), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:trinity_em9400 -->
- qbs-attribution:trinity_goblin Register preview from Quantum Bit Solutions 'Modbus Device Maps' (trinity/goblin), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:trinity_goblin -->
- qbs-attribution:trinity_infinity Register preview from Quantum Bit Solutions 'Modbus Device Maps' (trinity/infinity), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:trinity_infinity -->
- qbs-attribution:trinity_nf29 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (trinity/nf29), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:trinity_nf29 -->
- qbs-attribution:trinity_powerpro Register preview from Quantum Bit Solutions 'Modbus Device Maps' (trinity/powerpro), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:trinity_powerpro -->
- qbs-attribution:trinity_xpert Register preview from Quantum Bit Solutions 'Modbus Device Maps' (trinity/xpert), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:trinity_xpert -->
- `protocols/trinity/trinity_em9400.json` and its CSV map(s)
- `protocols/trinity/trinity_goblin.json` and its CSV map(s)
- `protocols/trinity/trinity_infinity.json` and its CSV map(s)
- `protocols/trinity/trinity_nf29.json` and its CSV map(s)
- `protocols/trinity/trinity_powerpro.json` and its CSV map(s)
- `protocols/trinity/trinity_xpert.json` and its CSV map(s)
