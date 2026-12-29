# Delta RPI Solar Inverters - Scraper Setup Guide

> **Supported Models:** Delta RPI M6 to M50A and H3 to H5A solar inverters (`delta_rpi_m_series`, `delta_rpi_h_series`, `delta_rpi_gen2`)
> **Protocol:** Delta's own public RS485 protocol. **This is not Modbus.**
> **Transport:** `serial_delta`
> **Status:** Transport and protocols available in MPG. Tested against Delta's published frame, CRC and block layouts and a simulated inverter; **not yet run against a real inverter**

---

## Table of Contents

1. [Overview](#1-overview)
2. [Choosing the Protocol](#2-choosing-the-protocol)
3. [Hardware and Settings](#3-hardware-and-settings)
4. [MPG Configuration](#4-mpg-configuration)
5. [What the Maps Publish](#5-what-the-maps-publish)
6. [How It Works](#6-how-it-works)
7. [SunSpec Mode](#7-sunspec-mode-modbus-rtu)
8. [Troubleshooting](#8-troubleshooting)
9. [Verification Status](#9-verification-status)
10. [Not Mapped](#10-not-mapped)
11. [Source Documents](#11-source-documents)

---

## 1. Overview

Delta Solivia and RPI inverters speak a protocol that Delta Energy Systems (Germany) GmbH publishes as *Public Solar Inverter Communication Protocol (Version 1.2)*. A master asks one inverter for a block of data and the inverter answers with the whole block, framed as `STX ENQ address length command sub-command data CRC ETX` with a CRC-16 checksum. It is not Modbus, so MPG reads these inverters with a dedicated transport, `serial_delta`, built on the same length-framed family as the JBD and JK transports.

One request returns the whole measurement block, so a poll is fast: a single exchange of about 160 bytes.

---

## 2. Choosing the Protocol

The data block layout depends on the inverter **variant**, and the three layouts are not interchangeable. Choosing the wrong one would misread every value without an error, so each protocol file lists the variants it is valid for and the transport **warns when it connects** if the inverter reports a different one.

| Protocol | Models (variant) | Block |
| --- | --- | --- |
| `delta_rpi_m_series` | RPI M6 (200), M8 (201), M10 (202), M12 (203), M15A (204), M20A (205), M30 (206) | Guide section 8.4, 155 bytes |
| `delta_rpi_h_series` | RPI H3 (207), H5 (208), H3A (209), H4A (210), H5A (211); SOLIVIA 3.0 / 5.0 EU T4 TL (85, 88) | Section 8.8, 163 bytes |
| `delta_rpi_gen2` | RPI H3A (212), H4A (213), H5A (214), M6A (215), M8A (216), M10A (217), M50A (218), M30A (219), M15A (220), M20A (221), H3 (222) | Section 8.9, 158 bytes |

The SOLIVIA EU TL and T4 TL variants 27, 28, 43, 44, 89, 90, 91, 93 and 95 share the section 8.4 layout and are listed under `delta_rpi_m_series`; they have not been tested.

The older stub `delta_rpi` has been replaced by these three protocols. If you are not sure of your variant, connect with `delta_rpi_m_series` and read the warning, which names the variant and model.

---

## 3. Hardware and Settings

- A USB to RS485 adapter, or a serial server on the network (see [Serial Network](../usage/transports.md#serial-network))
- Serial settings: **19200 baud, 8 data bits, no parity, 1 stop bit** (the protocol also allows 2400, 4800, 9600 and 38400)
- Set the inverter's **RS485 address** (1-254) and baud rate in its menu, and give every inverter on the bus a unique address
- Wire A and B per the inverter's installation manual and terminate the bus at both ends

---

## 4. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.delta]
transport = serial_delta
protocol_version = delta_rpi_m_series
port = /dev/ttyUSB0
baudrate = 19200
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Delta
device_model = RPI M20A
```

Several inverters on one bus share a `port` and `baudrate`; add one section per inverter with its own `address`. See [Serial Delta](../usage/transports.md#serial-delta) for every setting.

---

## 5. What the Maps Publish

Every row is read-only. Each protocol has about 110 rows.

| Group | Values |
| --- | --- |
| Identity (read once per connection) | Variant, software version, SAP part number, serial number, date code, revision, firmware revisions and dates of every controller |
| AC output | Voltage, current, power and frequency for each phase, the same voltage and frequency from the redundant controller, total AC power |
| PV inputs | Voltage, current and power for inputs 1 and 2 |
| DC bus | Positive and negative bus voltage |
| Energy | Energy today, total energy, runtime today and total runtime |
| Temperature | Calculated temperature inside the rack |
| Diagnostics | Sixteen status and error bytes, ten history status messages |
| Setup (read once per connection) | The 29 grid protection settings: over- and undervoltage, over- and under-frequency, trip times, DC injection, insulation resistance, restart and synchronization times, ground current, maximum power, country configuration |

Energy today is published in kWh, voltage, current and frequency in their usual units. A single-phase model reads 0 for phases 2 and 3, and a single-MPPT model reads 0 for input 2.

---

## 6. How It Works

- The measurement block (command 96, sub-command 1) is requested every cycle. The identification, software version and setup blocks are static and are read once per connection.
- The registry map's `register` column is `0xCCSS.N`: the command and sub-command as one number (`0x6001` measurement, `0x6002` setup, `0x0000` identification, `0x0040` software version) and `N` the byte offset into the response. Values are big-endian, so no row needs an adjustment.
- Frames are read by their length byte, never by scanning for the end byte, because `0x03` can appear inside the binary data.
- After every exchange MPG waits the gap Delta's timing table asks for between frames: 48 ms at 2400 baud, 24 ms at 4800, 12 ms at 9600, 6 ms at 19200 and 3 ms at 38400.
- **The inverter sleeps at night** and does not answer. That is normal: MPG stays disconnected without warnings and tries again each cycle. The default timeout is one second so a sleeping inverter does not slow the retries.
- The transport **only reads**. Sub-commands of `0x80` and above are writes and are refused, and a map row that used one would be ignored with a warning.

---

## 7. SunSpec Mode (Modbus RTU)

Most Delta RPI inverters can speak **SunSpec over Modbus RTU** on the same RS485 port instead of the Delta protocol described above. The two are mutually exclusive: the inverter answers one or the other, so switching changes which MPG protocol applies.

### Switching the inverter

- Delta's RPI M50A manual: **Main Menu > General settings > Protocol**, then choose `Prot. Delta/Solivia` or `Prot. Sunspec`. The newer Flex models document the switch as an optional step.
- Teleport's instructions for newer firmware: **Main Menu > Settings > Coefficients Settings**, set the baud rate to 19200 and the protocol to Sunspec, and give each inverter a unique **Inverter ID** in the install settings.
- Menu names differ between models and firmware, so check the inverter's own manual. Solar-Log lists SunSpec support from COM firmware 2.44 on the RPI M15A and M20A, 1.39 on the M30A and 1.38 on the M50A.

### Which models

The SunSpec Alliance certifies these Delta models:

| Certified models | SunSpec models |
| --- | --- |
| RPI M30A, M50A; RPI H7U, H10U | 1, 103, 120, 121, 122, 123, 127, 160 |
| The larger M-series and U-series family (M6A to M125HV, M24U to M80U) | the above plus 126, 128-132, 135, 136, 139, 140 and 401 |

### What MPG handles today

| Piece | Status |
| --- | --- |
| **Transport** | The Modbus RTU transport reads SunSpec like any other Modbus device. Use `baudrate = 19200` and set `address` to the inverter's ID. |
| **Discovery** | The SunSpec provider walks the model chain on connect and resolves the template rows. It runs in the Modbus base class, so it works over RS485 exactly as over TCP. Model 103 is the inverter, model 160 gives the MPPT modules, and models 1, 120, 121, 122, 123 and 127 are addressed by number. All of them are covered. |
| **Startup read** | Works for SunSpec rows. |
| **Protocol file** | `delta_rpi_sunspec` |

`delta_rpi_sunspec` maps SunSpec models 1, 103, 120, 121, 122, 123 and 160 (up to 12 MPPT modules). It is read-only, marks the static blocks `startup`, and has **not been run against a Delta inverter**. Models 126 to 140 and 401 are not mapped.

``` ini
[transport.delta_sunspec]
transport = modbus_rtu
protocol_version = delta_rpi_sunspec
port = /dev/ttyUSB0
baudrate = 19200
address = 1
read_interval = 10
bridge = transport.mqtt
```

See [Dynamic Register Discovery](../usage/dynamic_register_discovery.md).

---

## 8. Troubleshooting

| Symptom | Likely cause | Resolution |
| --- | --- | --- |
| Never connects | Wrong address or baud rate; A and B swapped; no termination | Check the inverter menu; swap A and B |
| Never connects, at night only | The inverter is asleep | Normal; it reconnects at sunrise |
| Warning "variant ... misread" | The wrong protocol for this model | Use the protocol for the variant the warning names |
| Values look scaled wrongly | The wrong layout, or a single-phase model | Check the variant; phases 2 and 3 read 0 on single-phase models |
| CRC errors in the log | Bus noise or a wiring fault | Check wiring, termination and the baud rate |
| "refused ... not acknowledged" | The inverter variant does not support that block | Report the variant |

---

## 9. Verification Status

The CRC follows the guide's test vector (the ASCII string `123456789` gives `0xBB3D`). The measurement layouts were checked by adding up every field's size against the sizes Delta documents (155, 163 and 158 bytes) and the setup block against its documented 59 bytes. The transport runs against a simulated inverter through the real serial client, including a data block that contains `0x03` bytes. **It has not been run on a real inverter by the maintainer.**

---

## 10. Not Mapped

- **Status byte meanings.** The guide gives no bit table for these variants in its text, so the status and error bytes are published raw, and the history messages as raw 16-bit values (`0xKKbb`, with `KK` the kind).
- The "Store setup to EEPROM" byte and every write command: the transport is read-only.
- The other variant families (older SOLIVIA, SOLIVIA NA and AP, DELTA TL): their layouts are in the same guide and could be added as further protocols.
- **Delta's SunSpec mode** map is untested on hardware; see [SunSpec Mode](#7-sunspec-mode-modbus-rtu).

---

## 11. Source Documents

- Delta Energy Systems (Germany) GmbH, *Public Solar Inverter Communication Protocol, Version 1.2*: sections 4 (framing), 5 (variants), 8.4, 8.8 and 8.9 (measurement data) and 9.4 (setup data)
- Delta, *RPI M50A Installation and Operation Manual*, protocol setting (General settings > Protocol)
- SunSpec Alliance, Delta Electronics certification entries (028-001, 028-002, 028-003)
- Teleport (Withthegrid), Delta Electronics asset library
- Solar-Log, Components Connection Manual (SunSpec firmware requirements)
- `classes/transports/serial_delta.py`
- `protocols/delta/delta_rpi_m_series.json`, `delta_rpi_h_series.json`, `delta_rpi_gen2.json` and their `.registry_map.csv` files

---

## Additional Delta Protocols From Public Previews

| Protocol | Model | Basis | Rows | Read disabled | Startup |
| --- | --- | --- | --- | --- | --- |
| `delta_dpm_520` | DPM-C520 | Maker's manual | 71 holding | 0 | 8 |
| `delta_dpm_530` | DPM-C530 | Maker's manual | 118 holding | 0 | 9 |

Configuration follows the usual form; change `protocol_version` to the protocol you need.

``` ini
[transport.delta]
transport = modbus_rtu
protocol_version = delta_dpm_520
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Delta
device_model = DPM 520
```

### Accuracy and Limits

- **No map here has been confirmed on hardware.**
- A *preview only* map holds just the representative registers that a public device preview publishes (usually 12). It is a starting point, not a complete map. Integer values are published raw, without units, because the preview gives no scale.
- A *secondary-source block* map covers a core measurement block taken from an open-source driver, a shared MPG layout or a layout match. See the notes for each protocol.
- The preview does not state word order, baud rate or unit ID. High word first, 9600 baud and unit ID 1 are assumptions.
- If every value reads one register off, or floats look scrambled, adjust the CSV. The [Live Analysis tool](../../README.md#live-device-analysis) helps.
- The manufacturer's own register manual was not reviewed for these maps unless the notes say so. Request it from the maker to finish a map.

### Sources for These Protocols

- DPM-C520: Delta Electronics, *Multi-functional Power Meter DPM-C520 User Manual*, section 7.1 (no revision printed), <https://www.automatikosbiuras.lt/app/default/files-module/local/products_files/ab00851-dpm-c520-delta-electronics-user-manual.pdf> (opened, a distributor's copy).
- **DPM-C520 limits:** not hardware tested. Function 03, floats low word first, at most 50 registers per read, default 9600 8N1 and address 1. Energy word order is assumed to match the floats. CT and PT settings are published and applied to nothing. Maximum, minimum and alarm blocks are not mapped. This bullet overrides the preview assumptions above for this model.
- **DPM-C530 limits:** not hardware tested. Function 03, floats low word first, default 9600 8N1 and address 1. The manual does not give the word order of the one 32-bit integer (running time); low word first is assumed. No ratio is applied. Not mapped: peak date stamps, maximum, minimum, alarm, tariff, harmonic (function 0xFE) and writable settings. This bullet overrides the preview assumptions above for this model.
- **C530 against C520:** 65 rows are the same. The six energy rows at 0x15C-0x166 differ: the C520 manual gives `uint` in Wh, varh and VAh, the C530 manual gives `Float` in kWh, kvarh and kVAh. The C530 map adds 47 rows. The two maps are kept separate.
- **Manual wording to check:** 0x16A is printed with the same name as 0x15C, and 0x16E and 0x172 read "delivered to received". They may be net values.
- DPM-C530: Delta Electronics, *Multi-functional Power Meter DPM-C530 Series Operation Manual* (`DELTA_IA-OMS_DPM-C530_C530E_C532_OM_EN_20250918`), chapter 5: <https://c-profil.se/wp-content/uploads/2026/02/DELTA_IA-OMS_DPM-C530_C530E_C532_OM_EN_20250918.pdf> (opened).
- `protocols/delta/delta_dpm_520.json` and its CSV map(s)
- `protocols/delta/delta_dpm_530.json` and its CSV map(s)
