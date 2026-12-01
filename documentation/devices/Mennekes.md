# Mennekes AMTRON Wallboxes - MQTT Integration Guide

> **Supported Models:** MENNEKES AMTRON 4You 300, Compact 2.0s, Start 2.0s (RS485), AMTRON Xtra and Premium (HCC3, Modbus TCP), and AMTRON Charge Control, Professional, Twincharge and AMEDIO (ECU, Modbus TCP)
> **Protocols:** `mennekes_amtron` (Modbus RTU), `mennekes_amtron_hcc3` (Modbus TCP), `mennekes_amtron_charge_control` (Modbus TCP)
> **Status:** Protocols available in MPG. The maps follow the manufacturer's documents and public integrations and have **not** been confirmed on hardware by the maintainer

---

## Table of Contents

1. [Choosing the Protocol](#1-choosing-the-protocol)
2. [Important: Heartbeats, Connections and Control](#2-important-heartbeats-connections-and-control)
3. [AMTRON 4You 300, Compact 2.0s, Start 2.0s (Modbus RTU)](#3-amtron-4you-300-compact-20s-start-20s-modbus-rtu)
4. [AMTRON Xtra and Premium (HCC3, Modbus TCP)](#4-amtron-xtra-and-premium-hcc3-modbus-tcp)
5. [AMTRON Charge Control, Professional, Twincharge, AMEDIO (ECU, Modbus TCP)](#5-amtron-charge-control-professional-twincharge-amedio-ecu-modbus-tcp)
6. [MPG Configuration](#6-mpg-configuration)
7. [Troubleshooting](#7-troubleshooting)
8. [Verification Status](#8-verification-status)
9. [Source Documents](#9-source-documents)

---

## 1. Choosing the Protocol

| Wallbox | Protocol | Transport | Port, unit ID |
| --- | --- | --- | --- |
| AMTRON 4You 300 / 310, Compact 2.0s, Start 2.0s | `mennekes_amtron` | `modbus_rtu` | RS485, 57600 baud 8N2, address 50 |
| AMTRON Xtra, Premium (HCC3 controller) | `mennekes_amtron_hcc3` | `modbus_tcp` | 502, unit 255 |
| AMTRON Charge Control, Professional, Twincharge, AMEDIO Professional (ECU controller) | `mennekes_amtron_charge_control` | `modbus_tcp` | 502, unit 255 (503 for a second charging point) |

The three register sets are **not interchangeable**: addresses, word order, function codes and control mechanisms all differ. The AMTRON 4You 500 and 4Business 700 are reported to use the ECU set, but this has not been checked against a unit.

---

## 2. Important: Heartbeats, Connections and Control

- **RTU family:** charging under external control needs `21930` written to `0x0D00` at least every 10 seconds. MPG cannot send a heartbeat on a timer, so without another master the wallbox raises error 200 and stops. Use MPG for monitoring and keep an energy manager (evcc, Home Assistant) as the controller.
- **HCC3 and ECU (Modbus TCP):** the wallbox accepts **one** TCP connection at a time and has no keepalive. The HCC3 closes every connection after 30 seconds, so MPG reconnects regularly and reads its startup rows again after each reconnect. Do not run another Modbus master (evcc, Home Assistant) against the same wallbox at the same time.
- **HCC3 polling load:** community reports describe the wallbox's WiFi module becoming unstable under heavy polling. The map reads each type in a single request; use an Ethernet connection where you can and a `read_interval` of 30 seconds or more.
- **Another writer:** the Mennekes Charge app can change some values too, and the wallbox accepts the last write from either.

To write a row, enable its **W** toggle in the scraper's protocol table and set `write_enabled = true` on the transport; see [Managing Write-Back](../usage/protocols.md#managing-write-back-via-the-web-ui).

---

## 3. AMTRON 4You 300, Compact 2.0s, Start 2.0s (Modbus RTU)

Protocol `mennekes_amtron`, 51 holding-register rows. It tracks register layout **v01.03** (specification revision 2.5).

| Setting | Value |
| --- | --- |
| Baud | 57600 (the protocol stub's 9600 was changed to the vendor default) |
| Frame | 8 data bits, no parity, **2 stop bits** (set `stopbits = 2` on the transport) |
| Slave address | 50 by default (10 to 50) |
| Wallbox DIP switches | Satellite/slave with Modbus RTU on (bank S1: 4 ON, 5 ON, 7 OFF) |
| Function codes | 03 / 04 to read, 06 / 16 to write |
| Byte and word order | Big endian, high word first |

**What it publishes:** identity (`0x0000`-`0x0022`), status (`0x0100`-`0x0114`), settings (`0x0300`-`0x0314`, every 60th poll), the charging current limit (`0x0302`), per-phase current, voltage and power (`0x0500`-`0x0513`), temperature (`0x0900`), the session (`0x0B00`-`0x0B06`), functions (`0x0D00`-`0x0D19`), errors (`0x0E00`-`0x0E02`) and statistics (`0x1000`-`0x1003`).

**Startup rows:** layout version, firmware version, serial number and article number.

**Adjustments:** none. Measurements are IEEE floats and counters are 32-bit integers, high word first.

**Register layouts:** several registers exist only on layouts v01.01 to v01.03 (serial number, article number, CP state, signaled current, temperature, most settings, total energy). Read `modbus_layout_version` to see yours; on an older layout, disable the newer rows in the protocol editor. Register failure tracking also switches off a failing range after five failed reads.

**Control rows:**

| Register | Use |
| --- | --- |
| `0x0302` charging current (A) | `0` means no limitation. `0.01` to `5.99` is invalid and signals 0 A, the documented way to pause. `6` and above is a real limit. Change it no faster than every 5 seconds. Written as a 32-bit float with function 16 |
| `0x0D05` charging release | `1` allows charging, `0` prevents it |
| `0x0D06` lock EVSE | `1` locks the station against charging |
| `0x0D04` requested phases | `0` all available, `1` single phase; needs `phase_options_hw` = 2 |
| `0x0D03` solar charging mode | Drives the display and solar LEDs only |
| `0x0D00` heartbeat | Write `21930` (write-only) |
| `0x0D19` system restart | Write `187`; only while idle (write-only) |

The manufacturer recommends keeping pauses, resumes and phase switches more than five minutes apart.

---

## 4. AMTRON Xtra and Premium (HCC3, Modbus TCP)

Protocol `mennekes_amtron_hcc3`, with four maps: 27 input registers (FC04), 2 holding registers (FC03), 20 discrete inputs (FC02) and 1 coil (FC01/FC05).

| Setting | Value |
| --- | --- |
| Port, unit ID | 502, `0xFF` (255) |
| Software | 1.13 or newer, with the Modbus TCP server enabled in the service interface (`http://<wallbox>:25000/`, installation PIN) |
| Operation mode | The server is **off** in the Energy Manager and SCU modes |
| Connections | 1; closed by the wallbox after 30 seconds; no keepalive |
| 32-bit values | **Low word first** (`Reg_Low` at the lower address) |

**What it publishes:** temperatures, CP and PP state, error code, state, operation mode, connector type, phases, rated and installation current, serial number, session energy and power, the wallbox name, two tariffs, planned current and power (input `0x0300`-`0x0328`); the current limit and a charge command (holding `0x0400`-`0x0401`); 20 hardware and configuration flags (discrete `0x0200`-`0x0213`); and a reboot coil (`0x0108`).

**Startup rows:** serial number, connector type and number of phases (input), and the installed-hardware flags `0x0206`-`0x020A` (discrete). Rated and installation current, the name and the tariffs are read every 60th poll, and the planned values every 6th.

**Adjustments:** the three 32-bit values (serial number, session energy, actual power) carry `{"Register_Endian": "little_endian-CDAB"}` for the low-word-first order. The wallbox name carries `{"Register_Endian": "big_endian_byte_swap-BADC"}` because its first character sits in the low byte of each register. The tariff prices use a `0.1ct/kWh` unit multiplier (the register holds tenths of a eurocent).

**Reading all at once:** `batch_size` is 64 so the 41 input registers go out in one request, which keeps the load on the wallbox low.

**Control rows:**

| Register | Use |
| --- | --- |
| `0x0400` customer current limitation (A) | `0` or `6` to `32`, kept within the rated and installation currents. evcc writes `0` to stop charging |
| `0x0401` change charge state | `1` pause, `2` continue, `3` terminate, `4` start without a UID. Always reads 0, so it is write-only |
| coil `0x0108` reboot | Write `1` to reboot. Always reads 0, so it is write-only |

Actual power is derived from the delivered energy, overshoots and is poorly damped, and is present only when a meter is installed.

---

## 5. AMTRON Charge Control, Professional, Twincharge, AMEDIO (ECU, Modbus TCP)

Protocol `mennekes_amtron_charge_control`, 29 holding-register rows. The same controller sits inside a long list of other brands' wallboxes, but only the Mennekes models are claimed here.

| Setting | Value |
| --- | --- |
| Port, unit ID | 502, 255; a two-outlet station serves its second point on port 503 |
| Function codes | **03 only** (real units reject 04), 06 / 16 to write |
| Byte and word order | Big endian, high word first |
| Wallbox settings | Modbus TCP server on (load management), register address set **Mennekes**, Modbus Slave Allow Start/Stop Transaction on |
| Firmware | 5.12 or newer; 5.22 or newer recommended |

At least one report says the documented Mennekes register set answered only with errors on a Charge Control and worked after switching to the TQ-DM100 set in the wallbox's load-management page; if reads fail outright, check that setting first.

**What it publishes:** firmware, OCPP status, the error bitmap, protocol version and model, CP and relay state, meter energy, power, current and voltage, session energy, signaled current, and the HEMS current limit.

**Startup rows:** firmware version, Modbus protocol version and charge point model.

**Adjustments:** the error pair (`111`-`112`) carries `{"Register_Endian": "little_endian_byte_swap-DCBA"}` because the vendor defines it as word-swapped and byte-swapped. Its bits 0 to 21 are named in `error_flags`; the reserved pairs `105`-`110` are not mapped. The per-phase currents are milliamperes, so they use a `0.001A` multiplier. The firmware version is four ASCII characters (`0.91` is stored as `0x302E3931`).

**Not available values:** a 32-bit meter value of `0xFFFFFFFF` (any value with the top bit set) means no meter, and appears briefly during a restart. It is published as the raw number; do not use such a reading for energy statistics.

**Optional rows, off by default (`RD`):** phase 2 and 3 power, current and voltage, the IdTag and EVCCID (they need Allow UID Disclose), vehicle battery state, the 0.1 A current limit, the HEMS power limit (units with phase switching) and the present state of charge (4You and 4Business firmware). Enable the ones your unit serves in the protocol editor; set the two limits to `RW` to write them.

**Control rows:** `1000` HEMS current limit (`0` pauses, `6` to `32` A). Raising it alone resumes an existing session. Starting a new session needs authorization, which the vendor describes as writing an OCPP IdTag to registers `1110`-`1119` with free charging enabled; that write is **not mapped**.

---

## 6. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.amtron_rtu]
transport = modbus_rtu
protocol_version = mennekes_amtron
port = /dev/ttyUSB0
baudrate = 57600
stopbits = 2
address = 50
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Mennekes
device_model = AMTRON Compact 2.0s

[transport.amtron_xtra]
transport = modbus_tcp
protocol_version = mennekes_amtron_hcc3
host = 192.168.1.60
port = 502
address = 255
read_interval = 30
bridge = transport.mqtt
device_manufacturer = Mennekes
device_model = AMTRON Xtra

[transport.amtron_cc]
transport = modbus_tcp
protocol_version = mennekes_amtron_charge_control
host = 192.168.1.61
port = 502
address = 255
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Mennekes
device_model = AMTRON Charge Control
```

---

## 7. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| RTU: no response | Wrong baud, stop bits or address, A/B reversed, Modbus RTU off | Use 57600 baud, 8N2 and address 50; swap A and B; check the DIP switches |
| RTU: some rows never update | Older register layout | Read `modbus_layout_version`; disable rows newer than your layout |
| RTU: error 200 and charging stops | No heartbeat | Send it from your energy manager; see section 2 |
| HCC3: connection refused or times out | Modbus TCP server off, Energy Manager or SCU mode, or another client connected | Enable the server in the service interface, check the mode, close other clients |
| HCC3: repeated reconnect messages | The wallbox closes each connection after 30 seconds | Expected; MPG reconnects |
| HCC3: wallbox WiFi drops | Heavy polling | Use Ethernet, raise `read_interval` |
| HCC3: serial number or energy looks scrambled | Word order | Rows carry `little_endian-CDAB`; remove it only if your firmware differs |
| ECU: every read fails | Register address set | Set the wallbox's register set to Mennekes (or try TQ-DM100) |
| ECU: energy shows 4294967295 | The meter is not present | Ignore it; no meter data |
| Charging current or release keeps changing | Two systems writing | Let only one system write the control registers |

---

## 8. Verification Status

- **RTU:** the addresses, types and enums come from the register list of the `memphi2/ha-mennekes-amtron` integration, which restates specification revision 2.5, and match the evcc `mennekes-compact` driver.
- **HCC3:** read from the manufacturer's own description (v01, 2021-06-25), and cross-checked against the evcc `mennekes-hcc3` driver and the `mfaust78/AmtronXtraModbus` configuration.
- **ECU:** built from the `TenOfNine/Mennekes-HA-Integration` register list (specification revision 1.07) and the Bender-family table derived from evcc. The vendor PDF was not available. Rows found in only one source say so in their notes.

The vendor PDF for the RTU and ECU families could not be read here, and **nothing has been run against a wallbox by the maintainer**.

---

## 9. Source Documents

- MENNEKES, Description: access to AMTRON with HCC3 via MODBUS-TCP, v01, 2021-06-25
- MENNEKES, Modbus RTU Specification for the AMTRON 4You 300 / Compact 2.0s / Start 2.0s, revision 2.5
- MENNEKES, ECU-BRx and ECU-BBx Modbus TCP Server Specification, revision 1.07 (as restated in the community integration)
- `memphi2/ha-mennekes-amtron`, `TenOfNine/Mennekes-HA-Integration`, `mfaust78/AmtronXtraModbus`
- evcc `mennekes-compact`, `mennekes-hcc3` and `bender` charger drivers and templates
- `protocols/mennekes/` (all three protocols)
