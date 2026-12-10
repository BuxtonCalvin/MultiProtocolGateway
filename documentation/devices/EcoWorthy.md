# ECO-WORTHY Inverter & Battery BMS - MQTT Integration Guide

> **Supported Inverter Models:** Synch 12KP, Liber 10KP (`ECO10000W(SR)`), Liber 18KT, `ECO5000W` (48V), `ECO3000W` / `L03SRUS3.5KWYTJ-1` (24V/48V)
> **Supported Battery BMS:** ECO-WORTHY 48V Server Rack / Wall-Mount Batteries with JBD BMS (protocol `jbd_bms` over `serial_jbd` or `serial_bluetooth_jbd`; read-only)
> **Legacy Voltronic Models:** Early 3000W–5000W grey/white AIO units (`POW` / `VM` / `HFP` series) using Voltronic PI30/PI18 ASCII serial (see Section 7)
> **Not Supported by SRNE Maps:** Liber 6kP (`ECO-INV-48V6000WES01`), standalone DC-to-AC pure sine wave inverters (no telemetry port)
> **Protocol:** Modbus RTU over RS485 (`srne_*`) / JBD General Protocol V4 (protocol `jbd_bms`, not Modbus) / ASCII Serial (Legacy Voltronic)
> **Interface:** Dedicated `RS485` port, `Wi-Fi/RS485` RJ45 port, `RS232`/`USB` port, or Bluetooth Low Energy (`serial_bluetooth_jbd`)
> **Status:** Supported in MPG via SRNE (`modbus_rtu`) and JBD (`serial_jbd` / `serial_bluetooth_jbd`, read-only)

---

## Table of Contents

