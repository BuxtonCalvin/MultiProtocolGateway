# Zetara Batteries and Inspiration-T Inverters - MQTT Integration Guide

> **Supported Models:** Zetara 48V (15S/16S) lithium battery modules with the RS485 Modbus port (`zetara_bms_slpo`), and the Zetara Inspiration-T hybrid inverter (`zetara_inspiration`)
> **Protocol:** Modbus RTU over RS485 for the battery; Modbus RTU over RS485, or Modbus TCP, for the inverter
> **Interface:** Battery RS485 port; inverter RS485 port or Ethernet Modbus TCP server (port 502)
> **Status:** Both protocols are available in MPG. Neither has been confirmed on Zetara hardware by the maintainer, and the battery register table comes from a generic SLPO BMS document that does not name Zetara (see [Verification Status](#8-verification-status))

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [Battery Map (`zetara_bms_slpo`)](#3-battery-map-zetara_bms_slpo)
4. [Startup (Static) Registers](#4-startup-static-registers)
5. [The Warning Record](#5-the-warning-record)
6. [Inverter Map (`zetara_inspiration`)](#6-inverter-map-zetara_inspiration)
7. [MPG Configuration](#7-mpg-configuration)
8. [Verification Status](#8-verification-status)
9. [Troubleshooting](#9-troubleshooting)
10. [Not Mapped](#10-not-mapped)
11. [Source Documents](#11-source-documents)

---

## 1. Overview

Zetara sells two products MPG can read, and they use unrelated protocols:

| Product | Protocol file | Registers |
| --- | --- | --- |
| Battery module with a BMS | `zetara_bms_slpo` | Holding registers: real-time data, device information, warning record |
| Inspiration-T hybrid inverter | `zetara_inspiration` | Holding registers, the AlphaESS Smile layout |

The Inspiration-T is a whitelabeled AlphaESS Smile and speaks the AlphaESS Smile protocol (V1.45), so `zetara_inspiration` has the same rows as `alphaess_smile_series`; see [AlphaESS.md](AlphaESS.md) for the full description of that layout. Everything is read-only except the BMS `485 address` register.

---

## 2. Connection Settings

| Setting | Battery | Inverter |
| --- | --- | --- |
| Baud | 9600, 8 data bits, 1 stop bit, no parity | 9600 (RS485) |
| Modbus slave address | Dial code 1-15; with the dial empty the soft address is 170 (`0xAA`) | 85 (`0x55`), the AlphaESS default, assumed here |
| Modbus TCP | Not available | Port 502 |
| Function code | 03 (04 also works) | 03 |

The BMS is the slave and the inverter or MPG is the master. Several batteries on one RS485 bus need different dial codes.

---

## 3. Battery Map (`zetara_bms_slpo`)

| Group | Registers | Notes |
| --- | --- | --- |
| Warning and status bits | 1, 2 | Register 1 is eight 2-bit warning levels (restrictor, short circuit, over and low temperature, charge and discharge over current, cell over and under voltage); register 2 holds the system status (standby, charging, discharging) and the charge and discharge switches |
| Pack values | 3-8 | Voltage (0.01 V), current (0.1 A), SOC, SOH, cycle count and cell count |
| Cell voltages | 9-24 | Cells 1 to 16 at 0.001 V |
| Temperatures | 25-28, 35 | Heatsink and four battery points at 0.1 C |
| Cell voltage status | 29-32 | Over and under voltage status, 2 bits per cell, published raw |
| Temperature status | 33, 34 | Over and low temperature status for the heatsink and four battery points |
| Vp voltage | 36 | Documented only as "Vp voltage" |
| Device information | 5000-5019 | Identity, ratings, version numbers, build date (read at startup) |
| Warning record | 1000-1500 | Count, plus 100 records (read disabled) |
| Clock | 9000-9002 | Year to second, read every 60 polls |

Registers 0 and 37-63 are reserved, and 5020-5063 are reserved, so the map never reads them. Polling reads registers 1 to 36 as a single request.

**Signs.** The document gives the current as +/-xx.x A and does not say which sign is charging. Compare the published `current` with the display on the battery and apply an adjustment in the protocol editor if it looks inverted.

**Warning levels.** Each 2-bit field is published as a number plus a description: 0 is no warning, 1 is a warning, 2 is a fault. The restrictor status is the exception, where 0 is no warning and 3 is a fault.

---

## 4. Startup (Static) Registers

Read once per connection, and again after a reconnect: the cell count (register 8), the device ID (5000-5003, BCD, so the text reads as the digits), rated voltage, current and capacity, the function support flags (Wi-Fi AP, Wi-Fi STA, Bluetooth LE), rated cell voltage and capacity, the cell series and parallel counts, the `485 address`, the master and slave version numbers, the release number, the inverter protocol version, and the firmware build date and time. The build date is published as separate year, month, day, hour, minute and second values; the year is shown as 2000 plus the stored value.

The BMS clock (9000-9002) is read every 60 polls. The device accepts writes to it only as three whole words with function code 10, so the clock fields are listed read-only.

---

## 5. The Warning Record

The BMS keeps the last 100 warnings. Register 1000 holds the number of stored records and is published as `warning_record_count`. Each record is five registers starting at 1001 (record *k* starts at 1001 + 5 * (k - 1)): year and month, day and hour, minute and second (one byte each), the warning type and additional information.

The protocol declares this as a record block in `zetara_bms_slpo.json` and describes the fields once in template rows, so the record variables are named `warning_record_1_type`, `warning_record_2_type` and so on. They ship **read disabled**: enable the fields you want in the protocol editor and the startup routine reads each record that has an enabled field, once per connection. The type is published with a description from the `warning_record_types` table (the document's Appendix 3). Types that the document lists as a group of four numbers share one description, because it does not say which number is which level.

---

## 6. Inverter Map (`zetara_inspiration`)

The Sofar EMS manual describes the Inspiration-T as a whitelabeled AlphaESS Smile that uses the AlphaESS Smile communication protocol V1.45 over Modbus TCP and RS485. The map therefore publishes the same values as the AlphaESS map: grid meter, battery, inverter, PV strings, faults, settings and the dispatch state, with serial numbers, versions, battery capacity and PV capacities read once at startup and the optional PV meter block read disabled. Keep the two files in step: `pytests/test_zetara_maps.py` checks that their rows match.

Two points from the Sofar manual matter in practice:

- A compatible grid meter must be installed and communicating, or the inverter ignores charge and discharge setpoints.
- During a scan a PV string needs a measurable voltage to be detected, so a string at night may not appear.

---

## 7. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.zetara_battery]
transport = modbus_rtu
protocol_version = zetara_bms_slpo
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Zetara
device_model = 48V 100Ah
```

``` ini
[transport.zetara_inverter]
transport = modbus_tcp
protocol_version = zetara_inspiration
host = 192.168.1.50
port = 502
address = 85
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Zetara
device_model = Inspiration-T
```

For the inverter's RS485 port use `transport = modbus_rtu` with `port`, `baudrate = 9600` and `address = 85`.

---

## 8. Verification Status

- **Battery:** the register table is the "Communication Protocol Between 48V-15S/16S Lithium Battery Module and Inverter (RS485)" document for 48V SLPO series BMS. The document does not mention Zetara; the map treats it as the Zetara battery protocol at the maintainer's direction. Nothing has been run against a Zetara battery, so confirm the scale and sign of the first values against the battery display.
- **Inverter:** the rows are the AlphaESS Smile map, which was cross-checked between the AlphaESS household register list as transcribed for ioBroker and a field-tested community library. The Zetara link is the Sofar EMS manual statement above. Zetara battery type codes are not published, so the battery type table is the AlphaESS one.

---

## 9. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response from the battery | Wrong address, A/B reversed, two batteries with the same dial code | Check the dial code (soft address 170 when empty), swap A and B |
| Current sign looks inverted | The document does not state the sign | Compare with the battery display; apply an adjustment in the protocol editor |
| Warning record variables are missing | The fields are read disabled | Enable them in the protocol editor and reconnect |
| Inverter does not respond | Modbus TCP not enabled, wrong slave address | Enable Modbus TCP, try address 85 |
| Inverter ignores setpoints | No working grid meter | Install and check the grid meter |

---

## 10. Not Mapped

- Writing anything except the BMS `485 address`
- The BMS clock as a writable value (it needs a three-word FC10 write)
- Per-cell decoding of the over and under voltage status words (29-32), because the document defines only the normal state
- The meaning of the Vp voltage register and of the additional information field of a warning record
- Zetara battery type codes for the inverter map

---

## 11. Source Documents

- *The Communication Protocol Between 48V-15S/16S Lithium Battery Module and Inverter (RS485)*, 48V SLPO series BMS
- Sofar EMS manual, Zetara Inspiration-T page (<https://manual-sofar.eniris.be/en/Controller/Devices/PV-hybrid-and-battery-inverters/Zetara>)
- [AlphaESS.md](AlphaESS.md) and its source documents, for the Smile register layout
- `protocols/zetara/zetara_bms_slpo.json`
- `protocols/zetara/zetara_bms_slpo.holding_registry_map.csv`
- `protocols/zetara/zetara_inspiration.json`
- `protocols/zetara/zetara_inspiration.holding_registry_map.csv`
