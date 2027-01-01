# Schrack - Scraper Setup Guide

> **Supported Models:** NA96
> **Protocol:** Modbus RTU over RS485 module (or the Modbus TCP module)
> **Status:** Protocol available in MPG. **Not** confirmed on hardware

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
| `schrack_na96` | NA96, NA96+ | IME protocol PR106 | 80 holding | 4 |

The NA96 needs a plug-in communication module (MGF3900R for RS485, MGF3900E for Modbus TCP).

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Baud | 4800 to 38400 selectable; the protocol file uses 9600 (assumed) |
| Data format | 8 data bits, 1 stop bit; parity selectable (none assumed) |
| Unit ID | 1 to 255; the protocol file uses 1 (assumed) |
| Word order | Most significant word first (the meter offers other orders) |

---

## 3. Startup (Static) Registers

The current and voltage transformer ratios (`0x1200`, `0x1201`), the device configuration (`0x1202`) and the identifier (`0x1204`) are read once per connection. Reconnect after changing a ratio.

---

## 4. MPG Configuration

``` ini
[transport.schrack]
transport = modbus_rtu
protocol_version = schrack_na96
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Schrack
device_model = NA96
```

---

## Accuracy and Limits

- **Not confirmed on hardware.** Schrack's own copy of PR106 (firmware 2.24 or later) is a scanned file whose tables could not be read. The register list comes from IME's PR106 for the NEMO 96HD, which Schrack's module documents refer to.
- **Which table.** PR106 prints two tables. MPG uses the one from `0x1000`, whose addresses count 16-bit words. The older table from `0x0301` (the one public previews list) spaces 32-bit values four addresses apart and does not suit block reads. Older meter firmware without the second table will reject these reads.
- **Signs.** Powers are unsigned, with a separate sign register for each. MPG applies the sign.
- **Power scale.** Raw power is in W/100 when KTA x KTV is below 5000, otherwise in W. MPG applies this from the startup ratios. Voltages and currents need no ratio.
- **Energy scale.** One count is 0.01, 0.1, 1, 10 or 100 kWh as KTA x KTV passes 10, 100, 1000 and 10000. Above 100000 PR106's unit column (100 kWh) and display column (MWh) disagree; MPG follows the unit column.
- **Tariffs.** With the I/O module set to tariff metering, `0x101C` and `0x101E` are tariff 1 and `0x106A` and `0x106C` are tariff 2.
- **Not mapped.** I/O, temperature, pulse and setup module registers, writes, and the `0x1500` table (firmware 2.30 or later), whose signed-power scale is stated two ways.

---

## 6. Source Documents

- IME (Legrand), *Communication Modbus Protocol PR106, MF96001 / 021, NEMO 96HD*, 20/10/2016, opened: <https://assets.legrand.com/pim/DOCUMENT/PR106FR.pdf>
- Schrack Technik, *Communication Protocol NA96/NA96+, PR 106, firmware 2.24 or later* (06/2013), opened; only the contents page is readable: <https://image.schrackcdn.com/montageanleitungen/b_mgf3900r_en.pdf>
- Schrack Technik, catalog pages 162 to 172 (communication parameters), search excerpts: <https://image.schrackcdn.com/katalogseiten/k_trbmgen7_162-172_en.pdf>
- `protocols/schrack/schrack_na96.json` and its CSV map
