# YTL - Scraper Setup Guide

> **Supported Models:** 5300, DDS353H,5281,5282,5283
> **Protocol:** Modbus RTU over RS485
> **Status:** Mapped from YTL register spreadsheets. Not confirmed on hardware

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
| `ytl_5300` | 5300 (DTS353F-2/3, three phase) | YTL register matrix | 80 holding | 0 | 9 |
| `ytl_dds353h_5281_5282_5283` | DDS353H, 5281, 5282, 5283 (single phase) | YTL register spreadsheet | 15 holding | 0 | 6 |

---

## 2. Connection Settings

| Setting | 5300 | DDS353H and 528x |
| --- | --- | --- |
| Interface | RS485 | RS485 |
| Baud | 9600 (documented; 1200 to 4800 optional) | 9600 (documented) |
| Parity | **Even** | **None** per the maker's sheet; **even** per users |
| Unit ID | 1 (documented default) | 1 |
| Function code | 03 | 03 |

Set `parity` in the transport section; the protocol file does not set it.

---

## 3. Startup (Static) Registers

Identity, version and setting rows are marked `startup` and read once per connection.

---

## 4. MPG Configuration

``` ini
[transport.ytl]
transport = modbus_rtu
protocol_version = ytl_5300
port = /dev/ttyUSB0
baudrate = 9600
parity = E
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = YTL
device_model = 5300
```

---

## Accuracy and Limits

- **Neither map has been confirmed on hardware.**
- **Parity conflict (DDS353H):** the maker's spreadsheet says N81. A working driver and a Home Assistant report use even parity. If there is no reply with `N`, set `parity = E`.
- **5300 word order** is assumed high word first; no source states it, but the reference driver reads floats that way by default.
- **5300 reactive power** has no unit in any source used, so those rows have none.
- **5300 serial number** has no stated encoding and is shown as hex. The baud rate, combined code and holiday codes are raw.
- **5300 tariff labels:** the cFos list shifts some T1 labels from register 0x134. YTL's matrix is followed.
- **DDS353H power scale:** a Home Assistant report scales register 320 by 0.01 W; YTL's sheet (0.001 kW) is followed.
- **5300 not mapped:** clock, season switch, CRC code, time intervals and time zones.
- **DDS353H not mapped:** phase 2 and 3 and system totals (not marked single phase), tariff energies (no addresses given), last-month demand, temperature and time offset (no data type), CT rate, clock and time-of-use tables.

---

## 6. Source Documents

| Title | Used for | Opened |
| --- | --- | --- |
| [YTL5300 registry matrix (spreadsheet)](https://github.com/psy0rz/YTLmodbus) | 5300 addresses, types, serial settings | Yes |
| [DDS353H-3 MODBUS registers (spreadsheet)](https://github.com/psy0rz/YTLmodbus) | DDS353H addresses, types, scales | Yes |
| [psy0rz/YTLmodbus `ytl.py`](https://github.com/psy0rz/YTLmodbus/blob/master/ytl.py) | Cross-check, parity | Yes |
| [DTS353F-1/2/3 user manual, YongTaiLong, April 2013](http://www.elektromery.com/files/prod_files/ytl5300.pdf) | Units (reseller copy) | Yes |
| [cFos YTL DTS353 Modbus Registers](http://cfos-emobility.de/files/cfos-ytl-dts353-modbus-registers.pdf) | 5300 cross-check | Yes |
| [Home Assistant community: DDS353H](https://community.home-assistant.io/t/dds353h-single-phase-meter-with-modbus/218241) | DDS353H cross-check | Search excerpt only |

The spreadsheets have no document number or revision. They are the maker's files as republished by a third party.
