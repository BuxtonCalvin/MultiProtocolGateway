# Acrel DTSD1352-C - Scraper Setup Guide

> **Supported Models:** DTSD1352-C (CT-operated, 3×1(6)A) and the other DTSD1352 variants that share the manufacturer's register table (direct-connect 10(80)A, `-CH` harmonic option)
> **Protocol:** Modbus RTU over RS485 (`acrel_dtsd1352_c`)
> **Status:** Protocol available in MPG

---

## Table of Contents

1. [Overview](#1-overview)
2. [Meter Settings That Affect Scaling](#2-meter-settings-that-affect-scaling)
3. [Serial Settings](#3-serial-settings)
4. [What the Map Publishes](#4-what-the-map-publishes)
5. [Startup Read, History and Event Log](#5-startup-read-history-and-event-log)
6. [Word Order, Byte Order and Scaling](#6-word-order-byte-order-and-scaling)
7. [MPG Configuration](#7-mpg-configuration)
8. [Manufacturer Manual Errata](#8-manufacturer-manual-errata)
9. [Verification Status](#9-verification-status)
10. [Not Mapped](#10-not-mapped)
11. [Source Documents](#11-source-documents)

---

## 1. Overview

The DTSD1352 is a three-phase DIN-rail meter (three-phase 3-wire or 4-wire) sold under the Acrel name and also supplied for Sungrow inverters as the "Sungrow DTSD1352". Everything is read with Modbus function 03. Measurements are raw integers that the meter expects the reader to scale with the PT and CT ratios, so the map applies those ratios itself.

Registers that rarely change (the ratios, communication settings, pulse constant) are read **once per connection** instead of being polled, and the meter's history and event log are exposed as **record blocks** read the same way. Section 5 explains both.

## 2. Meter Settings That Affect Scaling

| Setting | Where | Effect in MPG |
| --- | --- | --- |
| PT ratio (menu `In` > `Pt`, register `0x008D`) | Meter keys or Modbus | Multiplies every voltage, power and energy value. Use 1 for direct voltage connection. |
| CT ratio (menu `In` > `Ct`, register `0x008E`) | Meter keys or Modbus | Multiplies every current, power and energy value. Use 1 for a direct-connect (80A) meter; for a CT-operated meter use the CT ratio, for example 40 for 200/5. |

**Set both correctly on the meter.** The map publishes `pt_ratio` and `ct_ratio`. They are startup rows: read when MPG connects and cached, and every scaled value uses the cached ratios. If you change a ratio at the meter, MPG picks it up at the next connection (restart MPG or reconnect). If the startup read could not get the ratios (see [section 5](#5-startup-read-history-and-event-log)), scaled rows publish the raw, unscaled value until a retry succeeds.

## 3. Serial Settings

| Setting | Value |
| --- | --- |
| Address | 1-247 |
| Baud | 1200, 2400, 4800, 9600, 19200 (the shipped protocol assumes 9600) |
| Data / parity / stop | 8 data bits; parity None or Even; 1 or 2 stop bits |

The manual does not state factory defaults; set the same values in `config.cfg`. The register table gives baud codes 1-4 (9600, 4800, 2400, 1200) only, although the menu also offers 19200.

## 4. What the Map Publishes

| Group | Registers | Default |
| --- | --- | --- |
| Phase voltage, line voltage, phase current, frequency | `0x0061`-`0x007A` | Polled |
| Active, reactive, apparent power per phase and total, power factor | `0x0164`-`0x017F` | Polled |
| Total, forward and reversing active energy; total, forward and reversing reactive energy | `0x0000`-`0x003A` (totals) | Polled |
| Forward active energy per phase | `0x0087`-`0x008C` | Polled |
| Voltage and current unbalance, DIDO/running status | `0x008F`-`0x0094` | Polled |
| PT/CT ratios, communication settings (address, baud, parity, stop bits), pulse constant | `0x003F`, `0x0040`, `0x008D`, `0x008E`, `0x0095` | **Startup** (read once per connection) |
| History records: last 48 months and last 90 days | `0x1001`-`0x1030`, `0x1101`-`0x115A` | Startup, Read Disabled until enabled |
| Event log: last 100 events | `0x3001`-`0x3064` | Startup, Read Disabled until enabled |
| Energy by tariff (sharp, peak, flat, valley) | `0x0002`-`0x003A` | Read Disabled |
| Maximum demand, daily maximum demand, current demand | `0x007B`-`0x0086`, `0x0180`-`0x019B` | Read Disabled |
| Max/Min voltage, current and power records | `0x0200`-`0x0280` | Read Disabled |
| Temperature (optional NTC probes) | `0x2000`-`0x2002` | Read Disabled |
| Real-time clock | `0x003C`-`0x003E` | Read Disabled |
| Harmonic data (`-CH` models): THD, harmonics 2-31, fundamental/harmonic V, I, P, Q | `0x05DD`-`0x06B2` | Read Disabled |
| Second RS485 path (dual-RS485 models) | `0x0096`, `0x0097` | Read Disabled |

Read Disabled rows (`RD` in the `writable` column) stay in the map but are not read. Enable them in the protocol editor when you have the option fitted or want them. Tariff energies need the meter's multi-tariff mode; the harmonic rows exist only on harmonic models. Clear commands do not exist in this register table, so there are no write-only rows.

## 5. Startup Read, History and Event Log

### Startup rows

A row whose `read interval` is `startup` is read once when MPG connects (and again after a reconnect) by the startup routine in `classes/discovery/startup.py`, then cached and added to every poll cycle's data. It is otherwise an ordinary row: listed in the register map, selectable, maskable and screenable in the web UI, with its normal unit, codes and adjustments. See [Startup Rows](../usage/protocols.md#startup-rows-read-once-per-connection).

If the first read is incomplete, it is retried at the start of a poll cycle, up to three more times, a minute apart. The log line `[acrel_dtsd1352_c] startup read: N values from R requests` says how it went.

### History records (assemblages)

The meter keeps the last 48 months and the last 90 days. Each is a **120-byte (60-register) assemblage** that can only be read whole: a read of 60 registers at `0x1001` returns last month, at `0x1002` the month before, up to `0x1030`; days are `0x1101` to `0x115A`. The records are addressed by number, not consecutive addresses, so the protocol declares them as [record blocks](../usage/protocols.md#record-blocks-history-and-event-logs) in the JSON and describes the layout once. Every record has the same layout:

| Word offset | Content | Variable suffix |
| --- | --- | --- |
| `0x00` | Frozen time: year (high byte, 20YY), month (low byte) | `_year`, `_month` |
| `0x01` | Frozen time: day (high), hour (low) | `_day`, `_hour` |
| `0x02`, `0x04`-`0x0A` | Forward active energy: total, sharp, peak, flat, valley (32-bit each) | `_forward_active_energy`, `_sharp`, `_peak`, `_flat`, `_valley` |
| `0x0C`-`0x14` | Reversing active energy, same five | `_reverse_active_energy…` |
| `0x16`-`0x1E` | Forward reactive energy, same five | `_forward_reactive_energy…` |
| `0x20`-`0x28` | Reversing reactive energy, same five | `_reverse_reactive_energy…` |
| `0x2A`, `0x2C`, `0x2E` | Active energy of phase A, B, C | `_forward_active_energy_l1` … `_l3` |
| `0x30`-`0x32` | Maximum forward active demand, time of occurrence (minute-hour, day-month) | `_max_forward_active_demand`, `_minute`, `_hour`, `_day`, `_month` |
| `0x33`-`0x35` | Maximum reversing active demand and its time | `_max_reverse_active_demand…` |
| `0x36`-`0x38` | Maximum forward reactive demand and its time | `_max_forward_reactive_demand…` |
| `0x39`-`0x3B` | Maximum reversing reactive demand and its time | `_max_reverse_reactive_demand…` |

Variable names are `history_month_<n>_<suffix>` and `history_day_<n>_<suffix>`; `<n>` = 1 is the most recent month or day. Energies are scaled like the live energies (`E = data × PT × CT × 0.01`).

### Event log

The meter keeps the last 100 events (`0x3001` for the latest, up to `0x3064`), 6 registers each: date (YY-MM), time (DD-hh), time (mm-ss), event number, event details, reserved. Variables are `event_<n>_year` … `event_<n>_second`, `event_<n>_number` and `event_<n>_details`.

The event numbers are in the `event_numbers` table of `acrel_dtsd1352_c.json` and shared by every record (`values` = `@event_numbers`), so `event_<n>_number_desc` carries the text:

| Number | Event |
| --- | --- |
| `0x0100` (256) | Power on |
| `0x0101` (257) | Power off |
| `0x0200` (512) | Clear |
| `0x0300` (768) | DO action |
| `0x0400` (1024) | UI record (alarm) |
| `0x0700` (1792) | Time calibration |

The meaning of `event_<n>_details` depends on the event: for Clear, 1 clear current energy, 2 clear history energy on flash, 3 clear maximum demand, 4 clear history energy, 5 clear maximum value in a period, 6 clear out; for DO action, 0 off, 1 on; for a UI record, bit flags 0-2 over-voltage A/B/C, 3-5 lose-voltage A/B/C, 6-8 reversing A/B/C, 9-11 over-current A/B/C, 12-14 low current A/B/C.

### Enabling records

All record fields ship Read Disabled, because more than 7,000 variables would be far too many to publish by default. Enable the ones you want in the protocol editor (for example `history_month_1_*` for last month's totals). A record is requested only when at least one of its fields is enabled, so a record you do not use costs no bus time. A meter without history (a basic model) answers none of the requests; MPG stops after three unanswered records in a block, so connecting is not held up.

A newly installed meter has fewer than 48 months of history; records that do not exist yet go unanswered and are skipped.

### Reserved registers

The manual lists many reserved ranges. A meter may refuse a request that touches one, so the JSON declares them under `unreadable_registers` and no poll or startup request ever spans one. For example, the voltage-and-current window is read as `0x0061`-`0x0066` and frequency (`0x0077`) as its own request, because `0x0067`-`0x0076` is reserved. Two documented blocks lie inside ranges the manual also marks reserved, and stay readable: the frozen-time registers `0x0121`-`0x0122` and the harmonic block `0x05DD`-`0x06B2`.

## 6. Word Order, Byte Order and Scaling

- **32-bit values (energies and power) are read high word first, big-endian bytes (ABCD)**, the MPG default, so no `Register_Endian` adjustment is used. The manual does not state the order; it was taken from AggSoft's DTSD1352 map (big-endian dwords). Confirm it on your meter ([section 9](#9-verification-status)).
- Active and reactive power are **signed** 32-bit (`INT`), negative = export. Apparent power and energies are unsigned (`UINT`). Power factor is signed 16-bit.
- Scaling follows the manufacturer's formulas:

| Quantity | Manufacturer formula | MPG |
| --- | --- | --- |
| Voltage | U = data × PT × 0.1 V | unit `0.1V`, then `x*{pt_ratio}` |
| Current | I = data × CT × 0.01 A | unit `0.01A`, then `x*{ct_ratio}` |
| Power (kW, kvar, kVA) | PQS = data × PT × CT × 0.001 | unit `0.001kW`, then `x*{power_scale}` |
| Energy (kWh, kvarh) | E = data × PT × CT × 0.01 | unit `0.01kWh`, then `x*{power_scale}` |
| Frequency | F = data × 0.01 Hz | unit `0.01Hz` |
| Power factor | PF = data × 0.001 | unit `0.001` |
| Unbalance | unit 0.1 % | unit `0.1%` |
| Temperature | 0.1 °C | unit `0.1°C` |

  `power_scale` (`{pt_ratio}*{ct_ratio}`) is defined once under `context_variables` in `acrel_dtsd1352_c.json`, so the PT×CT product is written in one place.
  
- **Byte-packed registers.** Several settings and the time fields share one register: register `0x003F` holds the address in its high byte and the baud code in its low byte; `0x0095` holds parity (high) and stop bits (low); `0x0091` holds two running-state bytes; the clock and every date/time in the history and event records are two bytes per register, first-named field in the high byte (confirmed by the manual's event-log example, `12 01 08 0A 01 01` = 2018-01-08 10:01:01). These are `BYTE` rows with a byte offset: `0x003F.0` is the high byte and `0x003F.1` the low byte, on Modbus integer words and raw bytes alike.

## 7. MPG Configuration

``` ini
transport = modbus_rtu
port = /dev/ttyUSB0
baud = 9600
unit_id = 1
protocol_version = acrel_dtsd1352_c
```

## 8. Manufacturer Manual Errata

| Manual | Used |
| --- | --- |
| Min apparent power of phase C listed at `027EH`; the total follows at `0280H` and every other record has a 4-register pitch | `0x027C` |
| Event number, details and reserved listed at `0004H`-`0006H` of an event record, but the worked example returns 6 registers with the event number in the fourth | Word offsets 3, 4, 5 |
| Line voltages labeled "A-B", "C-B", "A-C" in that order | `voltage_l1_l2`, `voltage_l2_l3` (labeled C-B), `voltage_l3_l1` (labeled A-C) |
| "Spike" energy | Named `sharp`, matching the tariff rate list ("1: sharp") |
| Baud code table has no code for 19200 | Not mapped as a code; the value is published as the raw code |
| `0x019B`-`0x01FF` listed as Reserved while `0x019B` is also a demand row | `0x019B` mapped as reverse reactive demand; reserved from `0x019C` |
| `0x00C4`-`0x0163` reserved, yet `0x0121`-`0x0122` documented (frozen time) | Reserved ranges split around them |
| `0x0285`-`0x06FF` reserved, yet the harmonic block `0x05DD`-`0x06B2` documented | Reserved ranges split around it |
| Current imbalance has no unit | 0.1 %, as the voltage imbalance above it |

## 9. Verification Status

The map follows the manufacturer's table but has not been run against a meter. These points rely on inference and should be checked once:

1. **Word order of 32-bit values.** Taken from AggSoft's map (big-endian dwords). Check that total active energy matches the meter display.
2. **Demand scaling** (live and in the history records). The manual says only "keep 3 decimal places"; the map applies PT × CT by analogy with the other power values. These rows are Read Disabled until checked.
3. **Reserved-register handling.** The map assumes the meter refuses a request that touches a reserved register, as the manual's "Reserve" entries suggest; if your meter tolerates them, nothing is lost by the extra requests.
4. **History and event records on your model.** Basic models may have no history. The record layouts follow the manual and its worked event example; compare one month and one event with the meter's display or the vendor software.
5. **Startup values after a meter-side change.** Ratios and communication settings are cached until the next connection by design.

## 10. Not Mapped

Time-zone and tariff-period tables (`0x0041`-`0x00C3` and the second block at `0x00B2`, plus the third and fourth lists at `0x0700`-`0x0729` and the eight-rate area at `0xE000`): they are static configuration and would make good startup rows, but the manual lists some periods twice and packs three bytes per period, so they are left for a later pass. Frozen-time settings (`0x0121`, `0x0122`), the time-of-occurrence registers that follow the live demand and Max/Min values, and the bit layout of the DIDO/over-voltage word (`0x008F`, published as a raw word) are also not mapped.

## 11. Source Documents

- Acrel, *DTSD1352 Installation and operation instruction V2.19* (history assemblages, event log, reserved ranges) and *V3.2* (register table, communication description)
- AggSoft, *Acrel (DTSD1352) - MODBUS Maps* (register list, big-endian dword types)
- `protocols/acrel/acrel_dtsd1352_c.json` and `acrel_dtsd1352_c.holding_registry_map.csv`

---

## Additional Acrel Protocols

| Protocol | Model | Basis | Rows | Read disabled | Startup |
| --- | --- | --- | --- | --- | --- |
| `acrel_acr10r` | ACR10R (ACR10RH) | Maker's manual | 82 holding | 0 | 11 |
| `acrel_adl100` | ADL100-ET | Maker's manual | 50 holding | 10 | 3 |
| `acrel_adl300` | ADL300 | Preview only (partial) | 12 holding | 0 | 0 |
| `acrel_pz300` | PZ300 | Third-party register table | 35 holding | 0 | 2 |
| `acrel_pz72_e3_p80_e3_pz96_e3` | PZ72-E3, P80-E3, PZ96-E3 | Maker's manual | 45 holding | 0 | 5 |
| `acrel_pz80` | PZ80 single phase | Maker's manual | 17 holding | 0 | 2 |

### ACR10R

- Source: Acrel, *External Roche Coil and Switched Transformer Harmonic Meter, Installation and operation instruction V1.5* (manual 167), <https://www.acrelenergy.com/uploads/file/three-phase-acr10r-d16te4-manual.pdf> (opened).
- Primary values: voltage = raw × PU / Ue, current = raw × PI / 1000, power and energy = raw × PI × PU / Ue / 10. PU, PI and Ue are startup rows, so restart MPG after changing them on the meter. Until they are read, values are raw.
- Manual disagreement: the register table puts the voltage coefficient at 14-15, a worked example says 13-14. The table is followed. The map computes from PU, PI and Ue and does not depend on the coefficient registers.
- Not stated: signedness of active and reactive power (read as signed; compare with the sign byte at 3001 if export looks wrong), and units of maximum demand and the 3002-3004 averages (not converted).
- The manual's default baud rate is 38400.
- Not mapped: harmonic spectra, wave samples, clock, event records, tariff schedules, alarm and transmission settings, extremes (3010-3137) and monthly history (1250-1379).
- A separate *single-phase* manual (ACR10R-DxxTE, manual 149 V1.3, <https://www.acrelenergy.com/uploads/file/single-phase-acr10r-d16te-manual.pdf>, opened) uses a **different register table**. Do not use this protocol for that model.

### ADL100-ET

- Sources (all opened): *ADL100-ET Installation and operation instruction* V2.8 (<https://www.jsacrel.cn/uploads/soft/230216/2-230216162142.pdf>) and V2.5 (<https://www.acrelenergy.com/uploads/file/adl100-et-manual.pdf>); *ADL100-EY, ADL300-EY* V1.0 (<https://www.acrel-global.com/Content/upload/PDF/202129798/manual.pdf>) for scales.
- The ADL100-ET manuals give addresses but no scale for the live block. Energy (0.01 kWh), power (0.001), power factor (0.001) and frequency (0.01 Hz) use the sibling ADL100-EY scales and are **unconfirmed**. Voltage and current are raw.
- The 32-bit word order and signedness are not stated.
- Not mapped: code, time zones and tariff time lists. The multi-rate energy block at E200H is partly mapped (totals only) and read disabled.

### ADL300

Still a preview map. Searched for an ADL300, ADL300-E or ADL300-ET register manual in English and Chinese. The only ADL300 table opened was for the prepaid **ADL300-EY** (manual 519 V1.0, link above). It shares the energy block at 0000H-0009H but reserves the area where the preview lists monthly energy, so it was not applied to this protocol.

### PZ300

- Source: AGG Software, *Acrel (PZ300) Measurement Data*, <https://www.aggsoft.com/modbus-data-logging/acrel-1.htm> (opened). No Acrel PZ300 manual was found.
- All values are raw. The source types them as 32-bit integers and mentions a scaling formula without giving it. If values look like nonsense, they may be IEEE floats: change the data type to `FLOAT32`.

### PZ72-E3, P80-E3, PZ96-E3

- Source: Acrel, *PZ Series programmable intelligent meters, Three phase electrical (E3/E4), V1.9* (manual 112), <https://www.acrelenergy.com/uploads/file/acrel-pz-energy-meter.pdf> (opened). Checked against the AGG Software table (link above, opened).
- Voltage, current and power = raw / 10000 × 10^(decimal point), with the decimal points read from 0023H and 0024H. P and Q signs come from the low byte of 0024H. PT and CT are not applied to these values: the manual does not say they are primary, but its decimal-point range (up to 10^7) implies it. Compare with the display.
- Primary energy (0047H) is the meter's float value in Wh or varh. Secondary energy (003FH) is published as read.
- V1.9 does not state the word order of 32-bit values. High word first is assumed, in line with a search excerpt of the related PZ96L-E4/KC manual (not opened in full).
- Units: the manual gives Wh and varh for the energy registers, while the AGG Software table says kWh and kvarh. The manual is followed.
- The manual's baud rate codes (0 = 38400 ... 3 = 4800) are used; its menu also offers other rates.

### PZ80 (single phase)

- Source: Acrel, *PZ Series programmable intelligent meters, single phase meters (AI, AV, E, DI, DV), Installation and Operation Instruction V1.8* (manual 003), section 6.4, <https://www.jsacrel.cn/uploads/soft/220927/2-22092G22H6.pdf> (opened).
- Each measurement has its own exponent register: reading = value x 10^(exponent - 3). The map applies it. P, Q and power factor are signed.
- Energy registers are in Wh and varh and are published in kWh and kvarh. **The manual disagrees with itself:** the word table says energy is the primary side and needs no ratio, while the worked example calls it secondary. The map applies no ratio. Compare with the display (menu `EP.EqE` selects the side shown).
- PT and CT ratios are published and applied to nothing. The manual shows voltage and current on the display as primary values.
- The manual lists PZ80-AI and PZ80-AV as current and voltage meters. Energy, power and frequency rows may not be meaningful on them.
- Default serial settings are 9600 8N1. Three-phase PZ80-E3 meters use `acrel_pz72_e3_p80_e3_pz96_e3` instead.

Configuration follows the usual form; change `protocol_version` to the protocol you need.

``` ini
[transport.acrel]
transport = modbus_rtu
protocol_version = acrel_acr10r
port = /dev/ttyUSB0
baudrate = 38400
address = 1
read_interval = 10
bridge = transport.mqtt
device_manufacturer = Acrel
device_model = ACR10R
```

### Accuracy and Limits

- **No map here has been confirmed on hardware.**
- The remaining bullets describe the preview-only map (ADL300).
- A *preview only* map holds just the representative registers that a public device preview publishes (usually 12). It is a starting point, not a complete map. Integer values are published raw, without units, because the preview gives no scale.
- A *secondary-source block* map covers a core measurement block taken from an open-source driver, a shared MPG layout or a layout match. See the notes for each protocol.
- The preview does not state word order, baud rate or unit ID. High word first, 9600 baud and unit ID 1 are assumptions.
- If every value reads one register off, or floats look scrambled, adjust the CSV. The [Live Analysis tool](../../README.md#live-device-analysis) helps.
- The manufacturer's own register manual was not reviewed for these maps unless the notes say so. Request it from the maker to finish a map.

### Sources for These Protocols

- qbs-attribution:acrel_adl300 Register preview from Quantum Bit Solutions 'Modbus Device Maps' (acrel/adl300), <https://github.com/Modbus-Monitor/modbus-device-maps>, licensed CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>). Adapted for MPG. <!-- qbs-attribution:acrel_adl300 -->
- `protocols/acrel/acrel_acr10r.json` and its CSV map(s)
- `protocols/acrel/acrel_adl100.json` and its CSV map(s)
- `protocols/acrel/acrel_adl300.json` and its CSV map(s)
- `protocols/acrel/acrel_pz300.json` and its CSV map(s)
- `protocols/acrel/acrel_pz72_e3_p80_e3_pz96_e3.json` and its CSV map(s)
- `protocols/acrel/acrel_pz80.json` and its CSV map(s)

### Covered by Existing Protocols

| Model | Use `protocol_version` | Note |
| --- | --- | --- |
| ADL3000 | `acrel_dtsd1352_c` | The preview's addresses and quantities match this layout. A register match only; not confirmed by the maker. |
