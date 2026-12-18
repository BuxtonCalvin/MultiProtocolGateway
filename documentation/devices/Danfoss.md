# Danfoss Inverters (ComLynx) - MQTT Integration Guide

> **Supported Models:** Danfoss TripleLynx TLX, TLX Pro and TLX Pro+ (`danfoss_tlx`), FLX (also `danfoss_tlx`), SLX (`danfoss_slx`) and UniLynx ULX (`danfoss_ulx`) solar inverters
> **Protocol:** Danfoss ComLynx over RS485. **This is not Modbus.**
> **Transport:** `serial_comlynx`
> **Status:** Transport and protocol available in MPG. Tested against Danfoss's published frames and a simulated inverter; **not yet run against a real inverter**

---

## Table of Contents

1. [Overview](#1-overview)
2. [Hardware and Wiring](#2-hardware-and-wiring)
3. [Addressing](#3-addressing)
4. [Inverter Families](#4-inverter-families)
5. [MPG Configuration](#5-mpg-configuration)
6. [What the TLX and SLX Maps Publish](#6-what-the-tlx-and-slx-maps-publish)
7. [UniLynx (ULX)](#7-unilynx-ulx)
8. [How It Works](#8-how-it-works)
9. [Troubleshooting](#9-troubleshooting)
10. [Verification Status](#10-verification-status)
11. [Not Mapped](#11-not-mapped)
12. [Source Documents](#12-source-documents)

---

## 1. Overview

Danfoss TLX, FLX, SLX and UniLynx inverters speak **ComLynx**, Danfoss's own RS485 protocol, not Modbus. A master asks for one parameter at a time and the inverter answers with that parameter, so MPG reads the inverter with a dedicated transport, `serial_comlynx`, instead of one of the Modbus transports. It is built on a new HDLC framing family, `serial_hdlc_transport`, in the same way `serial_pylon` is built on `serial_frame_transport`.

The protocol follows Danfoss's *ComLynx and EtherLynx User Guide* (L00410320-04_01): messages framed with `0x7E` flags, `0x7D` byte stuffing and a PPP CRC-16 checksum, with parameters read through the Embedded CAN Kingdom message.

---

## 2. Hardware and Wiring

- A USB to RS485 adapter, or a serial server on the network (see [Serial Network](../usage/transports.md#serial-network))
- Serial settings: **19200 baud, 8 data bits, no parity, 1 stop bit**
- RJ45 connector on the inverter (as documented by evcc for the TLX; Danfoss's own wiring is in a separate RS485 application note):

| Pin | Signal |
| --- | --- |
| 1 | GND |
| 2 | B (RS485-) |
| 3 | A (RS485+) |
| 6 | B, to the next device |
| 7 | A, to the next device |

Terminate the bus with 120 Ω at **both ends**. On the inverter, evcc bridges pins 4 to 6 and 5 to 7 for this.

---

## 3. Addressing

Every ComLynx node has a three part address: **network** (1-14), **subnet** (0-14) and **node address** (0-254). MPG takes each part as a decimal setting:

| Setting | Meaning | Default |
| --- | --- | --- |
| `network` | Network number of the inverter | 1 |
| `subnet` | Subnet number of the inverter | 0 |
| `address` | Node address of the inverter | 0 |
| `master_address` | Node address MPG uses for itself (always network 0, subnet 0) | 2 |

**Hex versus decimal.** evcc prints a node as hex `network-subnet-node`, for example `c-6-b1`. In MPG that is `network = 12`, `subnet = 6`, `address = 177`.

MPG does not scan the bus. If you do not know the inverter's node address, the guide's appendix D describes the network scan (a broadcast ping to subnet `0xF`, node `0xFF`); evcc runs it at startup and prints the address it finds. If you run evcc against the same RS485 bus, read the address from its log.

---

## 4. Inverter Families

Appendix C of the guide lists one parameter table for all of Danfoss's inverters, with one column for UniLynx (ULX), one shared by TripleLynx (TLX) and FLX, and one for SLX. The families differ in which **module** answers and which parameters exist, so each has its own protocol file.

| Family | `protocol_version` | Modules read | Notes |
| --- | --- | --- | --- |
| TripleLynx TLX, TLX Pro, TLX Pro+ | `danfoss_tlx` | 8 (communication board) | Three-phase; PV inputs 1 and 2, PV input 3 on the three-string models |
| FLX | `danfoss_tlx` | 8 (communication board) | **Uses `danfoss_tlx`; there is no FLX map.** The guide gives FLX the TLX column. The differences are only that FLX does not support the hardware type id (which the TLX map does not read) and that the nominal-power description names only TLX and SLX. A parameter an FLX does not have is skipped quietly |
| SLX | `danfoss_slx` | 8 (communication board) | The TLX map without PV inputs 2 and 3, which the SLX column marks as not supported |
| UniLynx ULX | `danfoss_ulx` | 1-3 (DC), 4 (AC), 13 (RS485 bridge), 14 (display) | Single-phase; own parameter table, see [UniLynx (ULX)](#7-unilynx-ulx) |

---

## 5. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.danfoss_tlx]
transport = serial_comlynx
protocol_version = danfoss_tlx
port = /dev/ttyUSB0
baudrate = 19200
network = 1
subnet = 0
address = 3
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Danfoss
device_model = TLX Pro
```

For an FLX, use the same section with `device_model = FLX`; it reads `danfoss_tlx`. For an SLX or a UniLynx change `protocol_version`:

``` ini
[transport.danfoss_slx]
transport = serial_comlynx
protocol_version = danfoss_slx
port = /dev/ttyUSB0
baudrate = 19200
network = 1
subnet = 0
address = 3
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Danfoss
device_model = SLX
```

``` ini
[transport.danfoss_ulx]
transport = serial_comlynx
protocol_version = danfoss_ulx
port = /dev/ttyUSB0
baudrate = 19200
network = 1
subnet = 0
address = 3
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Danfoss
device_model = UniLynx 3000
```

Several inverters on one bus share a `port` and `baudrate`; add one section per inverter with its own `address` (and `network` / `subnet` if they differ). See [Serial ComLynx](../usage/transports.md#serial-comlynx) for every setting.

---

## 6. What the TLX and SLX Maps Publish

The TLX and SLX maps read module 8, the communication board.

| Group | Values |
| --- | --- |
| Identity (read once per connection) | Product number, serial number, nominal AC power, software package version |
| State | Operation mode (with a table covering codes 0-89), latest event code |
| Energy | Total energy production, energy production today |
| PV inputs 1 and 2 (TLX only for input 2) | Voltage, current, power and energy for each |
| Grid | Voltage and 10 minute mean voltage, current, power, energy today, DC content and frequency for each phase; total power and energy today; mean frequency |
| **Read disabled** | PV input 3 (TLX three-string models: 10k, 12.5k, 15k; not in the SLX map), irradiance, ambient temperature, PV array temperature (these need optional sensors) |

The SLX map has the same rows except PV inputs 2 and 3. Energy is published in kWh, current in A and frequency in Hz. Grid power is the inverter's instantaneous output.

To enable PV input 3 or the sensors, switch their rows from `RD` to `R` in the protocol editor.

---

## 7. UniLynx (ULX)

UniLynx inverters are built from modules that each answer their own parameters, so the `danfoss_ulx` map reads several modules instead of one:

| Module | Meaning |
| --- | --- |
| 1, 2, 3 | DC modules |
| 4 | AC module; its values describe the **whole inverter** |
| 13 | RS485 bridge, which holds the **smoothed values** |
| 14 | Display |

**Smoothed values.** The live measurements (grid voltage, current and frequency, instant power, PV voltage and current) come from the RS485 bridge, module 13. Each is the average of 4 measurements taken 5 seconds apart, so they lag the real value by several seconds. The module 13 rows need bridge software **1.02 or later** (the bridge itself answers from 1.01, the display from 1.02); on older software those rows are skipped quietly while the AC module rows still work. Energy, instant power and the operation mode come from the AC module.

| Group | Values |
| --- | --- |
| Identity (read once per connection) | Product number, serial number, AC module hardware type (power class), software version of the inverter (module 4) and of the RS485 bridge |
| State | Operation mode (4 Standby, 5 Connecting, 6 Grid), modules in use mask, latest event and the module that raised it (needs 1.02) |
| Energy and power | Total energy and energy today (module 4), instant power (module 4), smoothed power |
| Grid | Voltage, current, frequency (module 13, smoothed) |
| PV inputs 1 and 2 | Voltage and current (module 13, smoothed); input 2 is skipped quietly on models with a single PV input |
| **Read disabled** | PV input 3 (models with fewer than three inputs do not have it), per-DC-module power, total energy and energy today (modules 1-3), DC module hardware type and software version, display software version |

UniLynx has **no PV power parameter**, so there is no `pv1_power`; multiply the PV voltage and current if you need it. The per-DC-module rows are read disabled because a UniLynx has between one and three DC modules and the totals of module 4 already cover the inverter; switch the rows for the modules you have from `RD` to `R` in the protocol editor if you want them. Parameters that need a newer software version than yours are skipped quietly.

**Operation mode.** "Off" is not reported: an inverter that is off does not answer at all (see below). **Events** are published as the code with a text from the guide's event table; codes the guide does not list read "Unspecified event".

**Timing and night shutdown.** A UniLynx answers within 100 ms in the worst case (70 ms for a ping). The gap between two bytes inside a message must not exceed **20 ms** (a TripleLynx allows 200 ms); see the troubleshooting table for USB adapters. A UniLynx powers down **completely** at night, and there is then no RS485 at all, so MPG stays disconnected without warnings until sunrise.

**Product, serial number and name.** The product and serial numbers come from Get Node Information (the `0x13` rows). The guide's character parameters for the product number, serial number and inverter name (`3C/01-03`, `46/01-03`, `3C/64-67`) are not read.

---

## 8. How It Works

- Each value is its own request and its own reply (about 60 ms at most for a TLX, 100 ms for a UniLynx), so a full TLX cycle of roughly forty parameters takes **two to three seconds**; a UniLynx cycle is about twenty requests. Use a `read_interval` of 5 seconds or more.
- Parameter values arrive **least significant byte first**; the protocol file sets `byteorder` to `little_endian_byte_swap-DCBA` and no row needs an adjustment.
- The registry map's `register` column is `0xMMIISS.N`: module `MM`, parameter index `II`, sub-index `SS`, and `N` the byte offset within the four value bytes. `0x13` is the Get Node Information message, which carries the product and serial numbers.
- Rows marked `RD` (read disabled) are **not requested** from the inverter.
- **The inverter sleeps at night** and does not answer. That is normal: MPG stays disconnected without warnings and tries again every cycle.
- A parameter the inverter does not support is skipped quietly; the rest of the cycle continues.
- The transport only reads. It never writes to the inverter.

---

## 9. Troubleshooting

| Symptom | Likely cause | Resolution |
| --- | --- | --- |
| Never connects | Wrong `network`, `subnet` or `address` | Check the three parts; remember evcc shows hex |
| Never connects | A and B swapped, or no termination | Swap the wires; terminate both ends with 120 Ω |
| Never connects, at night only | The inverter is asleep (a UniLynx powers down completely) | Normal; it reconnects at sunrise |
| Connects but values are missing | The model does not have that parameter or module | Check the log at debug level; unsupported parameters are skipped |
| UniLynx grid values are missing | RS485 bridge software older than 1.02 | The AC module values (energy, power, mode) still work |
| UniLynx replies are lost or garbled | A USB RS485 adapter delays bytes by more than the 20 ms gap UniLynx allows (unconfirmed) | Try an adapter with a short latency timer setting, or a different adapter |
| Values from a different inverter | Two inverters share the address | Give each inverter a unique node address |
| Occasional gaps in a cycle | Bus noise (a frame failed its checksum) | Check wiring and termination |
| A second master on the bus | evcc or another tool is also polling | Give MPG a different `master_address` |

---

## 10. Verification Status

The framing, checksum and byte stuffing are checked against the worked examples in Danfoss's guide, including its ping, node information and parameter frames and the total-energy example (`00 0E 27 07` reads 120 000 kWh). The TLX parameter table was cross-checked against the guide's appendix C: 43 of the 50 entries in the volschin/Danfoss-TLX-2-HA reference integration match on index, sub-index and data type, and the other seven were left out or handled as described below. The SLX map is the TLX map minus the rows the SLX column marks unsupported, and the UniLynx map is pinned row for row to the ULX column of appendix C by the tests. The transport runs against a simulated inverter through the real serial client. **None of it has been run on a real inverter by the maintainer.**

Unconfirmed: the character formats of the product number, serial number and name parameters (not read); the software version each individual UniLynx row needs (the guide gives 1.02 for the module 13 rows and 1.50 for the name); and whether the 20 ms inter-byte limit matters with USB RS485 adapters.

Two checksums printed in the guide are wrong (the parameter reply repeats the request's, and the node information reply's does not validate); the tests calculate the correct ones.

---

## 11. Not Mapped

- The **hardware type** id on TLX and SLX (not supported on TLX from software 2.10, not supported on SLX), the TLX and SLX **event code table** (it differs per inverter family) and the four logger-style production parameters used by the reference integration (they are not in the guide)
- Any setting or command: the transport is read-only
- A separate FLX map: FLX uses `danfoss_tlx`
- The inverter name and the character parameters of the product and serial number
- The energy production log and irradiation log parameters
- **EtherLynx**, the UDP version of the protocol on the inverter's Ethernet port (the volschin integration uses it). It would need its own transport
- A network scan for the node address (the guide's appendix D describes a broadcast ping to subnet `0xF`, node `0xFF`; evcc runs it at startup and prints the address it finds)

---

## 12. Source Documents

- Danfoss, *ComLynx and EtherLynx User Guide* (L00410320-04_01, 2014), chapters 3 and 4 and appendices B and C
- [volschin/Danfoss-TLX-2-HA](https://github.com/volschin/Danfoss-TLX-2-HA) (parameter table and EtherLynx reference)
- evcc, [Danfoss TripleLynx TLX/TLX+](https://docs.evcc.io/en/meters/danfoss-triplelynx-tlx-tlxplus) (RJ45 wiring, hex node format)
- `classes/transports/serial_hdlc_transport.py`, `classes/transports/serial_comlynx.py`
- `protocols/danfoss/danfoss_tlx.json`, `protocols/danfoss/danfoss_tlx.registry_map.csv`, and the `danfoss_slx` and `danfoss_ulx` equivalents
