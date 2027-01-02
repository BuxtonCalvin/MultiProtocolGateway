# Elster - Scraper Setup Guide

> **Supported Models:** A110C,A1100, A1140,A1700
> **Protocol:** Modbus RTU over RS485 (assumed; check your model)
> **Status:** A110C/A1100 built from module documentation; A1140/A1700 is a partial preview map. Not confirmed on hardware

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
| `elster_a110c_a1100` | A110C,A1100 | PowerCom module register list | 16 input | 0 | 0 |
| `elster_a1140_a1700` | A1140,A1700 | Preview only (partial) | 12 input | 0 | 0 |

- `elster_a110c_a1100`: needs a PowerCom serial to Modbus module on the meter's IrDA port. Wire address is the module's location minus 1 (assumed); a third-party listing uses the location number unchanged. If values read one register off, add 1 to every address. Word order (high first) comes from that listing. Floats are kWh; integer rows are raw (divide by 10 for whole-current, 100 for CT meters). CT meters need the CT ratio applied to both; add it in `adjustments`. The module uses 8N1; 9600 baud is assumed.
- `elster_a1140_a1700`: The preview list is treated as 1-based (offset = number - 1).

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
[transport.elster]
transport = modbus_rtu
protocol_version = elster_a110c_a1100
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Elster
device_model = A110C,A1100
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

- PowerCom, Model 2 serial to Modbus module procedures, P4.1.1.8 'A1100 and A100C Modbus Registers' v1.00 (2013-04-10). Opened. <https://www.camax.co.uk/downloads/Power-com-2-module-manual.pdf>
- AGG Software, Elster register listing. Opened. <https://www.aggsoft.com/modbus-data-logging/elster.htm>
- qbs-attribution:elster_a1140_a1700 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (elster/a1140-a1700), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:elster_a1140_a1700 -->
- `protocols/elster/elster_a110c_a1100.json` and its CSV map(s)
- `protocols/elster/elster_a1140_a1700.json` and its CSV map(s)
