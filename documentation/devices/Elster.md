# Elster - Scraper Setup Guide

> **Supported Models:** A110C,A1100, A1140,A1700
> **Protocol:** Modbus RTU over RS485 (assumed; check your model)
> **Status:** A110C/A1100 and A1140/A1700 built from communication module documents. Not confirmed on hardware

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
| `elster_a1140_a1700` | A1140,A1700 | Camax Powercom 3 module manual | 88 input | 0 | 5 |

- `elster_a110c_a1100`: needs a PowerCom serial to Modbus module on the meter's IrDA port. Wire address is the module's location minus 1 (assumed); a third-party listing uses the location number unchanged. If values read one register off, add 1 to every address. Word order (high first) comes from that listing. Floats are kWh; integer rows are raw (divide by 10 for whole-current, 100 for CT meters). CT meters need the CT ratio applied to both; add it in `adjustments`. The module uses 8N1; 9600 baud is assumed.
- `elster_a1140_a1700`: applies to a meter read through a Camax Powercom 3 (Undercover Modbus Unit); the address (1-31) is set by DIP switch and the baud rate by command (9600 8N1 assumed). FC04, high word first. Energies are 64-bit floats in Wh/varh/VAh. Units for TOU, maximum demand and multi-utility values are not stated. The manual's register table lists the serial number at 420, 422, 424, 426 but its example code reads 420-423; check on the meter. Third-party logger listings show a different layout (values from offset 1, integer energies) for an unidentified interface; it is not used.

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
- Baud rate and unit ID in the protocol files are starting values; check the module or meter settings.
- If every value reads one register off, or floats look scrambled, adjust the CSV. The [Live Analysis tool](../../README.md#live-device-analysis) helps.
- The manufacturer's own register manual was not reviewed for these maps unless the notes say so. Request it from the maker to finish a map.

---

## 6. Source Documents

- Camax UK, Undercover Modbus Unit (Powercom 3) user manual, revision 02. Opened. <https://www.camax.co.uk/downloads/Powercom-3-rev-1.pdf>
- PowerCom, Model 2 serial to Modbus module procedures, P4.1.1.8 'A1100 and A100C Modbus Registers' v1.00 (2013-04-10). Opened. <https://www.camax.co.uk/downloads/Power-com-2-module-manual.pdf>
- AGG Software, Elster register listing. Opened. <https://www.aggsoft.com/modbus-data-logging/elster.htm>
- `protocols/elster/elster_a110c_a1100.json` and its CSV map(s)
- `protocols/elster/elster_a1140_a1700.json` and its CSV map(s)
