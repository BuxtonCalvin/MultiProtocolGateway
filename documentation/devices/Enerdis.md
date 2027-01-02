# Enerdis - Scraper Setup Guide

> **Supported Models:** Enerium 100-200, Enerium 30, Enerium 50-150, Enerium Power Monitor 100-200-300
> **Protocol:** Modbus RTU over RS485 (assumed; check your model)
> **Status:** Enerium 100-200 built from the maker's manual; the others are core blocks. Not confirmed on hardware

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
| `enerdis_enerium_100_200` | Enerium 100-200 | Enerdis manual MS0-7377 | 229 holding | 0 | 10 |
| `enerdis_enerium_30` | Enerium 30 | Core block (third-party listing) | 60 holding | 10 | 0 |
| `enerdis_enerium_50_150` | Enerium 50-150 | Core block (manual excerpts and listing) | 70 holding | 8 | 4 |
| `enerdis_enerium_power_monitor_100_200_300` | Enerium Power Monitor 100-200-300 | Core block (third-party listing) | 58 holding | 8 | 4 |

---

- `enerdis_enerium_100_200`: from manual MS0-7377 (FC03, primary values as the meter reports them; ratios are not applied). Each energy is split into a units row and a mega row: total = mega x 1000000 + units. Harmonics, alarm and curve blocks are omitted.
- `enerdis_enerium_30`: no Enerdis document could be opened. Frequency is at 1348 here (1349 on the 100-200).
- `enerdis_enerium_50_150`: the maker's MS0-7388 could only be read as search excerpts. Power factor scale is 0.0001 (0.01 on the 100-200). I1-I3 were in neither source.
- `enerdis_enerium_power_monitor_100_200_300`: the maker's MS0-7423 could not be opened. Rows 1280-1348 agree with the 100-200 manual; the preview lists energy at 2454 where that manual has 2566.
- In the three core maps, preview rows that no opened source confirms are read disabled (RD).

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

- **No map here has been confirmed on hardware.**
- A *preview only* map holds just the representative registers that a public device preview publishes (usually 12). It is a starting point, not a complete map. Integer values are published raw, without units, because the preview gives no scale.
- A *secondary-source block* map covers a core measurement block taken from an open-source driver, a shared MPG layout or a layout match. See the notes for each protocol.
- The preview does not state word order, baud rate or unit ID. High word first, 9600 baud and unit ID 1 are assumptions.
- If every value reads one register off, or floats look scrambled, adjust the CSV. The [Live Analysis tool](../../README.md#live-device-analysis) helps.
- The manufacturer's own register manual was not reviewed for these maps unless the notes say so. Request it from the maker to finish a map.

---

## 6. Source Documents

- Enerdis, MS0-7377 01 (01/2007), Definition of the Modbus interface, Enerium 100-200. Opened. <http://www.enerdis.cn/sites/default/files/PDF/User_Guide_ENERIUM_MODBUS_PROTOCOL_EN.pdf>
- Chauvin Arnoux, MS0-7388 Ed04, Enerium 50/150 Modbus interface. Search excerpts only, not opened in full. <https://www.chauvin-arnoux-energy.com/sites/default/files/download/ms0_7388_mapping_enerium_50_150_ed04.pdf>
- AGG Software, Enerdis register listing (first 50 rows per model). Opened. <https://www.aggsoft.com/modbus-data-logging/enerdis.htm>
- qbs-attribution:enerdis_enerium_30 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (enerdis/enerium-30), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:enerdis_enerium_30 -->
- qbs-attribution:enerdis_enerium_50_150 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (enerdis/enerium-50-150), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:enerdis_enerium_50_150 -->
- qbs-attribution:enerdis_enerium_power_monitor_100_200_300 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (enerdis/enerium-power-monitor-100-200-300), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:enerdis_enerium_power_monitor_100_200_300 -->
- `protocols/enerdis/enerdis_enerium_100_200.json` and its CSV map(s)
- `protocols/enerdis/enerdis_enerium_30.json` and its CSV map(s)
- `protocols/enerdis/enerdis_enerium_50_150.json` and its CSV map(s)
- `protocols/enerdis/enerdis_enerium_power_monitor_100_200_300.json` and its CSV map(s)
