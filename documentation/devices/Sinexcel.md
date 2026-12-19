# Sinexcel Isuna - MQTT Integration Guide

> **Supported Models:** Sinexcel Isuna single-phase hybrid inverters (`sinexcel_isuna`), and the FEB PowerX, a probable rebadged Isuna
> **Protocol:** Modbus RTU over the RS485 EMS port, holding registers
> **Status:** Protocol available in MPG with a **partial, community-derived map**. Sinexcel does not publish the Isuna register document, and nothing has been run against an Isuna from this repository

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [Wiring](#3-wiring)
4. [What the Map Publishes](#4-what-the-map-publishes)
5. [Startup (Static) Registers](#5-startup-static-registers)
6. [Scaling and Word Order](#6-scaling-and-word-order)
7. [MPG Configuration](#7-mpg-configuration)
8. [Verification Status](#8-verification-status)
9. [Troubleshooting](#9-troubleshooting)
10. [Not Mapped](#10-not-mapped)
11. [Source Documents](#11-source-documents)

---

## 1. Overview

The Isuna is Sinexcel's residential single-phase hybrid inverter. Sinexcel does not publish a Modbus register document for it. The Eniris controller documentation lists a driver named "Isuna Hybrid V2 RS485 Protocol" but gives no registers. The addresses in this map come from a single community guide written for a FEB PowerX inverter, which a Home Assistant community reply identifies as a probable rebadged Isuna. No Sinexcel document confirms that.

The map is deliberately small: thirteen rows that the guide reports as working. It is a starting point for the **Analyze** page, not a full register set.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 (the EMS channel; the Wi-Fi dongle only talks to the Sinexcel cloud) |
| Function codes | 03 (holding registers); see [Troubleshooting](#9-troubleshooting) |
| Baud | 115200, 8 data bits, no parity, 1 stop bit |
| Slave address | 1 |
| Inverter setting | RS485 mode Slave, set in the inverter app or on its display |

The earlier stub used 9600 baud. Both the Eniris documentation and the community guide report 115200, so the protocol file now uses that.

---

## 3. Wiring

The inverter has one RS485 pair on its RJ45 battery port that the battery normally uses (BMS channel). The community guide splits pins 7 and 8 of that cable to an RS485 USB adapter and sets the slave channel in the app, while pins 1 to 6 still run to the battery. If there is no answer, swap the A and B wires. Never use the meter port: the Eniris documentation warns against it.

---

## 4. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| Battery state of charge | 4626, 45318 | Two 32-bit floats, in %; how they relate is not documented |
| Power | 4720-4727 | PV, battery, load and grid power as floats, in kW (the guide's label) |
| Energy | 4672-4675, 4700-4701, 4708-4711 | Grid import and export totals, PV total and today, grid import today, as floats, in kWh (the guide's label) |
| Identity | 8192, 8198 | Protocol version and phase type, read once per connection |

---

## 5. Startup (Static) Registers

Read once per connection: the protocol version (8192, read as 0x0681 in the guide) and the inverter phase type (8198, where 1 means single phase). Every other register in the map is live data.

---

## 6. Scaling and Word Order

- **Values are 32-bit IEEE 754 floats occupying two registers, high word first.** The state of charge in the guide reads `0x4290 0x0000`, which is 72.0. The map therefore needs no endian adjustment and no unit multiplier.
- **The kW and kWh units are the guide author's labels.** Compare the first readings with the inverter app.
- **Battery power and grid power are signed.** The guide does not state which direction is positive. If the sign is the wrong way round, apply an adjustment in the protocol editor.

---

## 7. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.isuna]
transport = modbus_rtu
protocol_version = sinexcel_isuna
port = /dev/serial/by-id/usb-1a86_USB_Serial-if00-port0
baudrate = 115200
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Sinexcel
device_model = Isuna
```

Use the `by-id` path of your own adapter so the port does not change on reboot.

---

## 8. Verification Status

Sinexcel does not publish a register document. The map is derived from one community guide and has not been confirmed on an Isuna. The guide read the protocol version and device type with function 03 and the live values with a script that used function 04, so it is not known which function code each register answers to.

---

## 9. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | Wrong baud, A and B swapped, wrong port, or the meter port was used | Use 115200 baud, swap A and B, use the EMS pins (7 and 8) |
| Startup rows appear but live rows are empty | The live values may answer only to function 04 | Copy the rows into an input register map (`sinexcel_isuna.input_registry_map.csv`) and enable `send_input_register` |
| Energy or power off by a fixed factor | The kW and kWh labels are unconfirmed | Compare with the app and add a unit multiplier or adjustment |
| Power sign inverted | The sign convention is not documented | Apply an adjustment in the protocol editor |

---

## 10. Not Mapped

- Everything outside the thirteen rows above: voltages, currents, frequency, temperatures, per-string PV values, fault and status words, battery BMS values
- Writable controls: working mode, remote control, charge and discharge limits, solar curtailment (the Eniris documentation says the Isuna cannot be curtailed over RS485)
- The second battery input (the Eniris documentation says the Isuna always reports two battery inputs)
- A BMS state of charge at address 1007 that a community reply mentions for a different Sinexcel map; it is unverified

---

## 11. Source Documents

- tuttoilmondo.it, "Come collegare un inverter FEB PowerX o simile a Raspberry Pi tramite Modbus RS485" (July 2026)
- Home Assistant community, "Connect inverter to HA with modbus", reply #3 (October 2026)
- Eniris controller documentation, Sinexcel page (supported devices, RS485 settings, two battery inputs)
- `protocols/sinexcel/sinexcel_isuna.json`
- `protocols/sinexcel/sinexcel_isuna.holding_registry_map.csv`
