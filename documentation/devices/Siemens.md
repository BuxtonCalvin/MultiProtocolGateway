# Siemens SENTRON PAC — Scraper Setup Guide

> **Supported Models:** SENTRON PAC3200 (`siemens_pac3200`), PAC3220 and PAC3120 (`siemens_pac3220`), PAC2200 (`siemens_pac2200`), PAC4200 (`siemens_pac4200`)  
> **Protocols:** all Modbus TCP, port 502  
> **Status:** Protocols available in MPG. All four maps follow Siemens' own manuals. **None** has been confirmed on hardware by the maintainer

---

## Table of Contents

1. [Choosing the Protocol](#1-choosing-the-protocol)
2. [Switching the Meter to Modbus TCP](#2-switching-the-meter-to-modbus-tcp)
3. [Measured Values](#3-measured-values)
4. [Settings and Commands](#4-settings-and-commands)
5. [Reading Rules the Meter Enforces](#5-reading-rules-the-meter-enforces)
6. [MPG Configuration](#6-mpg-configuration)
7. [Troubleshooting](#7-troubleshooting)
8. [Verification Status](#8-verification-status)
9. [PAC3220, PAC2200 and PAC4200](#9-pac3220-pac2200-and-pac4200)
10. [Models Not Mapped](#10-models-not-mapped)
11. [Source Documents](#11-source-documents)

---

## 1. Choosing the Protocol

| Meter | Protocol | Transport | Port, unit ID |
| --- | --- | --- | --- |
| SENTRON PAC3200 (`7KM2112-0BA00-2AA0`, `7KM2112-0BA00-3AA0`, `7KM2111-1BA00-3AA0`) | `siemens_pac3200` | Modbus TCP | 502, 1 (assumed) |
| SENTRON PAC3220 (`7KM3220-0BA01-1DA0`, `7KM3220-1BA01-1EA0`); PAC3120 over a serial transport | `siemens_pac3220` | Modbus TCP | 502, 1 (assumed) |
| SENTRON PAC2200 (`7KM2200-2EA30-1JA1`, `7KM2200-2EA40-1JA1`, `7KM2200-2EA30-1HA1`, `7KM2200-2EA40-1HA1`) | `siemens_pac2200` | Modbus TCP | 502, 1 (assumed) |
| SENTRON PAC4200 (`7KM4212-0BA00-3AA0`, `7KM4211-1BA00-3AA0`) | `siemens_pac4200` | Modbus TCP | 502, 1 (assumed) |

The PAC3200 has an Ethernet port built in. Modbus RTU needs the optional PAC RS485 expansion module; its serial settings are in the map as Read Disabled rows (`serial_*`), because MPG talks to the meter over Ethernet.

The older stub `siemens_pac_energy_meter` (Modbus RTU, holding registers only) was replaced by this map. Its settings did not come from a Siemens document.

## 2. Switching the Meter to Modbus TCP

The meter ships speaking **SEAbus TCP**, not Modbus. On the display:

1. Press F4 to open the main menu and choose SETTINGS, then COMMUNICATION.
2. Enter the IP address, subnet mask and gateway (F4 edits, F3 moves along the digits, F2 changes a digit).
3. Change PROTOCOL from SEAbus TCP to MODBUS TCP with F2, confirm with F4.
4. Press F1 and confirm the restart prompt with F4.

Give the meter a fixed address on your router. The server port is 502.

## 3. Measured Values

Everything is read with function code 03 (function code 04 returns the same registers). Floats are IEEE 754 single precision over two registers, energy counters are IEEE 754 double precision over four registers (Wh on the wire, scaled to kWh by MPG), and **both are high word first**, the MPG default, so no row needs an adjustment. The meter applies the voltage and current transformer ratios itself; MPG shows primary-side values.

| Registers | Content |
| --- | --- |
| 1 to 73 | Phase and line voltages, currents, apparent, active and reactive power per phase, power factor, THD of voltage and current, frequency, averages, totals, and voltage and current unbalance |
| 75 to 143 | Maximum of each value above (not the unbalance); `max_` rows |
| 145 to 201 | Minimum of each value above (not THD); `min_` rows |
| 203 to 221 | Limit violations, device status, digital output and input status, active tariff, working hours, universal counter, parameter-change counters |
| 501 to 519 | Demand values of the last completed demand period |
| 801 to 837 | Ten energy counters in Wh, varh and VAh, tariffs 1 and 2 |

Active and reactive power are signed; the current direction is set for all phases at once with `invert_ct_polarity`. Per-phase power factor is an absolute value from 0 to 1, while the total power factor is signed.

How the wiring (`connection_type`) limits the values: a 3P4W meter measures everything, but a 3P3W or 1P2W meter cannot form some phase values, and the display shows them as `----`. Read the connection type first and ignore rows the wiring cannot produce.

The status words (`limit_violations`, `device_status`, `digital_output_status`, `digital_input_status`) publish their number as text, for example `16`. A matching `_desc` field names the set bits, joined by commas, from the tables in each protocol's JSON file. Set bits with no published name are left out of `_desc`.

## 4. Settings and Commands

| Registers | Content |
| --- | --- |
| 50001 to 50061 | Connection type, voltage and current transformer ratios, CT polarity, zero point suppression, demand period and synchronization, digital input and output, language, phase labels, display |
| 50063 to 50146 | Six limit monitors with enable, hysteresis, delay, logic operation, source, threshold and mode |
| 63001 to 63025 | IP address, subnet mask, gateway, bootloader version, password state, Ethernet protocol (and the RS485 module's serial settings) |
| 64001 to 64027 | Identification: manufacturer ID (42 is Siemens), order number, serial number, hardware and firmware version |
| 60002 to 60009, 65300 | Write-only commands: reset maximum and minimum values, reset an energy counter, synchronize the demand period, switch tariff, acknowledge diagnostics, switch output, apply a changed IP configuration |

Settings the meter lists as read-write are `RW` rows and are written with function code 16. The command registers are `WO` rows written with function code 06 and MPG never reads them. Resetting an energy counter is not undoable, so test with value 0 only when you mean to clear everything.

**Deliberately not mapped:** the I&M 1 to 4 block (64028 to 64116, plant identifier, location, installation date, comment, signature) and the identification of a module in slot 1 (64117 to 64143). Both must be read whole in one request that is larger than MPG's default batch.

## 5. Reading Rules the Meter Enforces

Siemens states that a read starting in the second register of a value, or a request that ends inside one, returns an error. The identification block (64001) must also be read whole, 27 registers at a time. MPG handles this as follows:

- All values start on odd offsets and are two or four registers wide, so a batch of 40 never ends inside a value.
- The identification block is mapped in full (including the I&M counters) so MPG reads it as one request.
- Registers between the documented ones are listed as `unreadable_registers` in `siemens_pac3200.json`, so a request never spans an undocumented gap.
- Identification, wiring, ratio, display and Ethernet settings are read once per connection (`startup`), the limit settings every 60th poll, and maxima, minima, demand values and counters every 10th poll.

## 6. MPG Configuration

```ini
[transport.siemens_pac]
transport = modbus_tcp
protocol_version = siemens_pac3200
host = 192.168.1.60
port = 502
address = 1
```

Use one transport section per meter. The meter accepts Modbus TCP connections only after the protocol switch in section 2. The unit identifier a TCP request must carry is not stated in the manual; 1 is assumed, and a meter that ignores it needs no change.

## 7. Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| Connection refused, or garbage replies | The meter is still on SEAbus TCP (section 2) |
| Illegal address or error on one read | A request started or ended inside a multi-register value; do not raise `batch_size` to an odd number or hand-pick odd ranges |
| Some phase values look wrong or missing | The connection type does not measure them (section 3); the display shows `----` for the same values |
| Power sign is reversed | CT polarity; set `invert_ct_polarity` instead of re-wiring |
| Voltage or current looks scaled | The transformer ratio settings (`primary_*`, `secondary_*`) do not match the installation |
| An energy counter stopped | Doubles overflow at 1.0e+12 Wh/varh/VAh, or the counter was reset through register 60004 |

## 8. Verification Status

The PAC3200 map follows the SENTRON PAC3200 manual (A5E01168664B-04, section 3.9) and was cross-checked against a published transcription of the same manual by Proxus. It follows the convention of the open-source mbmd driver for the PAC2200, which sends the manual's offsets unchanged. The PAC3220, PAC2200 and PAC4200 maps were read from the uploaded Siemens manuals the same way. Nothing has been run against any meter by the maintainer, so confirm the first readings (voltage, frequency, an energy counter) against the display. The unit identifier and the `limit_violations_counter` format (register 221, not specified by Siemens) are assumptions.

## 9. PAC3220, PAC2200 and PAC4200

These maps share the PAC3200's layout rules: floats are IEEE 754 single over two registers, energy counters are IEEE 754 double over four registers (Wh on the wire, scaled to kWh by the unit column, so MPG shows kWh, kvarh and kVAh), both high word first, so no row needs an adjustment. A request must not start or end inside a value. All three come from Siemens' own manuals.

| Protocol | Source manual | What is mapped | Not mapped |
| --- | --- | --- | --- |
| `siemens_pac3220` | PAC3120 and PAC3220 equipment manual, L1V30425208F_RS-AA_002 (07/2024), appendix A.1 | Measured values with maxima and minima, neutral current, displacement factors, status words, counters, demand values, the time, tariff and per-phase energy counters, settings 50001 to 50247 (including six limits), Ethernet, SNTP and aggregation settings, the identification block, commands 60000 to 60009 | I&M 1 to 4 (64028) and the module I&M blocks (64117, 64144), the one-register DI/DO module settings (51199 to 51764), FC02 status bits, FC0x14 demand and energy history files |
| `siemens_pac2200` | PAC2200 equipment manual, L1V30415167B-06 (12/2022), appendix A.1.3 | Measured values, neutral current, status words, counters, demand values, current-period values, the time, tariff and per-phase energy counters, MID secondary registers | Settings, communication parameters, device information and commands (A.1.10 to A.1.13), FC0x14 and 0x64 files. The meter has no maxima or minima |
| `siemens_pac4200` | PAC4200 system manual, A5E02316180B-05 (05/2019), appendix A.2.1 to A.2.4 and A.2.6 | Measured values with maxima and minima, harmonics, angles, status words, counters, sliding window demand, pulse counters, tariff and process energy counters | Date and time, the load profile, time-stamped maxima and minima, odd harmonics, aggregation (A.2.5, A.2.7 to A.2.13), settings, I&M and commands (A.2.14 to A.2.18) |

Things worth knowing:

- **PAC3220 Modbus TCP is off by default.** The port is configurable (chapter 8.15 of the manual; the setting `ip_port` is register 62999) and 0 switches Modbus TCP off. The PAC3120 has RS485 built in and uses the same table over a `modbus_rtu` transport section.
- **Unit typos in the manuals:** several energy rows list the wrong unit (for example export active energy as varh). MPG follows the register names.
- **32-bit float energy copies** (2801 to 2883) are Read Disabled rows because Siemens says to use the doubles for anything but display.
- **Writable counters:** the operating hours and universal counters, the PAC4200 pulse counters and the tariff and process energy counters are RW in the manuals, so use the commands (registers 60002 to 60009) to reset them.
- **PAC3220 factory reset** (register 60000, value 4711) is mapped as a write-only row. Treat it as destructive.
- **PAC4200 labels:** the manual labels the three Q1 reactive power rows (285 to 289) L1 each time; MPG names them by register order.
- **Status words** publish a number; `_desc` names the set bits. The PAC4200 limit logic bit is not named, because its position was not confirmed from the manual.

## 10. Models Not Mapped

| Model | Where the table is | Notes found |
| --- | --- | --- |
| SENTRON PAC2200CLP | Proxus lists a separate map for it | Not read; it may differ from the PAC2200 |
| PAC2200 settings, PAC4200 settings | Appendix A.1.10 to A.1.13 of the PAC2200 manual, A.2.14 to A.2.18 of the PAC4200 manual | Not mapped yet |
| SENTRON PAC1200, PAC1600, PAC3100, PAC3200T, PAC5200, SEM3 | Supported by a Node-RED community package, no table read | SEM3 registers are 4xxxx numbered (offset minus 40001) per the Aggsoft listing |
| SENTRON COM / Powercenter 1000/1100 | Siemens forum post with the Modbus register map spreadsheet (V7-2, 2025-12) | Maps wirelessly paired circuit protection devices |
| SICAM P (7KG775x) | Siemens manual E50417-B1076-C241-A5 | Registers from 40001 (4xxxx numbering) |

Pull requests adding these are welcome, and the Live Analysis tool can confirm the first readings.

## 11. Source Documents

- Siemens, *SENTRON PAC3200 Power Monitoring Device Manual*, A5E01168664B-04, [section 3.9 Ethernet port](https://cache.industry.siemens.com/dl/files/150/26504150/att_906558/v1/A5E01168664B-04_EN-US_122016_201612221316360495.pdf)
- Proxus, [Siemens PAC3200 Modbus register map](https://proxus.io/tools/modbus-register-maps/siemens/pac3200/) (a transcription of the same manual)
- Siemens, [SENTRON PAC4200 system manual](https://cache.industry.siemens.com/dl/files/595/34261595/att_951630/v1/manual_pac4200_en-US_en-US.pdf), A5E02316180B-05, appendix A.2
- Siemens, [SENTRON 7KM PAC2200 equipment manual](https://cache.industry.siemens.com/dl/files/835/109746835/att_1123515/v2/MAN_L1V30415167B-06_en_en-US.pdf), L1V30415167B-06, appendix A.1
- Siemens, SENTRON 7KM PAC3120 and PAC3220 equipment manual, L1V30425208F_RS-AA_002, appendix A.1 (Siemens support entry 109767307)
- Proxus register maps for the [PAC3220](https://proxus.io/tools/modbus-register-maps/siemens/pac3220/), [PAC2200](https://proxus.io/tools/modbus-register-maps/siemens/pac2200/) and [PAC4200](https://proxus.io/tools/modbus-register-maps/siemens/pac4200/), used as a cross-check of the first versions of these maps
- `protocols/siemens/siemens_pac3200.*`, `siemens_pac3220.*`, `siemens_pac2200.*` and `siemens_pac4200.*`

---

## Additional Siemens Protocols

| Protocol | Model | Basis | Rows | Read disabled | Startup |
| --- | --- | --- | --- | --- | --- |
| `siemens_sem3_series` | SEM3 Series | SEM3 user manual | 8906 holding | 0 | 1297 |
| `siemens_sicam_p` | SICAM P | Manufacturer manual | 90 holding | 0 | 8 |

Configuration follows the usual form; change `protocol_version` to the protocol you need.

``` ini
[transport.siemens]
transport = modbus_rtu
protocol_version = siemens_sicam_p
port = /dev/ttyUSB0
baudrate = 9600
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Siemens
device_model = SICAM P
```

### SICAM P

- Modbus RTU or ASCII over RS485, FC03. Baud rate, parity and slave address are parameterized on the meter; 9600 and 1 are assumed here.
- The meter can send measured values as floats (the delivery setting) or 16-bit integers (register 40050). The map needs floats; `measured_value_format` shows the setting.
- Order number, serial number, firmware, calibration date, value format and direction setting are read at startup.
- Status words are decoded as bit flags. The labels for relay outputs 3 to 6 depend on the I/O modules fitted.
- Harmonics, analog inputs and outputs, limit value setup, time and commands are not mapped.
- Not confirmed on hardware.

### SEM3 Series

- `siemens_sem3_series` follows the register tables of Siemens' user manual: alarm flags, measurement blocks for 63 single-phase, 62 dual-phase and 61 three-phase monitor IDs, system, status and communication registers, and double-precision energy. Not confirmed on hardware.
- **Limit what you read.** The map covers every monitor ID, so a full poll is very slow. List the variables you want in a [variable mask](../usage/protocols.md) file, one name per line, for example `three_phase_monitor_1_volts_phase_1`. Registers 20300 to 20303 (`monitor_status_1_to_16` and so on) show which monitors are communicating.
- Modbus RTU defaults are address 126, 38400 baud, even parity and 1 stop bit; set `parity = E` in the transport section. Modbus TCP uses port 502.
- Mini-monitor blocks (external 40301 to 42160) are not mapped: the manual gives their base addresses but no field layout. The write-only Global Resets register is not mapped.
- The manual gives the double-precision energy block both as external 424000 and internal 24000. The map uses 24000. If those values look shifted, compare them with the single-precision energy of the same monitor.
- The manual labels the apparent and reactive power resolution in VA and VAR but names the items Kilo-VAs and Kilo-VARs; the map uses kVA and kvar.
- The manual does not state the word order; high word first is assumed.

### Sources for These Protocols

- Siemens, [SEM3 Embedded Micro Metering Module User Manual](https://cache.industry.siemens.com/dl/files/928/109748928/att_924992/v1/SIE_MA16_SEM3UserManual_201707060739103020.pdf) (opened; Modbus Information chapter read from a supplied copy)
- Siemens, "Power Meter SICAM P Modbus Manual", E50417-B1076-C241-A5, release 11.2012, opened: <https://cache.industry.siemens.com/dl/files/374/109752374/att_934502/v1/MAN_SICAM_P_7KG775x_MODBUS_EN.pdf>
- `protocols/siemens/siemens_sem3_series.json` and `siemens_sicam_p.json` with their CSV maps

---

