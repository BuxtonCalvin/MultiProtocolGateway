# Next Power Victor NM RE - MQTT Integration Guide

> **Supported Models:** Victor NM-ECO-LV 3.6KW Plus, Victor NM-ECO-LV 6.2KW Plus, related Next Power NM ECO models
> **Protocol:** Modbus RTU over serial (the PowMr WIFI-VM register family)
> **Interface:** WiFi communication / RS-232 port (not the RS-485 battery port)
> **Status:** Protocol available in MPG. The map follows two community projects and their captured traffic from PowMr inverters and has **not** been confirmed on a Next Power unit by the maintainer

---

## Table of Contents

1. [Overview](#1-overview)
2. [Supported Models & Protocol Versions](#2-supported-models--protocol-versions)
3. [Hardware Requirements](#3-hardware-requirements)
4. [Port Identification & Wiring](#4-port-identification--wiring)
5. [What the Map Publishes](#5-what-the-map-publishes)
6. [Byte Order and Adjustments](#6-byte-order-and-adjustments)
7. [Changing Settings](#7-changing-settings)
8. [MPG Configuration](#8-mpg-configuration)
9. [Changes From the Earlier Map](#9-changes-from-the-earlier-map)
10. [Troubleshooting](#10-troubleshooting)
11. [Verification Status](#11-verification-status)
12. [Source Documents](#12-source-documents)

---

## 1. Overview

Next Power Victor NM ECO inverters share their register family with the PowMr hybrid inverters that use the WIFI-VM monitoring dongle: the dongle polls the inverter as Modbus slave 5 at 2400 baud and reads registers `4501` and up. MPG's `next_power_victor_nm_re` protocol reads those registers for the working mode, grid and PV input, battery, load, status flags and the current settings, and can write the settings through the matching `50xx` registers.

The user manual identifies a WiFi communication / **RS-232** port and a battery communication / **RS-485** port. The register map is served on the **RS-232 (WiFi dongle) port**. The RS-485 port is for lithium battery (BMS) communication, where the inverter is the master, and carries no telemetry for MPG.

---

## 2. Supported Models & Protocol Versions

| Model | Protocol Version | Baud Rate | Notes |
| --- | --- | --- | --- |
| Victor NM-ECO-LV 3.6KW Plus | `next_power_victor_nm_re` | 2400 | Same register family; verify on your unit |
| Victor NM-ECO-LV 6.2KW Plus | `next_power_victor_nm_re` | 2400 | Listed in MPG tested-device notes |
| PowMr POW-HVM2.4H, HVM3.6M and similar WIFI-VM units | `next_power_victor_nm_re` | 2400 | The map was checked against captures from these |
| Related NM ECO / rebranded units | `next_power_victor_nm_re` | 2400 | Register compatibility likely but unconfirmed |

The same rows are available for PowMr POW-HVM inverters as `powmr_hvm` (see [PowMr.md](PowMr.md)). Some other white-label inverters (the ISolar/EASUN SMG II and Anenji, for example) use a different register set at 9600 baud, covered by `easun_smg_ii` (see [Easun.md](Easun.md)).

---

## 3. Hardware Requirements

The WiFi port uses **RS-232** signaling, so an RS-485 adapter will not work.

**What you need:**

- A USB to RS-232 adapter (or a TTL serial adapter with a MAX3232 level shifter)
- A cable to the inverter's WiFi / RS-232 RJ45 port
- Linux/Raspberry Pi host with an available USB port

The port normally carries the WiFi dongle and is a point-to-point connection, so unplug the dongle while MPG is connected.

---

## 4. Port Identification & Wiring

The NM ECO user manual labels:

| Port | Manual Description | MPG Use |
| --- | --- | --- |
| Wi-Fi communication / RS232 | Monitoring dongle port | **Use this port for MPG** |
| Battery communication / RS485 | Battery/BMS communication port | Do not use; it carries lithium battery communication only |

On PowMr units the RJ45 port is wired as pin 1 inverter TX, pin 2 inverter RX, pin 8 ground, and pin 4 a +12 V supply for the dongle. Pinouts can differ between rebrands, so confirm yours with a meter, and **never connect the +12 V pin to the adapter**.

``` text
Adapter RX   <-  Inverter TX   (pin 1)
Adapter TX   ->  Inverter RX   (pin 2)
Adapter GND  <-> Inverter GND  (pin 8)
```

---

## 5. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| State | `4501`-`4515` | Working mode, grid voltage and frequency, PV voltage and power, battery voltage, SOC and currents, output voltage and frequency, load |
| Diagnostic | `4516`, `4530` | Unidentified flags and the error code (no table of codes is published) |
| Settings | `4535`-`4552` | Settings flags, priorities, frequency, voltages and currents, equalization (read every 6th poll) |
| Status | `4553`-`4555`, `4557` | Operation and power source flags, charger state, temperature |
| Write registers | `5002`-`5033` | Read once at startup (the current setting) and writable |

There are no identity registers in this family (no serial number, firmware or model), so the only startup rows are the write registers. The undocumented registers `5003` and `5011`-`5016` are declared unreadable, so the startup reads skip them.

---

## 6. Byte Order and Adjustments

**Every register is sent low byte first**, the reverse of normal Modbus. The protocol JSON handles it once with `"byteorder": "big_endian_byte_swap-BADC"`, so no row needs an adjustment. Single-register writes are plain big-endian and are not affected.

Other points:

- Voltages and frequencies are in 0.1 units, battery and charge currents are whole amps, and the output voltage setting is whole volts.
- The two status flag registers (`4553`, `4554`) and the settings flag register (`4535`) are published as the names of the bits that are set; bits with no known name are not published.
- **Load power and VA** (`4512`, `4513`): the community configuration calls them watts and VA, but in every captured frame `4512` was the larger one, which is only possible for apparent power. The labels are kept as they were; check them against a known resistive load.
- The temperature (`4557`) is confirmed on the HVM3.6M only, and which sensor it is has not been confirmed.

---

## 7. Changing Settings

The `45xx` setting registers are read-only state. Writes go to the matching `50xx` register: `5017` to `5033` are the state register plus 481 (for example `5017` writes what `4536` shows), and `5002` to `5010` write the settings flags. The write rows are read once per connection, so they show the setting as it was at connect time (the `45xx` row is the live state), and MPG reads a register again before writing it. Only `5017` and `5024` are known to be readable on real hardware; if another one is not, its startup value is simply missing.

Only some writes have been tested on real hardware (alarm, beep on primary source failure, overload bypass, charger source priority, output source priority, maximum charge current and utility charge current, all on a PowMr HVM2.4H). The voltage writes assume the same 0.1 V unit as their read-backs. MPG writes with Modbus function 16 (write multiple registers, even when only one register changes), whereas the WiFi dongle and the ESPHome configurations write with function 6 (write single register). Many devices accept both, but some accept only one, so function 16 on this family is unconfirmed: if a write is refused, that is the first thing to suspect. To write a row, enable its **W** toggle in the scraper's protocol table and set `write_enabled = true` on the transport; see [Managing Write-Back](../usage/protocols.md#managing-write-back-via-the-web-ui).

---

## 8. MPG Configuration

Follow the MultiProtocolGateway Modbus RTU to MQTT configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples#modbus-rtu-to-mqtt>

``` ini
[transport.nextpower]
transport = modbus_rtu
port = /dev/ttyUSB0
baudrate = 2400
address = 5
protocol_version = next_power_victor_nm_re
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Next Power
device_model = Victor NM-ECO-LV 6.2KW Plus
```

At 2400 baud a full read takes a few seconds, so keep `read_interval` at 10 or more. If you use a network bridge, keep the same serial settings on its serial side.

---

## 9. Changes From the Earlier Map

The earlier map used scale factors that could not decode this byte order, and several rows had the wrong meaning. Entities that changed:

| Register | Earlier | Now |
| --- | --- | --- |
| `4505` | Charging settings | `pv_power` (W) |
| `4507` | `battery_state` | `battery_soc` (%) |
| `4508`, `4509` | 0.01 A signed | whole amps, unsigned |
| `4511` | `output_effective_current` | `load_frequency` (0.1 Hz) |
| `4536` | `output_mode` | `charger_source_priority` |
| `4540` | scaled number | 50 Hz / 60 Hz names |
| `4553` | `operation_mode` codes 1, 2, 10, 20, 40 | status flag names |
| `4554` | `bin_flags` (invalid JSON) | `power_source_flags` |
| `4517`-`4529`, `4531`-`4534` | Averages and temperatures copied from another inverter family | **Removed**: the captured values (2400, 230, 500, 10) are ratings and settings, not those quantities |

New rows: `battery_type` (`4539`), `temperature` (`4557`) and the write registers `5002`-`5033`. The writable column on the `45xx` rows was `R/W`, which is not a valid value; they are now `R`.

---

## 10. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No Modbus response | Wrong port, wrong pinout, TX and RX swapped, dongle still attached | Use the WiFi / RS-232 port, check the pinout, swap TX and RX, remove the dongle |
| Timeouts at 9600 baud | Protocol requires 2400 baud | Set `baudrate = 2400` |
| Reads time out with `address = 1` | The slave address is 5 | Set `address = 5` |
| Values look like 7680 or 64008 | Byte order not applied | The protocol sets `byteorder`; do not override it |
| Only battery data appears | Connected to the RS-485 battery port | Use the RS-232 port |
| Garbage values | Rebrand uses a different register map | Compare live registers against `next_power_victor_nm_re.holding_registry_map.csv` |
| Writes do not take effect | Function 16 not accepted, register untested on your firmware, or the read-before-write fails | Check the log, and try the tested writes first |

---

## 11. Verification Status

The map was rebuilt from the `odya/esphome-powmr-hybrid-inverter` register map and configuration and the `leodesigner/powmr_comm` sniffed traffic, and cross-checked against the ISolar/EASUN SMG-RS232 protocol document. Every scale, flag and name was checked against real captured frames from a PowMr inverter, which are also the test fixtures. The Next Power manual only names the ports, and **nothing has been run against a Next Power unit by the maintainer**. The note on each row says where a detail rests on a single source.

---

## 12. Source Documents

- `protocols/next_power/next_power_victor_nm_re.json`
- `protocols/next_power/next_power_victor_nm_re.holding_registry_map.csv`
- `odya/esphome-powmr-hybrid-inverter` (register map, `inverter.yaml`)
- `leodesigner/powmr_comm` (sniffed dongle traffic)
- ISolar/EASUN SMG-RS232 Communication Protocol V1.0.1 (cross-reference)
- Next Power NM ECO Solar Inverter User Manual: <https://manuals.plus/ae/1005008122667693>