1. [Overview](#1-overview)
2. [Supported Models & Protocol Versions](#2-supported-models--protocol-versions)
3. [Hardware Requirements](#3-hardware-requirements)
4. [Port Identification & Wiring](#4-port-identification--wiring)
5. [Protocol Selection](#5-protocol-selection)
6. [MPG Configuration](#6-mpg-configuration)
7. [Legacy Voltronic (Axpert) Protocol Notes](#7-legacy-voltronic-axpert-protocol-notes)
8. [ECO-WORTHY Battery JBD BMS Protocol Notes](#8-eco-worthy-battery-jbd-bms-protocol-notes)
9. [Troubleshooting](#9-troubleshooting)
10. [Source Documents](#10-source-documents)

---

## 1. Overview

ECO-WORTHY does not maintain a single proprietary Modbus protocol across its product lines. Most modern ECO-WORTHY hybrid and off-grid all-in-one (AIO) inverters are OEM-manufactured by **SRNE** and use SRNE's energy-storage Modbus RTU register maps (`srne_2021_v1.96` or `srne_v1.7`), while ECO-WORTHY's 48V LiFePO4 server-rack and wall-mount batteries use **JBD (Jiabaida)** BMS boards read by MPG's dedicated `serial_jbd` and `serial_bluetooth_jbd` transports (`jbd_bms`, **read-only**).

When configured with the matching SRNE protocol definition, MPG publishes PV input, battery voltage/current/SOC, grid values, split-phase/three-phase inverter output, AC load, charge state, device state, temperatures, alarms, fault flags, and selected writable settings.

> **Important Exceptions:**
>
> - **ECO-WORTHY Batteries (JBD BMS):** Direct telemetry polling uses JBD's binary request/response protocol (`0xDD` / `0x77` framing at `9600-8-N-1`) via `serial_jbd` (RS232/RS485) or `serial_bluetooth_jbd` (BLE)—**not** Modbus RTU, with **one pack per serial port** and **read-only** support in MPG (see [Section 8](#8-eco-worthy-battery-jbd-bms-protocol-notes)).
> - **Legacy 3kW–5kW Grey/White AIO Units:** Early ECO-WORTHY AIO units built on **Voltronic (Axpert)** hardware use Voltronic's CRC-framed ASCII serial protocol (`PI30` / `PI18`) over RS232 or USB-HID (see [Section 7](#7-legacy-voltronic-axpert-protocol-notes)).
> - **Liber 6kP (`ECO-INV-48V6000WES01`):** Uses a non-SRNE OEM board (`ECO-INV`

---

## 2. Supported Models & Protocol Versions

| ECO-WORTHY Model | SKU / Internal Model | Underlying OEM Platform | MPG Transport & Protocol | Notes |
| --- | --- | --- | --- | --- |
| **Synch 12KP** (12kW Split-Phase Hybrid) | `Synch 12KP` | SRNE `HESP 12K` series | `modbus_rtu` / `srne_2021_v1.96` | Hybrid grid-interactive split-phase |
| **Liber 10KP** (10kW Split-Phase AIO) | `ECO10000W(SR)` | SRNE `ASF` / `ASP` 10kW series | `modbus_rtu` / `srne_2021_v1.96` | Off-grid split-phase AIO |
| **Liber 18KT** (18kW Three-Phase AIO) | `Liber 18KT` | SRNE Three-Phase AIO series | `modbus_rtu` / `srne_2021_v1.96` (or `srne_v1.7`) | Three-phase output registers |
| **5000W Off-Grid AIO** (48V) | `ECO5000W` | SRNE `HYP` / `HF` 5kW series | `modbus_rtu` / `srne_2021_v1.96` (or `srne_v1.7`) | Check state register mapping on older firmware |
| **3000W / 3500W Off-Grid AIO** (24V/48V) | `ECO3000W` / `L03SRUS3.5KWYTJ-1` | SRNE `HF` 24V/48V series | `modbus_rtu` / `srne_2021_v1.96` (or `srne_v3.9`) | Older 24V units may align closer to `srne_v3.9` |
| **48V 100Ah Server Rack / Wall Battery** | `ECO-LFP48100` / Cubix 100 | JBD (Jiabaida) BMS | `serial_jbd` or `serial_bluetooth_jbd` / `jbd_bms` | `9600-8-N-1` over RS232/RS485-1, or BLE; **read-only**, 1 pack per serial port |
| **Legacy 3kW–5kW Grey/White AIO** | Early `POW` / `VM` / `HFP` | Voltronic (Axpert) | Voltronic `PI30` / `PI18` ASCII | Uses RS232 (`2400-8-N-1`) or `/dev/hidraw*` USB |
| **Liber 6kP** (6kW Split-Phase AIO) | `ECO-INV-48V6000WES01` | Non-SRNE (`ECO-INV`) | *Not supported by `srne_*`* | Requires dedicated `ECO-INV` register map |

If your ECO-WORTHY inverter is an SRNE-based AIO/hybrid and you are unsure of the firmware revision, start with `srne_2021_v1.96` and fall back to `srne_v1.7` if device states do not match.

---

## 3. Hardware Requirements

### Option A - USB to RS485 Adapter (SRNE-Based Inverters & JBD RS485)

**What you need:**

- USB to RS485 adapter (isolated recommended)
- Custom RJ45-to-RS485 cable (with power pins isolated; see Section 4)
- Linux/Raspberry Pi host running MPG

> **Multi-Battery Note:** Because the JBD protocol has no address field (`max_address = 0`), **only one JBD battery pack can be connected per serial port**. To poll multiple packs over wired RS232/RS485, use one USB serial adapter per pack.

### Option B - RS485 / RS232 to Ethernet/Wi-Fi Bridge

Use a serial-to-IP bridge (such as a Waveshare RS232/RS485-to-ETH adapter) when the inverter or battery bank is far from the MPG host. Configure transparent serial mode and match the serial settings below:

| Setting | SRNE Inverter (`modbus_rtu`) | JBD Battery BMS (`serial_jbd`) |
| --- | --- | --- |
| Baud | 9600 | 9600 |
| Data / parity / stop | 8N1 | 8N1 |
| Address | `1`–`247` (default `1`) | None (no address field; 1 pack per port) |

### Option C - RS232 / USB-B / Bluetooth BLE (JBD Battery & Legacy Voltronic)

- **JBD Battery Bluetooth (BLE):** Linux/Raspberry Pi host with Bluetooth 4.0+ adapter using the `serial_bluetooth_jbd` transport (see [Bluetooth.md](Bluetooth.md))
- **JBD Battery RS232:** RJ11/RJ12 (`6P4C`/`6P6C`) or RJ45-to-DB9 RS232 cable + USB-to-RS232 adapter (`9600-8-N-1`)
- **Legacy Voltronic Inverters:** RJ45-to-DB9 RS232 cable (`2400-8-N-1`) or direct USB-B cable (`/dev/hidraw0`)
RS232 cable (`2400-8-N-1`) or direct USB-B cable (`/dev/hidraw0`)

---

## 4. Port Identification & Wiring

ECO-WORTHY SRNE-based inverters typically expose two or more RJ45 communication ports:

- **Inverter / Dongle Port (`RS485` or `Wi-Fi/RS485`):** Use this port for Modbus RTU polling with MPG.
- **Battery BMS Port (`BMS` / `RS485-2` / `CAN`):** Reserved for closed-loop battery communication (e.g., Pylontech/LuxPower BMS protocols). Do **not** connect your Modbus master here unless specifically bridging BMS traffic.

### RJ45 Pinout & 5V/12V Power Pin Warning

Many ECO-WORTHY / SRNE `Wi-Fi/RS485` RJ45 ports supply **5V or 12V DC on Pins 1 and 2** to power external Wi-Fi/BLE data loggers.

- **Do not use a standard straight-through Ethernet patch cable** into a breakout without checking pins 1 and 2.
- Leave **Pins 1 and 2 disconnected/snipped** on the cable going to your USB-to-RS485 adapter to prevent damaging the transceiver.

Typical RS485 data wiring (verify pin numbers against your model's user manual before crimping):

```text
USB-RS485 Adapter A+   ->  Inverter RS485 A (commonly RJ45 Pin 7 or Pin 5 depending on chassis)
USB-RS485 Adapter B-   ->  Inverter RS485 B (commonly RJ45 Pin 8 or Pin 4 depending on chassis)
USB-RS485 Adapter GND  ->  Inverter Signal GND (commonly RJ45 Pin 3 or Pin 6; never Pin 1/2)
```

---

## 5. Protocol Selection

| Device / Observed Behavior | Try First | Why |
| --- | --- | --- |
| `Synch 12KP`, `Liber 10KP`, `Liber 18KT`, `ECO5000W` | `modbus_rtu` + `srne_2021_v1.96` | Standard SRNE 2021+ energy-storage hybrid/AIO register map |
| Older `ECO5000W` / `ECO3000W` with legacy state codes (e.g., `"Mains powered operation"`) | `modbus_rtu` + `srne_v1.7` | Earlier SRNE energy-storage inverter state map |
| Early 24V/48V off-grid AIO showing only DC/PV charge controller registers | `modbus_rtu` + `srne_v3.9` | Controller-derived register layout |
| ECO-WORTHY 48V 100Ah Server Rack / Wall Battery (Wired RS232/RS485) | `serial_jbd` + `jbd_bms` | JBD general protocol V4 (`9600-8-N-1`, read-only) |
| ECO-WORTHY 48V 100Ah Server Rack / Wall Battery (Wireless BLE) | `serial_bluetooth_jbd` + `jbd_bms` | JBD general protocol V4 over BLE (see [Bluetooth.md](Bluetooth.md)) |
| Older grey/white AIO with `RS232` RJ45 port and `USB-B` port | Voltronic `PI30` / `PI18` | Axpert OEM firmware; does not use Modbus RTU |

---

## 6. MPG Configuration

Follow the MultiProtocolGateway Modbus RTU to MQTT configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway>

### ECO-WORTHY Hybrid / Split-Phase AIO (Recommended Default)

```ini
transport = modbus_rtu
port = /dev/ttyUSB0
baud = 9600
unit_id = 1
protocol_version = srne_2021_v1.96
```

### ECO-WORTHY Older Energy-Storage Firmware

```ini
transport = modbus_rtu
port = /dev/ttyUSB0
baud = 9600
unit_id = 1
protocol_version = srne_v1.7
```

### ECO-WORTHY Controller-Derived Units

```ini
transport = modbus_rtu
port = /dev/ttyUSB0
baud = 9600
unit_id = 1
protocol_version = srne_v3.9
```

### ECO-WORTHY 48V Battery (JBD BMS - Wired RS232 / RS485)

```ini
[transport.jbd_battery]
transport = serial_jbd
protocol_version = jbd_bms
port = /dev/ttyUSB1
baudrate = 9600
read_interval = 15
bridge = transport.mqtt
device_model = 48V LiFePO4 (JBD BMS)
```

## 7. Legacy Voltronic (Axpert) Protocol Notes

Older ECO-WORTHY 3000W–5000W all-in-one inverters (typically white or grey enclosures with an RJ45 `RS232` port and a square `USB-B` port) are rebadged **Voltronic Axpert** units rather than SRNE units.

### Protocol Characteristics

- **Transport:** Serial RS232 (`2400 baud, 8 data bits, No parity, 1 stop bit`) or USB HID (`/dev/hidraw*`).
- **Framing:** ASCII command strings terminated with a 2-byte CRC16-XMODEM checksum and carriage return (`<CRC_HIGH><CRC_LOW>\r`).
- **Protocol Variants:** Most ECO-WORTHY Axpert clones implement **`PI30`** (standard Axpert `Q...` commands); select newer VM/MAX-derived variants use **`PI18`**.

### Common Inquiry Commands (`PI30`)

| Command | Hex Payload (with CRC + CR) | Description |
| --- | --- | --- |
| `QPI` | `51 50 49 BE AC 0D` | Query protocol ID (returns `(PI30` or `(PI18`) |
| `QPIGS` | `51 50 49 47 53 B7 A9 0D` | General status (grid V/Hz, AC output V/Hz/VA/W, load %, bus V, battery V/charge/discharge/SOC, PV V/A/W, temp) |
| `QPIRI` | `51 50 49 52 49 F8 54 0D` | Device rating & configuration parameters |
| `QMOD` | `51 4D 4F 44 49 C1 0D` | Operating mode (`P` Power On, `S` Standby, `L` Line, `B` Battery, `F` Fault, `H` Power Saving) |
| `QPIWS` | `51 50 49 57 53 B4 DA 0D` | Active warning and fault bitmask |
| `QID` | `51 49 44 D6 EA 0D` | Device serial number |

### RS232 RJ45 Pinout (Voltronic Standard)

| RJ45 Pin | Signal | Notes |
| --- | --- | --- |
| Pin 1 | TX (Inverter -> PC) | Connect to PC/Adapter RX |
| Pin 2 | RX (PC -> Inverter) | Connect to PC/Adapter TX |
| Pin 8 | GND | Signal Ground |

> **Note on Voltronic RS485:** Any `RS485` or `BMS` RJ45 port on a Voltronic Axpert unit is strictly for **inverter-to-battery BMS** communication (e.g., Pylontech/Voltronic BMS protocol) or parallel current-sharing cards—it does **not** expose a Modbus RTU slave interface for external polling unless an optional Voltronic Modbus Card is installed in the intelligent slot.

## 8. ECO-WORTHY Battery JBD BMS Protocol Notes

ECO-WORTHY 48V 100Ah server-rack and wall-mount LiFePO4 batteries (including the Cubix 100 and 3U rackmount models) use **JBD (Jiabaida)** "software board" smart BMS hardware. MPG reads them using the `jbd_bms` protocol over `serial_jbd` (wired) or `serial_bluetooth_jbd` (BLE) as **read-only** devices.

### Port & Interface Architecture

| Battery Interface | Connector / Medium | MPG Transport | Function & Telemetry Behavior |
| --- | --- | --- | --- |
| **Bluetooth Low Energy (BLE)** | Integrated BLE module (`0xFF00` GATT service) | `serial_bluetooth_jbd` | Wireless monitoring (see [Bluetooth.md](Bluetooth.md)); tunnels standard JBD `0xDD` frames over GATT (`0xFF02` TX / `0xFF01` RX). Supports **one active client at a time**—disconnect the Xiaoxiang/ECO-WORTHY mobile app before polling |
| **RS232** | RJ11/RJ12 (`6P4C` or `6P6C`) | `serial_jbd` | Dedicated host monitoring port; outputs native JBD V4 binary telemetry at `9600-8-N-1` regardless of inverter BMS protocol settings |
| **RS485-1** | RJ45 | `serial_jbd` | Dual-purpose port: outputs native JBD V4 binary telemetry at `9600-8-N-1` when standalone, or switches to inverter BMS closed-loop emulation (e.g., Pylontech/LuxPower/EG4) when configured in the BMS DIP/protocol settings |
| **CAN** | RJ45 | *N/A (Inverter BMS)* | Dedicated closed-loop CAN bus (`500 kbps`) for inverter communication (Pylontech/LuxPower/Victron profiles) |
| **RS485-2 / Link** | RJ45 (Pair) | *N/A (Inter-pack)* | Inter-battery daisy-chain bus for multi-pack parallel communication |

> **Best Practice for Simultaneous Closed-Loop + Monitoring:**
>
> - If `RS485-1` or `CAN` is connected to an inverter for closed-loop BMS control, poll the battery from the dedicated **`RS232` port** (`serial_jbd`) or over **Bluetooth** (`serial_bluetooth_jbd`) so host queries do not collide with inverter BMS traffic.
> - Because the JBD protocol has **no address field** (`max_address = 0`), connect **only one battery pack per wired serial port** (use separate USB serial adapters for multiple packs).

### JBD Framing, Commands & Published Data

Every frame starts with `0xDD` and ends with `0x77` (`9600-8-N-1` on wired UART):

- **Request:** `DD A5 <command> <length> <data> <checksum:2> 77`
- **Response:** `DD <command> <status> <length> <data> <checksum:2> 77`

MPG polls three read-only commands (`jbd_bms.registry_map.csv` maps `<command>.<byte offset>`):

| Command | Read Request Hex | Published Entries & Notes |
| --- | --- | --- |
| `0x03` | `DD A5 03 00 FF FD 77` | `total_voltage` (`0.01 V`), `current` (`0.01 A`, **positive = charging, negative = discharging**), `residual_capacity`, `nominal_capacity`, `cycle_count`, `state_of_charge`, `production_date_raw`, `software_version`, `balance_status_1_16`, `balance_status_17_32`, `protection_status`, `mosfet_status`, `cell_count`, `temperature_sensor_count`, `temperature_1`–`temperature_6` (`0.1 K` converted to `°C`) |
| `0x04` | `DD A5 04 00 FF FC 77` | `cell_1_voltage` to `cell_32_voltage` (`mV`; rows beyond reported `cell_count` are dropped, so a 16S 48V pack publishes `cell_1_voltage`–`cell_16_voltage`) |
| `0x05` | `DD A5 05 00 FF FB 77` | `hardware_version` (ASCII string up to 31 characters) |

> **Read-Only Limitation:** Writing to the BMS (MOSFET control, parameter changes, factory mode via `0xDD 0x5A ...`) is **not implemented** in MPG.

### Typical JBD RJ11/RJ12 RS232 Pinout

| RJ11/RJ12 Pin | Signal | Notes |
| --- | --- | --- |
| Pin 3 (or Pin 2 on 4-pin) | TX (BMS -> PC) | Connect to USB-RS232 RX |
| Pin 4 (or Pin 3 on 4-pin) | RX (PC -> BMS) | Connect to USB-RS232 TX |
| Pin 5 (or Pin 4 on 4-pin) | GND | Signal Ground (verify before connecting; outer pins on 6P6C can carry VCC) |

---

## 9. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response / timeout on inverter | Connected to `BMS`/`CAN` port instead of `RS485`/`Wi-Fi` port, or A/B reversed | Move cable to the `Wi-Fi/RS485` port or swap A/B lines |
| No response on older grey/white `POW`/`VM` unit | Voltronic/Axpert OEM hardware | Connect via `RS232` (`2400-8-N-1`) or `USB-B` and poll using Voltronic `PI30` ASCII commands (`QPI` / `QPIGS`) |
| No JBD response on battery `RS485-1` | `RS485-1` is set to closed-loop inverter protocol (Pylontech/CAN/RS485 mode) | Poll via the battery's dedicated `RS232` port (`serial_jbd` at `9600-8-N-1`) or `serial_bluetooth_jbd` instead |
| Only one of two JBD packs appears on serial | Two packs wired to one serial port | Use one USB serial adapter per pack (`serial_jbd` has no address field) |
| JBD Bluetooth (`serial_bluetooth_jbd`) fails to connect | Mobile app still connected, or metal rack cabinet blocking BLE signal | Close the Xiaoxiang/ECO-WORTHY mobile app and move the BLE adapter closer to the battery (see [Bluetooth.md](Bluetooth.md)) |
| Garbled data or timeouts on `Liber 6kP` (`ECO-INV-48V6000WES01`) | `Liber 6kP` uses non-SRNE `ECO-INV` firmware | Cannot use `srne_*` maps; requires a dedicated `ECO-INV` protocol definition |
| Values are shifted or nonsensical on inverter | Wrong SRNE protocol revision | Switch between `srne_2021_v1.96`, `srne_v1.7`, and `srne_v3.9` |
| Adapter gets hot or fails on connection | RJ45 Pins 1–2 (5V/12V dongle power) or JBD RJ12 outer VCC pins wired to data/GND | Isolate power pins on custom serial cables before connecting |
| Writes fail | Register is read-only on ECO-WORTHY firmware, or attempting writes on `jbd_bms` | Verify inverter writable registers against vendor PDF; note that `jbd_bms` is strictly read-only in MPG |

---

## 10. Source Documents

- `protocols/srne/srne_2021_v1.96.json`
- `protocols/srne/srne_v1.7.json`
- `protocols/srne/srne_v3.9.json`
- `documentation/3rdparty/protocols/SRNE Solar.Charge.Inverter.MODBUS.Protocol1.96.pdf`
- `documentation/3rdparty/protocols/SRNE MODBUS_v3.9.pdf`
- `classes/transports/serial_jbd.py`
- `protocols/jbd/jbd_bms.json`
- `protocols/jbd/jbd_bms.registry_map.csv`
- `Jiabaida, *Software board general protocol V4* (UART / RS232 / RS485): <https://mypower.cz>`
- `Voltronic Power AXPERT KS&MKS&V RS232 Communication Protocol (PI30 / PI18 specification)`
