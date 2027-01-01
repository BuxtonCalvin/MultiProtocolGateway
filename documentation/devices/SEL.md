# SEL - Scraper Setup Guide

> **Supported Models:** SEL-351A, SEL-710, SEL-735, SEL-751A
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
| `sel_351a` | SEL-351A | Preview only (partial) | 3 input, 9 discrete | 8 | 0 |
| `sel_710` | SEL-710 | Preview only (partial) | 12 input | 0 | 0 |
| `sel_735` | SEL-735 | Secondary listing and preview (partial) | 53 holding | 0 | 0 |
| `sel_751a` | SEL-751A | Manual settings and preview (partial) | 5 holding, 12 input | 0 | 5 |

- `sel_351a`: The preview list is treated as 1-based (offset = number - 1).
- `sel_351a` and `sel_710`: unchanged. SEL's product pages and web search results were checked; no SEL register table for either was opened.
- `sel_735`: rows 350 to 454 follow the AGG Software listing (scale x0.01, engineering units not stated). It shows 50 of 181 registers. Its labels `Ucd rec` and `Qdc rec` break the naming pattern. Rows 500, 900 and 910 are still preview rows. SEL's instruction manual appendix E holds the full map but was not read.
- `sel_751a`: rows 261 to 265 come from sheet 1 of 56 of Table E.32 in SEL's manual. The other sheets were not read. The preview row `BFActive` at input 267 sits in the manual's general settings area, so treat it with particular doubt.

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
[transport.sel]
transport = modbus_rtu
protocol_version = sel_351a
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = SEL
device_model = SEL-351A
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

- SEL, SEL-751A Instruction Manual, date code 20100129, [ManualsLib page 488](https://manualslib.com/manual/1458079/Sel-751a.html?page=488) (opened, that page only)
- AGG Software, [SEL-735 registers](https://www.aggsoft.com/modbus-data-logging/schweitzer-engineering-laboratories.htm) (opened)
- SEL, [Modbus register addressing white paper](https://selinc.com/api/download/114988) (search excerpt only: LONG100 is a 32-bit signed value scaled by 100)
- qbs-attribution:sel_351a Register preview from Quantum Bit Solutions 'Modbus Device Maps' (sel/sel-351a), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:sel_351a -->
- qbs-attribution:sel_710 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (sel/sel-710), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:sel_710 -->
- qbs-attribution:sel_735 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (sel/sel-735), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:sel_735 -->
- qbs-attribution:sel_751a Register preview from Quantum Bit Solutions 'Modbus Device Maps' (sel/sel-751a), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:sel_751a -->
- `protocols/sel/sel_351a.json` and its CSV map(s)
- `protocols/sel/sel_710.json` and its CSV map(s)
- `protocols/sel/sel_735.json` and its CSV map(s)
- `protocols/sel/sel_751a.json` and its CSV map(s)
