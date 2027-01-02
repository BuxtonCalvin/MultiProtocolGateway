# Elster - Scraper Setup Guide

> **Supported Models:** A110C,A1100, A1140,A1700
> **Protocol:** Modbus RTU over RS485 (assumed; check your model)
> **Status:** Built from converter module documentation. Not confirmed on hardware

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
| `elster_a1140_a1700` | A1140,A1700 | PowerCom Model 2 module list | 72 input | 0 | 0 |
| `elster_a1140_a1700_undercover` | A1140,A1700 | PowerCom Undercover unit manual | 85 input | 0 | 2 |

- `elster_a110c_a1100`: needs a PowerCom serial to Modbus module on the meter's IrDA port. Wire address is the module's location minus 1 (assumed); a third-party listing uses the location number unchanged. If values read one register off, add 1 to every address. Word order (high first) comes from that listing. Floats are kWh; integer rows are raw (divide by 10 for whole-current, 100 for CT meters). CT meters need the CT ratio applied to both; add it in `adjustments`. The module uses 8N1; 9600 baud is assumed.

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

- The A1140 and A1700 have no Modbus port of their own here: pick the map that matches your converter module. The two modules have different register lists and are not interchangeable.
- `elster_a1140_a1700` (PowerCom Model 2): wire address is the module location minus 1 (assumed). The list states no units or scales, so values are published as read. Location 122-124 is listed for one 32-bit value; only two registers are read.
- `elster_a1140_a1700_undercover` (PowerCom Undercover Modbus Unit): the serial number is listed at 420, 422, 424 and 426, while the example code reads 420-423. The map follows the code.
- **No map here has been confirmed on hardware.**
- Word order, baud rate and unit ID are assumed unless the module manual states them.
- If every value reads one register off, or floats look scrambled, adjust the CSV. The [Live Analysis tool](../../README.md#live-device-analysis) helps.

---

## 6. Source Documents

- `elster_a1140_a1700`: PowerCom Model 2 serial to Modbus module procedures, P4.1.1.7 'A1700 and A1140 Modbus Registers' v1.00 (2013-04-10), https://www.camax.co.uk/downloads/Power-com-2-module-manual.pdf
- `elster_a1140_a1700_undercover`: PowerCom / Camax UK 'Undercover Modbus Unit User Manual' revision 02, Annexure A and E, https://www.camax.co.uk/downloads/Powercom-3-rev-1.pdf
- PowerCom, Model 2 serial to Modbus module procedures, P4.1.1.8 'A1100 and A100C Modbus Registers' v1.00 (2013-04-10). Opened. <https://www.camax.co.uk/downloads/Power-com-2-module-manual.pdf>
- AGG Software, Elster register listing. Opened. <https://www.aggsoft.com/modbus-data-logging/elster.htm>
- `protocols/elster/elster_a110c_a1100.json` and its CSV map(s)
- `protocols/elster/elster_a1140_a1700.json` and its CSV map(s)
- `protocols/elster/elster_a1140_a1700_undercover.json` and its CSV map(s)
