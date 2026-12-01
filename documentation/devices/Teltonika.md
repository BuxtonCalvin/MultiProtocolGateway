# Teltonika TeltoCharge EV Chargers - MQTT Integration Guide

> **Supported Models:** TeltoCharge EVC2 EV chargers (`teltocharge`)
> **Protocol:** Modbus RTU over RS485, or Modbus TCP, with the charger set up as a secondary (server) device
> **Status:** Protocol available in MPG. The map follows the Teltonika Energy wiki and has **not** been confirmed on hardware

---

## Table of Contents

1. [Overview](#1-overview)
2. [Charger Preparation](#2-charger-preparation)
3. [What the Map Publishes](#3-what-the-map-publishes)
4. [Controls](#4-controls)
5. [The Communication Watchdog](#5-the-communication-watchdog)
6. [Startup (Static) Registers](#6-startup-static-registers)
7. [Units and Word Order](#7-units-and-word-order)
8. [MPG Configuration](#8-mpg-configuration)
9. [Troubleshooting](#9-troubleshooting)
10. [Not Mapped](#10-not-mapped)
11. [Source Documents](#11-source-documents)

---

## 1. Overview

The TeltoCharge charger exposes a Modbus interface for external control and monitoring when it is configured as a secondary device in its load management settings. MPG acts as the primary (client) device. The same register table is served over RS485 (terminals marked LM) and, on the EVC2, over Modbus TCP, so the protocol file works with either transport.

---

## 2. Charger Preparation

In the TeltoCharge mobile app: User menu, Installer menu, Load Management, select Modbus RTU (or Modbus TCP), select Secondary, and enable the secondary device. Check the Modbus address the app shows. The wiki does not give a default address or serial speed, so the protocol file uses 9600 baud as a placeholder; set the transport to match the app.

---

## 3. What the Map Publishes

| Group | Registers | Notes |
| --- | --- | --- |
| Supply | 0-5 | Phase voltages (V) and currents (0.1 A) |
| Status | 6-8, 27, 30, 33 | EVSE status with the time in that status, charge point state, socket lock and IEC 61851 state |
| Power and energy | 38-44 | Instant power, session energy and duration, and lifetime energy (64-bit) |
| Diagnostics | 13, 31, 32, 34-36 | Phases in use, internal temperature, OCPP connection, warning bits, error bits and the cause of any current limit |
| Identity | 9-12, 22-26, 37 | EVSE ID, phase capability, amp limit, product code, serial number, firmware version and power class |
| Settings | 18-20, 22, 28-29, 45 | Socket lock mode, watchdog, failsafe current, grid and user limits, random delay |

---

## 4. Controls

These registers are read and write and are exposed with the `config` entity category:

| Register | Control | Notes |
| --- | --- | --- |
| 14 | Phase to use | L1, L2, L3, pairs, three phases or none |
| 15 | Amps to use | 0 stops charging; otherwise 6 to 32 A |
| 16 | Start/stop session | 0 leaves the session alone, 1 stops it, 2 starts it if stopped |
| 17 | Request authorize | |
| 18 | Socket lock mode | Auto lock, always lock, or force unlock (resets when the EV disconnects) |
| 19 | Communication timeout | Watchdog in seconds; see below |
| 20 | Failsafe current | Current allowed after a communication timeout |
| 21 | Request reboot | Write 1 to reboot |
| 45 | Random delay limit | Upper limit of the randomized start delay (EVC2) |

---

## 5. The Communication Watchdog

The communication timeout (register 19, default 30 s) stops charging when no valid communication arrives within it, and the charger then falls back to the failsafe current (register 20, default 6 A) and does not charge until communication returns. Keep the MPG read interval well below the timeout, or write 0 to disable the watchdog. The wiki does not say whether read requests count as valid communication, so test this on your charger before relying on read-only polling.

Because the mobile app can change the same settings, the wiki recommends that the primary read, compare and rewrite settings periodically. MPG reads the settings every 60 polls.

---

## 6. Startup (Static) Registers

Read once per connection: the EVSE ID (always 21571, ASCII "TC"), the three-phase and phase-change capability, the amp limit, the product code, the serial number, the firmware version and the maximum supported power class.

---

## 7. Units and Word Order

Currents and temperature are x10 and energy is x100 in the registers, so the map publishes 0.1 A, 0.1 C and 0.01 kWh. The 32-bit status time and serial number and the 64-bit lifetime energy are split across words with the first (lowest numbered) word the lowest, so the rows are declared low word first with a little-endian word-order adjustment. The session duration is a single 16-bit register and wraps at 65535 s.

---

## 8. MPG Configuration

Follow the MultiProtocolGateway configuration guide:
<https://github.com/BuxtonCalvin/MultiProtocolGateway/wiki/Configuration-Examples>

``` ini
[transport.teltocharge]
transport = modbus_rtu
protocol_version = teltocharge
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Teltonika
device_model = TeltoCharge EVC2
```

For Modbus TCP use `transport = modbus_tcp` with `host` and `port = 502`.

---

## 9. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| No response | Secondary device not enabled, wrong address or serial speed, A/B reversed | Check the app's Load Management settings and the address |
| Charging stops after about 30 s | The communication watchdog expired | Poll faster, raise the timeout, or write 0 to register 19 |
| Charging limited to 6 A | The charger is in failsafe | Restore communication; check register 20 |
| Settings keep changing | The mobile app and the primary both write them | Decide which one owns each setting |

---

## 10. Not Mapped

- Session history, RFID and OCPP configuration
- Hardware-dependent warning and error bits are published but may never be set on your model
- The older wiki page has no register 45 and differs on a few ranges; the newer EVC2 page is followed

---

## 11. Source Documents

- Teltonika Energy Wiki, *External control RS485* (TeltoCharge)
- Teltonika Energy Wiki, *EMS configuration EVC2* (revision 5989)
- `protocols/teltonika/teltocharge.json`
- `protocols/teltonika/teltocharge.holding_registry_map.csv`
