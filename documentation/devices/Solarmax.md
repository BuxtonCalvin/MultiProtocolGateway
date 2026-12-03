# SolarMax Inverters - MQTT Integration Guide

> **Supported Models:** SolarMax SMT string inverters (6SMT to 15SMT) and SP series (5000SP) over Modbus TCP (`solarmax`); the older S, P and MT series over the MaxComm protocol (`solarmax_maxcomm`)
> **Protocol:** Modbus TCP over the inverter's Wi-Fi or LAN interface (port 502), or MaxComm over RS485 or TCP port 12345
> **Status:** Both protocols are available in MPG. The maps are built from community reports; the official point list could not be retrieved for Modbus, and MaxComm is not publicly documented, so neither has been confirmed on hardware

---

## Table of Contents

1. [Overview](#1-overview)
   - [MaxComm (S, P and MT series)](#maxcomm-s-p-and-mt-series)
2. [Connection Settings (Modbus TCP)](#2-connection-settings-modbus-tcp)
3. [What the Map Publishes](#3-what-the-map-publishes)
4. [Scaling and Word Order](#4-scaling-and-word-order)
5. [Startup (Static) Registers](#5-startup-static-registers)
6. [MPG Configuration](#6-mpg-configuration)
7. [Verification Status](#7-verification-status)
8. [Troubleshooting](#8-troubleshooting)
9. [Not Mapped](#9-not-mapped)
10. [Source Documents](#10-source-documents)

---

## 1. Overview

SolarMax string inverters have two interfaces. The RS485 port (and, with a network card, TCP port 12345) speaks the proprietary MaxComm (MaxTalk) protocol, and the Wi-Fi/LAN interface of the newer SMT and SP models also serves Modbus TCP. MPG reads both: the `solarmax` protocol uses `modbus_tcp` for the Modbus interface, and `solarmax_maxcomm` reads MaxComm with the `serial_maxcomm` (RS485) or `serial_network_maxcomm` (TCP) transport. Use the Modbus protocol if the inverter has the Wi-Fi/LAN Modbus interface and MaxComm for the older S, P and MT models, which have no Modbus. SolarMax publishes a "Wechselrichter Modbus Datenpunktliste" (2024-07-05) on its downloads page; it lists 27 read registers (4097 to 4123, 4125, 4129 and 4130, 4151 to 4154), and owners report a few more that work.

---

### MaxComm (S, P and MT series)

The older SolarMax inverters (S series 2000S to 6000S, P series, MT series 10MT to 15MT) have no Modbus. Their RS485 port, and the TCP port 12345 of an inverter with a network card, speak MaxComm: the gateway sends a list of three or four letter keys and the inverter answers each with a hexadecimal value.

```ini
[transport.solarmax_s6000]
transport = serial_maxcomm
protocol_version = solarmax_maxcomm
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 15
bridge = transport.mqtt
```

For TCP use `transport = serial_network_maxcomm` with `host` and `port = 12345` (or the port of a serial server on the RS485 bus). The settings are described under [Serial MaxComm](../usage/transports.md#serial-maxcomm-solarmax).

| Value | Keys | Notes |
| --- | --- | --- |
| Grid | `UL1`, `IL1`, `TNF` | Voltage (0.1 V), current (0.01 A) and frequency (0.01 Hz) |
| DC input | `UDC`, `IDC`, `PDC` | Voltage (0.1 V), current (0.01 A) and power (half watts) |
| Power | `PAC`, `PRL`, `PIN` | AC power (half watts), relative output (%) and installed power (half watts) |
| Energy | `KDY`, `KLD`, `KMT`, `KLM`, `KYR`, `KLY`, `KT0` | Today and yesterday (0.1 kWh), month, last month, year, last year and total (kWh) |
| Status | `SYS`, `SYS,1`, `SAL`, `TKK`, `KHR`, `CAC` | Operating status code and table, the second value of `SYS`, alarm bits, temperature, operating hours and start-ups |
| Identity | `ADR`, `TYP`, `SWV`, `BDN` | Address, device type (2000S to 6000S), software version and build number, read once per connection |
| Clock | `DDY`, `DMT`, `DYR`, `THR`, `TMI` | The inverter's clock |

**How it works.** A request is `{FB;<address>;<length>|64:<key>;<key>|<checksum>}`; the address is two hexadecimal digits, the length counts the whole frame and the checksum is the sum of the ASCII codes between the braces. The gateway checks the length and the checksum of every reply, and `ignore_checksum_errors` relaxes both. The keys are sent in batches of `keys_per_query` (16 by default); a key the model does not have is simply missing from the reply.

**Source and licensing.** The manufacturer's MaxComm interface description is licensed and may not be disclosed, so the protocol here comes only from community reverse engineering: the frame format and checksum are checked in the tests against frames published by the Home Assistant, openHAB and python-solarmax communities, and the scales and codes come from those projects. The MT series' second and third phases and DC inputs and the event counters are not mapped because no source documents their scales.

---

## 2. Connection Settings (Modbus TCP)

| Setting | Value |
| --- | --- |
| Transport | Modbus TCP, port 502, unit ID 1 |
| Registers | Holding registers (FC03), read-only |
| Concurrent connections | One at a time is safest; owners report the inverter is touchy with more than one |
| Interface | Wi-Fi or LAN; RS485 is MaxComm and is not used |

---

## 3. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| Grid | 4097, 4098, 4101 | Grid voltage and current (SP list; scale assumed 0.1) and frequency |
| PV inputs | 4107-4119 | String 1 to 3 voltage, current and power (string 3 on the 13SMT and 15SMT) |
| Status | 4124, 4125, 4150 | Temperature, status code, error code |
| Energy | 4129-4136 | Total yield (kWh), total hours, today's yield (Wh) |
| Power | 4151-4157 | Active power, reactive power, maximum power today and power factor |

---

## 4. Scaling and Word Order

- **Powers hold 0.1 W** (the FHEM, Home Assistant and evcc reports agree) and are 32-bit values with the high word at the lower register, so no endian adjustment is needed.
- **Total yield is in whole kWh** and total hours in hours, both 32-bit.
- **Today's yield** is 16-bit and the Home Assistant configuration scales it by 0.001 to kWh, so it is in Wh. The MaxComm value for the same quantity is in 0.1 kWh, so confirm against the display.
- **Grid voltage and current** come from the SP list without a stated scale; 0.1 is assumed, like the DC values.

---

## 5. Startup (Static) Registers

The software version (6672 to 6679, ASCII) is the only static row and is read once per connection. It is reported on the SP series only, so it may read blank on an SMT. The official list documents no other identity registers.

---

## 6. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.solarmax]
transport = modbus_tcp
protocol_version = solarmax
host = 192.168.1.70
port = 502
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = SolarMax
device_model = 13SMT
```

---

## 7. Verification Status

The register meanings and scales come from the FHEM forum thread for the 5000SP, a working Home Assistant configuration for a 13SMT and an evcc discussion for a 10SMT. The official point list could not be read, and an SP owner reports that some registers are shifted relative to the SMT, so compare each value with the display. Nothing has been run against a SolarMax inverter from this repository.

---

## 8. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| Connection refused or timeouts | Wi-Fi/LAN not enabled, or another client is connected | Close other clients (for example the app or a logger) |
| Data stops after some days | The inverter's network stack hangs (reported on a 13SMT) | Restart the inverter |
| Power is 10x too high or low | Scale confusion | The register holds 0.1 W |
| Values look shifted | Model-specific register layout | Report the model and the raw register values |

---

## 9. Not Mapped

- MAX.STORAGE and MAX.STORAGE Ultimate home batteries: they have their own Modbus TCP point list (input registers, low word first, firmware 3.4.4 or later), which is not covered here
- MaxComm phases L2 and L3 and the second and third DC inputs of the MT series, the event counters, and writing to the inverter over MaxComm (the transports only read)
- AC phases L2 and L3 and any registers the official list names but the community reports do not

---

## 10. Source Documents

- SolarMax "Wechselrichter Modbus Datenpunktliste" (2024-07-05), as described in the Home Assistant and Photovoltaikforum threads
- FHEM forum, "Solarmax Wechselrichter der SP Serie (z.B. 5000SP) per Modbus auslesen"
- Home Assistant Community, "SolarMax Inverter Integration" (13SMT configuration)
- evcc discussion #11309 (SMT as a meter)
- `protocols/solarmax/solarmax.json`
- `protocols/solarmax/solarmax.holding_registry_map.csv`
- `protocols/solarmax/solarmax_maxcomm.json`
- `protocols/solarmax/solarmax_maxcomm.holding_registry_map.csv`
- `classes/transports/serial_maxcomm.py`, `serial_network_maxcomm.py` and `serial_maxcomm_base.py`
