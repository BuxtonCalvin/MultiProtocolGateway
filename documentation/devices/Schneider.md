# Schneider Electric — Scraper Setup Guide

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
- Documentation lists SunEzy 2000, 2800 and 4000 (and 400E and 600E) as RS485 devices, gives the A/B terminal mapping, and says RS232 units need an RS232-to-RS485 converter. It publishes no registers.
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
- Schneider Electric, *PM700 Instruction Bulletin* 63230-501-201A3 (4/2004), Appendix C, opened: <https://www.luckinslive.com/data/d2b26e18-dc8c-4714-af34-7f35b4dd45b6/df2e5875-65af-4a5b-9ba3-3d3070ae93df.PDF> (`schneider_pm200`).
- Schneider Electric, *PM200 series Installation and User Guide* 63230-510-200A1, search excerpts only: <https://manualzz.com/doc/en/5230450/schneider-electric-power-meter-pm200-user-guide>.
- Schneider Electric FAQ FA221536, *How to read kWh value from PM200 and PM700 Modbus registers?*, search excerpt: <https://www.se.com/us/en/faqs/FA221536>.
- Schneider Electric, *SunEzy 2000, 2800, 3000, 4000 and 400E* and *SunEzy 600E* instruction manuals (communication chapter).
- `protocols/schneider/schneider_compact_nsxe.json` and `schneider_compact_nsxe.holding_registry_map.csv`.

---

## Additional Schneider Electric Protocols From Public Previews

