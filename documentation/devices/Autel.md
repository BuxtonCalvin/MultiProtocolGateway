# Autel MaxiCharger — MQTT Integration Guide

> **Supported Models:** MaxiCharger AC Wallbox (Elite), AC Ultra and AC Single Charger (`autel_maxicharger`); DH, DS and DT series, DC Compact, DC Fast and DC HiPower (`autel_maxicharger_dc`)  
> **Protocols:** `autel_maxicharger` (AC) and `autel_maxicharger_dc` (DC), both Modbus TCP, port 502  
> **Status:** Protocols available in MPG. The maps follow Autel's own register table and a community report, and have **not** been confirmed on hardware by the maintainer

---

## Table of Contents

1. [Choosing the Protocol](#1-choosing-the-protocol)
2. [Turning on the Modbus Server](#2-turning-on-the-modbus-server)
3. [AC Chargers](#3-ac-chargers)
4. [DC Chargers](#4-dc-chargers)
5. [Controlling the Charger](#5-controlling-the-charger)
6. [MPG Configuration](#6-mpg-configuration)
7. [Troubleshooting](#7-troubleshooting)
8. [Verification Status](#8-verification-status)
9. [Source Documents](#9-source-documents)

---

## 1. Choosing the Protocol

| Charger | Protocol | Transport | Port, unit ID |
| --- | --- | --- | --- |
| AC Wallbox (Elite), AC Ultra, AC Single Charger | `autel_maxicharger` | Modbus TCP | 502, 1 |
| DH240 to DH600, DS480 to DS1800, DS600L, DT300 to DT1500, DC Compact, DC Fast, DC HiPower | `autel_maxicharger_dc` | Modbus TCP | 502, 1 |

Autel's register table names the AC Wallbox, AC Ultra and AC Single Charger. The energy-management chapter of the same manual groups the AC Compact with the AC Wallbox, but the register table does not list it, so MPG makes no claim for the AC Compact. Try `autel_maxicharger` on one and check the first readings.

## 2. Turning on the Modbus Server

The charger answers Modbus TCP only while it is set up as the Modbus server of an energy management system (EMS):

- **AC Wallbox, AC Compact, Single Charger:** in the Autel Charge app tap Account, Charger, pick the charger, then Load Balancing, Connect to EMS, Start Setting. Choose **Charger as server**, enter the IP address (manual or automatic) and server port **502**, then tap Save.
- **AC Ultra, DC Compact, DC Fast:** on the charger's screen open Device Maintenance, choose Modbus and switch Modbus Communication on, then choose **Charger as server** and the port.

The manual says the EMS link works over Wi-Fi or Ethernet. One community user reports that a MaxiCharger refused Modbus TCP connections over Wi-Fi and worked over Ethernet, so prefer a cable. Give the charger a fixed IP address on your router. The charger and the load-balancing roles are mutually exclusive; the manual describes EMS mode as the mode where a third-party system sets the limits.

## 3. AC Chargers

### Read-only values (input registers, FC04)

| Registers | Content |
| --- | --- |
| 100 to 149, 10100 to 10116 | Product type, software version, serial number, number of connectors (read once per connection) |
| 10000 | Charger status: Available, Unavailable or Faulted |
| 10005 | Charging power in watts |
| 10009 to 10013 | L1, L2 and L3 voltage |
| 11027 to 11031 | Connector 1 power per phase |
| 11145 | Connector 1 type (AC Type 1 or Type 2) |

These rows are listed by Autel for every AC model, so they are enabled. Registers that Autel lists for only some models are **Read Disabled** (`RD`): charging time and charged energy, per-phase current and power (10015 to 10025), per-connector status, voltage and current (11000 to 11019, 12000 to 12033), fault codes, rated current and power, and connector 2. Each row's note names the models, so enable only the ones your charger lists.

### Settings (holding registers, FC03)

| Registers | Content |
| --- | --- |
| 0 | Charging control mode: power mode (0) or current mode (1) |
| 20000, 20004 | Charger power limit and offline power limit, in watts |
| 21000 to 21006 | Connector 1 power limit, current limit, offline power limit, offline current limit |
| 1, 2, 3, 21008, 20002, 20006, 22000 to 22006 | Link type, communication timeout, slave ID, phase switching, Wallbox current limits and connector 2 limits (Read Disabled) |

Current values are in hundredths of an ampere (3200 is 32 A) and power values are in watts. All 32-bit values are high word first, which a community user's reads confirm: a 22000 W limit reads as registers 0 and 22000.

**Deliberately not mapped:** the cumulative charging energy registers (11035 and 12035), because the manual's description of their 64-bit word order is ambiguous; the IdToken registers (11147 and 12147), because they carry the charging authorization token; the firmware upgrade register (30002); and the slave ID confirm register (4). Autel's table also gives the current charging energy at 11033 the unit "1W", which is a power unit, so that row is Read Disabled until the unit is confirmed.

## 4. DC Chargers

The DC table repeats each value for the charger itself (offset 0) and for each connector (offset 4 for connector 1, 8 for connector 2, and so on in steps of 4). MPG maps the charger and connectors 1 and 2: status, voltage, current, power, charging time, session energy and vehicle state of charge as input registers, and the power, current and offline limits as holding registers. Connector 2 rows are Read Disabled by default; a charger with more connectors follows the same offset rule.

Autel's DC table gives no length for the product type and software version strings, so those rows are Read Disabled and assume the AC lengths (30 and 20 registers). The rated and reactive power registers (2900, 2902, 10116, 10119, 10121) are also Read Disabled because only some DC models list them. The RFID card number register (2400) is not mapped because it holds authentication data.

## 5. Controlling the Charger

Autel's registers set limits; the charger does not start or stop a session because a limit was written.

1. Set `charging_control_mode` (register 0) to 0 for power limits or to 1 for current limits, and keep it matching the limits you write.
2. Write the connector limit: register 21000 for power (watts) or 21002 for current (hundredths of an ampere, so 16 A is 1600). The values are 32-bit, so each write covers two registers.
3. A community user reports that a charge current of less than 6 A pauses charging, and that charging resumes when a higher value is written.
4. The offline limits apply when the EMS connection is lost, so a gateway that stops polling leaves the charger on those limits. The communication timeout register (2) sets how long the charger waits.

Start/stop and connector lock controls are write-only rows (registers 30000, 30001, 31000, 31001, 32000, 32001). MPG never reads them. Autel lists 0 as start and 1 as stop, which is the opposite of what most people expect, so test it with the vehicle unplugged.

## 6. MPG Configuration

```ini
[transport.autel_ac]
transport = modbus_tcp
protocol_version = autel_maxicharger
host = 192.168.1.50
port = 502
address = 1
```

Use `autel_maxicharger_dc` for the DC models. Use one transport section per charger. The charger accepts connections only while the EMS server mode in section 2 is on.

## 7. Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| Connection refused | The Modbus server is not enabled (section 2), the port differs, or the charger is on Wi-Fi and refuses the connection; try Ethernet |
| Only a few registers answer | Community reads show the charger answers the documented blocks; undocumented registers read 0 |
| Limit writes seem ignored | The control mode (register 0) does not match the limit you wrote; power limits need mode 0 and current limits mode 1 |
| A row reads 0 on your model | The row is listed for a different model; leave it Read Disabled |
| Charging time and energy are wrong | The manual's table says UINT32 for one register; MPG reads a single 16-bit register as section 5.5 lists |

## 8. Verification Status

The AC map follows Autel's register table (EMS manual V4.1, section 5) and is cross-checked against reads one community user posted in the lbbrhzn/ocpp issue tracker (registers 0 to 4, 20000 to 20009 and 21000 to 21009, and a Home Assistant configuration reading 11000 to 11100 and writing 21002). No part of it has been run by the maintainer against a charger. The DC map comes from the manual alone, and its 32-bit word order is assumed to match the AC chargers.

## 9. Source Documents

- Autel, *Energy Management System Operation and Installation Manual for AC Wallbox (EU)*, version V4.1, 10 February 2026, [section 5 Modbus Register](https://www.zaspot.cz/documents/autel-ems-installation-manual-v4.1.pdf)
- lbbrhzn/ocpp, [Autel MaxiCharger - Can't modify the amp value (issue 1019)](https://github.com/lbbrhzn/ocpp/issues/1019)
- `protocols/autel/autel_maxicharger.*` and `protocols/autel/autel_maxicharger_dc.*`
