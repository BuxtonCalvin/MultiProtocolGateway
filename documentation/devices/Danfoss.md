# Danfoss TLX Inverters (ComLynx) - MQTT Integration Guide

> **Supported Models:** Danfoss TripleLynx TLX, TLX Pro and TLX Pro+ solar inverters (`danfoss_tlx`)
> **Protocol:** Danfoss ComLynx over RS485. **This is not Modbus.**
> **Transport:** `serial_comlynx`
> **Status:** Transport and protocol available in MPG. Tested against Danfoss's published frames and a simulated inverter; **not yet run against a real inverter**

---

## Table of Contents

1. [Overview](#1-overview)
2. [Hardware and Wiring](#2-hardware-and-wiring)
3. [Addressing](#3-addressing)
4. [MPG Configuration](#4-mpg-configuration)
5. [What the Map Publishes](#5-what-the-map-publishes)
6. [How It Works](#6-how-it-works)
7. [Troubleshooting](#7-troubleshooting)
8. [Verification Status](#8-verification-status)
9. [Not Mapped](#9-not-mapped)
10. [Source Documents](#10-source-documents)

---

## 1. Overview

Danfoss TLX inverters speak **ComLynx**, Danfoss's own RS485 protocol, not Modbus. A master asks for one parameter at a time and the inverter answers with that parameter, so MPG reads the inverter with a dedicated transport, `serial_comlynx`, instead of one of the Modbus transports. It is built on a new HDLC framing family, `serial_hdlc_transport`, in the same way `serial_pylon` is built on `serial_frame_transport`.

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

## 4. MPG Configuration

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

Several inverters on one bus share a `port` and `baudrate`; add one section per inverter with its own `address` (and `network` / `subnet` if they differ). See [Serial ComLynx](../usage/transports.md#serial-comlynx) for every setting.

---

## 5. What the Map Publishes

The map reads module 8, the TLX communication board.

| Group | Values |
| --- | --- |
| Identity (read once per connection) | Product number, serial number, nominal AC power, software package version |
| State | Operation mode (with a table covering codes 0-89), latest event code |
| Energy | Total energy production, energy production today |
| PV inputs 1 and 2 | Voltage, current, power and energy for each |
| Grid | Voltage and 10 minute mean voltage, current, power, energy today, DC content and frequency for each phase; total power and energy today; mean frequency |
| **Read disabled** | PV input 3 (three-string models: TLX 10k, 12.5k, 15k), irradiance, ambient temperature, PV array temperature (these need optional sensors) |

Energy is published in kWh, current in A and frequency in Hz. Grid power is the inverter's instantaneous output.

To enable PV input 3 or the sensors, switch their rows from `RD` to `R` in the protocol editor.

---

## 6. How It Works

- Each value is its own request and its own reply (about 60 ms at most), so a full cycle of roughly forty parameters takes **two to three seconds**. Use a `read_interval` of 5 seconds or more.
- Parameter values arrive **least significant byte first**; the protocol file sets `byteorder` to `little_endian_byte_swap-DCBA` and no row needs an adjustment.
- The registry map's `register` column is `0xMMIISS.N`: module `MM`, parameter index `II`, sub-index `SS`, and `N` the byte offset within the four value bytes. `0x13` is the Get Node Information message, which carries the product and serial numbers.
- **The inverter sleeps at night** and does not answer. That is normal: MPG stays disconnected without warnings and tries again every cycle.
- A parameter the inverter does not support is skipped quietly; the rest of the cycle continues.
- The transport only reads. It never writes to the inverter.

---

## 7. Troubleshooting

| Symptom | Likely cause | Resolution |
| --- | --- | --- |
| Never connects | Wrong `network`, `subnet` or `address` | Check the three parts; remember evcc shows hex |
| Never connects | A and B swapped, or no termination | Swap the wires; terminate both ends with 120 Ω |
| Never connects, at night only | The inverter is asleep | Normal; it reconnects at sunrise |
| Connects but values are missing | The model does not have that parameter or module | Check the log at debug level; unsupported parameters are skipped |
| Values from a different inverter | Two inverters share the address | Give each inverter a unique node address |
| Occasional gaps in a cycle | Bus noise (a frame failed its checksum) | Check wiring and termination |
| A second master on the bus | evcc or another tool is also polling | Give MPG a different `master_address` |

---

## 8. Verification Status

The framing, checksum and byte stuffing are checked against the worked examples in Danfoss's guide, including its ping, node information and parameter frames and the total-energy example (`00 0E 27 07` reads 120 000 kWh). The parameter table was cross-checked against the guide's appendix C: 43 of the 50 entries in the volschin/Danfoss-TLX-2-HA reference integration match on index, sub-index and data type, and the other seven were left out or handled as described below. The transport runs against a simulated inverter through the real serial client. **It has not been run on a real inverter by the maintainer.**

Two checksums printed in the guide are wrong (the parameter reply repeats the request's, and the node information reply's does not validate); the tests calculate the correct ones.

---

## 9. Not Mapped

- The **hardware type** id (not supported on TLX from software 2.10), the **event code table** (it differs per inverter family) and the four logger-style production parameters used by the reference integration (they are not in the guide)
- Any setting or command: the transport is read-only
- UniLynx, FLX, ULX and SLX parameter tables, which use other module numbers
- **EtherLynx**, the UDP version of the protocol on the inverter's Ethernet port (the volschin integration uses it). It would need its own transport
- A network scan for the node address

---

## 10. Source Documents

- Danfoss, *ComLynx and EtherLynx User Guide* (L00410320-04_01, 2014), chapters 3 and 4 and appendices B and C
- [volschin/Danfoss-TLX-2-HA](https://github.com/volschin/Danfoss-TLX-2-HA) (parameter table and EtherLynx reference)
- evcc, [Danfoss TripleLynx TLX/TLX+](https://docs.evcc.io/en/meters/danfoss-triplelynx-tlx-tlxplus) (RJ45 wiring, hex node format)
- `classes/transports/serial_hdlc_transport.py`, `classes/transports/serial_comlynx.py`
- `protocols/danfoss/danfoss_tlx.json`, `protocols/danfoss/danfoss_tlx.registry_map.csv`
