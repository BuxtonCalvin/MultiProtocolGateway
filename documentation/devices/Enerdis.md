# Enerdis - Scraper Setup Guide

> **Supported Models:** Enerium 100-200, Enerium 30, Enerium 50-150, Enerium Power Monitor 100-200-300
> **Protocol:** Modbus RTU over RS485 (assumed; check your model)
> **Status:** 100-200 built from the maker's manual; the others are partial. Not confirmed on hardware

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
| `enerdis_enerium_100_200` | Enerium 100-200 | Maker's Modbus manual | 188 holding | 0 | 8 |
| `enerdis_enerium_30` | Enerium 30 | Third-party list (partial) | 50 holding | 0 | 0 |
| `enerdis_enerium_50_150` | Enerium 50-150 | Manual excerpts and third-party list (partial) | 82 holding | 0 | 0 |
| `enerdis_enerium_power_monitor_100_200_300` | Enerium Power Monitor 100-200-300 | Third-party list (partial) | 50 holding | 0 | 4 |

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
[transport.enerdis]
transport = modbus_rtu
protocol_version = enerdis_enerium_100_200
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Enerdis
device_model = Enerium 100-200
```

---

## Accuracy and Limits

- Harmonic arrays, alarms, recording curves and option-board settings are omitted from `enerdis_enerium_100_200`.
- Energies are published as the meter holds them: one register pair in Wh (or varh, VAh) and one in MWh (or Mvarh, MVAh). They are not added together.
- Transformer ratios are read at startup for reference. No reading is rescaled.
- The Enerium 30, 50-150 and Power Monitor maps are incomplete. Harmonics, dates and extremes vary by model. Ask Chauvin Arnoux for MS0-7388 (50/150) or MS0-7423 (100/200/300).
- The PF scale is 0.01% in most lists and 0.0001 for the 50-150 in the third-party list; check it on the meter.
- The Power Monitor map shares nearly all its rows with the 100-200 map. It is kept separate until the V2 register list confirms they are the same.
- **No map here has been confirmed on hardware.**
- Enerium 50/150 serial settings, from the operating manual: factory default 9600 baud, no parity, 1 stop bit, address 1. Selectable: 2400 to 115200 baud, no/odd/even parity, 1 or 2 stop bits, address 1-247. Response delay 0-500 ms (default 50). RS485 and Ethernet cannot be used together.
- Enerium 50/150 over Ethernet: port 502. The manual calls it Modbus/TCP "in RTU mode", so check which framing your unit expects.
- Enerium 50/150 readings are primary-side values (the meter applies its own VT and CT settings), so do not add ratios in `adjustments`.
- The Enerium 50/150 screen shows each energy total as an MWh part plus a kWh part.
- Baud rate and unit ID for the other models are assumed.
- If every value reads one register off, or floats look scrambled, adjust the CSV. The [Live Analysis tool](../../README.md#live-device-analysis) helps.

---

## 6. Source Documents

- `enerdis_enerium_100_200`: Enerdis 'Definition of the Modbus interface: Power monitor Enerium 100-200' MS0-7377 01 (01/2007), appendix 3, http://www.enerdis.cn/sites/default/files/PDF/User_Guide_ENERIUM_MODBUS_PROTOCOL_EN.pdf
- `enerdis_enerium_100_200`: AGG Software 'Enerdis' MODBUS register map, https://www.aggsoft.com/modbus-data-logging/enerdis.htm
- `enerdis_enerium_30`: AGG Software 'Enerdis' MODBUS register map, https://www.aggsoft.com/modbus-data-logging/enerdis.htm (third party; first 50 of 134 registers).
- `enerdis_enerium_50_150`: Chauvin Arnoux 'Operating Manual Enerium 50-150' MS1_7385 Ed02, chapters 10, 14, 22 and 24. Gives settings and units, no register addresses.
- `enerdis_enerium_50_150`: Enerdis 'Interface ModBus Enerium 50/150' MS0-7388 Ed04 (search excerpts only; the PDF could not be fetched), https://www.chauvin-arnoux.co.uk/sites/default/files/download/ms0_7388_mapping_enerium_50_150_ed04.pdf
- `enerdis_enerium_50_150`: AGG Software 'Enerdis' MODBUS register map, https://www.aggsoft.com/modbus-data-logging/enerdis.htm (third party; first 50 of 388 registers).
- `enerdis_enerium_power_monitor_100_200_300`: AGG Software 'Enerdis' MODBUS register map, https://www.aggsoft.com/modbus-data-logging/enerdis.htm (third party; first 50 of 481 registers).
- `protocols/enerdis/enerdis_enerium_100_200.json` and its CSV map(s)
- `protocols/enerdis/enerdis_enerium_30.json` and its CSV map(s)
- `protocols/enerdis/enerdis_enerium_50_150.json` and its CSV map(s)
- `protocols/enerdis/enerdis_enerium_power_monitor_100_200_300.json` and its CSV map(s)
