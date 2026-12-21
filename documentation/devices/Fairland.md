# Fairland InverX Pool Heat Pumps - MQTT Integration Guide

> **Supported Models:** Fairland Inverx Elite XLiT5 (`fairland_inverx_elite_xlit5`); the same map should fit other InverX and Inverter Plus pool heat pumps and rebadged units that use the MWH216 or MWH298 control board
> **Protocol:** Modbus RTU over the RS485 header of the control board, with input, holding, coil and discrete input registers
> **Status:** Protocol available in MPG with a **partial, community-derived map**. Fairland does not publish its RS485 protocol, and nothing has been run on an XLiT5 from this repository

---

## Table of Contents

1. [Overview](#1-overview)
2. [Connection Settings](#2-connection-settings)
3. [Wiring](#3-wiring)
4. [What the Map Publishes](#4-what-the-map-publishes)
5. [Startup (Static) Registers](#5-startup-static-registers)
6. [Scaling and Writes](#6-scaling-and-writes)
7. [MPG Configuration](#7-mpg-configuration)
8. [Verification Status](#8-verification-status)
9. [Troubleshooting](#9-troubleshooting)
10. [Not Mapped](#10-not-mapped)
11. [Source Documents](#11-source-documents)

---

## 1. Overview

Fairland makes inverter-driven pool heat pumps (the InverX and Inverter Plus ranges) that are also sold under other brands, for example Pool Systems IPS Pro. The Eniris controller documentation lists the Inverx Elite XLiT5 with RS485 and curtailment support, no Modbus TCP, and a default of 9600 baud, 8N1, but gives no registers.

Fairland does not publish an RS485 protocol. A table titled "RS485 communication address table for MWH216 and MWH298" circulates among owners, and a Home Assistant community member transcribed its addresses into an ESPHome file in 2023. The King007t ESPHome package (MIT license, updated November 2025) adds the scaling and the error codes and runs on an InverX 13 (NPCR14) and an Inverter Plus IPHCR45. The MPG map combines the two. It is assumed, not confirmed, that the XLiT5 uses the same control board and table.

---

## 2. Connection Settings

| Setting | Value |
| --- | --- |
| Interface | RS485 on the four-pin header of the control board (B, A, GND, 12V) |
| Function codes | 04 (input registers), 03 (holding registers), 02 (discrete inputs), 01 (coils) |
| Baud | 9600, 8 data bits, no parity, 1 stop bit |
| Slave address | 1 |
| Addressing | 0-based |
| Frame spacing | At least 60 ms between frames. The protocol file reads blocks of three registers (`batch_size` 3), as the vendor table describes, and the gateway's `batch_delay` (default 0.85 s) keeps the spacing |

The earlier stub already used 9600 baud and the protocol file now also records the slave address and the block size.

---

## 3. Wiring

The control board has a four-pin header labeled **B, A, GND (12V-), 12V+**, normally used by the optional Wi-Fi module. On many units it is already wired to a connector outside the cabinet. Connect an RS485 adapter to B and A. If there is no answer, swap A and B first.

Disconnect all poles before opening the unit: it contains mains voltage and large capacitors, and opening it may void the warranty. Unplug the original Wi-Fi module while the adapter is connected, because two masters on the same pair collide.

---

## 4. What the Map Publishes

| Map | Registers | Notes |
| --- | --- | --- |
| Input (FC04) | 0 to 14, 15 to 20, 30, 31 | Compressor speed, target and running frequency, PFC voltage, water inlet, outlet and ambient temperature, coil, exhaust and cooling plate temperatures, compressor current, expansion valve opening, fan speed, the six setpoint limits, supply voltage and the compressor protection timer |
| Input startup | 21 to 25, 26 to 29 | Board version and model code, read once per connection |
| Holding (FC03/06) | 0 to 7, 9, 19 to 21, 25 | Mode, working mode, three target temperatures, water pump mode and time, installer parameters, power-off memory |
| Coil (FC01/05) | 0 | Power on and off |
| Discrete (FC02) | 0 to 13, 15 to 17, 49 to 91 | Status bits, the malfunction indicator and 33 error bits |

---

## 5. Startup (Static) Registers

Two rows are read once per connection: the motherboard version (input registers 21 to 25) and the model code (26 to 29). Each register holds one ASCII character, which MPG joins into text. The second model character is `C` for a heating and cooling unit and `H` for a heating only unit. Every other row is live data.

---

## 6. Scaling and Writes

- **Type 1 temperatures** are sent as `(raw - 60) / 2` degrees C (raw 100 is 20 C). The water inlet, outlet, ambient and inner coil temperatures and the six setpoint limits carry that formula. A raw 0 in a setpoint limit means the register is unused and reads as -30.
- **Type 2 temperatures** (gas exhaust and cooling plate) use a 0.5 multiplier. Only the ESPHome README states this; the package itself does not read those registers. The outer coil and suction temperatures have no documented scale and are published raw.
- **Compressor current** uses a 0.1 A multiplier.
- **The target temperatures are published raw** (holding registers 2, 3 and 4). A formula cannot be reversed on a write, so write `raw = degrees C * 2 + 60`: 20 C is 100, 28 C is 116. The `values` ranges (heating 96 to 140, cooling 84 to 120, auto 84 to 140) are the community package's limits. The unit enforces its own limits, which input registers 15 to 20 report.
- **Working mode** value 0 is Normal in the vendor table and Smart in the community package. An InverX 13 accepts only Normal and Silence; the unit reverts a value it rejects.
- **Installer parameters** (compressor run time before defrost, defrost time, expansion valve mode and openings) are read-only in this map. Change them only with the manufacturer's guidance.

---

## 7. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.fairland]
transport = modbus_rtu
protocol_version = fairland_inverx_elite_xlit5
port = /dev/serial/by-id/usb-1a86_USB_Serial-if00-port0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Fairland
device_model = InverX
```

Use the `by-id` path of your own adapter so the port does not change on reboot.

---

## 8. Verification Status

The input registers 0 to 5, 9 to 11 and 15 to 20, the holding registers 0 to 4, the power coil, the malfunction bit (discrete input 16) and the error bits are used by the King007t package on an InverX 13 and an Inverter Plus IPHCR45. The remaining rows come from the transcribed vendor table and have not been confirmed on a running unit. Nothing has been run on an XLiT5.

---

## 9. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | A and B swapped, wrong port, or the Wi-Fi module is still connected | Swap A and B, unplug the Wi-Fi module, check 9600 baud and address 1 |
| Timeouts or missing values | The vendor table asks for at least 60 ms between frames | Keep `batch_size` at 3 and leave `batch_delay` at its default |
| E3 shows after power-on | The unit checks the system for about three minutes and E3 stays until the pump provides flow | Wait, then check the water flow |
| A target temperature reads as a large number | Targets are raw | Convert with `(raw - 60) / 2` |
| Setpoint limits read -30 | The firmware leaves registers 15 to 20 unused | Ignore them; they are filled by InverX firmware only |
| A working mode write reverts | The model does not accept that mode | Use Normal or Silence |
| Ambient temperature is several degrees low | An owner reported the same offset against a reference thermometer | Compare with a second thermometer before relying on it |

---

## 10. Not Mapped

- The defrost start and quit temperatures, the expansion valve superheat levels, the fixed speed mode, the low temperature shutdown correction and the medium frequency ratio, which the table lists without a usable description
- Forced defrosting (coil 1), which the community package marks unused
- The error bits that the table leaves unnamed or reserved: E0, E9, EC, EE, EF, PB to PF, F0 and FC to FF
- The Eniris curtailment function, which Eniris lists for the XLiT5 but does not describe

---

## 11. Source Documents

- Home Assistant community, [Controlling a Fairland Pool Heatpump eliminating Tuya](https://community.home-assistant.io/t/controlling-a-fairland-pool-heatpump-eliminating-tuya/579467) (the transcribed MWH216 / MWH298 address table and register list, 2023)
- King007t, [esphome-fairland-heatpump](https://github.com/King007t/esphome-fairland-heatpump) (scaling, confirmed registers, error codes, timing; MIT license)
- Eniris controller documentation, [Fairland](https://docs.eniris.com/en/Controller/Devices/PV-hybrid-and-battery-inverters/Fairland) (supported device Inverx Elite XLiT5, RS485 only, 9600 baud 8N1)
- `protocols/fairland/fairland_inverx_elite_xlit5.json`
- `protocols/fairland/fairland_inverx_elite_xlit5.input_registry_map.csv`
- `protocols/fairland/fairland_inverx_elite_xlit5.holding_registry_map.csv`
- `protocols/fairland/fairland_inverx_elite_xlit5.coil_registry_map.csv`
- `protocols/fairland/fairland_inverx_elite_xlit5.discrete_registry_map.csv`
