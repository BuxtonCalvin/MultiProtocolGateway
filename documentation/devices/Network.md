# Wi-Fi and Ethernet Batteries (JBD, EG4, PACEEX, JK-PB, Daly, Renogy, Seplos) - MQTT Integration Guide

> **Supported Models:** JBD / Xiaoxiang / Overkill Solar, EG4 LL / LL-S / LifePower4, PACEEX smart BMS, JK (Jikong) BMS including the JK-PB series, Daly smart BMS, Renogy Smart Lithium, Seplos V2
> **Protocols:** `jbd_bms`, `eg4_ll_s`, `paceex_bms`, `jk_bms_4g_gps_serial`, `daly_bms_d2`, `daly_bms_x81`, `renogy_bms`, `seplos_bms_v2`
> **Transports:** `serial_network_jbd`, `_eg4`, `_pace`, `_jk`, `_daly`, `_renogy`, `_seplos` (all built on `serial_network`; EG4, Daly and Renogy share `serial_network_modbus`)
> **Status:** Protocols available in MPG, **read-only**. Tested against a simulated serial server; the tests do not cover a physical module

---

## Table of Contents

1. [Overview](#1-overview)
2. [Supported Devices](#2-supported-devices)
3. [Requirements](#3-requirements)
4. [Settings](#4-settings)
5. [MPG Configuration](#5-mpg-configuration)
6. [How It Works](#6-how-it-works)
7. [What Each Protocol Publishes](#7-what-each-protocol-publishes)
8. [Troubleshooting](#8-troubleshooting)
9. [Not Implemented and Known Limits](#9-not-implemented-and-known-limits)
10. [Writing Another Network Transport](#10-writing-another-network-transport)
11. [Source Documents](#11-source-documents)

---

## 1. Overview

A serial server puts a battery's UART, RS232 or RS485 port on the network: a module with a serial port on one side and a TCP or UDP socket on the other. Examples are the Elfin EW11, USR-TCP232, a Waveshare RS485 to Ethernet gateway, an ESP32 running a serial bridge, or a Wi-Fi or Ethernet module built into the battery.

In **transparent** mode the bytes on the socket are exactly the bytes the battery speaks on the wire. `serial_network` is the base transport for that. It is built on `serial_base`, so it inherits the shared client per device, the per-device lock, startup rows, scheduling and cleanup, and adds the socket side using only Python's standard library.

Each manufacturer speaks its own protocol, so each has a transport of its own on top of `serial_network`.

---

## 2. Supported Devices

| Device | Transport | `protocol_version` | `address` | Map shared with |
| Per-brand guides: [Daly.md](Daly.md), [Renogy.md](Renogy.md), [Seplos.md](Seplos.md).

--- | --- | --- | --- | --- |
| Daly smart BMS, newer boards | `serial_network_daly` | `daly_bms_x81` | none | `serial_bluetooth_daly` |
| Daly smart BMS, older boards | `serial_network_daly` | `daly_bms_d2` | none | `serial_bluetooth_daly` |
| EG4 LL, LL-S and LifePower4 | `serial_network_eg4` | `eg4_ll_s` | Modbus unit id `1` to `247` | `modbus_eg4_ll_s_rtu`, `serial_bluetooth_eg4` |
| JBD / Xiaoxiang / Overkill Solar and other JBD white-labels | `serial_network_jbd` | `jbd_bms` | none | `serial_jbd`, `serial_bluetooth_jbd` |
| JK (Jikong) BMS, JK-B / JK-BD and JK-PB (UART protocol `000`) | `serial_network_jk` | `jk_bms_4g_gps_serial` | terminal number | `serial_jk` |
| PACEEX smart BMS | `serial_network_pace` | `paceex_bms` | none | `serial_bluetooth_pace` |
| Renogy Smart Lithium | `serial_network_renogy` | `renogy_bms` | none | `serial_bluetooth_renogy` |
| Seplos V2 BMS (`BP02` to `BP29`) | `serial_network_seplos` | `seplos_bms_v2` | none | `serial_bluetooth_seplos` |

`paceex_bms` is not the Modbus protocol of the PACE RS485 batteries (see [PACE.md](PACE.md)). JK-PB units set to a Modbus protocol are not read here (see [JK.md](JK.md)).

The protocol files are reused, so a protocol file's own `transport` value names a serial or Bluetooth transport. A config section names the network transport itself, as in the examples below.

LiTime and ANT batteries have Bluetooth transports only (see [Bluetooth.md](Bluetooth.md)).

---

## 3. Requirements

- **A serial server in transparent mode** (also called raw, TCP server or "none" protocol). A module set to convert to Modbus TCP is not transparent: read it with [`modbus_tcp`](../usage/transports.md#modbus-tcp) instead.
- **The serial settings set on the module.** Baud rate, parity and stop bits are configured on the serial server and must match the battery. JBD uses 9600 and JK's `000` protocol uses 115200; for the others, check the battery's manual.
- **The right port on the battery.** Wire the module to the port that speaks the protocol in the table above. Many batteries also have CAN or inverter-communication ports that look the same.
- **One client per module.** Most serial servers accept one TCP client at a time, so close any vendor tool or monitoring app before starting MPG.
- **A fixed IP address** for the module (a DHCP reservation or a static address).

---

## 4. Settings

| Setting | Default | Meaning |
| --- | --- | --- |
| `host` | none (required) | IP address or hostname of the serial server |
| `port` | `8899` | TCP or UDP port of the serial server. A common factory default, not a standard |
| `network_protocol` | `tcp` | `tcp`, or `udp` for a module that exchanges datagrams |
| `timeout` | `5.0` | Seconds a response may take |
| `connect_timeout` | `10.0` | Seconds to allow for opening the connection |
| `address` | `0` | EG4: the Modbus unit id, `1` to `247` (the pack answers on `1`, so set it). JK: the terminal number. Not used by the others |

There is no `baudrate` setting. Common settings (`read_interval`, `bridge`, `variable_mask`, `variable_screen`, ...) are as for any transport. A module that is off the network when MPG starts is simply tried again on every cycle.

---

## 5. MPG Configuration

``` ini
[transport.jbd_battery]
transport = serial_network_jbd
protocol_version = jbd_bms
host = 192.168.1.50
port = 8899
read_interval = 15
bridge = transport.mqtt
device_manufacturer = JBD
device_model = Smart BMS

[transport.eg4_battery]
transport = serial_network_eg4
protocol_version = eg4_ll_s
host = 192.168.1.51
address = 1
read_interval = 15
bridge = transport.mqtt
device_manufacturer = EG4
device_model = LL-S

[transport.pace_battery]
transport = serial_network_pace
protocol_version = paceex_bms
host = 192.168.1.52
read_interval = 15
bridge = transport.mqtt

[transport.jk_battery]
transport = serial_network_jk
protocol_version = jk_bms_4g_gps_serial
host = 192.168.1.53
address = 0
read_interval = 15
bridge = transport.mqtt
device_manufacturer = JK
device_model = JK-PB2A16S20P

[transport.daly_battery]
transport = serial_network_daly
protocol_version = daly_bms_d2        ; or daly_bms_x81 for the newer boards
host = 192.168.1.54
read_interval = 15
bridge = transport.mqtt

[transport.renogy_battery]
transport = serial_network_renogy
protocol_version = renogy_bms
host = 192.168.1.55
read_interval = 15
bridge = transport.mqtt

[transport.seplos_battery]
transport = serial_network_seplos
protocol_version = seplos_bms_v2
host = 192.168.1.56
read_interval = 15
bridge = transport.mqtt
```

Several sections may use one serial server if they use the same transport and `network_protocol`; they then share one connection. This is how several EG4 packs on one RS485 bus are read, each section with its own `address`.

---

## 6. How It Works

- **Connection.** The transport opens a TCP connection (or a UDP socket) on the first read. A failed attempt is logged and retried on the next cycle. A connection the module closed while idle is noticed before the next request and reopened. Startup rows are read again after a reconnect.
- **Frames.** A TCP stream arrives in slices of any size. Each protocol has a frame finder that joins them by the frame's own length and check bytes and skips noise.
- **Requests.** Anything received before a request is discarded, so a stale reply is never mistaken for the answer.

Per protocol:

| Transport | Requests per cycle | Notes |
| --- | --- | --- |
| `serial_network_jbd` | `0x03` (pack), `0x04` (cells); hardware version and configuration once | Same frames as `serial_jbd`. To read the configuration it enters factory mode and exits again |
| `serial_network_eg4` | Modbus read of registers 0 to 38; registers 105 to 150 once | Modbus RTU frames, CRC included |
| `serial_network_pace` | `0x0A00` stack, `0x0A01` pack, `0x0A02` cells, `0x0A03` balance; versions and serial number once | `9A ... 9D` frames, CRC-16 |
| `serial_network_jk` | one read-all request (`0x06`) | `4E 57` frames with a 16-bit sum checksum |
| `serial_network_daly` | D2: registers 0 to 61 and 62 to 70, versions once; X81: 0 to 63 and 65 to 126, versions and serial number once | Modbus RTU; D2 uses unit `0xD2`; X81 asks `0x81` and is answered from `0x51` |
| `serial_network_renogy` | registers 5042 to 5048, 5000 to 5033, 5100 to 5107; serial number, name and firmware once | Modbus RTU on unit `0x30` |
| `serial_network_seplos` | one request (`0x61`, telemetry of one pack) | `7E ... 0D` frames with CRC-16/XMODEM; fixed blocks are built for the map |

---

## 7. What Each Protocol Publishes

A network transport publishes what the map it shares publishes: see [JBD.md](JBD.md), [EG4.md](EG4.md), [JK.md](JK.md), and [section 7 of the Bluetooth guide](Bluetooth.md#7-what-each-protocol-publishes) for PACEEX, Daly and Renogy.

- **Cells and sensors** the battery does not have are dropped.
- **JK** current is published as positive when charging, and temperatures below zero are converted from the protocol's offset form.
- **Seplos** publishes up to 16 cell voltages and 8 temperature sensors (the last two are ambient and MOSFET), followed by the pack values.

---

## 8. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| "Cannot reach network device ..." | Wrong `host` or `port`, module off the network, or another client holds the socket | Ping the module; check its TCP server port; close other apps |
| "closed the connection" | The module dropped the link, often because of an idle timeout or a second client | Check the module's timeout and client limit |
| Connects, but every read times out | Wrong baud rate, A/B wires swapped, wrong battery port, or wrong protocol | Check the module's serial settings and wiring; confirm the transport in section 2 |
| "checksum error" in the log | Noise on the serial side, or a module that is not transparent | Shorten the cable; set the module to transparent mode |
| EG4 does not answer | `address` left at `0`, or not the pack's unit id | Set `address` to the pack's id (usually `1`) |
| Daly does not answer | The board is the other variant | Switch between `daly_bms_d2` and `daly_bms_x81` |
| JK-PB does not answer | UART protocol is not `000` | Change it on the BMS, or use the Modbus map in [JK.md](JK.md) |
| "uses different frames than the section that connected" | Two sections with different transports point at one `host` and `port` | Give each battery type its own serial server |

---

## 9. Not Implemented and Known Limits

- **Read-only.** MPG changes no battery settings. (JBD factory mode, used to read the configuration, is entered and exited with commands.)
- **Gateway connects out.** A serial server set up to connect to the gateway (TCP client mode) is not supported.
- **One client.** Most modules cannot serve MPG and a vendor tool at the same time.
- **PACEEX** reads battery 1's pack, cell and balance data.
- **Daly variants.** Choose `daly_bms_d2` or `daly_bms_x81` yourself. Fault codes are published as numbers.
- **Renogy.** Alarm bits are not decoded.
- **Seplos.** Only the V2 boards are covered, not V3. MOSFET states, alarms, protection settings, the pack count and the model are not decoded.
- **EG4.** Protection settings are outside the two register windows and are not read.

---

## 10. Writing Another Network Transport

Subclass `serial_network` (or `serial_network_modbus` for Modbus RTU), declare `transport_type = "scraper"`, and implement `extract_frame()` (a static method that joins stream slices into whole frames), `build_frame()`, `decode_frame()` and `_read_command()`, as in `serial_network_pace.py`. Then add an entry to `classes/WebServer/transport_defaults.json` that extends `_network_base`, a protocol file and map under `protocols/`, and tests: `pytests/network_support.py` provides a fake serial server. See [Writing a New Serial Transport](../usage/transports.md#writing-a-new-serial-transport).

---

## 11. Source Documents

- [Serial Network](../usage/transports.md#serial-network) in the transports guide
- `classes/transports/serial_network.py`, `serial_network_modbus.py`, `serial_network_jbd.py`, `serial_network_eg4.py`, `serial_network_pace.py`, `serial_network_jk.py`, `serial_network_daly.py`, `serial_network_renogy.py`, `serial_network_seplos.py`
- `pytests/test_serial_network*.py`, `pytests/network_support.py`
- Protocol sources are listed in [Bluetooth.md](Bluetooth.md#11-source-documents), [JBD.md](JBD.md) and [JK.md](JK.md)
