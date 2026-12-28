# Baker Hughes - Scraper Setup Guide

> **Supported Models:** SureSens SDA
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
| `baker_hughes_suresens_sda` | SureSens SDA | Third-party register list | 48 input | 0 | 0 |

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
[transport.baker_hughes]
transport = modbus_rtu
protocol_version = baker_hughes_suresens_sda
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Baker Hughes
device_model = SureSens SDA
```

---

## Accuracy and Limits

- **Not confirmed on hardware.** No Baker Hughes register manual was found.
- Gauges 1-16, each with pressure (psia, published with unit `psi`), temperature (°F) and status. Function 04, 32-bit float, ABCD, wire address 17 upward.
- Status values are published as read; their codes are not given.
- Rows for gauges that are not installed carry no meaning. Read-disable them in the protocol editor.
- Baud rate and unit ID are assumptions.

---

## 6. Source Documents

- AGG Software, *Baker Hughes (SureSens SDA) MODBUS Registers Map*, <https://www.aggsoft.com/modbus-data-logging/baker-hughes.htm> (opened).
- `protocols/baker_hughes/baker_hughes_suresens_sda.json` and `.input_registry_map.csv`
