# Bytronic - Scraper Setup Guide

> **Supported Models:** By4100, By6150, By8700
> **Protocol:** Modbus RTU over RS485 (assumed; check your model)
> **Status:** Maps from a third-party register list. Not confirmed on hardware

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
| `bytronic_by4100` | By4100 | Third-party register list | 50 holding | 0 | 10 |
| `bytronic_by6150` | By6150 | Third-party register list | 43 holding | 0 | 10 |
| `bytronic_by8700` | By8700 (DC and single channel) | Third-party register list | 25 holding | 0 | 6 |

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
[transport.bytronic]
transport = modbus_rtu
protocol_version = bytronic_by4100
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Bytronic
device_model = By4100
```

---

## Accuracy and Limits

- **Not confirmed on hardware.** The maker's register maps are offered on bytronic.it, but the site refused automated access.
- Function 03. Listed addresses are used unchanged. 32-bit values are read high word first; this follows a search excerpt of a Bytronic protocol document for another product code.
- The source calls both 16-bit and 32-bit unsigned values `dword`. The map reads a value as 32-bit where the next listed address is two registers on.
- Voltage and power have no published scale on By4100 and By6150 and are published as read. The calibration rows are marked as needing a formula that the source does not give.
- By4100 and By6150 share most addresses but **differ in current scale** (0.01 A and 0.1 A). By6150 also lists no average voltage, average current, per-phase active power or reactive power for L2, L3 and total.
- On By6150 the source merges four reactive-power labels onto register 554; only that one value is mapped.
- The source counts 51 registers for By4100 and lists 50.
- Baud rate and unit ID are assumptions.

---

## 6. Source Documents

- AGG Software, *Bytronic By4100, By6150, By8700 MODBUS registers*, <https://www.aggsoft.com/modbus-data-logging/bytronic.htm> (opened).
- Bytronic, *UG_X_05550-05531 Modbus Communication*, <https://www.bytronic.it/images/docs/UG_X_05550-05531_ModbusCommunication_01_IE.pdf> (**not opened**; search excerpt, used for word order only).
- `protocols/bytronic/` JSON and CSV files for the three protocols.
