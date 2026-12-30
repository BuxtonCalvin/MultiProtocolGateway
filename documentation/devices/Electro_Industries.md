# Electro Industries - Scraper Setup Guide

> **Supported Models:** Shark 200 / 200T, Shark 50
> **Protocol:** Modbus RTU over RS485
> **Status:** Mapped from the maker's manuals. Not confirmed on hardware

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

| Protocol | Model | Basis | Rows | Startup |
| --- | --- | --- | --- | --- |
| `electro_industries_shark_200` | Shark 200 / 200T | Maker's Modbus map | 85 holding | 9 |
| `electro_industries_shark_50` | Shark 50 | Maker's manual | 92 holding | 17 |

The Shark 200 and 200T share one map, so there is no separate 200T protocol.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Baud | 9600 (factory default on the Shark 50; assumed on the Shark 200) |
| Frame | 8N1 |
| Unit ID | 1 (assumed) |

---

## 3. Startup (Static) Registers

Identity and the Power & Energy Format register (30005) are read once per connection. That register holds the energy scale and decimal places that every energy row uses, so reconnect after changing it. The Shark 50 also reads its CT and PT settings; primary readings already include them.

---

## 4. MPG Configuration

``` ini
[transport.electro_industries]
transport = modbus_rtu
protocol_version = electro_industries_shark_200
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Electro Industries
device_model = Shark 200
```

---

## Accuracy and Limits

- **No map here has been confirmed on hardware.**
- Energy is published in Wh, varh and VAh. Received and delivered energy carry opposite signs.
- Shark 200: the register 30005 bit layout is taken from the Shark 50 manual; the Shark 200 map's example value agrees with it.
- Shark 200: harmonics, minimum and maximum, waveform, logs and option cards are not mapped.
- Shark 250 was listed with the old preview. It was not researched here.
- The Shark 200 rows also appear, at the same addresses and types, in `eaton_iq250_iq260`, and the Shark 50 map is close to `eaton_iq100` ([Eaton](Eaton.md)).

---

## 6. Source Documents

Opened:

- Electro Industries/GaugeTech, *Shark 200 Meter User Manual*, Appendix B Modbus map, Doc# E149701: <https://www.electroind.com/products/Shark200/pdf/manuals/Shark%20200%20User%20Manual_Modbus_Map_pagesfromusermanual.pdf> (retrieved text ends part way through the option card section)
- Electro Industries/GaugeTech, *Shark 50 Meter Installation and Operation Manual*, v1.01, Doc# E170701: <http://www.electroind.com/pdf/E170701_Shark50_UserMan.pdf>

Seen only as a search excerpt:

- *Shark 50/50B/100/100B User Manual*, v1.40, Doc# E145701: <https://www.electroind.com/products/Shark100/pdf/manuals/Shark%2050%2050B%20100%20100B%20100BT%20100T%20Power%20and%20Energy%20Meter%20User%20Manual_E145701.pdf>
