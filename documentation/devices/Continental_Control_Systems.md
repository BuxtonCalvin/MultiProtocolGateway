# Continental Control Systems - Scraper Setup Guide

> **Supported Models:** WattNode
> **Protocol:** Modbus RTU over RS485
> **Status:** Map from the maker's manual. Not confirmed on hardware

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
| `continental_control_systems_wattnode` | WattNode | Maker's manual | 67 holding | 0 | 8 |

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 (some models also offer Modbus TCP) |
| Baud | 9600, 8N1 (manual default) |
| Unit ID | Set by the DIP switches; the protocol file uses 1 |

---

## 3. Startup (Static) Registers

Identity and transformer-ratio rows are marked `startup` and read once per connection. The table above counts them; `0` means the source lists none.

---

## 4. MPG Configuration

``` ini
[transport.continental_control_systems]
transport = modbus_rtu
protocol_version = continental_control_systems_wattnode
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Continental Control Systems
device_model = WattNode
```

---

## Accuracy and Limits

- **Not confirmed on hardware.**
- Wire address is the manual's register number minus 1. 32-bit values are low word first.
- The basic and advanced float lists are mapped. Integer duplicates and writable settings are not.
- Readings already include the configured CT ratings, so no ratio is applied. Potential transformer ratios are not handled by the map.
- Models differ; a meter may not support every register.

---

## 6. Source Documents

- Continental Control Systems, *WattNode Modbus Installation and Operation Manual*, WNC-MB-1.18c (November 3, 2015), <https://ctlsys.com/wp-content/uploads/2016/10/WNC-Modbus-Manual-V18c.pdf> (opened).
- `protocols/continental_control_systems/continental_control_systems_wattnode.json` and its CSV map
