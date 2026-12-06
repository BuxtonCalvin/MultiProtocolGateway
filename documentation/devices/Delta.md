# Delta RPI Solar Inverters - MQTT Integration Guide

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
7. [Troubleshooting](#7-troubleshooting)
8. [Verification Status](#8-verification-status)
9. [Not Mapped](#9-not-mapped)
10. [Source Documents](#10-source-documents)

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

## 7. Troubleshooting

| Symptom | Likely cause | Resolution |
| --- | --- | --- |
| Never connects | Wrong address or baud rate; A and B swapped; no termination | Check the inverter menu; swap A and B |
| Never connects, at night only | The inverter is asleep | Normal; it reconnects at sunrise |
| Warning "variant ... misread" | The wrong protocol for this model | Use the protocol for the variant the warning names |
| Values look scaled wrongly | The wrong layout, or a single-phase model | Check the variant; phases 2 and 3 read 0 on single-phase models |
| CRC errors in the log | Bus noise or a wiring fault | Check wiring, termination and the baud rate |
| "refused ... not acknowledged" | The inverter variant does not support that block | Report the variant |

---

## 8. Verification Status

The CRC follows the guide's test vector (the ASCII string `123456789` gives `0xBB3D`). The measurement layouts were checked by adding up every field's size against the sizes Delta documents (155, 163 and 158 bytes) and the setup block against its documented 59 bytes. The transport runs against a simulated inverter through the real serial client, including a data block that contains `0x03` bytes. **It has not been run on a real inverter by the maintainer.**

---

## 9. Not Mapped

- **Status byte meanings.** The guide gives no bit table for these variants in its text, so the status and error bytes are published raw, and the history messages as raw 16-bit values (`0xKKbb`, with `KK` the kind).
- The "Store setup to EEPROM" byte and every write command: the transport is read-only.
- The other variant families (older SOLIVIA, SOLIVIA NA and AP, DELTA TL): their layouts are in the same guide and could be added as further protocols.
- Delta's SunSpec Modbus option, which some M-series firmware offers: it is a different protocol on the same port.

---

## 10. Source Documents

- Delta Energy Systems (Germany) GmbH, *Public Solar Inverter Communication Protocol, Version 1.2*: sections 4 (framing), 5 (variants), 8.4, 8.8 and 8.9 (measurement data) and 9.4 (setup data)
- `classes/transports/serial_delta.py`
- `protocols/delta/delta_rpi_m_series.json`, `delta_rpi_h_series.json`, `delta_rpi_gen2.json` and their `.registry_map.csv` files
