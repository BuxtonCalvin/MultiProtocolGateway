# PowMr Hybrid Inverter - MQTT Integration Guide

> **Supported Models:** PowMr POW-SunSmart and related off-grid / hybrid inverters built on SRNE hardware (single-phase, and the three-phase 12KL3 variant for L2 / L3 values)
> **Protocols:** `powmr` (SRNE-style, Modbus RTU over RS485) and `powmr_hvm` (POW-HVM units on the WIFI-VM dongle, Modbus RTU over RS-232, see [section 12](#12-powmr-pow-hvm-wifi-vm-inverters-powmr_hvm))
> **Interface:** RS485 (RJ45) port on the inverter for `powmr`; the WiFi dongle (RS-232) port for `powmr_hvm`
> **Status:** Protocols available in MPG. The `powmr` map is a small curated map with several unverified scalings; the `powmr_hvm` map was checked against captured inverter traffic but not run on hardware by the maintainer
> PowMr inverters use the **SRNE register layout** (0x0100 battery SOC, 0xE204 output priority). For the full SRNE register set, see [SRNE.md](SRNE.md). Sunmart uses an identical map; see [Sunmart.md](Sunmart.md).

---

## Table of Contents

1. [Overview](#1-overview)
2. [Supported Models & Protocol Versions](#2-supported-models--protocol-versions)
3. [Hardware Requirements](#3-hardware-requirements)
4. [Port Identification & Wiring](#4-port-identification--wiring)
5. [Serial Settings](#5-serial-settings)
6. [What the Map Publishes](#6-what-the-map-publishes)
7. [Writable Registers](#7-writable-registers)
8. [Scaling Caveats](#8-scaling-caveats)
9. [MPG Configuration](#9-mpg-configuration)
10. [Troubleshooting](#10-troubleshooting)
11. [Source Documents](#11-source-documents)
12. [PowMr POW-HVM (WIFI-VM) Inverters (`powmr_hvm`)](#12-powmr-pow-hvm-wifi-vm-inverters-powmr_hvm)

---

## 1. Overview

PowMr sells rebadged SRNE-platform inverters. The `powmr` protocol is a 49-row subset of the SRNE map chosen for Home Assistant use (the register notes mention select and text-sensor entities). It reads telemetry and a few settings, and can change three of them. Everything is a holding register (function code 03).

The protocol JSON sets no `transport`, `baud` or `batch_size`, so set the transport, baud rate and address in your own configuration.

---

## 2. Supported Models & Protocol Versions

| Model | Protocol Version | Notes |
| --- | --- | --- |
| PowMr POW-SunSmart (single phase) | `powmr` | Rows for L1 and PV1 / PV2 |
| PowMr POW-SunSmart 12KL3 (three phase) | `powmr` | L2 / L3 rows are included (the community integration this map derives from targets this model) |
| PowMr POW-HVM1.5H-12V, 2.0H-12V, 2.4H-24V, 3.2H-24V, 10.2M with the WIFI-VM dongle | `powmr_hvm` | Different register set at 2400 baud; see [section 12](#12-powmr-pow-hvm-wifi-vm-inverters-powmr_hvm) |
| PowMr POW-HPM families | `powmr` | Not confirmed; port type varies, see section 4 |
| Other SRNE-platform brands | `srne_v1.7`, `srne_2021_v1.96`, `srne_v3.9` | See [SRNE.md](SRNE.md) |

---

## 3. Hardware Requirements

- USB to RS485 adapter (an isolated adapter is recommended) or an RS485 to Ethernet bridge
- A cable or RJ45 breakout for the inverter's communication port
- Linux/Raspberry Pi host

---

## 4. Port Identification & Wiring

The communication port differs between PowMr models, and community reports disagree:

- Some models have a true RS485 port on an RJ45 jack. Reports place A and B on different pins (pins 5/6 on one model and 7/8 on another), so there is no single PowMr pinout.
- Some RJ45 ports carry **RS232**, not RS485. An RS485 adapter will not work on those.
- For comparison, the SRNE ABP family documented by SolarAssistant uses pin 2 for ground, pin 7 for A and pin 8 for B.

**Check your model's manual or the label next to the port before wiring**, and try swapping A and B if there is no response.

---

## 5. Serial Settings

| Setting | Value |
| --- | --- |
| Baud | 9600 (SRNE default) |
| Data / parity / stop | 8N1 is the SRNE default; one forum user reports parity E on their unit |
| Slave address | 1 on most units; check the inverter display or app |
| Function code | 03 (read) and 06 (write) |

`modbus_rtu` takes `baudrate`, `parity` and `stopbits` from your transport section (defaults 9600, `N`, 1).

---

## 6. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| Battery | `0x0100`-`0x0102` | SOC (%), voltage (0.1 V), current (0.1 A) |
| PV | `0x0107`-`0x0109`, `0x010F`-`0x0111` | PV1 and PV2 voltage, current and power |
| Faults | `0x0204`-`0x0205` | Two active fault codes. The 40 code names are in `powmr.json` |
| Grid and inverter output | `0x0213`-`0x0218`, `0x021B`, `0x021F` | Grid voltage, current, frequency; inverter output voltage, current, frequency, active power, load ratio (L1) |
| Temperatures | `0x0220`-`0x0222` | DC/DC, DC/AC and transformer (0.1 degC) |
| Three-phase extras | `0x022A`-`0x0239` | L2 and L3 grid voltage and current, inverter voltage, current, active power and load ratio |
| Settings (read) | `0xE001`, `0xE006`-`0xE009`, `0xE205`, `0xE20A` | PV maximum charging current, charge limit, equalization, boost / bulk and float voltage, grid and total maximum charging current |
| Daily counters | `0xF02D`-`0xF031` | Battery Ah charged / discharged today, energy generated and consumed today (0.1 kWh), days in operation |

Several rows are read at a reduced rate (the notes mention `skip_updates`), and the register addresses are quoted in hex in each row's note.

---

## 7. Writable Registers

| Register | Variable | Values |
| --- | --- | --- |
| `0xE01D` (57373) | `charge_cutoff_soc` | 50-100 %, a maximum-SOC cut-off |
| `0xE204` (57860) | `output_source_priority` | 0 = Solar-Utility-Battery (SUB), 1 = Utility-Solar-Battery (USB), 2 = Solar-Battery-Utility (SBU) |
| `0xE210` (57872) | `buzzer_alarm` | 0 = off, 1 = on |

Writes only happen when write-back is enabled for the transport. Changing the output priority changes where your load is powered from, so test with a non-critical load first. The two select-style writes are described in the CSV as "optimistic": MPG assumes the write succeeded rather than reading it back.

---

## 8. Scaling Caveats

- **Charge voltages** (`0xE006`-`0xE009`) are published at 0.1 V per count with a 9.0-15.5 V range. In the SRNE protocol these voltages are quoted for a **12 V** system, so on a 24 V or 48 V battery the inverter's actual voltage is the published value multiplied by the system voltage / 12 (x2 and x4). SRNE's protocol document (V1.92, section 4) states that all battery setting voltages are expressed for a 12 V battery and converted for other system voltages. That multiplier is not applied by this protocol, so compare with the inverter display. The notes on `equalization_charge_voltage` and `boost_bulk_charge_voltage` (`0xE007`, `0xE008`) are copies of the `0xE006` note.
- **Battery current sign:** the CSV applies a -0.1 multiplier so that charging and discharging read in the opposite sense to the raw register. Confirm the direction on your unit.
- Registers without a scale in the note (`pv1_power`, `inverter_active_power_l1`, load ratios, Ah counters) are raw values.

---

## 9. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.powmr]
transport = modbus_rtu
protocol_version = powmr
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = PowMr
device_model = POW-SunSmart
```

---

## 10. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | RS232 port, wrong pins, A/B swapped, wrong address | Confirm the port type for your model; swap A and B; try address 1 |
| Garbled or no frames | Parity mismatch | Try `parity = E` |
| Charge voltage is 2 or 4 times lower than the display | 24 V / 48 V system (12 V reference) | Multiply by system voltage / 12, or add an adjustment in the protocol editor |
| Battery current sign is backwards | Sign convention | Add a value formula to invert it |
| L2 / L3 rows are zero | Single-phase inverter | Expected |

---

## 11. Source Documents

- SRNE, *Energy storage inverter MODBUS communication protocol* V1.92 (section 4, battery setting voltages) and the repository's `srne_v1.7` map; see also [SRNE.md](SRNE.md)
- Home Assistant community, [Integrating SRNE MPPT inverter with HA](https://community.home-assistant.io/t/integrating-srne-mppt-inverter-with-ha/490475)
- Akkudoktor forum, [PowMr POW-HPM5.6KW RS485 MQTT](https://akkudoktor.net/t/powmr-pow-hpm5-6kw-rs485-mqtt/13415)
- odya, [esphome-powmr-hybrid-inverter](https://github.com/odya/esphome-powmr-hybrid-inverter)
- SolarAssistant, [SRNE ABP RS485](https://solar-assistant.io/help/inverters/srne/ABP/rs485) (comparison pinout)
- `protocols/powmr/powmr.json`
- `protocols/powmr/powmr_holding_registry_map.csv`

---

## 12. PowMr POW-HVM (WIFI-VM) Inverters (`powmr_hvm`)

Many PowMr POW-HVM inverters do not use the SRNE register layout at all. They talk to the **WIFI-VM monitoring dongle** over RS-232 as Modbus slave 5 at 2400 baud and publish their state in registers `4501` and up, with settings written through `5002` to `5033`. The `powmr_hvm` protocol covers that family. The Next Power Victor NM-ECO shares it; see [Next_Power.md](Next_Power.md), whose `next_power_victor_nm_re` protocol has identical rows.

### Which protocol do I use?

| If the inverter... | Use |
| --- | --- |
| Has a WIFI-VM dongle on a WiFi / RS-232 port and answers slave 5 at 2400 baud | `powmr_hvm` |
| Answers SRNE registers such as `0x0100` on an RS485 port | `powmr` |
| Is a POW-HVM5.5K-48V that does not answer the first two | `easun_smg_ii` (slave 1, 9600 baud), see [Easun.md](Easun.md); the POW-HVM5.5K-48V is reported on both families |

### Connection

| Setting | Value |
| --- | --- |
| Port | WiFi dongle port (RJ45, RS-232 levels). Remove the dongle first |
| Baud, frame | 2400, 8 data bits, no parity, 1 stop bit |
| Slave address | 5 |
| Cable | On PowMr units pin 1 is inverter TX, pin 2 is inverter RX, pin 8 is ground and pin 4 supplies 12 V for the dongle. Confirm the pinout on your unit, and never connect the 12 V pin to the adapter |
| Adapter | USB to RS-232, or a TTL adapter with a MAX3232 level shifter; an RS-485 adapter will not work |

### What to know

- **Byte order:** every register is sent low byte first. The protocol JSON sets `"byteorder": "big_endian_byte_swap-BADC"` once, so no row needs an adjustment, and single-register writes stay plain big-endian.
- **State and settings:** `4501`-`4515` and `4530` hold the live state, `4535`-`4552` the current settings (read every 6th poll), `4553`-`4555` and `4557` the status flags, charger state and temperature. Voltages and frequencies are in 0.1 units; battery and charge currents are whole amps.
- **Writes:** the `50xx` registers are read once at startup (the current setting) and writable. `5017` to `5033` are the matching `45xx` state register plus 481. Only seven writes have been tested on real hardware, all on an HVM2.4H, and `5017` and `5024` are the only ones known to read back.
- **Function code:** the protocol sets `"write_function": 6`, so MPG writes each setting with Modbus function 6 (write single register), as the dongle and the ESPHome configurations do, instead of its default function 16. See [Write Function Code](../usage/protocols.md#write-function-code-write_function).
- **Load power and VA** (`4512`, `4513`) may be reversed: in every captured frame `4512` was the larger one. Check them against a known resistive load.
- **Models:** captured traffic and tests come from the HVM1.5H-12V, 2.0H-12V, 2.4H-24V, 3.2H-24V and 10.2M. The temperature register is confirmed on the HVM3.6M only.
- **No identity registers:** this family has no serial number, firmware or model registers.

### MPG configuration

``` ini
[transport.powmr_hvm]
transport = modbus_rtu
port = /dev/ttyUSB0
baudrate = 2400
address = 5
protocol_version = powmr_hvm
read_interval = 10
bridge = transport.mqtt
device_manufacturer = PowMr
device_model = POW-HVM2.4H-24V
```

At 2400 baud a full read takes a few seconds, so keep `read_interval` at 10 or more.

### Source documents (HVM)

- `odya/esphome-powmr-hybrid-inverter` (register map and ESPHome configuration)
- `leodesigner/powmr_comm` (sniffed WIFI-VM dongle traffic, including the captured frames used as test fixtures)
- ISolar/EASUN SMG-RS232 Communication Protocol V1.0.1 (cross-reference for flag names)
- `protocols/powmr/powmr_hvm.json`
- `protocols/powmr/powmr_hvm.holding_registry_map.csv`
