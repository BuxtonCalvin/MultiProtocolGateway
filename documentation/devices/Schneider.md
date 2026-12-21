# Schneider Electric — MQTT Integration Guide

> **Supported Models:** ComPacT NSX100–630 circuit breakers with a MicroLogic 5, 6 or 7 trip unit (`schneider_compact_nsxe`)  
> **Protocol:** Modbus RTU (IFM interface or BSCM Modbus SL/ULP module), or Modbus TCP (IFE interface)  
> **Status:** Protocol available in MPG. The map follows Schneider's own guide and has **not** been confirmed on hardware by the maintainer.  
> **SunEzy:** no register map is available; see [section 8](#8-sunezy-inverters-no-register-map).

---

## Table of Contents

1. [Choosing the Protocol](#1-choosing-the-protocol)
2. [Connecting the Breaker](#2-connecting-the-breaker)
3. [MPG Configuration](#3-mpg-configuration)
4. [Measured Values](#4-measured-values)
5. [Static Registers and Signs](#5-static-registers-and-signs)
6. [What Each Trip Unit Reports](#6-what-each-trip-unit-reports)
7. [Not Mapped](#7-not-mapped)
8. [SunEzy Inverters (No Register Map)](#8-sunezy-inverters-no-register-map)
9. [Troubleshooting](#9-troubleshooting)
10. [Source Documents](#10-source-documents)

---

## 1. Choosing the Protocol

`schneider_compact_nsxe` maps the **standard dataset** of Schneider's ComPacT NSX Modbus guide. It is the table Schneider recommends for remote supervision: breaker status, trip causes, alarms, currents, voltages, frequency, power, energy, demand, power factor and harmonic distortion in registers 32000 to 32341. The same dataset is used by ComPacT NS, MasterPacT NT/NW and MasterPacT MTZ breakers, but this map keeps only the rows the guide marks as available on the NSX trip units.

NSXe is the electronic-trip-unit configuration of the ComPacT NSX family. The guide this map was built from covers the NSX100–630 frame sizes with MicroLogic 5, 6 and 7 trip units, so those are the units to expect.

## 2. Connecting the Breaker

A ComPacT NSX has no Modbus port of its own. One of these modules carries its data:

| Module | Network | Notes |
| --- | --- | --- |
| IFM Modbus SL interface | RS485 | One breaker per interface. Factory Modbus address 99. |
| BSCM Modbus SL/ULP module with a Modbus SL hub | RS485 | Breaker status and counters come from the BSCM; trip unit data passes through. |
| IFE Ethernet interface | Modbus TCP, port 502 | The Modbus address is fixed at 255. |

For RS485 the factory serial settings are 19200 baud, even parity, one stop bit, with Auto-Speed sensing. Set `parity = E` in the transport section and match the baud rate to the network. MPG's JSON default is 19200 baud and address 99.

## 3. MPG Configuration

```ini
[transport.nsx]
transport = modbus_rtu
protocol_version = schneider_compact_nsxe
port = /dev/ttyUSB0
baudrate = 19200
parity = E
address = 99
```

For an IFE interface use a `modbus_tcp` transport section with the interface's IP address and `address = 255`.

The guide limits one read to 125 registers and the JSON sets `batch_size` to 100. The whole dataset needs about four requests per poll.

## 4. Measured Values

| Group | Registers (guide numbers) | Trip units |
| --- | --- | --- |
| Breaker status, IO status, trip cause, overrun, alarms, inhibit close | 32000–32023, 32340–32341 | A and E |
| Phase and neutral currents, maximum currents | 32028–32051 | A and E |
| Voltages, frequency, power, energy | 32056–32131 | E |
| Current and power demand | 32156–32169 | E |
| Maximum voltages, power factor, harmonic distortion | 32194–32241 | E |

- **Register numbers.** The CSV holds the guide's *Address* column in hex (`0x7D1B`), which is the register number minus one and is sent in the Modbus frame unchanged. Register 32028 in the guide is `0x7D1B` in the map.
- **Floats and energy.** Currents, voltages, power, power factor and harmonic distortion are IEEE 754 single floats. The energy counters are 64-bit integers in Wh, VARh or VAh that the unit column scales to kWh, kvarh or kVAh. Both are most significant register first, which is the MPG default, so no row needs an endian adjustment. The guide's worked example (registers 32096 to 32099 holding 0, 0, 23 and 38546) decodes to 1545.874 kWh in the tests.
- **Quality registers.** Each status register has a *validity* register before it. A bit set in the validity register means the matching bit is valid. Bit 15 of the status registers means the data is not available, and then every other bit must be ignored.
- **Harmonic distortion** is a ratio to the fundamental from 0 to 2, so 1.0 is 100 %.
- **Refresh rates.** The breaker refreshes energy counters and maximum values every 5 seconds, so those rows are read every 5th poll. Everything else refreshes every second.
- **Resets.** Maximum values clear with the reset minimum/maximum command and the resettable energy counters with the reset energies command. Both are in the command interface, which MPG does not map.

## 5. Static Registers and Signs

These rows change only through commands, so MPG reads them once per connection (`startup`):

| Variable | Register | Meaning |
| --- | --- | --- |
| `system_type` | 3314 | 30, 31, 40 or 41. Decides which neutral and phase-to-neutral values the breaker reports. |
| `power_flow_sign` | 3316 | 0: active power flows top to bottom (factory). 1: bottom to top. |
| `power_factor_sign` | 3318 | 0: IEC convention. 2: IEEE convention (factory). |
| `energy_accumulation_mode` | 3324 | 0: absolute (EpIn + EpOut). 1: signed (EpIn − EpOut). |
| `current_demand_window` | 3352 | Minutes, 5 to 60. |
| `power_demand_method` | 3354 | 0 sliding, 2 block, 5 synchronized to communication. |
| `power_demand_window` | 3355 | Minutes, 5 to 60. |
| `nominal_voltage` | 9616 | Volts, factory 400. |

The breaker applies the sign conventions itself, so power, power factor and energy rows are published exactly as the breaker reports them and need no formula. The startup rows tell you which convention is in force. A change made on the breaker is picked up at the next connection. The registers between these rows are undocumented in the guide, so the JSON lists them as unreadable and a startup request never spans them.

The system type decides what exists:

| System type | Neutral current | Phase-to-neutral voltage, per-phase power, per-phase power factor |
| --- | --- | --- |
| 30 (3-pole, neutral current transformer) | Yes | No |
| 31 (3-pole, none fitted) | No | No |
| 40 (3-pole, neutral voltage tap) | No | Yes |
| 41 (4-pole, or both fitted) | Yes | Yes |

## 6. What Each Trip Unit Reports

Type A (ammeter) trip units report currents only. Type E (energy) units add voltage, power, energy, demand, power factor and harmonic distortion. MPG reads the whole dataset, and Schneider documents that three read requests cover it, so a type A unit answers with unavailable values instead of refusing the read. Ignore the rows your trip unit does not support. If a read is rejected, check the trip unit firmware.

## 7. Not Mapped

- Dataset rows the guide marks for MasterPacT and ComPacT NS only (average and maximum power values, peak demand, per-order extras, current ground and earth-leakage maxima, MicroLogic P and H protection registers).
- The legacy dataset (registers 12000 to 12165), which duplicates the standard dataset for older masters.
- MicroLogic trip unit registers outside the dataset: identification, alarm and trip history, protection settings, SDx configuration, maintenance indicators and time-stamped information.
- BSCM module registers, IO module registers, and IFM and IFE interface registers.
- The command interface (registers 8000 to 8149), which resets values and changes the settings above.

## 8. SunEzy Inverters (No Register Map)

`schneider_sunezy` is a stub. The SunEzy string inverters (SunEzy 2000, 2800, 3000, 4000, 400E and 600E) were sold by Schneider Electric, and searches of Schneider's documentation and the usual data-logger guides found no Modbus register list for them.

What is documented:

- The inverter has an **RS232** port as standard, used by Schneider's *SunEzy Control* PC software.
- An optional **SunEzy RS485 communication card** connects the inverter to the *SunEzy Logger* data recorder and its monitoring service. The manuals describe that link only as the logger's interface and give no protocol.
- The Eniris controller documentation lists SunEzy 2000, 2800 and 4000 (and 400E and 600E) as RS485 devices, gives the A/B terminal mapping, and says RS232 units need an RS232-to-RS485 converter. It publishes no registers.
- The stub's `modbus_rtu`, 9600 baud settings are placeholders and are not confirmed against any inverter.

A map can only be built from a protocol document supplied by Schneider or an installer, or from a capture against a real inverter. To capture one, see [Analyze.md](../usage/Analyze.md).

## 9. Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| No reply at all | Wrong parity (use even), wrong address (factory 99 for IFM and BSCM, 255 for IFE) or A/B reversed. |
| Replies, but every status bit looks wrong | Bit 15 of the status register is set. The trip unit data is not available yet. |
| Voltage and power are blank or not-a-number | The trip unit is type A, or the system type is 30 or 31. |
| Neutral current missing | The system type is not 30 or 41. |
| Power or power factor has the wrong sign | Check `power_flow_sign` and `power_factor_sign`; the breaker, not MPG, applies them. |
| Exception 2 on a request | The trip unit firmware does not implement a register in that window. Read the dataset rows you need only, by masking the others in the web UI. |

## 10. Source Documents

- Schneider Electric, *ComPacT NSX – Modbus Communication User Guide*, DOCA0213EN-02 (06/2024), and the online edition of DOCA0091EN (Modbus Registers Tables, Standard Dataset Common Registers, Measurement Parameters).
- Schneider Electric, *SunEzy 2000, 2800, 3000, 4000 and 400E* and *SunEzy 600E* instruction manuals (communication chapter).
- Eniris, [SunEzy controller guide](https://docs.eniris.be/en/Controller/Devices/PV-hybrid-and-battery-inverters/Schneider%20sunezy).
- `protocols/schneider/schneider_compact_nsxe.json` and `schneider_compact_nsxe.holding_registry_map.csv`.
