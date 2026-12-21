# ESY Sunhome HM6 - MQTT Integration Guide

> **Supported Models:** ESY Sunhome HM6 single-phase residential hybrid inverter (`esy_sunhome_hybrid_inverter_inverter_single_phase`)
> **Protocol:** Modbus RTU over the RS485 RJ45 port, input registers (function 04) and one holding register (function 03)
> **Status:** Protocol available in MPG with a **partial, community-derived map**. ESY does not publish a register document, and nothing has been run against an HM6 from this repository

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [Wiring](#3-wiring)
4. [What the Map Publishes](#4-what-the-map-publishes)
5. [Startup (Static) Registers](#5-startup-static-registers)
6. [Scaling and Signs](#6-scaling-and-signs)
7. [MPG Configuration](#7-mpg-configuration)
8. [Verification Status](#8-verification-status)
9. [Troubleshooting](#9-troubleshooting)
10. [Not Mapped](#10-not-mapped)
11. [Source Documents](#11-source-documents)

---

## 1. Overview

The Sunhome HM6 is ESY's single-phase residential hybrid inverter with a stackable battery. ESY does not publish a Modbus register document. In August 2025 its support team told a customer that the residential products have no Modbus or RS485 data interface, and that the ESYsunhome mobile app is the supported way to read and configure the system. The RS485 port exists on the unit, though, and the Eniris controller documentation lists the HM6 as readable over RS485 (curtailment supported, Modbus TCP not supported).

Two community projects have read the port and published what they found:

- **wes314/ESY-Sunhome-MODBUS** scanned input registers 1 to 100 and named the first dozen values.
- **branko-lazarevic/esy_sunhome_modbus** is an ESPHome configuration built on that work. It adds the signed battery power logic and one holding register.

The MPG map holds fourteen rows from those two projects. It is a starting point for the **Analyze** page, not a full register set.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 on the RJ45 communication port of the inverter |
| Function codes | 04 (input registers) for the live values, 03 (holding register) for the daily counter |
| Baud | 9600, 8 data bits, no parity, 1 stop bit |
| Slave address | 1 |
| Addressing | 0-based (the community projects also quote 1-based numbers; register 29 is address 28) |

The earlier stub already used 9600 baud and the protocol file now also records the slave address.

---

## 3. Wiring

On the RJ45 communication port of the inverter, pin 5 is RS485 A/+ and pin 4 is RS485 B/-. Use an RS485 adapter and, on a long run, a 120 ohm termination resistor. If there is no answer, swap A and B. The USB port on the inverter is a communication port as well; the ESPHome project warns against powering a microcontroller from it.

A serial-to-Ethernet bridge works too. The wes314 project polls a bridge at port 4196 with unit ID 1. Point the `modbus_tcp` transport at such a bridge (unit ID 1), or use `modbus_rtu` over a serial adapter.

---

## 4. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| Modes | 5, 28 | Operating mode (Regular, Export, Import) and battery mode (Charging, Charge Topping, Full, Discharging), with names from the protocol JSON |
| Battery | 31, 32 | Battery power in W, signed (positive while charging), and state of charge in % |
| PV | 22, 25 | Power of each PV string, in W |
| Grid | 39, 42, 49, 54 | Frequency (0.01 Hz), voltage (0.1 V), power in W (positive when importing) and a second frequency reading |
| Load | 90 | Household load power, in W |
| Other voltages | 57, 75 | External and internal PV AC voltage; the meaning of both is unconfirmed |
| Energy | 30 (holding) | Daily generation in kWh |

The unnamed registers 64, 67 and 72 appear in the wes314 scan script with scales applied, but no name, so they are not mapped.

---

## 5. Startup (Static) Registers

None. No community project found a register that holds a model, serial number, firmware version or any other configuration value. Every row is live data and is polled on the normal interval. If a document from ESY or an installer names such registers, add them with `read_interval` set to `startup` so they are read once per connection.

---

## 6. Scaling and Signs

- **Voltages and frequencies** use unit multipliers: 0.1 V and 0.01 Hz. A raw 5002 publishes 50.02 Hz and 2301 publishes 230.1 V.
- **Daily generation** uses a 0.001 kWh multiplier (12345 publishes 12.345 kWh).
- **Battery power needs the battery mode.** The register holds a magnitude. The row carries a `Context` adjustment that makes it negative when the battery mode (register 28) is 5, Discharging. Both rows sit in the same read block so the sign is applied on every poll.
- **Grid power is signed** by the inverter: positive when importing, negative when exporting.
- **All values are 16-bit** with the default byte order, so no endian adjustment is needed.

---

## 7. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.esy]
transport = modbus_rtu
protocol_version = esy_sunhome_hybrid_inverter_inverter_single_phase
port = /dev/serial/by-id/usb-1a86_USB_Serial-if00-port0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = ESY
device_model = Sunhome HM6
```

Use the `by-id` path of your own adapter so the port does not change on reboot.

---

## 8. Verification Status

ESY does not publish a register document and the map has not been confirmed on an HM6 from this repository. The two community projects agree on every register they share (the second one reuses the first one's findings). Only the first project's scan shows the input registers directly; the daily generation holding register appears in the second project only. The names of registers 54, 57 and 75 are unconfirmed; the wes314 project marks 57 and 75 with question marks.

---

## 9. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | Wrong baud, A and B swapped, wrong port, or a different RJ45 pin pair | Use 9600 baud, swap A and B, use pins 4 and 5 |
| Battery power always positive | The battery mode row is missing or not in the same read | Keep `battery_mode` in the map and do not mask it |
| Daily generation is empty | Only one project reads it, and only as a holding register | Compare with the app; try reading address 30 as an input register |
| Voltage or frequency off by a factor | The scales come from the community projects, not from ESY | Compare with the app and change the unit multiplier |

---

## 10. Not Mapped

- Identity, firmware and serial registers (none are known)
- All writable controls: working mode, charge and discharge power, cut-off state of charge, backup reserve. The community projects set these only through the ESY cloud API, which MPG does not use
- Battery voltage, current and temperature, per-module data, fault and alarm words
- Cumulative energy counters other than the daily generation (the ESPHome configuration calculates the rest by integrating power)
- Registers 64, 67 and 72 from the wes314 script, which have scales but no names

---

## 11. Source Documents

- wes314, [ESY-Sunhome-MODBUS](https://github.com/wes314/ESY-Sunhome-MODBUS) (RS485 pinout, input register scan, first register names; public domain)
- Branko Lazarevic, [esy_sunhome_modbus](https://github.com/branko-lazarevic/esy_sunhome_modbus) (ESPHome configuration, register names, battery power sign, daily generation)
- Home Assistant community, [ESY Sunhome Integration](https://community.home-assistant.io/t/esy-sunhome-integration/918634) (ESY's reply on Modbus access, August 2025)
- Eniris controller documentation, [ESY Residential Hybrid Inverters](https://docs.eniris.be/en/Controller/Devices/PV-hybrid-and-battery-inverters/ESY) (supported device HM6, RS485 only, curtailment)
- `protocols/esy/esy_sunhome_hybrid_inverter_inverter_single_phase.json`
- `protocols/esy/esy_sunhome_hybrid_inverter_inverter_single_phase.input_registry_map.csv`
- `protocols/esy/esy_sunhome_hybrid_inverter_inverter_single_phase.holding_registry_map.csv`
