# Sinotimer - Scraper Setup Guide

> **Supported Models:** DDS578
> **Protocol:** Modbus RTU over RS485
> **Status:** Not confirmed on hardware

---

## Table of Contents

1. [Protocols](#1-protocols)
2. [Connection Settings](#2-connection-settings)
3. [Startup (Static) Registers](#3-startup-static-registers)
4. [MPG Configuration](#4-mpg-configuration)
5. [Accuracy and Limits](#5-accuracy-and-limits)
6. [Source Documents](#6-source-documents)

---

## 1. Protocols

| Protocol | Model | Basis | Rows | Read disabled | Startup |
| --- | --- | --- | --- | --- | --- |
| `sinotimer_dds578` | DDS578 | Vendor protocol transcription | 20 input | 0 | 0 |

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485, FC04 |
| Serial | 9600 baud; even parity according to AGG Software (try none if there is no reply) |
| Unit ID | 1 |

---

## 3. Startup (Static) Registers

The data register list has no identity or ratio registers, so no row is read at startup.

---

## 4. MPG Configuration

``` ini
[transport.sinotimer]
transport = modbus_rtu
protocol_version = sinotimer_dds578
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Sinotimer
device_model = DDS578
```

---

## 5. Accuracy and Limits

- **No value here has been confirmed on hardware.**
- The vendor text says data registers use function code 04, but its table column shows 03. FC04 is used, as AGG Software also does.
- Power factor addresses disagree: the vendor list has phase B at 0x2E and phase C at 0x2C; AGG Software has them the other way round. The vendor order is used.
- The vendor list prints kWh as the unit of the powers; kW and var are used, as AGG Software does.
- The writable parameter registers (FC03 and FC16) are not mapped.

---

## 6. Source Documents

- DDS578R "MODBUS-RTU communication protocol Description", transcribed on the Chaosdorf wiki (no revision), opened: <https://wiki.chaosdorf.de/Modbus_protokoll_rs485>
- AGG Software, "Sinotimer (DDS578)" register listing, opened: <https://www.aggsoft.com/modbus-data-logging/sinotimer.htm>