| Protocol | Model | Basis | Rows | Read disabled | Startup |
| --- | --- | --- | --- | --- | --- |
| `schneider_cm2000` | CM2000 | Preview only (partial) | 12 holding | 0 | 0 |
| `schneider_em4800` | EM4800 | Preview only (partial) | 12 holding | 0 | 1 |
| `schneider_em6400` | EM6400 | Preview only (partial) | 12 holding | 0 | 5 |
| `schneider_em7290` | EM7290 | Preview only (partial) | 12 holding | 0 | 3 |
| `schneider_iem3000` | iEM3000 | Secondary-source block | 38 holding | 5 | 4 |
| `schneider_ion7400` | ION7400 / ION9000 | Preview only (partial) | 12 holding | 0 | 2 |
| `schneider_ion7500_ion7550` | ION7500 / ION7550 | Preview only (partial) | 12 holding | 0 | 0 |
| `schneider_ion8800` | ION8800 | Preview only (partial) | 12 holding | 0 | 0 |
| `schneider_pm200` | PM200 series (PM210) | Manufacturer sibling document; see [PM200 series](#pm200-series) | 126 holding | 0 | 21 |
| `schneider_pm5000_pm5100_pm5300` | PM5000 / PM5100 / PM5300 | Secondary-source block | 43 holding | 10 | 8 |
| `schneider_pm5500_pm5560_pm5580` | PM5500 / PM5560 / PM5580 | Secondary-source block | 43 holding | 10 | 7 |
| `schneider_pm5650_pm5760` | PM5650 / PM5760 | Secondary-source block | 43 holding | 10 | 7 |
| `schneider_pm8000` | PM8000 | Preview only (partial) | 11 holding | 1 | 2 |
| `schneider_symmetra_px` | Symmetra PX | Preview only (partial) | 12 holding | 0 | 1 |

- `schneider_iem3000`: Schneider's common PowerLogic block (current, voltage, power, energy); core addresses cross-checked against the open-source mbmd meter driver (github.com/volkszaehler/mbmd, BSD-3-Clause), which names the manufacturer manual it was written from (iem3000.go); identity rows and the remaining rows follow Schneider's register list as recalled and are not independently confirmed.
- `schneider_pm5000_pm5100_pm5300`: Schneider's common PowerLogic block (current, voltage, power, energy); core addresses cross-checked against the open-source mbmd meter driver (github.com/volkszaehler/mbmd, BSD-3-Clause), which names the manufacturer manual it was written from (iem3000.go); identity rows and the remaining rows follow Schneider's register list as recalled and are not independently confirmed.
- `schneider_pm5500_pm5560_pm5580`: Schneider's common PowerLogic block (current, voltage, power, energy); core addresses cross-checked against the open-source mbmd meter driver (github.com/volkszaehler/mbmd, BSD-3-Clause), which names the manufacturer manual it was written from (iem3000.go); identity rows and the remaining rows follow Schneider's register list as recalled and are not independently confirmed.
- `schneider_pm5650_pm5760`: Schneider's common PowerLogic block (current, voltage, power, energy); core addresses cross-checked against the open-source mbmd meter driver (github.com/volkszaehler/mbmd, BSD-3-Clause), which names the manufacturer manual it was written from (iem3000.go); identity rows and the remaining rows follow Schneider's register list as recalled and are not independently confirmed.
- `schneider_pm8000`: Not mapped because the preview address cannot be interpreted: Over Demand Act Pwr Last (14320).

### PM200 Series

`schneider_pm200` replaces the two preview maps `schneider_pm200` and `schneider_pm210`: Schneider publishes one instruction bulletin and one register list for the series. Only the **PM210** has an RS485 port; the PM200 and PM200P do not communicate.

- **Source.** The rows follow the register list in the **PM700** bulletin (63230-501-201A3). The PM200 guide (63230-510-200A1) could only be read as search excerpts, which show the same layout and device ID 15201 (PM700: 15165). Check each value against the meter's display.
- **Addresses.** Wire address = register number minus 1, the Schneider convention also used by `schneider_iem3000`. The bulletin does not state it. If values read one register off, shift the map.
- **Scaling.** Registers 4105 to 4108 hold a power of ten (-4 to 4) for current, voltage, power and energy. They are read at startup and applied to the raw values, which are already primary values.
- **Not mapped.** Schneider's floating-point block (registers from 1000) is listed in *Series_PM200_PM700_Register_List.xls* (Schneider FAQ FA212154), which was not opened, so the integer block is used. The command interface and the write-only reset register are left out.
- **Removed preview rows.** The float row at register 1000 and the command rows from 7015 could not be confirmed.
- **Disagreement.** The bulletin calls registers 4006 to 4104 unsigned, so power in reverse flow has no documented sign.

Configuration follows the usual form; change `protocol_version` to the protocol you need.

``` ini
[transport.schneider]
transport = modbus_rtu
protocol_version = schneider_cm2000
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Schneider Electric
device_model = CM2000
```

### Accuracy and Limits

- **No map here has been confirmed on hardware.**
- A *preview only* map holds just the representative registers that a public device preview publishes (usually 12). It is a starting point, not a complete map. Integer values are published raw, without units, because the preview gives no scale.
- A *secondary-source block* map covers a core measurement block taken from an open-source driver, a shared MPG layout or a layout match. See the notes for each protocol.
- The preview does not state word order, baud rate or unit ID. High word first, 9600 baud and unit ID 1 are assumptions.
- If every value reads one register off, or floats look scrambled, adjust the CSV. The [Live Analysis tool](../../README.md#live-device-analysis) helps.
- The manufacturer's own register manual was not reviewed for these maps unless the notes say so. Request it from the maker to finish a map.

### Sources for These Protocols

- qbs-attribution:schneider_cm2000 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (schneider-electric/cm2000), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:schneider_cm2000 -->
- qbs-attribution:schneider_em4800 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (schneider-electric/em4800), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:schneider_em4800 -->
- qbs-attribution:schneider_em6400 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (schneider-electric/em6400), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:schneider_em6400 -->
- qbs-attribution:schneider_em7290 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (schneider-electric/em7290), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:schneider_em7290 -->
- qbs-attribution:schneider_iem3000 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (schneider-electric/iem3000), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:schneider_iem3000 -->
- qbs-attribution:schneider_ion7400 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (schneider-electric/ion7400), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:schneider_ion7400 -->
- qbs-attribution:schneider_ion7500_ion7550 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (schneider-electric/ion7500-ion7550), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:schneider_ion7500_ion7550 -->
- qbs-attribution:schneider_ion8800 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (schneider-electric/ion8800), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:schneider_ion8800 -->
- qbs-attribution:schneider_pm5000_pm5100_pm5300 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (schneider-electric/pm5000-pm5100-pm5300), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:schneider_pm5000_pm5100_pm5300 -->
- qbs-attribution:schneider_pm5500_pm5560_pm5580 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (schneider-electric/pm5500-pm5560-pm5580), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:schneider_pm5500_pm5560_pm5580 -->
- qbs-attribution:schneider_pm5650_pm5760 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (schneider-electric/pm5650-pm5760), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:schneider_pm5650_pm5760 -->
- qbs-attribution:schneider_pm8000 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (schneider-electric/pm8000), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:schneider_pm8000 -->
- qbs-attribution:schneider_symmetra_px Register preview from Quantum Bit Solutions 'Modbus Device Maps' (schneider-electric/symmetra-px), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:schneider_symmetra_px -->
- `protocols/schneider/schneider_cm2000.json` and its CSV map(s)
- `protocols/schneider/schneider_em4800.json` and its CSV map(s)
- `protocols/schneider/schneider_em6400.json` and its CSV map(s)
- `protocols/schneider/schneider_em7290.json` and its CSV map(s)
- `protocols/schneider/schneider_iem3000.json` and its CSV map(s)
- `protocols/schneider/schneider_ion7400.json` and its CSV map(s)
- `protocols/schneider/schneider_ion7500_ion7550.json` and its CSV map(s)
- `protocols/schneider/schneider_ion8800.json` and its CSV map(s)
- `protocols/schneider/schneider_pm200.json` and its CSV map(s)
- `protocols/schneider/schneider_pm5000_pm5100_pm5300.json` and its CSV map(s)
- `protocols/schneider/schneider_pm5500_pm5560_pm5580.json` and its CSV map(s)
- `protocols/schneider/schneider_pm5650_pm5760.json` and its CSV map(s)
- `protocols/schneider/schneider_pm8000.json` and its CSV map(s)
- `protocols/schneider/schneider_symmetra_px.json` and its CSV map(s)
